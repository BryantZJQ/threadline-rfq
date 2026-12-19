import sys

import httpx
import pytest

from scripts.example_report import render
from threadline import __main__ as cli
from threadline.ingest import DEMO


@pytest.mark.parametrize("data", [{"ok": True}, None, {"data": {"application": "Other"}}])
def test_probe_wrong_service(monkeypatch, data):
    monkeypatch.setattr(cli.httpx, "get", lambda *_a, **_kw: httpx.Response(200, json=data))
    assert not cli.running("http://127.0.0.1:8765")


def test_open_reuses_existing_server(monkeypatch, client):
    body = client.get("/api/v1/health").json()
    visited = []
    monkeypatch.setattr(cli.httpx, "get", lambda *_a, **_kw: httpx.Response(200, json=body))
    monkeypatch.setattr(cli.webbrowser, "open_new_tab", visited.append)
    monkeypatch.setattr(sys, "argv", ["threadline", "serve", "--open"])
    cli.main()
    assert visited == ["http://127.0.0.1:8765"]


def test_opens_only_after_success(monkeypatch):
    calls = [False, True]
    visited = []
    monkeypatch.setattr(cli, "running", lambda _: calls.pop(0))
    monkeypatch.setattr(cli.time, "sleep", lambda _: None)
    monkeypatch.setattr(cli.webbrowser, "open_new_tab", visited.append)
    cli.open_ready(8888)
    assert not calls
    assert visited == ["http://127.0.0.1:8888"]


def test_start_without_models(monkeypatch, tmp_path):
    monkeypatch.delenv("THREADLINE_LLM_URL", raising=False)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "Popen", lambda *_a, **_kw: pytest.fail("unexpected runtime launch"))
    with cli.local_chat(True):
        assert not cli.os.getenv("THREADLINE_LLM_URL")


def test_downloadable_report_is_current():
    assert (DEMO / "review.html").read_text(encoding="utf-8") == render()
