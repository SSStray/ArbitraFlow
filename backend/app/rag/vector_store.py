"""Versioned policy stores. Both remote ranking branches filter before top-k."""

import json
import math
from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass
from datetime import date
from threading import RLock
from typing import ClassVar

from sqlalchemy import text

from .policy_rag import CORPUS, Clause, PolicyHybridRAG, tokens


@dataclass(frozen=True)
class PolicyClause(Clause):
    category: str = "general"


def day_of(value):
    if isinstance(value, str):
        return date.fromisoformat(value)
    return value or date.today()


class PolicyVectorStore(ABC):
    @property
    @abstractmethod
    def corpus(self) -> tuple[Clause, ...]: ...

    @abstractmethod
    def upsert_clauses(self, clauses): ...

    @abstractmethod
    def search(self, query, *, as_of=None, active_only=True, k=4, mode="hybrid"): ...

    def is_empty(self):
        return not self.corpus

    def close(self):
        pass


class LocalPolicyVectorStore(PolicyVectorStore):
    def __init__(self, clauses=CORPUS, reranker=None):
        self._lock = RLock()
        self.reranker = reranker
        self.index = PolicyHybridRAG(clauses) if clauses else None

    @property
    def corpus(self):
        return self.index.corpus if self.index else ()

    def upsert_clauses(self, clauses):
        with self._lock:
            merged = {c.id: c for c in self.corpus}
            merged.update((c.id, c) for c in clauses)
            if merged:
                self.index = PolicyHybridRAG(tuple(merged.values()))

    def search(self, query, *, as_of=None, active_only=True, k=4, mode="hybrid"):
        if not self.index:
            return []
        matches = self.index.search(
            query, as_of=day_of(as_of), active_only=active_only, k=k * 4, mode=mode
        )
        if self.reranker and mode == "hybrid":
            return self.reranker.rerank(query, matches, k)
        return matches[:k]


class RankedStore(PolicyVectorStore):
    def __init__(self, embeddings, reranker):
        self.embeddings = embeddings
        self.reranker = reranker

    def _combine(self, query, sparse, dense, k, mode):
        if mode == "bm25":
            return sparse[:k]
        if mode == "dense":
            return dense[:k]
        if mode != "hybrid":
            raise ValueError("Unknown retrieval mode")
        return self.reranker.rerank(query, self.reranker.rrf(sparse, dense), k)


class PgVectorPolicyStore(RankedStore):
    columns = "id, text, effective_date, end_date, category"

    def __init__(self, engine, embeddings, reranker):
        super().__init__(embeddings, reranker)
        self.engine = engine
        dim = int(embeddings.dimensions)
        if not 1 <= dim <= 2000:
            raise ValueError("pgvector HNSW requires 1 to 2000 dimensions")
        with engine.begin() as db:
            db.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            db.execute(
                text(f"""CREATE TABLE IF NOT EXISTS policy_clauses (
                id TEXT PRIMARY KEY, text TEXT NOT NULL, category TEXT NOT NULL,
                effective_date DATE NOT NULL, end_date DATE NULL,
                embedding vector({dim}) NOT NULL)""")
            )
            db.execute(
                text("""CREATE INDEX IF NOT EXISTS policy_embedding_hnsw
                ON policy_clauses USING hnsw (embedding vector_cosine_ops)""")
            )
            actual = db.scalar(
                text("""SELECT atttypmod FROM pg_attribute
                WHERE attrelid = 'policy_clauses'::regclass AND attname = 'embedding'""")
            )
            if actual != dim:
                raise ValueError(
                    "Embedding dimension changed. Reindex policy_clauses first."
                )

    def is_empty(self):
        with self.engine.connect() as db:
            return db.scalar(text("SELECT 1 FROM policy_clauses LIMIT 1")) is None

    @property
    def corpus(self):
        with self.engine.connect() as db:
            return tuple(
                PolicyClause(*r)
                for r in db.execute(
                    text(f"SELECT {self.columns} FROM policy_clauses ORDER BY id")
                )
            )

    def upsert_clauses(self, clauses):
        if not clauses:
            return
        vectors = self.embeddings.embed_many([c.text for c in clauses])
        records = [
            {
                "id": c.id,
                "text": c.text,
                "category": getattr(c, "category", "general"),
                "effective": c.effective_date,
                "end": c.end,
                "vector": json.dumps(vector),
            }
            for c, vector in zip(clauses, vectors, strict=True)
        ]
        with self.engine.begin() as db:
            db.execute(
                text("""INSERT INTO policy_clauses
                (id, text, category, effective_date, end_date, embedding)
                VALUES (:id, :text, :category, :effective, :end, CAST(:vector AS vector))
                ON CONFLICT (id) DO UPDATE SET text=excluded.text,
                category=excluded.category, effective_date=excluded.effective_date,
                end_date=excluded.end_date, embedding=excluded.embedding"""),
                records,
            )

    def search(self, query, *, as_of=None, active_only=True, k=4, mode="hybrid"):
        where = "effective_date <= :day"
        if active_only:
            where += " AND (end_date IS NULL OR end_date > :day)"
        params = {"day": day_of(as_of), "limit": max(16, k * 4)}
        sparse, dense = [], []
        if mode != "bm25":
            params["qvec"] = json.dumps(self.embeddings.embed(query))
        with self.engine.connect() as db:
            if mode != "bm25":
                dense = [
                    PolicyClause(*r)
                    for r in db.execute(
                        text(f"""
                    SELECT {self.columns} FROM policy_clauses WHERE {where}
                    ORDER BY embedding <=> CAST(:qvec AS vector) LIMIT :limit"""),
                        params,
                    )
                ]
            if mode != "dense":
                # PostgreSQL simple text search alone misses unsegmented Chinese.
                params.update(query=query, terms=list(tokens(query)))
                sparse = [
                    PolicyClause(*r)
                    for r in db.execute(
                        text(f"""
                    SELECT {self.columns} FROM policy_clauses WHERE {where}
                    ORDER BY ts_rank_cd(to_tsvector('simple', text),
                        plainto_tsquery('simple', :query)) +
                        (SELECT count(*) FROM unnest(CAST(:terms AS text[])) AS t(term)
                         WHERE strpos(lower(text), term) > 0) DESC, id
                    LIMIT :limit"""),
                        params,
                    )
                ]
        return self._combine(query, sparse, dense, k, mode)


def _bm25(query, candidates):
    """Full sparse pass over eligible documents, independent of dense recall."""
    if not candidates:
        return []
    terms = tokens(query)
    rows = [tokens(c.text) for c in candidates]
    df = Counter(term for row in rows for term in row)
    avg = sum(row.total() for row in rows) / len(rows) or 1

    def score(row):
        norm = 1.5 * (0.25 + 0.75 * row.total() / avg)
        return sum(
            math.log1p((len(rows) - df[t] + 0.5) / (df[t] + 0.5))
            * n
            * row[t]
            * 2.5
            / (row[t] + norm)
            for t, n in terms.items()
            if row[t]
        )

    return [
        c
        for _, c in sorted(
            zip(rows, candidates), key=lambda pair: (-score(pair[0]), pair[1].id)
        )
    ]


def _day_int(day):
    return day.year * 10000 + day.month * 100 + day.day if day else 0


def _clause(row):
    def parse(n):
        return date(n // 10000, n // 100 % 100, n % 100) if n else None

    return PolicyClause(
        row["id"],
        row["text"],
        parse(row["effective_date_int"]),
        parse(row["end_date_int"]),
        row["category"],
    )


class MilvusPolicyStore(RankedStore):
    fields: ClassVar = ["id", "text", "category", "effective_date_int", "end_date_int"]

    def __init__(self, settings, embeddings, reranker, client=None):
        from pymilvus import DataType, MilvusClient

        super().__init__(embeddings, reranker)
        self.name = settings.milvus_collection
        self.client = client or MilvusClient(
            uri=settings.milvus_uri,
            timeout=10,
            token=settings.milvus_token.get_secret_value()
            if settings.milvus_token
            else "",
        )
        if not self.client.has_collection(collection_name=self.name):
            schema = self.client.create_schema(
                auto_id=False, enable_dynamic_field=False
            )
            schema.add_field("id", DataType.VARCHAR, is_primary=True, max_length=512)
            schema.add_field("text", DataType.VARCHAR, max_length=65535)
            schema.add_field("category", DataType.VARCHAR, max_length=512)
            schema.add_field("effective_date_int", DataType.INT64)
            schema.add_field("end_date_int", DataType.INT64)
            schema.add_field(
                "embedding", DataType.FLOAT_VECTOR, dim=embeddings.dimensions
            )
            index = self.client.prepare_index_params()
            index.add_index(
                field_name="embedding", index_type="AUTOINDEX", metric_type="COSINE"
            )
            self.client.create_collection(
                collection_name=self.name,
                schema=schema,
                index_params=index,
                consistency_level="Strong",
            )
        self.client.load_collection(collection_name=self.name, timeout=30)

    def _read(self, expression):
        iterator = self.client.query_iterator(
            collection_name=self.name,
            filter=expression,
            output_fields=self.fields,
            batch_size=512,
            consistency_level="Strong",
            timeout=15,
        )
        try:
            while batch := iterator.next():
                for row in batch:
                    yield _clause(row)
        finally:
            iterator.close()

    def is_empty(self):
        return not self.client.query(
            collection_name=self.name,
            filter='id != ""',
            output_fields=["id"],
            limit=1,
            consistency_level="Strong",
            timeout=15,
        )

    @property
    def corpus(self):
        return tuple(self._read('id != ""'))

    def upsert_clauses(self, clauses):
        if not clauses:
            return
        vectors = self.embeddings.embed_many([c.text for c in clauses])
        self.client.upsert(
            collection_name=self.name,
            data=[
                {
                    "id": c.id,
                    "text": c.text,
                    "category": getattr(c, "category", "general"),
                    "effective_date_int": _day_int(c.effective_date),
                    "end_date_int": _day_int(c.end),
                    "embedding": v,
                }
                for c, v in zip(clauses, vectors, strict=True)
            ],
            timeout=30,
        )

    def search(self, query, *, as_of=None, active_only=True, k=4, mode="hybrid"):
        day = _day_int(day_of(as_of))
        expression = f"effective_date_int <= {day}"
        if active_only:
            expression += f" and (end_date_int == 0 or end_date_int > {day})"
        dense, sparse = [], []
        limit = max(16, k * 4)
        if mode != "bm25":
            hits = self.client.search(
                collection_name=self.name,
                data=[self.embeddings.embed(query)],
                anns_field="embedding",
                search_params={"metric_type": "COSINE"},
                filter=expression,
                output_fields=self.fields,
                limit=limit,
                consistency_level="Strong",
                timeout=15,
            )
            dense = [_clause(dict(hit["entity"], id=hit["id"])) for hit in hits[0]]
        if mode != "dense":
            sparse = _bm25(query, list(self._read(expression)))[:limit]
        return self._combine(query, sparse, dense, k, mode)

    def close(self):
        self.client.close()
