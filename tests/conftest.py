import pytest
from fastapi.testclient import TestClient

from threadline.agent import analyze
from threadline.api import build_app
from threadline.ingest import example


@pytest.fixture
def batch():
    return example()


@pytest.fixture
def results(batch):
    return analyze(batch, dense=False)[0]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("THREADLINE_LLM_URL", raising=False)
    with TestClient(build_app(tmp_path / "test.sqlite3", dense=False)) as http:
        yield http


@pytest.fixture
def batch_id(client, batch):
    response = client.post(
        "/api/v1/batches", json=batch.model_dump(), headers={"Idempotency-Key": "test-batch"}
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]
