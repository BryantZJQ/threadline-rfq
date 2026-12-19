"""Exercise every allowed RFQ / catalog row with generated, unique metric variants."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from time import perf_counter

from threadline.agent import analyze
from threadline.reports import bundle
from threadline.schema import MAX_CATALOG, MAX_LINES, Batch, Product, RequestLine


def sample() -> Batch:
    products = []
    requests = []
    for i in range(MAX_CATALOG):
        diameter = 4 + (i // 200)
        grade = ("8.8", "10.9")[i % 2]
        length = 5 + (i // 2) % 100
        size = f"M{diameter}×{length}"
        products.append(
            Product(
                row=i + 2,
                sku=f"HX-{i:04}",
                description=f"外六角螺栓 {size} {grade}级 DIN 933",
            )
        )
        if i % 10 == 0:
            number = len(requests)
            if number % 4 == 0:
                desc = f"Hex bolt {size} DIN 933 {grade}"
            elif number % 4 == 1:
                desc = f"Hex bolt {size} DIN 933"
            elif number % 4 == 2:
                desc = f"Hex bolt M{diameter}x222 DIN 933 {grade}"
            else:
                desc = f"Flat washer M{diameter} A2"
            requests.append(
                RequestLine(row=number + 2, line=str(number + 1), description=desc, quantity=200)
            )
    assert len(requests) == MAX_LINES
    return Batch(title="Synthetic load test", lines=requests, catalog=products)


def benchmark(dense: bool):
    batch = sample()
    start = perf_counter()
    results, mode = analyze(batch, dense=dense)
    analysis = perf_counter()
    blob = bundle({"title": batch.title, "results": [r.model_dump() for r in results]})
    end = perf_counter()
    states = Counter(r.status for r in results)
    if states != dict.fromkeys(["match", "clarify", "conflict", "unlisted"], MAX_LINES // 4):
        raise RuntimeError(f"Unexpected states: {states}")
    for n, r in enumerate(results):
        if r.status == "match" and r.candidates[0].product.sku != f"HX-{10 * n:04}":
            raise RuntimeError("Unexpected SKU")
    return {
        "engine": mode,
        "catalog_rows": len(batch.catalog),
        "rfq_rows": len(batch.lines),
        "decisions": dict(states),
        "analyze_seconds": round(analysis - start, 3),
        "export_seconds": round(end - analysis, 3),
        "zip_bytes": len(blob),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dense", action="store_true")
    args = parser.parse_args()
    print(json.dumps(benchmark(args.dense), indent=2))
