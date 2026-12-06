<div align="center">

# FitScore

### AI resume matcher with an explainable score

Paste your resume and a job post. Get a match score, the line from your resume behind every point, the gaps to close, and stronger bullets for that job.

[![CI](https://github.com/osamaayub/fitscore/actions/workflows/ci.yml/badge.svg)](https://github.com/osamaayub/fitscore/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![LangChain](https://img.shields.io/badge/LangChain-1C3C3C?logo=langchain&logoColor=white)
![pgvector](https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?logo=postgresql&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-000?logo=nextdotjs)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**[Live demo: fitscore-navy.vercel.app](https://fitscore-navy.vercel.app)** · [API health](https://fitscore-api.vercel.app/api/health)

</div>

---

## Contents

- [Why FitScore](#why-fitscore)
- [Quick start (5 minutes)](#quick-start-5-minutes)
- [How it works](#how-it-works)
- [System design](#system-design)
- [Configuration](#configuration)
- [API](#api)
- [Tests](#tests)
- [Deploy for free](#deploy-for-free)
- [Troubleshooting](#troubleshooting)
- [Roadmap](#roadmap)

## Why FitScore

Asking a chatbot "rate my resume for this job" gives a different number every time and happily praises skills you never wrote. FitScore is built so you can trust the result:

| | Typical AI resume checker | FitScore |
|---|---|---|
| Score | Guessed by the model, changes between runs | Calculated in code from the evidence. Same input, same score |
| Evidence | "You have strong Kubernetes experience" | The exact line from your resume, or nothing |
| Made-up skills | Slip through silently | Rejected: every quote is checked against your resume |
| What the AI sees | Your whole resume in one prompt | Only the resume lines relevant to each requirement (hybrid RAG: vectors + keywords) |
| Cost | Paid API per check | Free models (Groq, Gemini, Ollama), local embeddings, cached repeats |

## Quick start (5 minutes)

You need **Docker** and a **free Groq API key** (no card): [console.groq.com/keys](https://console.groq.com/keys).

```bash
git clone https://github.com/osamaayub/fitscore.git
cd fitscore
cp backend/.env.example backend/.env
# open backend/.env and paste your key after GROQ_API_KEY=
docker compose up --build
```

Open **http://localhost:3000**, press **Use a sample** on both boxes, then **Check my fit**.

No key at all? Use Ollama instead (fully offline): set `LLM_PROVIDER=ollama` in `backend/.env` and run `ollama pull qwen2.5:7b` first.

<details>
<summary><b>Run without Docker</b></summary>

```bash
# 1. PostgreSQL with pgvector
docker run -d --name fitscore-db -p 5432:5432 \
  -e POSTGRES_USER=fitscore -e POSTGRES_PASSWORD=fitscore -e POSTGRES_DB=fitscore \
  pgvector/pgvector:pg16

# 2. API (Python 3.11+)
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env                 # add GROQ_API_KEY
uvicorn app.main:app --reload        # http://localhost:8000/docs

# 3. Web (Node 20+), in a second terminal
cd frontend
npm install
cp .env.example .env.local
npm run dev                          # http://localhost:3000
```

</details>

## How it works

```mermaid
flowchart LR
  U[Browser] -->|resume + job| N[Next.js route<br/>/api/analyze]
  N -->|X-Client-Id from httpOnly cookie| F[FastAPI<br/>POST /api/analyses]
  F --> C{Cache hit?<br/>sha256 of inputs}
  C -->|yes, free| R[Return saved analysis]
  C -->|no| L[Take 1 daily credit<br/>atomic SQL upsert]
  L --> E[LLM call 1: extract<br/>requirements from job]
  E --> I[Chunk resume into bullets<br/>embed once into pgvector]
  I --> S[Retrieve top-k resume lines<br/>per requirement]
  S --> J[LLM call 2: judge all<br/>requirements with quotes]
  J --> V[Verify every quote<br/>exists in the resume]
  V --> P[Score in plain Python]
  P --> D[(PostgreSQL)]
```

1. **Extract.** A LangChain chain with structured output turns the job post into 5 to 12 requirements, each marked `must` or `nice`.
2. **Index.** The resume is split one bullet per chunk and embedded with a free local model (`BAAI/bge-small-en-v1.5`). Vectors go into pgvector, keyed by a hash of the resume, so a resume is embedded **once** however many jobs you check it against.
3. **Retrieve (hybrid).** For each requirement, pgvector returns the most similar resume lines, then Reciprocal Rank Fusion blends that ranking with keyword overlap and keeps the top `k`. Vectors catch meaning ("CI/CD" finds "deploys went from weekly to daily"); keywords catch exact skills small embedding models miss ("automated tests" finds "pytest suites ... test coverage"). This is the "R" in RAG.
4. **Judge.** One structured-output call sees every requirement with its retrieved lines and returns `yes`, `partial` or `no`, plus an exact quote.
5. **Verify.** Every quote must really appear in the resume (case, spacing and bullet symbols ignored). If it doesn't, the verdict becomes `no` and the UI says why. Suggested rewrites of bullets that don't exist are dropped too.
6. **Score.** Plain Python: `must` is worth 3 points, `nice` 1. `yes` earns full points, `partial` half. If any required skill is missing, the score is capped at 69.

Two LLM calls per analysis, however long the job post is.

## System design

### Decisions and trade-offs

| Decision | Why | Trade-off |
|---|---|---|
| Score in code, AI only judges evidence | Stable, testable, explainable | The formula is opinionated (weights live in `domain/scoring.py`) |
| Quote verification | Hallucinated skills become a visible, handled case | A correct match with a paraphrased quote is rejected, so the prompt insists on exact words |
| Hybrid retrieval (vector + keyword, RRF) | On a real resume, pure vector search missed "pytest ... test coverage" for "automated tests". Fusing both rankings fixed it (`test_hybrid_rerank_lifts_the_keyword_match`) | A few more candidates are fetched per query (`k * 4`) |
| One chunk per bullet | One requirement retrieves one precise, quotable line | Very long bullets are split, which can separate context |
| pgvector in the same PostgreSQL | One database to run, back up and pay for | Fine for this scale; a dedicated vector DB only pays off at millions of vectors |
| Content-hash cache | The same resume + job + model + prompt version is never paid for twice | Changing a prompt means bumping `PROMPT_VERSION` |
| Atomic daily limit | `INSERT ... ON CONFLICT DO UPDATE ... WHERE count < limit` cannot be raced. Tested with 20 parallel requests and limit 10: exactly 10 pass | Per anonymous browser, not per account |
| Credit refunded on AI failure | Users never pay for a provider outage | |
| Ports, not frameworks, in the use case | `Analyzer` takes chains, an index and a store as arguments, so the whole flow is unit tested with fakes and no network | Slightly more wiring in `main.py` |
| Provider factory | Groq, Gemini, Ollama, Anthropic or OpenAI is one `.env` line | Structured output quality varies by model; 7B local models are weaker |
| Next.js route as backend-for-frontend | The API URL stays server-side; the client id lives in an httpOnly cookie | One extra hop |

### Data model

```mermaid
erDiagram
  resumes ||--o{ analyses : "matched in"
  resumes ||--o{ langchain_pg_embedding : "chunks"
  resumes { text id PK "sha256 of resume" int chunks timestamptz created_at }
  analyses { uuid id PK text cache_key UK text client_id text resume_id FK int score jsonb data timestamptz created_at }
  usage { text client_id PK date day PK int count }
  langchain_pg_embedding { text id PK vector embedding text document jsonb cmetadata }
```

### Project structure

```
backend/
  app/
    config.py              settings, fails fast on a missing key
    main.py                FastAPI routes and wiring
    domain/                models, scoring, evidence check (pure Python, no I/O)
    rag/chunking.py        resume -> one chunk per bullet
    rag/index.py           pgvector index (LangChain PGVector) + local embeddings
    llm/factory.py         Groq / Gemini / Ollama / Anthropic / OpenAI
    llm/chains.py          extract + judge prompts with structured output
    services/analyzer.py   the use case: cache, limit, RAG, verify, score
    storage/repository.py  PostgreSQL with psycopg 3, atomic SQL
  tests/                   26 tests
frontend/
  src/app/                 / form, /a/[id] result, /history, /api/analyze (BFF)
  src/components/          analyze form
  src/lib/                 typed API client, sample resume and job
docker-compose.yml         pgvector + API + web
.github/workflows/ci.yml   lint, tests with a pgvector service, frontend build
```

## Configuration

All settings are environment variables (see `backend/.env.example`). The API refuses to start if a required value is missing.

| Variable | Default | What it does |
|---|---|---|
| `DATABASE_URL` | none (required) | PostgreSQL with the `vector` extension |
| `LLM_PROVIDER` | `groq` | `groq`, `gemini`, `ollama`, `anthropic` or `openai` |
| `GROQ_API_KEY` | | Needed for `groq` (free) |
| `GOOGLE_API_KEY` | | Needed for `gemini` (free tier). Install with `pip install -e ".[gemini]"` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | For `ollama`. Install with `pip install -e ".[ollama]"` |
| `LLM_MODEL` | provider default | Groq default `openai/gpt-oss-120b`; also e.g. `llama-3.1-8b-instant`, `gemini-2.5-flash`, `qwen2.5:7b` |
| `EMBEDDING_PROVIDER` | `fastembed` | `fastembed` (in-process) or `ollama` |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | With Ollama, e.g. `nomic-embed-text` |
| `RETRIEVE_K` | `3` | Resume lines retrieved per requirement (1 to 8) |
| `DAILY_LIMIT` | `20` | New analyses per browser per day. Cached results are free |
| `CORS_ORIGINS` | `http://localhost:3000` | Comma-separated allowed origins |

Frontend: `API_URL` (default `http://localhost:8000`), server-side only.

## API

Interactive docs at **http://localhost:8000/docs**.

| Method | Path | Result |
|---|---|---|
| `POST` | `/api/analyses` | Body `{"resume": "...", "job": "..."}`, header `X-Client-Id`. `201` analysis, `400` missing client id, `422` invalid input, `429` daily limit, `502` AI failed (credit refunded) |
| `GET` | `/api/analyses/{id}` | One analysis, `404` if unknown |
| `GET` | `/api/analyses` | History for `X-Client-Id`, newest first |
| `GET` | `/api/health` | `{"status": "ok", "model": "groq:openai/gpt-oss-120b"}` |

```bash
curl -X POST localhost:8000/api/analyses \
  -H "Content-Type: application/json" \
  -H "X-Client-Id: 3f6c2a1e-8d4b-4c5a-9e2f-1a2b3c4d5e6f" \
  -d @request.json
```

## Tests

```bash
cd backend
pytest                                                    # 23 tests, no database needed
TEST_DATABASE_URL=postgresql://fitscore:fitscore@localhost:5432/fitscore pytest   # all 26
```

| File | What it proves |
|---|---|
| `test_domain.py` | Scoring weights, partial credit, the 69 cap, quote matching, chunking, hybrid re-ranking |
| `test_service.py` | An invented quote is rejected, only retrieved lines reach the judge, repeats come from cache for free, a resume is embedded once, the limit holds, an AI failure refunds the credit |
| `test_api.py` | Every status code: 201, 400, 404, 422, 429, 502 |
| `test_postgres.py` | Real pgvector: 20 concurrent requests with limit 10 give exactly 10 credits; vector search never returns another person's resume |

CI runs ruff, the full test suite against a pgvector service, and the frontend lint, typecheck and build on every push.

## Deploy for free (how the live demo runs)

| Part | Where | Settings |
|---|---|---|
| Database | [Neon](https://neon.tech) (free) | PostgreSQL 16 with pgvector. Use the **pooled** connection string as `DATABASE_URL` |
| API | Vercel project, root directory `backend` | Framework FastAPI (`backend/index.py` is the entry point, `backend/vercel.json` sets a 60 s limit). Env: `DATABASE_URL`, `GROQ_API_KEY` (both Secret), `LLM_PROVIDER=groq` |
| Web | Vercel project, root directory `frontend` | Framework Next.js. Env: `API_URL=https://<your-api>.vercel.app` |

Put the API in the same region as the database (the demo uses Singapore for both). Serverless notes, learned the hard way:

- The embedding model downloads into `/tmp` (the only writable folder) on the first analysis of a cold instance, so that one request takes a few seconds longer.
- Vercel's FastAPI support routes requests itself. Don't add a catch-all rewrite to `index.py`, or every path arrives as `/index.py` and returns 404.
- If Groq answers `model_not_found`, your Groq project may not have access to that model. Set `LLM_MODEL` to one listed in your Groq console.

## Troubleshooting

| Problem | Fix |
|---|---|
| API exits with `needs GROQ_API_KEY` | Add the key to `backend/.env`, or switch `LLM_PROVIDER` |
| `type "vector" does not exist` | Your PostgreSQL lacks pgvector. Use the `pgvector/pgvector:pg16` image, or run `CREATE EXTENSION vector;` |
| First analysis is slow | The embedding model (about 130 MB) downloads once, then it's cached. The Docker image downloads it at build time |
| "The analysis server is not reachable" in the browser | The API isn't running, or `API_URL` points to the wrong place |
| `429 You've used all 20 analyses` | Raise `DAILY_LIMIT`, or wait until midnight UTC. Re-checking the same resume and job is always free |
| Groq `model_not_found` | Your Groq project can't use that model. Set `LLM_MODEL` to one shown in your Groq console |
| Groq `rate_limit_exceeded` | The free tier has per-minute limits. Wait a minute, or switch to Gemini or Ollama |
| Ollama gives poor or invalid results | Use a 7B+ model with tool support, e.g. `qwen2.5:7b` or `llama3.1:8b` |

## Roadmap

- PDF and DOCX upload
- Synonyms in keyword search ("K8s" = "Kubernetes")
- Accounts, so history syncs across devices
- Compare one resume against several jobs side by side

## License

MIT. Built by [Osama Ayub](https://github.com/osamaayub). Tutorials on YouTube: [@osamaayubdev](https://www.youtube.com/@osamaayubdev).
