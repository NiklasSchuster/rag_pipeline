"""Hybrid search over the FAQ documents (the "R" in RAG).

1. LOAD the Markdown documents, either from an S3 bucket (FAQ_DOCS_BUCKET is set) or from the
   docs/ folder next to this file (the default for local runs and tests).
2. CHUNK them: each "## " section of a file becomes one chunk.
3. INDEX each chunk twice:
   - BM25: keyword search, like a simple search engine. Great for exact terms ("Prime plan").
   - Embeddings (optional): an embedding model (mistral-embed) turns each chunk into a vector, a
     list of ~1000 numbers. Texts with a similar MEANING get vectors that point in a similar
     direction, even with different words ("buy shares" ~ "order fees").
4. SEARCH: rank the chunks with both methods, then merge the two rankings with Reciprocal Rank
   Fusion (RRF): every chunk gets 1 / (60 + its rank) from each list, and the sums are compared.
"""

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from langchain_core.embeddings import Embeddings
from rank_bm25 import BM25Okapi

DOCS_DIR = Path(__file__).parent / "docs"
RRF_K = 60  # the usual constant: dampens the difference between rank 1 and rank 2


@dataclass
class Chunk:
    source: str
    heading: str
    text: str

    @property
    def content(self) -> str:
        return f"{self.heading}\n{self.text}"


# --- 1. Loading: returns (file name, text) pairs ------------------------------------------------


def load_local_docs(docs_dir: Path = DOCS_DIR) -> list[tuple[str, str]]:
    return [(p.name, p.read_text(encoding="utf-8")) for p in sorted(docs_dir.glob("*.md"))]


def load_s3_docs(bucket: str, prefix: str = "docs/", s3=None) -> list[tuple[str, str]]:
    """Read every .md file under s3://bucket/prefix. Needs s3:ListBucket and s3:GetObject."""
    if s3 is None:
        import boto3  # imported here so local runs don't need AWS credentials

        s3 = boto3.client("s3")
    docs = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            if obj["Key"].endswith(".md"):
                body = s3.get_object(Bucket=bucket, Key=obj["Key"])["Body"].read()
                docs.append((obj["Key"].removeprefix(prefix), body.decode("utf-8")))
    return sorted(docs)


# --- 2. Chunking --------------------------------------------------------------------------------


def split_markdown(source: str, text: str) -> list[Chunk]:
    """One chunk per "## " section. The text before the first "## " (the title) is skipped."""
    chunks = []
    for section in text.split("\n## ")[1:]:
        heading, _, body = section.partition("\n")
        chunks.append(Chunk(source, heading.strip(), body.strip()))
    return chunks


def load_chunks(docs: list[tuple[str, str]]) -> list[Chunk]:
    return [chunk for name, text in docs for chunk in split_markdown(name, text)]


# --- 3. and 4. Indexing and search --------------------------------------------------------------


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9äöüß]+", text.lower())


def _normalize(vectors: np.ndarray) -> np.ndarray:
    # After this, a dot product of two vectors IS their cosine similarity.
    return vectors / np.linalg.norm(vectors, axis=-1, keepdims=True)


def reciprocal_rank_fusion(rankings: list[list[int]], k: int = RRF_K) -> list[int]:
    """Merge several rankings (lists of chunk indices, best first) into one."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, idx in enumerate(ranking, start=1):
            scores[idx] = scores.get(idx, 0.0) + 1.0 / (k + rank)
    return sorted(scores, key=lambda idx: scores[idx], reverse=True)


class Retriever:
    def __init__(self, chunks: list[Chunk] | None = None, embeddings: Embeddings | None = None):
        self.chunks = chunks if chunks is not None else load_chunks(load_local_docs())
        if not self.chunks:
            raise ValueError("No document chunks found. Are there .md files with '## ' sections?")
        self.bm25 = BM25Okapi([_tokens(c.content) for c in self.chunks])

        # Embed all chunks ONCE, at start-up. One API call for all 12 chunks.
        self.embeddings = embeddings
        self.vectors = None
        if embeddings is not None:
            vectors = embeddings.embed_documents([c.content for c in self.chunks])
            self.vectors = _normalize(np.array(vectors, dtype=float))

    def keyword_ranking(self, query: str) -> list[int]:
        scores = self.bm25.get_scores(_tokens(query))
        ranked = np.argsort(-scores)
        return [int(i) for i in ranked if scores[i] > 0]  # only chunks sharing a word

    def vector_ranking(self, query: str, top: int) -> list[int]:
        query_vector = _normalize(np.array(self.embeddings.embed_query(query), dtype=float))
        similarities = self.vectors @ query_vector  # cosine similarity with every chunk
        return [int(i) for i in np.argsort(-similarities)[:top]]

    def search(self, query: str, k: int = 3) -> list[Chunk]:
        rankings = [self.keyword_ranking(query)]
        if self.vectors is not None:
            rankings.append(self.vector_ranking(query, top=2 * k))
        return [self.chunks[i] for i in reciprocal_rank_fusion(rankings)[:k]]
