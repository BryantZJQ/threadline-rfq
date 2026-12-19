"""Import text, value-only sheets and simple text PDFs without silently losing rows."""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Literal
from zipfile import ZipFile

from openpyxl import load_workbook
from pydantic import ValidationError
from pypdf import PdfReader

from .schema import (
    MAX_BYTES,
    MAX_CATALOG,
    MAX_LINES,
    QUANTITY,
    AppError,
    Batch,
    Product,
    RequestLine,
)

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples"
Role = Literal["catalog", "rfq"]
ALIASES = {
    "sku": {
        "sku",
        "partnumber",
        "partno",
        "itemcode",
        "料号",
        "产品编号",
        "货号",
        "物料编码",
        "编码",
    },
    "line": {"line", "lineno", "item", "id", "序号", "行号", "编号"},
    "description": {
        "description",
        "product",
        "name",
        "productname",
        "名称",
        "品类",
        "itemdescription",
        "产品名称",
        "描述",
        "产品描述",
        "规格描述",
        "品名",
    },
    "quantity": {"qty", "qtypcs", "quantity", "quantitypcs", "pcs", "数量", "数量件", "需求数量"},
    "size": {"size", "dimensions", "spec", "specification", "规格", "尺寸", "规格型号"},
    "material": {"material", "材质", "材料"},
    "grade": {"grade", "propertyclass", "class", "等级", "强度等级"},
    "standard": {"standard", "norm", "标准", "执行标准"},
    "finish": {"finish", "coating", "表面处理", "镀层"},
    "thread": {"threadcoverage", "螺纹范围", "牙型"},
    "unit": {"unit", "uom", "单位", "计量单位"},
}


def filename(value: str) -> str:
    name = re.split(r"[\\/]", value)[-1].strip()
    if not name or len(name) > 80 or any(ord(c) < 32 for c in name):
        raise AppError("Use a filename of 1 to 80 characters.")
    return name


def cells_from_sheet(blob: bytes, limit: int) -> list[tuple[int, list[str]]]:
    try:
        with ZipFile(io.BytesIO(blob)) as archive:
            if (
                len(archive.infolist()) > 512
                or sum(info.file_size for info in archive.infolist()) > 16 * 1024 * 1024
            ):
                raise AppError("The expanded workbook exceeds 16 MiB or contains too many entries.")
            if any(
                "vbaproject" in n.lower() or "externallinks/" in n.lower()
                for n in archive.namelist()
            ):
                raise AppError("Remove macros and external links before importing.")
        book = load_workbook(io.BytesIO(blob), read_only=True, data_only=False, keep_links=False)
        try:
            if len(book.worksheets) != 1:
                raise AppError("Export one worksheet per file so no tabs are skipped.")
            sheet = book.worksheets[0]
            sheet.reset_dimensions()
            records = []
            for n, row in enumerate(sheet.iter_rows(), 1):
                if n > limit + 20 or len(row) > 32:
                    raise AppError(f"Use at most {limit} records and 32 columns.")
                if any(c.data_type in {"f", "e"} for c in row):
                    raise AppError(f"Row {n} contains a formula or error. Paste values first.")
                records.append((n, ["" if c.value is None else str(c.value).strip() for c in row]))
            return records
        finally:
            book.close()
    except AppError:
        raise
    except Exception as exc:
        raise AppError(
            "Cannot read this workbook. Export an unencrypted .xlsx with plain values."
        ) from exc


def text_rows(text: str, source: str, role: Role) -> list[tuple[int, list[str]]]:
    lines = text.splitlines()
    if not any(line.strip() for line in lines):
        raise AppError("No readable rows found.")
    first = next(line for line in lines if line.strip())
    header = first.split(",")[0].lower().strip(' "')
    if "\t" in first:
        sep = "\t"
    elif "|" in first:
        sep = "|"
    elif (
        source.lower().endswith(".csv")
        or header in set().union(*ALIASES.values())
        or role == "catalog"
    ):
        sep = ";" if ";" in first and "," not in first else ","
    else:
        return [(i, [line.strip()]) for i, line in enumerate(lines, 1)]
    try:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=sep, strict=True)
        output = []
        for row in reader:
            if len(row) > 32:
                raise AppError("Use at most 32 columns.")
            output.append((reader.line_num, [cell.strip() for cell in row]))
        return output
    except csv.Error as exc:
        raise AppError("Invalid table. Check quotes and separators.") from exc


def headers(cells: list[str]) -> dict[str, int]:
    mapped = {}
    for i, cell in enumerate(cells):
        key = re.sub(r"[\s_#().-]", "", cell.lower())
        for name, names in ALIASES.items():
            if key in names:
                if name in mapped:
                    raise AppError("Duplicate column heading. Keep one column per field.")
                mapped[name] = i
    return mapped


def quantity(raw: str, description: str, row: int) -> int | None:
    embedded = QUANTITY.findall(description)
    values = [s.strip() for s in [raw, *embedded] if s.strip()]
    numbers = set()
    for v in values:
        if not re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d{1,10})(?:\s*(?:pcs?|ea|件|个))?", v, re.I):
            raise AppError(f"Row {row} needs a whole quantity in pieces.")
        value = int(re.match(r"[\d,]+", v)[0].replace(",", ""))
        if not 1 <= value <= 1_000_000_000:
            raise AppError(f"Check quantity on row {row}.")
        numbers.add(value)
    if len(numbers) > 1:
        raise AppError(f"Two different quantities on row {row}.")
    return next(iter(numbers), None)


def records(rows: list[tuple[int, list[str]]], source: str, role: Role, offset: int = 0):
    rows = [(n, cells) for n, cells in rows if any(cells)]
    if not rows:
        raise AppError("No records found.")
    mapping = headers(rows[0][1])
    if mapping and ("description" in mapping or len(mapping) > 1):
        if "description" not in mapping and "size" in mapping:
            mapping["description"] = mapping.pop("size")
        if "description" not in mapping or (role == "catalog" and "sku" not in mapping):
            raise AppError(
                "Use sku,description for a catalog or line,description,quantity for an RFQ."
            )
        header_cells = rows.pop(0)[1]
        if len(mapping) != len([x for x in header_cells if x]):
            raise AppError("Remove unused columns. Combine all specifications into description.")
        if role == "catalog" and ({"line", "quantity"} & set(mapping)):
            raise AppError("Keep SKU, description and specifications in the catalog.")
        if role == "rfq" and "sku" in mapping:
            raise AppError(
                "The RFQ uses line, description and quantity. Supply SKU codes in the catalog."
            )
    else:
        mapping = {}
    out = []
    for n, cells in rows:
        nonempty = [i for i, c in enumerate(cells) if c]
        if mapping:
            if any(i not in mapping.values() for i in nonempty):
                raise AppError(f"Extra data in row {n}. Check delimiters and columns.")
            data = {key: cells[i] if i < len(cells) else "" for key, i in mapping.items()}
        else:
            if role == "catalog":
                keys = ["sku", "description"]
            else:
                keys = {
                    1: ["description"],
                    2: ["description", "quantity"],
                    3: ["line", "description", "quantity"],
                }.get(len(cells), [])
            if len(keys) != len(cells):
                raise AppError(
                    f"Check columns in row {n}. Use a header or copy the supplied example."
                )
            data = dict(zip(keys, cells, strict=True))
        try:
            if data.get("unit", "").casefold() not in {
                "",
                "each",
                "ea",
                "piece",
                "pieces",
                "pcs",
                "pc",
                "件",
                "个",
                "只",
            }:
                raise AppError(f"Row {n} must use pieces. Do not mix packs with individual items.")
            if data.get("grade") in {"4", "5", "8", "10", "12"}:
                data["grade"] = "class " + data["grade"]
            extra = [
                data[k]
                for k in ("size", "material", "grade", "standard", "finish", "thread")
                if data.get(k)
            ]
            if extra and data["description"]:
                data["description"] = " ".join([data["description"], *extra])
            base = {"description": data["description"], "source": source, "row": n}
            if role == "catalog":
                out.append(Product(**base, sku=data["sku"]))
            else:
                line = data.get("line") or f"{offset + len(out) + 1:02d}"
                out.append(
                    RequestLine(
                        **base,
                        line=line,
                        quantity=quantity(data.get("quantity", ""), data["description"], n),
                    )
                )
        except ValidationError as exc:
            raise AppError(
                f"Invalid ID or description at row {n}. Use a short ID and 1–500 characters of text."
            ) from exc
    return out


def parse_file(blob: bytes, name: str, role: Role):
    name = filename(name)
    if len(blob) > MAX_BYTES:
        raise AppError("Each input must be 4 MiB or smaller.", 413, 41301)
    limit = MAX_CATALOG if role == "catalog" else MAX_LINES
    suffix = Path(name).suffix.lower()
    if suffix == ".xlsx":
        out = records(cells_from_sheet(blob, limit), name, role)
    elif suffix == ".pdf" and role == "rfq":
        try:
            pdf = PdfReader(io.BytesIO(blob))
            if pdf.is_encrypted or not 1 <= len(pdf.pages) <= 12:
                raise AppError("Use an unencrypted text PDF with at most 12 pages.")
            out = []
            for number, page in enumerate(pdf.pages, 1):
                text = page.extract_text() or ""
                if not text.strip():
                    raise AppError(
                        f"Page {number} contains no selectable text. Convert the scan to text first."
                    )
                rows = text_rows(text, "page.txt", role)
                out.extend(records(rows, f"{name} p.{number}", role, len(out)))
        except AppError:
            raise
        except Exception as exc:
            raise AppError("Cannot read this PDF. Use one text row per item.") from exc
    elif suffix in {".csv", ".tsv", ".txt"}:
        try:
            text = blob.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise AppError("Save the table as UTF-8 CSV or .xlsx.") from exc
        rows = text_rows(text, name, role)
        if len(rows) > limit + 20:
            raise AppError(f"Too many rows. Limit is {limit}.")
        out = records(rows, name, role)
    else:
        raise AppError("Use UTF-8 CSV, TSV, TXT, XLSX or an RFQ text PDF.")
    if not 1 <= len(out) <= limit:
        raise AppError(f"Supply between 1 and {limit} records.")
    keys = [(r.sku if role == "catalog" else r.line).casefold() for r in out]
    if len(set(keys)) != len(keys):
        raise AppError("Duplicate SKU or line ID. Keep one unique identifier per row.")
    return out


def example() -> Batch:
    return Batch(
        title="RFQ-2419",
        lines=parse_file((DEMO / "rfq.csv").read_bytes(), "rfq.csv", "rfq"),
        catalog=parse_file((DEMO / "catalog.csv").read_bytes(), "catalog.csv", "catalog"),
    )
