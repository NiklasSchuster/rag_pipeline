"""Retrieval tests: chunking, rank fusion, hybrid search and loading from S3. No API key needed."""

import boto3
from langchain_core.embeddings import Embeddings
from moto import mock_aws

from faq_agent.retriever import (
    Chunk,
    Retriever,
    load_chunks,
    load_s3_docs,
    reciprocal_rank_fusion,
    split_markdown,
)


class ConceptEmbeddings(Embeddings):
    """A fake embedding model: one dimension per 'concept', so synonyms land close together.
    A real model like mistral-embed learns this from data, with ~1000 dimensions."""

    CONCEPTS = [
        {"trade", "trades", "order", "orders", "buy", "buying", "shares", "stock", "stocks"},
        {"savings", "plan", "monthly", "regular", "invest"},
    ]

    def _embed(self, text: str) -> list[float]:
        words = set(text.lower().replace("?", " ").split())
        return [len(words & concept) + 0.01 for concept in self.CONCEPTS]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


CHUNKS = [
    Chunk("price_list.md", "Order fees", "EUR 0.99 per trade."),
    Chunk("price_list.md", "Savings plans", "Free of charge, monthly execution."),
]


def test_split_markdown_one_chunk_per_section():
    chunks = split_markdown("x.md", "# Title\nintro\n\n## A\nfirst\n\n## B\nsecond")
    assert [(c.heading, c.text) for c in chunks] == [("A", "first"), ("B", "second")]


def test_rrf_prefers_items_ranked_well_in_both_lists():
    assert reciprocal_rank_fusion([[1, 2, 3], [2, 3, 1]])[0] == 2


def test_keyword_search_misses_a_paraphrase():
    # No word of the question appears in any chunk, so BM25 finds nothing.
    assert Retriever(CHUNKS).search("how much to buy stocks", k=1) == []


def test_hybrid_search_finds_the_paraphrase():
    hits = Retriever(CHUNKS, ConceptEmbeddings()).search("how much to buy stocks", k=1)
    assert hits[0].heading == "Order fees"


@mock_aws
def test_load_docs_from_s3():
    s3 = boto3.client("s3", region_name="eu-central-1")
    s3.create_bucket(
        Bucket="docs", CreateBucketConfiguration={"LocationConstraint": "eu-central-1"}
    )
    s3.put_object(Bucket="docs", Key="docs/fees.md", Body=b"# Fees\n\n## Order fees\nEUR 0.99")
    s3.put_object(Bucket="docs", Key="docs/notes.txt", Body=b"ignored, not Markdown")

    docs = load_s3_docs("docs", "docs/", s3=s3)
    assert [name for name, _ in docs] == ["fees.md"]
    assert load_chunks(docs)[0].heading == "Order fees"
