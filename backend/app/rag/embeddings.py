"""CPU-only feature hashing or batched OpenAI-compatible embeddings."""

import hashlib
import math

import httpx

from .policy_rag import tokens


def _origin(url: httpx.URL):
    return url.scheme, url.raw_host, url.port


class EmbeddingClient:
    def __init__(self, settings, transport=None):
        self.settings = settings
        self.dimensions = settings.embedding_dimensions
        self.transport = transport

    def _local(self, text):
        vector = [0.0] * self.dimensions
        for term, count in (tokens(text) or {text: 1}).items():
            digest = hashlib.blake2b(term.encode(), digest_size=8).digest()
            index = int.from_bytes(digest[:7], "big") % self.dimensions
            vector[index] += count if digest[-1] % 2 else -count
        norm = math.hypot(*vector)
        if not norm:
            vector[0] = 1.0
            return vector
        return [x / norm for x in vector]

    def embed(self, text: str) -> list[float]:
        return self.embed_many([text])[0]

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        s = self.settings
        if s.embedding_provider == "local":
            return [self._local(text) for text in texts]
        base = s.embedding_base_url or s.llm_base_url
        url = httpx.URL(base.rstrip("/") + "/embeddings")
        key = s.embedding_api_key
        if not key or not key.get_secret_value().strip():
            if s.embedding_base_url and _origin(url) != _origin(
                httpx.URL(s.llm_base_url)
            ):
                raise ValueError(
                    "DISPUTEFLOW_EMBEDDING_API_KEY is required when embedding_base_url "
                    "uses a different origin than llm_base_url"
                )
            key = s.llm_api_key
        if key and url.userinfo:
            # URL credentials would override the explicit bearer header in HTTPX.
            url = url.copy_with(userinfo=b"")
        headers = {"Authorization": "Bearer " + key.get_secret_value()} if key else {}
        vectors = []
        with httpx.Client(
            transport=self.transport, timeout=s.timeout_seconds
        ) as client:
            for start in range(0, len(texts), 64):
                batch = texts[start : start + 64]
                payload = {"model": s.embedding_model, "input": batch}
                if s.embedding_model.startswith("text-embedding-3-"):
                    payload["dimensions"] = self.dimensions
                response = client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                data = sorted(response.json()["data"], key=lambda item: item["index"])
                if [item["index"] for item in data] != list(range(len(batch))):
                    raise ValueError("Incomplete embedding response")
                for item in data:
                    vector = list(map(float, item["embedding"]))
                    if (
                        len(vector) != self.dimensions
                        or not all(map(math.isfinite, vector))
                        or not any(vector)
                    ):
                        raise ValueError("Invalid embedding dimensions or values")
                    vectors.append(vector)
        return vectors
