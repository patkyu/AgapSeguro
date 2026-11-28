"""
Lightweight local embedding function for the PoC.

In production you would call a real embedding model (e.g. sentence-transformers,
OpenAI, or a local Ollama model). For this proof of concept we use a
deterministic "hashing trick" bag-of-words embedding so the whole system runs
fully offline with zero external API calls or model downloads -- this keeps
the PoC easy to demo and easy for your groupmates to run without any API keys.

Document this substitution explicitly in your "Lessons Learned" section:
the *architecture* (embed -> store in pgvector -> similarity search) is what
you are validating, not the embedding model's quality.
"""

import hashlib
import math
import re
from typing import List

from app.models import EMBEDDING_DIM

_TOKEN_RE = re.compile(r"[a-zA-Z]+")


def embed_text(text: str, dim: int = EMBEDDING_DIM) -> List[float]:
    """Deterministically embed text into a fixed-length vector.

    Each token is hashed into a bucket (the "hashing trick"); bucket counts
    are then L2-normalized so cosine similarity behaves sensibly.
    """
    vector = [0.0] * dim
    tokens = _TOKEN_RE.findall(text.lower())

    for token in tokens:
        digest = hashlib.md5(token.encode("utf-8")).hexdigest()
        bucket = int(digest, 16) % dim
        # Sign trick reduces hash collisions from always adding constructively
        sign = 1.0 if int(digest, 16) % 2 == 0 else -1.0
        vector[bucket] += sign

    norm = math.sqrt(sum(v * v for v in vector))
    if norm > 0:
        vector = [v / norm for v in vector]

    return vector
