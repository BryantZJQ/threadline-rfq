"""Produce a deterministic, self-contained review of only the public example."""

from threadline.agent import analyze
from threadline.ingest import DEMO, example
from threadline.reports import html_report


def render():
    demo = example()
    rows, _ = analyze(demo, dense=False)
    record = {"title": "RFQ-2419 · Synthetic sample", "results": [row.model_dump() for row in rows]}
    return html_report(record) + "\n"


if __name__ == "__main__":
    (DEMO / "review.html").write_text(render(), encoding="utf-8", newline="\n")
