"""Rank by stable document ID. Remote rerankers can only reorder candidates."""

import logging

import httpx

log = logging.getLogger(__name__)


class Reranker:
    def __init__(self, settings, transport=None):
        self.settings = settings
        self.transport = transport

    @staticmethod
    def rrf(*rankings):
        documents = {}
        scores = {}
        for ranking in rankings:
            for rank, doc in enumerate(ranking, 1):
                documents.setdefault(doc.id, doc)
                scores[doc.id] = scores.get(doc.id, 0.0) + 1 / (60 + rank)
        return sorted(documents.values(), key=lambda doc: -scores[doc.id])

    def rerank(self, query, candidates, k=4):
        s = self.settings
        if not candidates or s.rerank_provider != "api" or not s.rerank_url:
            return candidates[:k]
        headers = {}
        if s.rerank_api_key:
            headers["Authorization"] = "Bearer " + s.rerank_api_key.get_secret_value()
        url = s.rerank_url.rstrip("/")
        native = url.endswith("/text-rerank")
        if not native and not url.endswith(("/rerank", "/reranks")):
            url += "/rerank"
        inputs = {"query": query, "documents": [c.text for c in candidates]}
        options = {"top_n": min(k, len(candidates))}
        payload = {"model": s.rerank_model, **inputs, **options}
        if native:
            payload = {"model": s.rerank_model, "input": inputs, "parameters": options}
        try:
            with httpx.Client(
                transport=self.transport, timeout=s.timeout_seconds
            ) as client:
                response = client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                body = response.json()
            indices = [row["index"] for row in body.get("output", body)["results"]]
            if len(set(indices)) != len(indices) or any(
                type(i) is not int or not 0 <= i < len(candidates) for i in indices
            ):
                raise ValueError("Invalid reranking indices")
            return (
                [candidates[i] for i in indices]
                + [doc for i, doc in enumerate(candidates) if i not in indices]
            )[:k]
        except (
            httpx.HTTPError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
        ) as exc:
            log.warning(
                "Reranker unavailable (%s), keeping fused ranking", type(exc).__name__
            )
            return candidates[:k]
