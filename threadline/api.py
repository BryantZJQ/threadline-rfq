"""FastAPI surface for a loopback, single-user workbench."""

from __future__ import annotations

import base64
import binascii
import os
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlparse

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__
from .answers import answer, endpoint
from .ingest import ROOT, example, parse_file
from .reports import bundle, email, html_report, parsed, workbook
from .retrieval import Index, encoder_available
from .schema import (
    MAX_BYTES,
    AppError,
    Ask,
    Batch,
    Identifier,
    Label,
    Locale,
    Model,
    Product,
    Result,
    Review,
)
from .store import Store

PREFIX = "/api/v1"
Idempotency = Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[a-zA-Z0-9_.:-]{8,100}$")]
BatchId = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]


class Upload(Model):
    name: Label
    role: Literal["rfq", "catalog"]
    content: str = Field(min_length=1, max_length=4 * ((MAX_BYTES + 2) // 3))


class RowReview(Review):
    line: Identifier


class CatalogQuery(Model):
    query: str = Field(min_length=1, max_length=200)
    page: int = Field(default=1, ge=1, le=100000, strict=True)
    pageSize: int = Field(default=20, ge=1, le=100, strict=True)


def ok(data):
    return {"code": 0, "message": "ok", "data": data}


def error(status: int, code: int, message: str):
    return JSONResponse({"code": code, "message": message, "data": None}, status_code=status)


def build_app(database: Path | None = None, *, dense: bool | None = None) -> FastAPI:
    app = FastAPI(
        title="Threadline RFQ",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=PREFIX + "/openapi.json",
    )
    store = Store(database or Path(os.getenv("THREADLINE_DB", ".local/batches.sqlite3")))

    @app.middleware("http")
    async def local_boundary(request: Request, call_next):
        # The shipped frontend uses same-origin JSON. Reject cross-site requests
        # to localhost and unbounded request bodies before parsing their content.
        host = request.url.hostname
        if host not in {"localhost", "127.0.0.1", "::1", "testserver"}:
            return error(403, 40301, "Use the local address.")
        origin = request.headers.get("origin")
        if origin and (
            urlparse(origin).netloc != request.url.netloc
            or urlparse(origin).scheme != request.url.scheme
        ):
            return error(403, 40302, "Only same-origin requests are accepted.")
        if request.method in {"POST", "PATCH", "PUT"}:
            length = request.headers.get("content-length", "")
            if not length.isdecimal() or len(length) > 9 or int(length) > 6 * 1024 * 1024:
                return error(413, 41301, "Request body must be at most 6 MiB.")
            if request.headers.get("content-type", "").split(";")[0] != "application/json":
                return error(415, 41501, "Expected a JSON request.")
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'self'; object-src 'none'"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(AppError)
    async def business_error(_request, exc: AppError):
        return error(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def bad_request(_request, exc):
        first = exc.errors()[0]
        location = ".".join(str(v) for v in first["loc"][:4])
        message = f"Check {location}. Use the documented format and limits."
        if first["type"] == "value_error" and "Duplicate" in first["msg"]:
            message = "Use a unique SKU per catalog row and a unique ID per RFQ line."
        return error(400, 40002, message)

    @app.exception_handler(StarletteHTTPException)
    async def route_error(_request, exc):
        return error(
            exc.status_code, exc.status_code * 100, "Requested resource or method is unavailable."
        )

    @app.exception_handler(Exception)
    async def internal_error(_request, _exc):
        return error(
            500, 50001, "Processing failed. Check local storage and model files, then retry."
        )

    @app.get(PREFIX + "/health")
    def health():
        return ok(
            {
                "application": "Threadline RFQ",
                "version": __version__,
                "retrieval": "hybrid"
                if dense or (dense is None and encoder_available())
                else "lexical",
                "modelConfigured": bool(endpoint()),
                "limits": {"catalog": 2000, "lines": 200, "fileBytes": MAX_BYTES},
            }
        )

    @app.get(PREFIX + "/examples/fasteners")
    def demo():
        return ok(example().model_dump())

    @app.post(PREFIX + "/previews")
    def preview(upload: Upload):
        try:
            blob = base64.b64decode(upload.content, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise AppError("Cannot decode file.") from exc
        rows = parse_file(blob, upload.name, upload.role)
        return ok({"items": [row.model_dump() for row in rows], "total": len(rows)})

    @app.post(PREFIX + "/batches", status_code=201)
    def create(batch: Batch, key: Idempotency):
        return ok(store.create(batch, key, dense=dense))

    @app.get(PREFIX + "/batches")
    def list_batches(
        page: int = Query(1, ge=1, le=1_000_000), pageSize: int = Query(20, ge=1, le=100)
    ):
        return ok(store.list(page, pageSize))

    @app.get(PREFIX + "/batches/{batch_id}")
    def get(batch_id: BatchId):
        data = store.get(batch_id)
        return ok(data | {"draft": email(parsed(data))})

    @app.delete(PREFIX + "/batches/{batch_id}")
    def remove(batch_id: BatchId):
        return ok(store.delete(batch_id))

    @app.post(PREFIX + "/batches/{batch_id}/reviews", status_code=201)
    def review(batch_id: BatchId, review: RowReview, key: Idempotency):
        return ok(store.review(batch_id, review.line, review, key))

    @app.post(PREFIX + "/batches/{batch_id}/searches")
    def lookup(batch_id: BatchId, body: CatalogQuery):
        catalog = [Product.model_validate(p) for p in store.get(batch_id)["catalog"]]
        return ok(Index(catalog, dense=dense).lookup(body.query, body.page, body.pageSize))

    @app.post(PREFIX + "/batches/{batch_id}/answers")
    def ask(batch_id: BatchId, body: Ask):
        row = next(
            (r for r in store.get(batch_id)["results"] if r["request"]["line"] == body.line), None
        )
        if not row:
            raise AppError("Line not found.", 404, 40402)
        return ok(answer(Result.model_validate(row), body))

    @app.get(PREFIX + "/batches/{batch_id}/exports/{kind}")
    def export(batch_id: BatchId, kind: Literal["xlsx", "zip", "html"], locale: Locale = "en"):
        record = store.get(batch_id)
        if kind == "xlsx":
            raw = workbook(record, locale)
        elif kind == "html":
            raw = html_report(record, locale).encode()
        else:
            raw = bundle(record, locale)
        return ok(
            {
                "filename": f"Threadline-{batch_id[:8]}-{locale}.{kind}",
                "content": base64.b64encode(raw).decode("ascii"),
            }
        )

    dist = ROOT / "frontend" / "dist"
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    def home():
        if not (dist / "index.html").exists():
            raise AppError("Build the frontend first with npm ci and npm run build.", 503, 50301)
        return FileResponse(dist / "index.html")

    return app
