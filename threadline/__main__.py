"""Run the local UI or process two files directly without a web server."""

from __future__ import annotations

import argparse
import os
import sys
import time
import webbrowser
from contextlib import contextmanager
from pathlib import Path
from subprocess import DEVNULL, Popen
from threading import Thread

import httpx
import uvicorn
from pydantic import ValidationError

from .agent import analyze
from .api import build_app
from .ingest import ROOT, parse_file
from .reports import bundle
from .schema import MAX_BYTES, AppError, Batch


@contextmanager
def local_chat(enabled: bool):
    """Optional Windows runtime. Start only a known loopback process and own its lifetime."""
    exe = ROOT / ".models" / "runtime" / "llama-server.exe"
    model = ROOT / ".models" / "qwen" / "qwen2.5-1.5b-instruct-q4_k_m.gguf"
    if not enabled or os.getenv("THREADLINE_LLM_URL") or not (exe.exists() and model.exists()):
        yield
        return
    proc = Popen(
        [
            str(exe),
            "--model",
            str(model),
            "--alias",
            "threadline",
            "--host",
            "127.0.0.1",
            "--port",
            "8766",
            "--ctx-size",
            "4096",
            "--threads",
            "4",
            "--parallel",
            "1",
            "--no-ui",
            "--no-slots",
            "--offline",
            "--log-disable",
        ],
        stdin=DEVNULL,
        stdout=DEVNULL,
        stderr=DEVNULL,
    )
    try:
        for _ in range(60):
            if proc.poll() is not None:
                break
            try:
                if (
                    httpx.get(
                        "http://127.0.0.1:8766/health", timeout=0.5, trust_env=False
                    ).is_success
                    and proc.poll() is None
                ):
                    os.environ["THREADLINE_LLM_URL"] = "http://127.0.0.1:8766/v1"
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.25)
        if not os.getenv("THREADLINE_LLM_URL"):
            print("Local chat was unavailable. Evidence-only answers remain enabled.")
        yield
    finally:
        os.environ.pop("THREADLINE_LLM_URL", None)
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=10)


def read(path: Path, role):
    with path.open("rb") as handle:
        return parse_file(handle.read(MAX_BYTES + 1), path.name, role)


def running(url: str) -> bool:
    try:
        response = httpx.get(url + "/api/v1/health", timeout=0.5, trust_env=False)
        return response.is_success and response.json()["data"]["application"] == "Threadline RFQ"
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        return False


def open_ready(port: int):
    url = f"http://127.0.0.1:{port}"
    for _ in range(60):
        if running(url):
            webbrowser.open_new_tab(url)
            return
        time.sleep(0.25)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="cmd", required=True)
    serve = subs.add_parser("serve")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument(
        "--open", action="store_true", help="Open the local workbench in your browser"
    )
    serve.add_argument(
        "--local-chat", action="store_true", help="Start bundled-path llama-server if installed"
    )
    match = subs.add_parser("match")
    match.add_argument("--rfq", type=Path, required=True)
    match.add_argument("--catalog", type=Path, required=True)
    match.add_argument("--out", type=Path, required=True)
    match.add_argument("--locale", choices=["zh", "en"], default="en")
    for p in (serve, match):
        p.add_argument("--lexical", action="store_true", help="Use BM25 without embeddings")
    args = parser.parse_args()
    dense = False if args.lexical else None
    if args.cmd == "serve":
        if not 1024 <= args.port <= 65535:
            parser.error("Choose a port between 1024 and 65535")
        url = f"http://127.0.0.1:{args.port}"
        if args.open and running(url):
            webbrowser.open_new_tab(url)
            return
        with local_chat(args.local_chat):
            if args.open:
                Thread(target=open_ready, args=(args.port,), daemon=True).start()
            uvicorn.run(
                build_app(dense=dense), host="127.0.0.1", port=args.port, proxy_headers=False
            )
    else:
        if args.out.suffix.lower() != ".zip":
            parser.error("Choose a new .zip output path")
        try:
            batch = Batch(
                title=args.rfq.stem,
                lines=read(args.rfq, "rfq"),
                catalog=read(args.catalog, "catalog"),
            )
            results, mode = analyze(batch, dense=dense)
            blob = bundle(
                {"title": batch.title, "results": [r.model_dump() for r in results]}, args.locale
            )
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("xb") as fp:
                fp.write(blob)
            print(
                f"{len(results)} rows · {sum(bool(r.question) for r in results)} questions · {mode} · {args.out}"
            )
        except (AppError, OSError, ValidationError) as exc:
            message = (
                "Check IDs, required fields and row limits."
                if isinstance(exc, ValidationError)
                else str(exc)
            )
            sys.exit(message)


if __name__ == "__main__":
    main()
