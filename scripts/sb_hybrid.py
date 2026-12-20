"""Optional offline BGE retrieval. No network calls, no disk index, no model code.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import os
import re
import threading
import warnings

FILES = {
    "tokenizer.json": "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26",
    "model_quantized.onnx": "15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc",
}
MODES = ("bm25", "dense", "hybrid", "rerank")


class Encoder:
    def __init__(self, directory):
        from tokenizers import Tokenizer
        import onnxruntime as ort
        import numpy as np

        self.np = np
        base = Path(directory)
        for name, expected in FILES.items():
            if sha256((base / name).read_bytes()).hexdigest() != expected:
                raise ValueError("unexpected BGE artifact")
        self.tok = Tokenizer.from_file(str(base / "tokenizer.json"))
        self.tok.enable_truncation(max_length=512)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.model = ort.InferenceSession(str(base / "model_quantized.onnx"), options,
                                          providers=["CPUExecutionProvider"])
        self.lock = threading.Lock()
        self.cache = {}

    def encode(self, text):
        np = self.np
        # Cache only digest -> vector. One sequence per batch avoids quantization
        # changes from unrelated rows. Bound retained vectors even in long sessions.
        key = sha256(text.encode()).digest()
        with self.lock:
            if key not in self.cache:
                ids = np.asarray([self.tok.encode(text).ids], dtype=np.int64)
                feed = dict(input_ids=ids, attention_mask=np.ones_like(ids),
                            token_type_ids=np.zeros_like(ids))
                vec = self.model.run(None, feed)[0][0, 0, :]
                norm = np.linalg.norm(vec)
                if not np.isfinite(norm) or norm == 0:
                    raise ValueError("invalid embedding")
                if len(self.cache) >= 4096:
                    self.cache.pop(next(iter(self.cache)))
                self.cache[key] = vec / norm
            return self.cache[key]

    def scores(self, query, records):
        q = self.encode(query)
        return [float(q @ self.encode(m["content"])) for m in records]


@lru_cache(maxsize=1)
def encoder(directory):
    return Encoder(directory)


def lexical_support(query, text):
    """Require a real substring, not just a matching single character."""
    text = text.casefold()
    return any(token in text for token in re.findall(
        r"(?=([一-鿿]{3}))", query.casefold()) if token) or any(
            word in text for word in re.findall(r"[a-z0-9_]{2,}", query.casefold()))


def evidence_flags(query, text, score, confirmed):
    """Review cues only. Absence of flags never establishes entailment."""
    flags = []
    if not confirmed:
        flags.append("unconfirmed")
    if score < 0.55:
        flags.append("weak_similarity")
    if not lexical_support(query, text):
        flags.append("no_phrase_overlap")
    return flags


def rank(query, pool, lexical, mode, directory, limit):
    """Only the scope- and date-filtered pool is eligible, never the cache."""
    if not query.strip() or not pool or limit <= 0:
        return []
    lexical_scores = {m["id"]:score for m, score, _ in lexical}
    candidates = [m for m, _, _ in lexical] if mode == "rerank" else pool
    if not candidates:
        return []
    scores = encoder(directory).scores(query, candidates)
    ranked = []
    for m, cosine in zip(candidates, scores):
        bm = lexical_scores.get(m["id"], 0)
        support = bm and lexical_support(query, m["content"])
        score = cosine if mode == "dense" or not support else 0.90*cosine + 0.10*bm
        ranked.append((m, max(0.0, min(1.0, score)), mode))
    ranked.sort(key=lambda r:r[1], reverse=True)
    return ranked[:limit]


def retrieve(query, pool, lexical, mode, limit, strict=False):
    if mode not in MODES:
        raise ValueError("Unsupported retrieval mode")
    if mode == "bm25":
        return lexical[:limit]
    directory = os.environ.get("SUPERBRAIN_BGE_DIR")
    try:
        if not directory:
            raise ValueError("SUPERBRAIN_BGE_DIR unset")
        return rank(query, pool, lexical, mode, directory, limit)
    except Exception as exc:
        if strict:
            raise
        warnings.warn(f"Local vector retrieval unavailable ({type(exc).__name__}), using BM25",
                      RuntimeWarning, stacklevel=2)
        return lexical[:limit]
