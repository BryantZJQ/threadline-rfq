import sys
from zipfile import ZipFile

import pytest
from pydantic import ValidationError

from threadline.__main__ import main
from threadline.agent import analyze
from threadline.ingest import DEMO, parse_file
from threadline.schema import AppError, RequestLine


def test_cli_creates_without_clobbering(tmp_path, monkeypatch, capsys):
    target = tmp_path / "output.zip"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "threadline",
            "match",
            "--rfq",
            str(DEMO / "rfq.csv"),
            "--catalog",
            str(DEMO / "catalog.csv"),
            "--out",
            str(target),
            "--lexical",
        ],
    )
    main()
    assert "8 rows" in capsys.readouterr().out
    with ZipFile(target) as archive:
        assert archive.testzip() is None
    with pytest.raises(SystemExit):
        main()


def test_separate_fields():
    source = "行号,品名,规格,等级,标准,数量,单位\n1,内六角螺钉,M6×20,A4-70,ISO 4762,200,件"
    row = parse_file(source.encode(), "a.csv", "rfq")[0]
    assert row.description == "内六角螺钉 M6×20 A4-70 ISO 4762"
    assert row.quantity == 200
    with pytest.raises(AppError, match="packs"):
        parse_file(source.replace(",件", ",箱").encode(), "a.csv", "rfq")
    catalog = "SKU,Product,Size,Grade,Finish,Standard\nX,Hex bolt,M10x40,8.8,Zinc plated,DIN933"
    item = parse_file(catalog.encode(), "b.csv", "catalog")[0]
    assert item.description == "Hex bolt M10x40 8.8 DIN933 Zinc plated"


def test_nut_class_in_its_own_column():
    from threadline.specs import extract

    row = parse_file(b"sku,description,size,grade\nNT,Hex nut,M10,8", "nuts.csv", "catalog")[0]
    parsed = extract(row.description)
    assert parsed.grade == "8" and not parsed.notes


def test_catalog_pack_size_is_not_unit_price(batch):
    batch.catalog[4].description += " 50 pcs"
    batch.lines = [RequestLine(row=1, line="1", description="SHCS M8x25 DIN912 12.9", quantity=55)]
    result = analyze(batch, dense=False)[0][0]
    assert result.status == "clarify"
    assert "catalog_pack_size" in result.candidates[0].specs.notes


def test_validate_quantities_even_without_preview():
    for text in ["SHCS -3 pcs", "M6x20 20 pcs"]:
        with pytest.raises(ValidationError):
            RequestLine(row=1, line="1", description=text, quantity=3)


def test_cross_language_lookup(client, batch_id):
    path = f"/api/v1/batches/{batch_id}/searches"

    def lookup(query, **kwargs):
        return client.post(path, json={"query": query, **kwargs}).json()["data"]

    response = lookup("M6x20 Socket head cap screw")
    assert response["method"] == "fields"
    assert {p["sku"] for p in response["items"]} == {"SC-0620-A2", "SC-0620-A4"}
    assert lookup("NT-08-A4")["method"] == "sku"
    assert lookup("M19 flat washers")["total"] == 0
    assert lookup("M8", pageSize=2)["total"] > 2
    assert len(lookup("M8", pageSize=2)["items"]) == 2
    assert client.post(path, json={"query": "M8", "pageSize": 101}).status_code == 400
    assert lookup("Flat washer with a special coating")["partial"]
