"""Report retrieval and end-to-end decisions separately, including the misses."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from threadline.agent import reconcile
from threadline.ingest import example
from threadline.retrieval import BM25, Index, order, tokens
from threadline.schema import RequestLine
from threadline.specs import extract

CASES = Path(__file__).with_name("cases.csv")


def evaluate(dense: bool = False):
    with CASES.open(encoding="utf-8-sig", newline="") as f:
        cases = list(csv.DictReader(f))
    catalog = example().catalog
    index = Index(catalog, dense)
    plain = BM25([tokens(p.description) for p in catalog])
    texts = [case["description"] for case in cases]
    specs = [extract(text) for text in texts]
    hits = index.search(texts, specs)
    groups = Counter(c["expected"] for c in cases)
    metrics = Counter()
    ranks = {"raw_bm25": [], "field_bm25": []}
    if dense:
        ranks.update(minilm=[], rrf=[])
    misses = []
    for n, (case, parsed, ranking) in enumerate(zip(cases, specs, hits, strict=True), 2):
        q = case["quantity"]
        line = RequestLine(
            line=case["case"],
            description=case["description"],
            quantity=int(q) if q else None,
            source=CASES.name,
            row=n,
        )
        result = reconcile(line, parsed, ranking, index)
        if case["sku"]:
            target = next(i for i, p in enumerate(catalog) if p.sku == case["sku"])
            hit = next(h for h in ranking if h.index == target)
            ranks["raw_bm25"].append(order(plain.score(tokens(line.description)))[target])
            ranks["field_bm25"].append(hit.lexical)
            if dense:
                ranks["minilm"].append(hit.semantic)
                ranks["rrf"].append(hit.rank)
        chosen = result.candidates[0].product.sku if result.status == "match" else ""
        metrics["proposed"] += bool(chosen)
        metrics["correct_proposals"] += bool(chosen and chosen == case["sku"])
        metrics["unsafe_accepts"] += bool(chosen and not case["sku"])
        metrics["wrong_sku"] += bool(chosen and case["sku"] and chosen != case["sku"])
        metrics["missed_matches"] += bool(case["sku"] and not chosen)
        if result.status == case["expected"] and chosen == case["sku"]:
            metrics["correct"] += 1
        else:
            misses.append(
                {
                    "case": case["case"],
                    "expected": case["expected"],
                    "actual": result.status,
                    "sku": chosen,
                    "reasons": result.reasons,
                }
            )

    def ratio(a, b):
        return round(a / b, 4) if b else None

    return {
        "dataset": CASES.name,
        "scope": "Synthetic regression fixtures, not customer accuracy",
        "engine": "hybrid" if dense else "lexical",
        "catalog_size": len(catalog),
        "cases": len(cases),
        "expected": dict(groups),
        "retrieval_on_unique_positives": {
            name: {
                "n": len(values),
                "top1": sum(v == 1 for v in values),
                "top3": sum(v <= 3 for v in values),
                "mrr": round(sum(1 / r for r in values) / len(values), 4),
            }
            for name, values in ranks.items()
        },
        "decisions": dict(metrics)
        | {
            "precision": ratio(metrics["correct_proposals"], metrics["proposed"]),
            "recall": ratio(metrics["correct_proposals"], groups["match"]),
            "accuracy": ratio(metrics["correct"], len(cases)),
        },
        "misses": misses,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dense", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = evaluate(args.dense)
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    print(text, end="")
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    if report["misses"]:
        raise SystemExit(1)
