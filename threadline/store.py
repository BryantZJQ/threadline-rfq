"""Small local store with durable idempotency and optimistic row versions."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from collections import Counter
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from .agent import analyze
from .schema import AppError, Batch, Result, Review


def fingerprint(data) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def summary(record: dict) -> dict:
    return {key: record[key] for key in ("id", "title", "createdAt", "engine")} | {
        "lines": len(record["results"]),
        "products": len(record["catalog"]),
        "counts": dict(Counter(r["status"] for r in record["results"])),
        "reviewed": sum(r["decision"] != "open" for r in record["results"]),
    }


def load(conn: sqlite3.Connection, batch_id: str) -> dict:
    row = conn.execute("SELECT payload FROM batches WHERE id=?", (batch_id,)).fetchone()
    if not row:
        raise AppError("This batch no longer exists.", 404, 40401)
    return json.loads(row[0])


def replay(conn: sqlite3.Connection, key: str, digest: str):
    previous = conn.execute("SELECT digest,reply FROM writes WHERE key=?", (key,)).fetchone()
    if not previous:
        return None
    if previous[0] != digest:
        raise AppError("This idempotency key was already used for another request.", 409, 40901)
    return json.loads(previous[1])


class Store:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS batches (
                    id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                    overview TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS writes (
                    key TEXT PRIMARY KEY, digest TEXT NOT NULL, reply TEXT NOT NULL,
                    batch_id TEXT NOT NULL REFERENCES batches(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS newest ON batches(created_at DESC,id);
            """)

    @contextmanager
    def connect(self, *, write: bool = False):
        con = sqlite3.connect(self.path, timeout=10)
        try:
            con.execute("PRAGMA foreign_keys=ON")
            if write:
                con.execute("BEGIN IMMEDIATE")
            with con:
                yield con
        finally:
            con.close()

    def list(self, page: int, size: int):
        with self.connect() as con:
            con.execute("BEGIN")
            total = con.execute("SELECT COUNT(*) FROM batches").fetchone()[0]
            rows = con.execute(
                "SELECT overview FROM batches ORDER BY created_at DESC,id LIMIT ? OFFSET ?",
                (size, (page - 1) * size),
            )
            return {
                "items": [json.loads(r[0]) for r in rows],
                "total": total,
                "page": page,
                "pageSize": size,
            }

    def get(self, batch_id: str):
        with self.connect() as con:
            return load(con, batch_id)

    def create(self, batch: Batch, key: str, *, dense: bool | None = None):
        digest = fingerprint(batch.model_dump())
        with self.connect() as con:
            if old := replay(con, key, digest):
                return old
        # Expensive inference runs outside the write lock. The second check is
        # required when an HTTP retry arrives while a worker is still computing.
        results, engine = analyze(batch, dense=dense)
        record = {
            "id": uuid.uuid4().hex,
            "title": batch.title,
            "createdAt": now(),
            "engine": engine,
            "catalog": [p.model_dump() for p in batch.catalog],
            "results": [r.model_dump() for r in results],
            "history": [],
        }
        response = {"id": record["id"]}
        with self.connect(write=True) as con:
            if old := replay(con, key, digest):
                return old
            con.execute(
                "INSERT INTO batches VALUES(?,?,?,?)",
                (
                    record["id"],
                    record["createdAt"],
                    json.dumps(summary(record)),
                    json.dumps(record, ensure_ascii=False),
                ),
            )
            con.execute(
                "INSERT INTO writes VALUES(?,?,?,?)",
                (key, digest, json.dumps(response), record["id"]),
            )
        return response

    def review(self, batch_id: str, line: str, review: Review, key: str):
        digest = fingerprint([batch_id, line, review.model_dump()])
        with self.connect(write=True) as con:
            if old := replay(con, key, digest):
                return old
            record = load(con, batch_id)
            result = next((r for r in record["results"] if r["request"]["line"] == line), None)
            if not result:
                raise AppError("Line not found.", 404, 40402)
            r = Result.model_validate(result)
            if r.version != review.version:
                raise AppError("This line changed in another window. Reload the batch.", 409, 40902)
            if review.decision == "accepted":
                if (
                    r.status != "match"
                    or not r.candidates
                    or review.sku != r.candidates[0].product.sku
                ):
                    raise AppError(
                        "Only a single fully checked match can be accepted. Resolve exceptions in a new batch."
                    )
            elif review.sku is not None:
                raise AppError("An open or held item cannot carry an approved SKU.")
            result.update(
                decision=review.decision,
                note=review.note,
                selected=review.sku,
                version=r.version + 1,
            )
            record["history"].append(
                {
                    "line": line,
                    "at": now(),
                    "decision": review.decision,
                    "sku": review.sku,
                    "note": review.note,
                    "version": r.version + 1,
                }
            )
            response = {"line": line, "version": r.version + 1}
            con.execute(
                "UPDATE batches SET overview=?,payload=? WHERE id=?",
                (json.dumps(summary(record)), json.dumps(record, ensure_ascii=False), batch_id),
            )
            con.execute(
                "INSERT INTO writes VALUES(?,?,?,?)", (key, digest, json.dumps(response), batch_id)
            )
            return response

    def delete(self, batch_id: str):
        with self.connect(write=True) as con:
            con.execute("DELETE FROM batches WHERE id=?", (batch_id,))
            return {"id": batch_id}
