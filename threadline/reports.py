"""Read-only exports. Supplier prices, review notes and chat text are excluded."""

from __future__ import annotations

from html import escape
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import xlsxwriter

from .answers import verdict
from .schema import Result
from .specs import LABELS, display

STATUS = {
    "match": ("字段一致", "Aligned"),
    "clarify": ("待澄清", "Clarify"),
    "conflict": ("规格冲突", "Conflict"),
    "unlisted": ("未收录", "Unlisted"),
}
STATE = {
    "open": ("未处理", "Open"),
    "held": ("已搁置", "On hold"),
    "accepted": ("已复核", "Reviewed"),
}
COLORS = {
    "match": ("#116A51", "#E1F5EE"),
    "clarify": ("#90520D", "#FFF1D7"),
    "conflict": ("#B3343F", "#FDE9ED"),
    "unlisted": ("#555F70", "#EAEFF5"),
}


def parsed(record: dict) -> list[Result]:
    return [Result.model_validate(x) for x in record["results"]]


def email(results: list[Result]) -> str:
    questions = [r.question for r in results if r.question]
    if not questions:
        return ""
    return "\n".join(
        [
            "Hello,",
            "",
            "Thank you for the RFQ. Could you clarify the following items before we proceed?",
            "",
            *questions,
            "",
            "We have kept the original specifications unchanged. Thank you for checking.",
            "",
            "Best regards",
        ]
    )


def columns(r: Result, lang: int) -> list:
    return [
        r.request.line,
        r.request.description,
        r.request.quantity,
        STATUS[r.status][lang],
        r.candidates[0].product.sku if r.status == "match" else "",
        r.viable,
        verdict(r, lang),
        f"{r.request.source} · {r.request.row}",
        STATE[r.decision][lang],
    ]


def report_data(record: dict, locale: str = "en") -> list[dict]:
    lang = int(locale == "en")
    results = parsed(record)
    compared = []
    for r in results:
        for c in r.candidates:
            lines = []
            for f in c.checks:
                if f.state == "same":
                    continue
                a = display(f.field, f.requested, locale)
                b = display(f.field, f.catalog, locale)
                lines.append(f"{LABELS[f.field][lang]}  {a} / {b}")
            if c.specs.notes:
                lines.append(
                    ("部分目录描述未识别", "Some catalog modifiers were not recognized")[lang]
                )
            compared.append(
                [
                    r.request.line,
                    c.product.sku,
                    c.product.description,
                    (("是", "Yes") if c.compatible else ("否", "No"))[lang],
                    "\n".join(lines) or ("字段一致", "All checked fields agree")[lang],
                    f"{c.product.source} · {c.product.row}",
                ]
            )
    questions = [[r.request.line, r.request.description, r.question] for r in results if r.question]
    return [
        {
            "name": ("询价核对", "Review")[lang],
            "headers": (
                [
                    "行号",
                    "询价原文",
                    "数量（件）",
                    "核对结果",
                    "唯一候选",
                    "相符行数",
                    "核对依据",
                    "原文件与行号",
                    "复核状态",
                ],
                [
                    "Line",
                    "Original RFQ",
                    "Qty (pcs)",
                    "Result",
                    "Unique SKU",
                    "Viable rows",
                    "Finding",
                    "Source row",
                    "Review",
                ],
            )[lang],
            "widths": [11, 47, 15, 17, 18, 16, 52, 24, 17],
            "rows": [columns(r, lang) for r in results],
        },
        {
            "name": ("目录证据", "Evidence")[lang],
            "headers": (
                [
                    "行号",
                    "候选料号",
                    "目录原文",
                    "已列要求相符",
                    "差异或附加项（询价 / 目录）",
                    "原文件与行号",
                ],
                [
                    "Line",
                    "Candidate SKU",
                    "Catalog description",
                    "Stated fields agree",
                    "Differences or extras (RFQ / catalog)",
                    "Source row",
                ],
            )[lang],
            "widths": [11, 20, 50, 24, 54, 26],
            "rows": compared,
        },
        {
            "name": ("英文追问", "Questions")[lang],
            "headers": (
                ["行号", "询价原文", "待买方确认"],
                ["Line", "Original RFQ", "Draft question for the buyer"],
            )[lang],
            "widths": [11, 51, 85],
            "rows": questions,
        },
    ]


def workbook(record: dict, locale: str = "en") -> bytes:
    """App-side export for clients running the public project offline."""
    buffer = BytesIO()
    with xlsxwriter.Workbook(
        buffer, {"in_memory": True, "strings_to_urls": False, "strings_to_formulas": False}
    ) as wb:
        common = {"font_name": "Arial", "font_size": 10, "valign": "vcenter", "text_wrap": True}
        header = wb.add_format(
            common | {"bold": True, "bg_color": "#243B5B", "font_color": "white", "align": "center"}
        )
        body = [
            wb.add_format(common | {"bg_color": bg, "font_color": "#1A2A3F"})
            for bg in ["#FFFFFF", "#F3F7FC"]
        ]
        statuses = {
            k: wb.add_format(
                common | {"bold": True, "font_color": fg, "bg_color": bg, "align": "center"}
            )
            for k, (fg, bg) in COLORS.items()
        }
        for pos, data in enumerate(report_data(record, locale)):
            ws = wb.add_worksheet(data["name"])
            ws.hide_gridlines(2)
            ws.freeze_panes(1, 1)
            ws.set_row(0, 32)
            ws.write_row(0, 0, data["headers"], header)
            for i, width in enumerate(data["widths"]):
                ws.set_column(i, i, width)
            rows = data["rows"]
            if rows:
                ws.autofilter(0, 0, len(rows), len(data["headers"]) - 1)
            for idx, row in enumerate(rows, 1):
                lines = max(
                    sum(
                        1 + sum(2 if ord(c) > 255 else 1 for c in line) // max(1, w - 3)
                        for line in str(value).split("\n")
                    )
                    for value, w in zip(row, data["widths"], strict=True)
                )
                ws.set_row(idx, min(405, max(34, lines * 16 + 9)))
                for col, value in enumerate(row):
                    style = body[(idx - 1) % 2]
                    if pos == 0 and col == 3:
                        style = statuses[record["results"][idx - 1]["status"]]
                    ws.write(idx, col, value, style)
            ws.set_landscape()
            ws.fit_to_pages(1, 0)
            ws.repeat_rows(0)
    return buffer.getvalue()


def html_report(record: dict, locale: str = "en") -> str:
    lang = int(locale == "en")
    results = parsed(record)
    pieces = []
    for r in results:
        line, desc, quantity, status, sku, _, finding, ref, _ = columns(r, lang)
        evidence = []
        for c in r.candidates:
            diffs = []
            for f in c.checks:
                if f.state == "same":
                    continue
                diff = f"{LABELS[f.field][lang]} · {display(f.field, f.requested, locale)} / {display(f.field, f.catalog, locale)}"
                diffs.append(escape(diff))
            state = (
                ("已列字段相符", "Stated fields agree")[lang]
                if c.compatible
                else ("仅供核对", "For comparison only")[lang]
            )
            evidence.append(f"""<li><b>{escape(c.product.sku)}</b> <small>{escape(c.product.source)} · {c.product.row} · {state}</small>
                <p>{escape(c.product.description)}</p><div>{"<br>".join(diffs)}</div></li>""")
        question = f"<blockquote>{escape(r.question)}</blockquote>" if r.question else ""
        color, bg = COLORS[r.status]
        pieces.append(f"""<details open><summary><span class="no">{escape(line)}</span><strong>{escape(desc)}</strong>
            <span>{quantity if quantity else "—"} pcs</span><em style="color:{color};background:{bg}">{status}</em></summary>
            <div class="body"><small>{escape(ref)}</small><p>{escape(finding)}</p><ul>{"".join(evidence)}</ul>{question}</div></details>""")
    title = ("紧固件询价核对", "Fastener RFQ review")[lang]
    lead = (
        "逐行对照买方原文和供应商目录。每行最多显示三个候选。需要买方确认的内容已列在对应行下方。",
        "Compare buyer text with up to three catalog candidates per line. Open questions appear below each item.",
    )[lang]
    count = sum(bool(r.question) for r in results)
    scope = (
        f"{len(results)} 条询价，{count} 条需澄清。仅核对已列字段，不确认可替代性、库存或价格。",
        f"{len(results)} lines, {count} open questions. Matching covers stated fields only. Substitutions, stock and price require separate confirmation.",
    )[lang]
    return f"""<!doctype html><html lang="{locale}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
    <title>{escape(record["title"])} | {title}</title>
    <style>
    *{{box-sizing:border-box}}body{{margin:0;background:#f1f5fa;color:#1a2a40;font:15px/1.55 system-ui,sans-serif}}main{{max-width:1040px;margin:auto;padding:46px 24px}}
    header{{border-top:5px solid #2855ce;padding:24px 0}}h1{{margin:8px 0;line-height:1.16}}p{{margin:8px 0}}small,.no{{font:13px ui-monospace,Consolas,monospace;color:#4c627e}}
    details{{background:white;border:1px solid #d6e1ec;border-radius:10px;margin:12px 0;break-inside:avoid;overflow-wrap:anywhere}}
    summary{{cursor:pointer;display:grid;grid-template-columns:38px 1fr 100px 128px;align-items:center;gap:12px;padding:18px}}
    em{{font-style:normal;font-weight:600;padding:4px 9px;border-radius:6px;text-align:center}}.body{{padding:0 18px 18px 68px}}
    ul{{padding:0;margin:14px 0 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:12px;list-style:none}}
    li{{background:#f4f7fc;padding:12px;border-radius:6px;font-size:14px}}li small{{display:block;margin-top:5px}}li div{{color:#536982;font-size:13px}}
    blockquote{{border-left:3px solid #2a57c9;margin:16px 0 0;padding-left:13px;color:#224aab}}
    @media(max-width:620px){{main{{padding:18px 12px}}.body{{padding:0 15px 15px}}summary{{grid-template-columns:1fr 3fr;padding:14px;font-size:14px}}}}
    @media print{{body{{background:white;font-size:10pt}}main{{padding:0}}details{{border-radius:0}}}}
    </style></head><body><main><header><small>THREADLINE / {escape(record["title"])}</small><h1>{title}</h1><p>{lead}</p><strong>{scope}</strong>
    </header>{"".join(pieces)}</main></body></html>"""


def bundle(record: dict, locale: str = "en") -> bytes:
    out = BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as archive:
        archive.writestr("review.xlsx", workbook(record, locale))
        archive.writestr("review.html", html_report(record, locale))
        draft = email(parsed(record))
        if draft:
            archive.writestr("buyer-questions.txt", draft)
    return out.getvalue()
