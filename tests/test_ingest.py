import io
from zipfile import ZipFile

import pytest
import xlsxwriter
from reportlab.pdfgen.canvas import Canvas

from threadline.ingest import parse_file
from threadline.schema import MAX_BYTES, AppError


@pytest.mark.parametrize(
    ("raw", "name", "qty"),
    [
        ("Flat washer M8 A2 1,000 pcs", "a.txt", 1000),
        ("M6x20 socket cap A2-70", "a.txt", None),
        ("01\tHex nuts M8 A2-70\t100", "a.tsv", 100),
        ("description,qty\nHex nuts M8 A2-70,4", "a.csv", 4),
        ("序号,品名,数量\nA-1,六角螺母 M8,88", "a.csv", 88),
        ("description;quantity\nhex nuts M8;4 pcs", "a.csv", 4),
        ('\ufeff"line","description","quantity"\n"A","Flat washers, M8","1,500"', "a.csv", 1500),
    ],
)
def test_text_import(raw, name, qty):
    rows = parse_file(raw.encode(), name, "rfq")
    assert len(rows) == 1 and rows[0].quantity == qty


@pytest.mark.parametrize(
    ("raw", "name", "role"),
    [
        (b"", "a.txt", "rfq"),
        (b"junk", "file.exe", "rfq"),
        (b"\xff\xff", "file.csv", "rfq"),
        (b"Not a workbook", "a.xlsx", "catalog"),
        (b"sku,description\nX,one\nx,two", "a.csv", "catalog"),
        (b"line,description,qty\nX,one,1\nX,two,1", "a.csv", "rfq"),
        (b"description,qty\nitem,0", "a.csv", "rfq"),
        (b"description,qty\nitem,1.1", "a.csv", "rfq"),
        (b"description,qty\nitem 2 pcs,1", "a.csv", "rfq"),
        (b"description,qty\nitem,2 cartons", "a.csv", "rfq"),
        (b"description,qty\nitem,-2", "a.csv", "rfq"),
        (b"description,qty\nitem,1000000001", "a.csv", "rfq"),
        (b"sku,description,secret\nX,one,two", "a.csv", "catalog"),
        (b"sku,description\nabc,test", "a.csv", "rfq"),
        (b"sku,description\nabc,item,unknown", "a.csv", "catalog"),
        (b"line,description,description\n1,a,b", "a.csv", "rfq"),
        (b"line,description,qty\n", "a.csv", "rfq"),
        (b'line,description\n1,"open quote', "a.csv", "rfq"),
        (b"A" * 501, "a.txt", "rfq"),
        (b"a\n" * 201, "a.txt", "rfq"),
        (b"x" * (MAX_BYTES + 1), "a.txt", "rfq"),
    ],
)
def test_reject_bad_inputs(raw, name, role):
    with pytest.raises(AppError):
        parse_file(raw, name, role)


def test_format_identity():
    rows = parse_file(
        "sku,description\n0003,六角螺母 M8\n\nB-9,螺栓".encode(), r"C:\temp\catalog.csv", "catalog"
    )
    assert rows[0].sku == "0003"
    assert rows[1].source == "catalog.csv" and rows[1].row == 4


def xlsx(*, formula=False, multisheet=False):
    fp = io.BytesIO()
    with xlsxwriter.Workbook(fp, {"in_memory": True}) as wb:
        sheet = wb.add_worksheet()
        sheet.write_row(0, 0, ["line", "description", "quantity"])
        sheet.write_row(1, 0, ["003", "M6x20 A2-70 SHCS", "=1+1" if formula else 10])
        if multisheet:
            wb.add_worksheet()
    return fp.getvalue()


def test_xlsx():
    line = parse_file(xlsx(), "book.xlsx", "rfq")[0]
    assert line.line == "003" and line.row == 2 and line.quantity == 10
    for bad in [xlsx(formula=True), xlsx(multisheet=True)]:
        with pytest.raises(AppError):
            parse_file(bad, "book.xlsx", "rfq")


def test_external_links_rejected():
    fp = io.BytesIO()
    with ZipFile(fp, "w") as z:
        z.writestr("xl/externalLinks/externalLink1.xml", "")
    with pytest.raises(AppError, match="external links"):
        parse_file(fp.getvalue(), "file.xlsx", "rfq")


def pdf(lines):
    fp = io.BytesIO()
    page = Canvas(fp)
    for raw in lines:
        if raw:
            page.drawString(50, 700, raw)
        page.showPage()
    page.save()
    return fp.getvalue()


def test_pages():
    lines = parse_file(pdf(["SHCS M6x20 40 pcs", "Nut M8 20 pcs"]), "a.pdf", "rfq")
    assert len(lines) == 2 and lines[1].source == "a.pdf p.2"
    assert lines[1].line == "02" and lines[0].quantity == 40
    with pytest.raises(AppError, match="no selectable text"):
        parse_file(pdf(["SHCS", ""]), "a.pdf", "rfq")
    with pytest.raises(AppError, match="12 pages"):
        parse_file(pdf(["Item"] * 13), "a.pdf", "rfq")
