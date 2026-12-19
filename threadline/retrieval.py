"""BM25 and optional multilingual ONNX retrieval with reciprocal rank fusion.

Indexes live for one request. Client text and vectors are never cached across
batches or sent to a hosted embedding service.
"""

from __future__ import annotations

import math
import os
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from .schema import QUANTITY, Product, Specs
from .specs import FIELDS, extract, normalize


def tokens(text: str, specs: Specs | None = None) -> list[str]:
    raw = normalize(text)
    terms = re.findall(r"[a-z]+|\d+(?:\.\d+)?", raw)
    for word in re.findall(r"[\u4e00-\u9fff]+", raw):
        terms.extend(word[i : i + 2] for i in range(max(1, len(word) - 1)))
    if specs:
        terms.extend(f"{key}={getattr(specs, key)}" for key in FIELDS if getattr(specs, key))
    return terms


class BM25:
    def __init__(self, documents: list[list[str]]):
        self.freqs = [Counter(doc) for doc in documents]
        self.lengths = [len(doc) for doc in documents]
        self.average = sum(self.lengths) / len(documents) or 1
        df = Counter(term for counts in self.freqs for term in counts)
        self.idf = {
            term: math.log1p((len(documents) - count + 0.5) / (count + 0.5))
            for term, count in df.items()
        }

    def score(self, query: list[str]) -> list[float]:
        terms = sorted(set(query) & self.idf.keys())
        scores = []
        for tf, length in zip(self.freqs, self.lengths, strict=True):
            factor = 1.5 * (0.25 + 0.75 * length / self.average)
            scores.append(
                sum(self.idf[t] * tf[t] * 2.5 / (tf[t] + factor) for t in terms if t in tf)
            )
        return scores


class MiniLM:
    def __init__(self, directory: Path):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.encoder = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.encoder.enable_padding(pad_id=1, pad_token="<pad>")
        self.encoder.enable_truncation(max_length=128)
        options = ort.SessionOptions()
        options.intra_op_num_threads = min(os.cpu_count() or 2, 4)
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(directory / "model_quantized.onnx"),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )

    def encode(self, texts: list[str]):
        import numpy as np

        blocks = []
        for start in range(0, len(texts), 32):
            encoded = self.encoder.encode_batch(texts[start : start + 32])
            ids = np.asarray([item.ids for item in encoded], dtype=np.int64)
            mask = np.asarray([item.attention_mask for item in encoded], dtype=np.int64)
            hidden = self.session.run(
                None,
                {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)},
            )[0]
            # Attention-aware mean pooling. Normalize before taking dot products.
            pooled = (hidden * mask[..., None]).sum(axis=1) / np.maximum(
                mask.sum(axis=1, keepdims=True), 1
            )
            blocks.append(pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-9))
        return np.vstack(blocks).astype(np.float32)


@lru_cache(maxsize=1)
def load_encoder(directory: Path) -> MiniLM:
    return MiniLM(directory)


def model_path() -> Path:
    return Path(os.environ.get("THREADLINE_EMBED_DIR", ".models/minilm"))


def encoder_available() -> bool:
    import importlib.util

    return all(
        (model_path() / name).is_file() for name in ("tokenizer.json", "model_quantized.onnx")
    ) and all(
        importlib.util.find_spec(name) is not None
        for name in ("onnxruntime", "numpy", "tokenizers")
    )


class Hit(NamedTuple):
    index: int
    lexical: int
    semantic: int | None
    rank: int


def order(scores) -> dict[int, int]:
    return {
        pos: rank
        for rank, pos in enumerate(sorted(range(len(scores)), key=lambda i: (-scores[i], i)), 1)
    }


class Index:
    def __init__(self, catalog: list[Product], dense: bool | None = None):
        self.catalog = catalog
        self.specs = [extract(p.description) for p in catalog]
        for item, parsed in zip(catalog, self.specs, strict=True):
            if QUANTITY.search(item.description):
                parsed.notes.append("catalog_pack_size")
        self.lexical = BM25(
            [tokens(p.description, s) for p, s in zip(catalog, self.specs, strict=True)]
        )
        self.encoder = None
        self.vectors = None
        if dense or (dense is None and encoder_available()):
            self.encoder = load_encoder(model_path())
            self.vectors = self.encoder.encode([p.description for p in catalog])

    def search(self, texts: list[str], specs: list[Specs]) -> list[list[Hit]]:
        matrix = None
        if self.encoder:
            matrix = self.encoder.encode(texts) @ self.vectors.T
        results = []
        for i, (text, parsed) in enumerate(zip(texts, specs, strict=True)):
            lex = order(self.lexical.score(tokens(text, parsed)))
            sem = order(matrix[i]) if matrix is not None else {}
            # RRF scores are a ranking signal, not probabilities of equivalence.
            fused = {k: 1 / (60 + v) + (1 / (60 + sem[k]) if sem else 0) for k, v in lex.items()}
            sorted_keys = sorted(fused, key=lambda k: (-fused[k], lex[k], k))
            results.append([Hit(k, lex[k], sem.get(k), r) for r, k in enumerate(sorted_keys, 1)])
        return results

    def lookup(self, query: str, page: int = 1, page_size: int = 20) -> dict:
        """Discovery only. Recognized specifications are hard filters, never substitutes."""
        parsed = extract(query)
        constraints = {field: getattr(parsed, field) for field in FIELDS if getattr(parsed, field)}
        direct = [
            i
            for i, product in enumerate(self.catalog)
            if product.sku.casefold() == query.casefold()
        ]
        if direct:
            positions = direct
            method = "sku"
            constraints = {}
        else:
            hits = self.search([query], [parsed])[0]
            if constraints:
                positions = [
                    h.index
                    for h in hits
                    if all(getattr(self.specs[h.index], k) == v for k, v in constraints.items())
                ]
                method = "fields"
            elif self.encoder:
                positions = [h.index for h in sorted(hits, key=lambda x: x.semantic)[:5]]
                method = "semantic"
            else:
                scores = self.lexical.score(tokens(query, parsed))
                positions = [h.index for h in hits if scores[h.index] > 0][:5]
                method = "lexical"
        start = (page - 1) * page_size
        return {
            "method": method,
            "constraints": constraints,
            "partial": bool(parsed.notes and not direct),
            "items": [self.catalog[i].model_dump() for i in positions[start : start + page_size]],
            "total": len(positions),
            "page": page,
            "pageSize": page_size,
        }
