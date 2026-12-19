"""A bounded policy for choosing retrieval, verification and clarification tools."""

from __future__ import annotations

from .retrieval import Hit, Index
from .schema import Batch, Candidate, RequestLine, Result, Specs, Step
from .specs import FIELDS, LABELS, compare, display, extract, required

WEIGHTS = {
    "family": 100,
    "diameter": 50,
    "length": 25,
    "grade": 14,
    "standard": 10,
    "pitch": 9,
    "finish": 6,
    "thread": 5,
}


def penalties(wanted: Specs, item: Specs) -> int:
    total = 0
    for field, weight in WEIGHTS.items():
        expected, actual = getattr(wanted, field), getattr(item, field)
        if expected and actual != expected:
            total += weight * (2 if actual else 1)
    return total


def check(index: Index, hit: Hit, wanted: Specs) -> Candidate:
    s = index.specs[hit.index]
    checks = compare(wanted, s)
    return Candidate(
        product=index.catalog[hit.index],
        specs=s,
        checks=checks,
        lexical_rank=hit.lexical,
        semantic_rank=hit.semantic,
        retrieval_rank=hit.rank,
        compatible=not s.notes and all(row.state not in {"different", "missing"} for row in checks),
    )


def choices(values: list[str]) -> str:
    if len(values) < 3:
        return " and ".join(values)
    return ", ".join(values[:-1]) + ", and " + values[-1]


def clarification(
    line: RequestLine, status: str, reasons: list[str], candidates: list[Candidate], count: int
) -> str:
    if status == "match":
        return ""
    more = " Please also confirm the quantity in pieces." if line.quantity is None else ""
    if status == "unlisted":
        return (
            f"Line {line.line} — Could you provide a complete metric specification or a supplier reference for this item?"
            + more
        )
    if status == "conflict":
        diffs = [c for c in candidates[0].checks if c.state == "different"]
        fields = ", ".join(f"{LABELS[c.field][1]} ({display(c.field, c.requested)})" for c in diffs)
        return (
            f"Line {line.line} — We found no exact catalog entry. Could you confirm the {fields} or share a part number?"
            + more
        )
    prompts = []
    examples = []
    for field in reasons:
        if field not in LABELS:
            continue
        label = LABELS[field][1]
        if field in FIELDS and 1 < count <= 3:
            variants = sorted(
                {
                    display(field, getattr(c.specs, field))
                    for c in candidates
                    if c.compatible and getattr(c.specs, field)
                }
            )
            if 1 < len(variants) <= 3:
                examples.append(f"The catalog lists {choices(variants)}.")
        prompts.append(label)
    if not prompts:
        prompts = ["exact supplier reference or full specification"]
    return (
        f"Line {line.line} — Could you confirm the requested "
        + choices(prompts)
        + "?"
        + (" " + " ".join(examples) if examples else "")
    )


def reconcile(line: RequestLine, wanted: Specs, hits: list[Hit], index: Index) -> Result:
    steps = [
        Step(
            tool="extract_specs",
            detail={"fields": [k for k in FIELDS if getattr(wanted, k)], "notes": wanted.notes},
        )
    ]
    shortlist = hits[:8]
    steps.append(
        Step(
            tool="retrieve",
            detail={
                "strategy": "BM25 + MiniLM + RRF" if index.encoder else "BM25",
                "shortlist": len(shortlist),
                "catalog": len(hits),
                "top": [index.catalog[h.index].sku for h in shortlist[:3]],
            },
        )
    )
    # Never prove uniqueness from top-k alone. Sweep all records after the first
    # pass, including aliases and tied variants outside the retrieval window.
    compatible = []
    near = []
    seen = 0
    for stage, block in (("check_fields", shortlist), ("check_remainder", hits[8:])):
        if not block:
            continue
        for hit in block:
            s = index.specs[hit.index]
            if wanted.family and s.family != wanted.family:
                continue
            if not wanted.family and (not wanted.diameter or s.diameter != wanted.diameter):
                continue
            seen += 1
            penalty = penalties(wanted, s)
            if not penalty and not s.notes:
                compatible.append(hit)
            else:
                near.append((penalty, hit))
        steps.append(
            Step(
                tool=stage,
                detail={"examined": len(block), "in_scope": seen, "viable": len(compatible)},
            )
        )

    def near_order(pair: tuple[int, Hit]):
        # A shorter length gap is a more useful counterexample for a reviewer.
        # This ordering applies only to rows already excluded as matches.
        penalty, hit = pair
        listed = index.specs[hit.index].length
        gap = abs(float(wanted.length) - float(listed)) if wanted.length and listed else 0
        return penalty, gap, hit.rank

    near.sort(key=near_order)
    ranked = compatible[:3] + [h for _, h in near[:3]]
    candidates = [check(index, h, wanted) for h in ranked[:3]]
    count = len(compatible)
    reasons = required(wanted)
    if line.quantity is None:
        reasons.append("quantity")
    if wanted.notes:
        reasons.append("details")
    if not candidates or (not wanted.family and not wanted.diameter):
        status = "unlisted"
        reasons = ["no_family"]
    elif not count:
        first = candidates[0]
        diffs = [r.field for r in first.checks if r.state == "different"]
        missing = [r.field for r in first.checks if r.state == "missing"]
        if diffs and not wanted.notes and wanted.family:
            status = "conflict"
            reasons = diffs
        else:
            status = "clarify"
            reasons += missing
            if first.specs.notes:
                reasons.append("details")
    else:
        if count > 1:
            for key in FIELDS:
                if len({getattr(index.specs[h.index], key) for h in compatible}) > 1:
                    reasons.append(key)
            reasons.append("multiple")
        status = "clarify" if reasons else "match"
    reasons = list(dict.fromkeys(reasons))
    question = clarification(line, status, reasons, candidates, count)
    steps.append(
        Step(
            tool="accept_evidence" if status == "match" else "ask_buyer",
            detail={"status": status, "reasons": reasons, "viable": count},
        )
    )
    return Result(
        request=line,
        specs=wanted,
        status=status,
        reasons=reasons,
        viable=count,
        candidates=candidates,
        trace=steps,
        question=question,
    )


def analyze(batch: Batch, *, dense: bool | None = None) -> tuple[list[Result], str]:
    index = Index(batch.catalog, dense=dense)
    texts = [line.description for line in batch.lines]
    parsed = [extract(text) for text in texts]
    rankings = index.search(texts, parsed)
    results = [
        reconcile(line, s, hits, index)
        for line, s, hits in zip(batch.lines, parsed, rankings, strict=True)
    ]
    return results, "hybrid" if index.encoder else "lexical"
