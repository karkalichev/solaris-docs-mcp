from __future__ import annotations

from dataclasses import dataclass

from openai import OpenAI


@dataclass(frozen=True)
class EmbeddingResult:
    vector: list[float]
    model: str


def embed_text(text: str, *, api_key: str, model: str) -> EmbeddingResult:
    client = OpenAI(api_key=api_key)
    resp = client.embeddings.create(model=model, input=text)
    return EmbeddingResult(vector=list(resp.data[0].embedding), model=resp.model)

