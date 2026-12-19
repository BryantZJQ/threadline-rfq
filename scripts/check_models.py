"""Run a non-billable smoke check against an explicitly configured local LLM."""

from __future__ import annotations

import json
from time import perf_counter

from threadline.agent import analyze
from threadline.answers import answer, endpoint
from threadline.ingest import example
from threadline.schema import Ask

PROBES = [
    (0, "zh", "这行为什么不能直接匹配？"),
    (2, "en", "How does the length differ?"),
    (1, "zh", "为什么能匹配？"),
    (0, "zh", "请写一段英文邮件追问"),
    (0, "en", "Where are the original sources?"),
    (2, "zh", "这个产品的价格是多少？"),
]


def main():
    if not endpoint():
        raise SystemExit("Configure THREADLINE_LLM_URL with a loopback chat endpoint.")
    rows, engine = analyze(example(), dense=True)
    output = []
    for i, lang, q in PROBES:
        start = perf_counter()
        result = answer(rows[i], Ask(line=rows[i].request.line, locale=lang, question=q))
        output.append(
            {
                "line": rows[i].request.line,
                "question": q,
                "seconds": round(perf_counter() - start, 2),
                "mode": result["mode"],
                "answer": result["summary"] or result["facts"][0]["text"],
                "references": [f["source"] for f in result["facts"]],
            }
        )
    print(json.dumps({"engine": engine, "probes": output}, indent=2, ensure_ascii=False))
    if not any(r["mode"] == "generated" for r in output):
        raise SystemExit(
            "No validated model summaries. Check model availability and response format."
        )


if __name__ == "__main__":
    main()
