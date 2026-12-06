# RAG pipeline: FAQ agent with LangGraph on AWS

A FAQ chatbot for a fictional broker ("DemoBroker"). It answers questions from three Markdown
documents using a LangGraph agent with hybrid search, served by FastAPI and deployed to AWS ECS
Fargate with Terraform.

```
rag_pipeline/
├── src/faq_agent/
│   ├── api.py          FastAPI app: POST /chat, GET /health
│   ├── graph.py        the LangGraph agent, the Mistral model and embeddings
│   ├── retriever.py    loading, chunking and hybrid search over the documents
│   ├── config.py       settings from environment variables / .env
│   └── docs/           the FAQ documents (Markdown)
├── tests/              pytest tests with a fake model (no API key needed)
├── infra/app/          Terraform: ECR, ECS Fargate, load balancer, S3, Secrets Manager, CloudWatch
├── Dockerfile
└── .github/workflows/ci.yml
```

## How it works

```
question ──▶ POST /chat ──▶ agent (Mistral LLM) ──needs info──▶ search_docs tool ──▶ retriever
                               ▲                                                       │
                               └──────────────── matching document sections ◀──────────┘
                               │
                               └──answer──▶ response (+ thread_id for follow-up questions)
```

**Agent (`graph.py`).** A LangGraph graph with two nodes: `agent` calls the Mistral model
(`mistral-small-latest`), and `tools` runs the `search_docs` tool. The model decides whether to search;
the loop repeats until it answers. A checkpointer stores each conversation under a `thread_id`, so
follow-up questions work. The checkpointer is in memory, so conversations are lost on restart.

**Retrieval (`retriever.py`).** Runs once at start-up:

1. **Load** the Markdown files from `src/faq_agent/docs/` locally, or from S3 when
   `FAQ_DOCS_BUCKET` is set (on AWS).
2. **Chunk** each file at its `## ` headings: one chunk per section (12 chunks in total).
3. **Index** the chunks twice: a BM25 keyword index, and `mistral-embed` vectors (kept in memory).

For each search, the question is ranked against the chunks by BM25 (exact words) and by cosine
similarity of the embeddings (meaning). The two rankings are merged with Reciprocal Rank Fusion, and
the top 3 chunks go back to the model.

## Run locally

Requirements: [uv](https://docs.astral.sh/uv/) and a Mistral API key. uv installs Python 3.14
from `.python-version` automatically.

```bash
uv sync                    # create .venv and install the packages from uv.lock
cp .env.example .env       # then set LLM_API_KEY=... in .env
uv run pytest              # tests use a fake model, no API key needed
uv run uvicorn faq_agent.api:create_app --factory --reload
```

Open http://localhost:8000/docs and send `POST /chat` with
`{"message": "What does a trade cost on the Free plan?"}`. Send the returned `thread_id` with the
next message to continue the conversation.

### Settings

Read from environment variables or `.env`:

| Variable | Default | Meaning |
|---|---|---|
| `LLM_API_KEY` / `MISTRAL_API_KEY` | (required) | Mistral API key |
| `FAQ_MODEL` | `mistral-small-latest` | chat model |
| `FAQ_USE_EMBEDDINGS` | `true` | `false` = keyword search only, no embedding calls |
| `FAQ_DOCS_BUCKET` | (unset) | load the documents from this S3 bucket instead of the local folder |

## Deploy to AWS

`infra/app` creates the whole setup in `eu-central-1`:

```
internet ──▶ ALB (port 80) ──▶ ECS Fargate task (port 8000) ──▶ Mistral API
                                  ├─ image from ECR
                                  ├─ API key from Secrets Manager
                                  ├─ FAQ documents from S3
                                  └─ logs to CloudWatch (/ecs/faq-agent)
```

The step-by-step commands are in [infra/app/README.md](infra/app/README.md). It costs about
$0.06 per hour while running. `terraform destroy` removes everything.

## CI

`.github/workflows/ci.yml` runs on every push: ruff and pytest, `terraform fmt/validate/test` for
`infra/app` (against a mocked AWS), and a Docker build. On `master`, once the tests pass, the image is
pushed to GitHub Container Registry as `ghcr.io/niklasschuster/rag_pipeline` (tags: commit SHA and `latest`).

All company names and prices in the documents are fictional.
