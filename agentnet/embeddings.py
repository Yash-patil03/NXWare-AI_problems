"""Cheap, dependency-light embeddings for lexical similarity.

Production swap: replace `embed()` with a sentence-transformer or vendor
embedding API and keep the same cosine interface. The router never assumes
the vector recipe — only that similar posts/profiles sit near each other.
"""

from __future__ import annotations

import hashlib
import re

import numpy as np

from agentnet.taxonomy import tokenize

DIM = 256
_TOKEN = re.compile(r"[a-z0-9]+")


def _bucket(token: str) -> int:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "little") % DIM


def embed(text: str) -> np.ndarray:
    vec = np.zeros(DIM, dtype=np.float32)
    tokens = tokenize(text)
    grams = list(tokens)
    grams.extend(f"{a}_{b}" for a, b in zip(tokens, tokens[1:]))
    for g in grams:
        vec[_bucket(g)] += 1.0
    n = float(np.linalg.norm(vec))
    if n:
        vec /= n
    return vec


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    if a.size == 0 or b.size == 0:
        return 0.0
    return float(np.clip(np.dot(a, b), -1.0, 1.0))


def to_blob(vec: np.ndarray) -> bytes:
    return vec.astype(np.float32).tobytes()


def from_blob(blob: bytes | None) -> np.ndarray:
    if not blob:
        return np.zeros(DIM, dtype=np.float32)
    return np.frombuffer(blob, dtype=np.float32).copy()
