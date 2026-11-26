"""Sentence embeddings shared by ingestion, retrieval and the validator.

The model is loaded once and reused. Vectors are L2-normalised, so the dot
product of two vectors is their cosine similarity.
"""
from functools import lru_cache

import numpy as np

from config import EMBED_MODEL


@lru_cache(maxsize=1)
def get_model():
    from sentence_transformers import SentenceTransformer  # slow import, keep it lazy
    return SentenceTransformer(EMBED_MODEL)


def embed(texts) -> np.ndarray:
    texts = list(texts)
    if not texts:
        return np.zeros((0, 384), dtype=np.float32)
    vectors = get_model().encode(
        texts,
        normalize_embeddings=True,
        batch_size=32,
        show_progress_bar=False,
        convert_to_numpy=True,
    )
    return vectors.astype(np.float32)
