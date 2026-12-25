import logging

from sqlalchemy.exc import OperationalError

from .embeddings import EmbeddingClient
from .policy_rag import CORPUS
from .reranker import Reranker
from .vector_store import LocalPolicyVectorStore, MilvusPolicyStore, PgVectorPolicyStore

log = logging.getLogger(__name__)


class PolicyRAGService:
    def __init__(self, settings, engine=None):
        self.embeddings = EmbeddingClient(settings)
        self.reranker = Reranker(settings)
        self.backend = settings.vector_store
        self.allow_fallback = settings.vector_allow_fallback
        self.fallback = None
        self.remote_errors = (OSError, OperationalError)
        if self.backend == "local":
            self.store = LocalPolicyVectorStore(reranker=self.reranker)
            return
        if self.backend == "milvus":
            from pymilvus.exceptions import MilvusException

            self.remote_errors += (MilvusException,)
        self.store = None
        try:
            if self.backend == "pgvector":
                if engine is None or engine.dialect.name != "postgresql":
                    raise ValueError("pgvector requires a PostgreSQL database URL")
                self.store = PgVectorPolicyStore(engine, self.embeddings, self.reranker)
            else:
                self.store = MilvusPolicyStore(settings, self.embeddings, self.reranker)
            if self.store.is_empty():
                self.store.upsert_clauses(CORPUS)
            if self.allow_fallback:
                self.snapshot = self.store.corpus
        except self.remote_errors as exc:
            self._degrade(exc)

    def _degrade(self, exc):
        if not self.allow_fallback:
            raise exc
        log.warning(
            "%s unavailable (%s), using read-only local policy snapshot",
            self.backend,
            type(exc).__name__,
        )
        self.fallback = LocalPolicyVectorStore(getattr(self, "snapshot", CORPUS))

    @property
    def status(self):
        return (
            f"local (fallback from {self.backend})" if self.fallback else self.backend
        )

    @property
    def corpus(self):
        if self.fallback:
            return self.fallback.corpus
        try:
            return self.store.corpus
        except self.remote_errors as exc:
            self._degrade(exc)
            return self.fallback.corpus

    def upsert_clauses(self, clauses):
        if self.fallback:
            raise ConnectionError("Policy fallback is read-only")
        try:
            self.store.upsert_clauses(clauses)
            if self.allow_fallback and self.backend != "local":
                self.snapshot = self.store.corpus
        except self.remote_errors as exc:
            self._degrade(exc)
            raise ConnectionError("Policy store unavailable") from exc

    def search(self, query, *, as_of=None, active_only=True, k=4, mode="hybrid"):
        kwargs = {"as_of": as_of, "active_only": active_only, "k": k, "mode": mode}
        if not self.fallback:
            try:
                return self.store.search(query, **kwargs)
            except self.remote_errors as exc:
                self._degrade(exc)
        return self.fallback.search(query, **kwargs)

    def close(self):
        if self.store:
            self.store.close()
