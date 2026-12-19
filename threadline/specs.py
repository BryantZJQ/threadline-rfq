"""Conservative extraction for a deliberately narrow fastener vocabulary.

A missing pitch is never expanded into a coarse pitch. Supplier names, standards
and grades are never substituted for one another. Unknown modifiers stay visible.
"""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

from .schema import QUANTITY, FieldCheck, Specs

FIELDS = ("family", "diameter", "length", "pitch", "grade", "standard", "finish", "thread")
LABELS = {
    "family": ("品类", "fastener type"),
    "diameter": ("公称直径", "nominal diameter"),
    "length": ("长度", "length"),
    "pitch": ("螺距", "thread pitch"),
    "grade": ("材质 / 等级", "material or grade"),
    "standard": ("标准", "standard"),
    "finish": ("表面处理", "finish"),
    "thread": ("螺纹范围", "thread coverage"),
    "quantity": ("数量", "quantity in pieces"),
    "details": ("补充要求", "additional requirements"),
}
FAMILIES = {
    "socket": ("内六角圆柱头螺钉", "socket head cap screw"),
    "hex": ("外六角螺栓", "hex bolt"),
    "countersunk": ("内六角沉头螺钉", "countersunk socket screw"),
    "button": ("内六角圆头螺钉", "button head screw"),
    "nut": ("六角螺母", "hex nut"),
    "washer": ("平垫圈", "flat washer"),
}
FAMILY_PATTERNS = {
    "countersunk": r"(?:内六角沉头|沉头内六角)(?:螺(?:钉|丝|栓))?|(?:flat head|countersunk|csk) (?:hex )?(?:socket |allen )?(?:head )?(?:cap )?screws?|(?:hex )?socket (?:flat head|countersunk|csk)(?: head)? screws?|fhs cs|fhcs",
    "button": r"内六角(?:半圆头|圆头|盘头)(?:螺(?:钉|丝|栓))?|(?:hex )?(?:socket )?button(?: head)? (?:socket )?(?:cap )?screws?|bhcs",
    "nut": r"(?:外)?六角(?:螺母|螺帽)|hex(?:agon|agonal)?(?: head)? nuts?",
    "washer": r"平(?:垫圈|垫片|垫)|(?:flat|plain) washers?",
    "hex": r"(?<!内)(?:外)?六角(?:头)?\s*(?:螺栓|螺丝|螺钉)|hex(?:agon|agonal)?(?: head)? (?:cap )?(?:bolts?|screws?)",
    "socket": r"内六角(?:圆柱头|杯头|柱头)?(?:螺(?:钉|丝|栓))|杯头(?:螺丝|螺钉)|(?:hex )?socket(?: head)? cap(?: screws?| bolts?)?|(?:hex )?socket head (?:screws?|bolts?)|allen(?: head)? (?:screws?|bolts?)|shcs",
}
FINISHES = {"Zn": r"zinc(?: plated| plating)?|镀锌", "black oxide": r"black oxide|发黑"}
THREADS = {
    "full": r"full(?:y)? thread(?:ed)?|全牙|全螺纹",
    "partial": r"part(?:ial)?(?:ly)? thread(?:ed)?|半牙|半螺纹",
}
DIMENSION = re.compile(
    r"(?<![a-z0-9])m\s*(\d{1,3}(?:\.\d{1,3})?)"
    r"(?:\s*(?:x|-)\s*(\d{1,4}(?:\.\d{1,3})?)(?:\s*mm)?"
    r"(?:\s*x\s*(\d{1,4}(?:\.\d{1,3})?)(?:\s*mm)?)?)?(?!\d|\.\d)"
)
GRADE = re.compile(
    r"(?<![a-z0-9.])(?:a[24](?:\s*-\s*\d{2})?|(?:sus|ss)\s*(?:304|316)l?|304l?|316l?|4\.8|5\.8|8\.8|10\.9|12\.9)(?![a-z0-9.]|\s*-\s*\d)"
)
STANDARD = re.compile(r"(?<![a-z])((?:din|iso|gb/t|gb))\s*(\d{2,6}(?:[.-]\d{1,3})?)(?!\d)")
PITCH = re.compile(r"(?<![a-z])(?:pitch|螺距|p)\s*[:=]?\s*(\d+(?:\.\d+)?)(?:\s*mm)?")
NOISE = re.compile(
    r"\b(?:please|quote|supply|need|pcs|pc|units?|each|ea|the|metric|mm|steel|class|grade|property|stainless|ss|st|screws?|bolts?|head|type|of|size|qty)\b|不锈钢|公制|等级|级|螺丝|螺钉|螺栓|请报价|件|个"
)


def normalize(text: str) -> str:
    cleaned = (
        unicodedata.normalize("NFKC", text).lower().translate(str.maketrans("×*✕−–‑—", "xxx----"))
    )
    cleaned = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def numeric(value: str) -> str:
    return format(Decimal(value).normalize(), "f")


def extract(text: str) -> Specs:
    raw = normalize(text)
    data: dict[str, str] = {}
    notes: list[str] = []

    def put(field: str, value: str):
        if field in data and data[field] != value:
            notes.append("multiple_" + field)
        else:
            data[field] = value

    def symbols(group: dict[str, str], field: str, rest: str) -> str:
        for key, pattern in group.items():
            pattern = r"(?<![a-z])(?:" + pattern + r")(?![a-z])"
            if re.search(pattern, rest):
                put(field, key)
                rest = re.sub(pattern, " ", rest)
        return rest

    if re.search(
        r"\b(?:except|not|without|no|or|instead|alternative|equivalent|approx|minimum|maximum)\b|不要|不含|不能|或者|替代|任选|或|±|[<>]",
        raw,
    ):
        notes.append("qualification")
    rest = QUANTITY.sub(" ", raw)
    for match in STANDARD.finditer(rest):
        put("standard", match[1].upper() + " " + match[2])
    rest = STANDARD.sub(" ", rest)
    for match in PITCH.finditer(rest):
        put("pitch", numeric(match[1]))
    rest = PITCH.sub(" ", rest)
    rest = symbols(THREADS, "thread", rest)
    rest = symbols(FINISHES, "finish", rest)
    rest = symbols(FAMILY_PATTERNS, "family", re.sub(r"\s+", " ", rest))
    for match in DIMENSION.finditer(rest):
        diameter, second, third = match.groups()
        put("diameter", "M" + numeric(diameter))
        if second and third:
            put("pitch", numeric(second))
            put("length", numeric(third))
        elif second:
            if data.get("family") == "nut":
                put("pitch", numeric(second))
            elif ("-" in match[0] or float(second) < 3) and "mm" not in match[0]:
                notes.append("ambiguous_size")
            else:
                put("length", numeric(second))
    rest = DIMENSION.sub(" ", rest)
    for match in GRADE.finditer(rest):
        grade = re.sub(r"\s+", "", match[0]).upper()
        put("grade", re.sub(r"^(SUS|SS)(?=\d)", "", grade))
    rest = GRADE.sub(" ", rest)
    if data.get("family") == "nut":
        for match in re.finditer(
            r"(?:class\s*|grade\s*)([458]|10|12)\b|(?<!\d)([458]|10|12)级", rest
        ):
            put("grade", match[1] or match[2])
        rest = re.sub(r"(?:class\s*|grade\s*)([458]|10|12)\b|(?<!\d)([458]|10|12)级", " ", rest)
    if re.search(r"stainless|不锈钢|\bss\b", rest) and (
        not data.get("grade", "").startswith(("A2", "A4", "304", "316"))
    ):
        notes.append("unspecified_material")
    if re.search(r"[a-z0-9\u4e00-\u9fff]|[+%/#\x22]", NOISE.sub(" ", rest)):
        notes.append("unparsed")
    if any(
        Decimal(v.removeprefix("M")) <= 0
        for k, v in data.items()
        if k in ("diameter", "length", "pitch")
    ):
        notes.append("invalid_size")
    return Specs(**data, notes=list(dict.fromkeys(notes)))


def compare(wanted: Specs, item: Specs) -> list[FieldCheck]:
    rows = []
    for key in FIELDS:
        a, b = getattr(wanted, key), getattr(item, key)
        if a is None and b is None:
            continue
        state = (
            "same" if a == b else "extra" if a is None else "missing" if b is None else "different"
        )
        rows.append(FieldCheck(field=key, requested=a, catalog=b, state=state))
    return rows


def required(s: Specs) -> list[str]:
    base = ["family", "diameter", "grade"]
    if s.family not in ("nut", "washer"):
        base.insert(2, "length")
    return [k for k in base if not getattr(s, k)]


def display(field: str, value: str | None, locale: str = "en") -> str:
    if not value:
        return "未注明" if locale == "zh" else "unspecified"
    if field == "family":
        return FAMILIES[value][int(locale == "en")]
    if field in {"length", "pitch"}:
        return value + " mm"
    if locale == "zh":
        return {"full": "全牙", "partial": "半牙", "Zn": "镀锌", "black oxide": "发黑"}.get(
            value, value
        )
    return value
