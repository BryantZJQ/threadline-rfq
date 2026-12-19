import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from io import BytesIO
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook

from threadline.store import Store

BASE = "/api/v1/batches"


def test_api_envelope_and_limits(client, batch_id):
    assert client.get("/api/v1/health").json()["data"]["retrieval"] == "lexical"
    result = client.get(BASE + "?page=1&pageSize=1").json()
    assert result["code"] == 0
    assert result["data"]["total"] == 1
    summary = result["data"]["items"][0]
    assert summary["id"] == batch_id and summary["counts"] == {
        "match": 4,
        "clarify": 2,
        "conflict": 2,
    }
    assert datetime.fromisoformat(summary["createdAt"]).tzinfo
    for url, code in [
        (BASE + "?page=0", 400),
        (BASE + "?pageSize=101", 400),
        (BASE + "/bad_id", 400),
        (BASE + "/" + "e" * 32, 404),
        ("/api/v1/missing", 404),
    ]:
        resp = client.get(url)
        assert resp.status_code == code
        data = resp.json()
        assert data["code"] and data["data"] is None and "Traceback" not in resp.text
    assert client.get(BASE, headers={"Origin": "https://example.org"}).status_code == 403
    assert client.get(BASE, headers={"Host": "example.org"}).status_code == 403
    assert client.get(BASE).headers["cache-control"] == "no-store"
    assert client.get(BASE + "?page=2").json()["data"]["items"] == []


def test_preview_is_read_only(client):
    data = {
        "name": "RFQ.csv",
        "content": base64.b64encode(b"line,description,qty\n1,M6x20 SHCS,40").decode(),
        "role": "rfq",
    }
    response = client.post("/api/v1/previews", json=data).json()
    assert response["data"]["items"][0]["quantity"] == 40
    assert client.get(BASE).json()["data"]["total"] == 0
    assert client.post("/api/v1/previews", json=data | {"content": "???"}).status_code == 400


def test_idempotent_create(client, batch, batch_id):
    headers = {"Idempotency-Key": "test-batch"}
    assert (
        client.post(BASE, json=batch.model_dump(), headers=headers).json()["data"]["id"] == batch_id
    )
    assert (
        client.post(BASE, json=batch.model_dump() | {"title": "Other"}, headers=headers).status_code
        == 409
    )
    assert client.post(BASE, json=batch.model_dump()).status_code == 400
    assert (
        client.post(BASE, json=batch.model_dump() | {"extra": True}, headers=headers).status_code
        == 400
    )
    assert (
        client.post(BASE, json=batch.model_dump() | {"lines": []}, headers=headers).status_code
        == 400
    )
    assert client.get(BASE).json()["data"]["total"] == 1


def test_reviews_optimistic_lock_and_no_bypass(client, batch_id):
    path = f"{BASE}/{batch_id}"

    def submit(data, key="decision-A1"):
        return client.post(path + "/reviews", headers={"Idempotency-Key": key}, json=data)

    accept = {
        "line": "02",
        "version": 0,
        "decision": "accepted",
        "sku": "HX-1040-88",
        "note": "Reviewed once",
    }
    assert submit(accept | {"line": "01", "sku": "SC-0620-A2"}).status_code == 400
    assert submit(accept | {"line": "03", "sku": "SC-0830-12"}).status_code == 400
    assert submit(accept | {"sku": "HX-1045-88"}).status_code == 400
    for _ in range(2):
        assert submit(accept).json()["data"]["version"] == 1
    assert submit(accept, "second-tab").status_code == 409
    assert submit(accept | {"note": "changed"}).status_code == 409
    assert (
        submit(
            {"line": "01", "version": 0, "decision": "held", "sku": "SC-0620-A2"}, "wrong-sku"
        ).status_code
        == 400
    )
    record = client.get(path).json()["data"]
    assert len(record["history"]) == 1
    assert record["results"][1]["selected"] == "HX-1040-88"
    assert (
        submit({"line": "02", "version": 1, "decision": "open"}, "decision-A2").status_code == 201
    )
    assert client.get(path).json()["data"]["results"][1]["selected"] is None
    assert (
        submit({"line": "99", "version": 0, "decision": "held"}, "decision-Z1").status_code == 404
    )


def test_concurrent_create(tmp_path, batch):
    db = Store(tmp_path / "db.sqlite")
    with ThreadPoolExecutor(max_workers=5) as pool:
        ids = list(pool.map(lambda _: db.create(batch, "deduplicate", dense=False)["id"], range(8)))
    assert len(set(ids)) == db.list(1, 20)["total"] == 1


def test_delete_releases_idempotency_key(client, batch, batch_id):
    for _ in range(2):
        assert client.delete(BASE + "/" + batch_id).status_code == 200
    assert client.get(BASE + "/" + batch_id).status_code == 404
    r = client.post(BASE, headers={"Idempotency-Key": "test-batch"}, json=batch.model_dump())
    assert r.json()["data"]["id"] != batch_id


@pytest.mark.parametrize("loc", ["en", "zh"])
def test_bundle_includes_only_customer_data(client, batch_id, loc):
    path = f"{BASE}/{batch_id}"
    client.post(
        path + "/reviews",
        json={"line": "01", "version": 0, "decision": "held", "note": "staff secret"},
        headers={"Idempotency-Key": "review-11"},
    )
    reply = client.get(path + "/exports/zip?locale=" + loc).json()["data"]
    with ZipFile(BytesIO(base64.b64decode(reply["content"]))) as bundle:
        assert set(bundle.namelist()) == {"review.html", "review.xlsx", "buyer-questions.txt"}
        letter = bundle.read("buyer-questions.txt").decode()
        assert letter.count("Line ") == 4 and "Line 02" not in letter
        page = bundle.read("review.html").decode()
        assert "staff secret" not in page + letter
        assert page.count("<details open>") == 8
        assert "A2-70" in page and "A4-70" in page and "35 mm" in page
        xlsx = load_workbook(BytesIO(bundle.read("review.xlsx")))
        assert len(xlsx.worksheets) == 3
        sheet = xlsx.worksheets[0]
        assert sheet.max_row == 9 and sheet["C2"].value == 500
        assert sheet["E2"].value is None and sheet["E3"].value == "HX-1040-88"
        assert sheet.freeze_panes == "B2"
        assert xlsx.worksheets[2].max_row == 5
        assert all("staff secret" not in str(c.value) for s in xlsx for row in s for c in row)
        xlsx.close()


def test_literal_customer_text_in_exports(client, batch):
    raw = '=1+1 <img src="x">'
    batch.lines[0].description = raw
    new = client.post(
        BASE, headers={"Idempotency-Key": "literal-row"}, json=batch.model_dump()
    ).json()["data"]["id"]

    def export(kind):
        return base64.b64decode(
            client.get(f"{BASE}/{new}/exports/{kind}").json()["data"]["content"]
        )

    html = export("html").decode()
    assert "<img " not in html and "&lt;img" in html
    book = load_workbook(BytesIO(export("xlsx")))
    assert book.active["B2"].value == raw
    assert book.active["B2"].data_type == "s"
    book.close()


def test_evidence_endpoint(client, batch_id):
    path = f"{BASE}/{batch_id}/answers"
    result = client.post(path, json={"line": "01", "question": "原文在哪里？"}).json()["data"]
    assert result["facts"][0]["source"] == "rfq.csv · 2"
    assert result["facts"][1]["source"].startswith("catalog.csv")
    assert client.post(path, json={"line": "nope", "question": "Describe"}).status_code == 404
