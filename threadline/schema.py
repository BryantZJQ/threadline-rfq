"""Typed boundaries shared by HTTP, CLI and the matching engine."""

from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

MAX_CATALOG = 2000
MAX_LINES = 200
MAX_BYTES = 4 * 1024 * 1024
QUANTITY = re.compile(
    r"(?<![\w.,+\-])(\d{1,3}(?:,\d{3})+|\d{1,10})\s*(?:pcs?|pieces?|units?|ea\b|件|个)(?![a-z])",
    re.I,
)
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Identifier = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, pattern=r"^[a-zA-Z0-9一-龥][a-zA-Z0-9.\-_一-龥/]{0,47}$"
    ),
]
Status = Literal["match", "clarify", "conflict", "unlisted"]
Decision = Literal["open", "accepted", "held"]
Locale = Literal["zh", "en"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*", mode="before")
    @classmethod
    def plain_text(cls, value):
        if isinstance(value, str) and re.search(r"[\x00-\x08\x0b-\x1f\x7f\ud800-\udfff]", value):
            raise ValueError("Use plain text")
        return value


class Row(Model):
    description: Text
    source: Label = "input"
    row: int = Field(ge=1, le=1_048_576)


class Product(Row):
    sku: Identifier


class RequestLine(Row):
    line: Identifier
    quantity: int | None = Field(default=None, gt=0, le=1_000_000_000, strict=True)

    @model_validator(mode="after")
    def consistent_quantity(self):
        if re.search(
            r"[-−]\s*\d[\d,.]*\s*(?:pcs?|pieces?|units?|ea\b|件|个)", self.description, re.I
        ):
            raise ValueError("Check the quantity in pieces.")
        embedded = {int(value.replace(",", "")) for value in QUANTITY.findall(self.description)}
        if embedded and embedded != {self.quantity}:
            raise ValueError("Use the same quantity in both fields.")
        return self


class Batch(Model):
    title: Label
    lines: list[RequestLine] = Field(min_length=1, max_length=MAX_LINES)
    catalog: list[Product] = Field(min_length=1, max_length=MAX_CATALOG)

    @model_validator(mode="after")
    def unique_ids(self):
        for attr, rows in (("sku", self.catalog), ("line", self.lines)):
            seen = set()
            for item in rows:
                key = getattr(item, attr).casefold()
                if key in seen:
                    raise ValueError("Duplicate " + attr)
                seen.add(key)
        return self


class Specs(Model):
    family: str | None = None
    diameter: str | None = None
    length: str | None = None
    pitch: str | None = None
    grade: str | None = None
    standard: str | None = None
    finish: str | None = None
    thread: str | None = None
    notes: list[str] = Field(default_factory=list)


class FieldCheck(Model):
    field: str
    requested: str | None
    catalog: str | None
    state: Literal["same", "missing", "different", "extra"]


class Candidate(Model):
    product: Product
    specs: Specs
    checks: list[FieldCheck]
    lexical_rank: int
    semantic_rank: int | None
    retrieval_rank: int
    compatible: bool


class Step(Model):
    tool: str
    detail: dict[str, int | str | list[str]]


class Result(Model):
    request: RequestLine
    specs: Specs
    status: Status
    reasons: list[str]
    candidates: list[Candidate]
    viable: int
    trace: list[Step]
    question: str
    decision: Decision = "open"
    note: str = ""
    selected: str | None = None
    version: int = 0


class Review(Model):
    decision: Decision
    version: int = Field(ge=0, le=1_000_000, strict=True)
    sku: Identifier | None = None
    note: str = Field(default="", max_length=300)


class Ask(Model):
    line: Identifier
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
    locale: Locale = "zh"
    use_model: bool = True


class AppError(Exception):
    def __init__(self, message: str, status: int = 400, code: int = 40001):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
