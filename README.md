# FitScore: AI Resume Matcher (FastAPI + LangChain + RAG)

Paste your resume and a job post. FitScore gives you a **match score you can trust**, the **evidence** for every requirement, the **gaps** to close, and **rewritten bullets** for that job.

What makes it different from "ask ChatGPT to rate my resume":

- **The AI can't invent skills.** Every "yes" must quote your resume, and the code checks that the quote is really there. If it isn't, that requirement counts as missing.
- **The score is computed in code, not guessed by the AI.** Same inputs, same score, and every point can be explained.
- **It's RAG, not one giant prompt.** Your resume is split into bullets, embedded into pgvector, and only the lines related to each requirement are sent to the model.
- **Free to run.** Works with free Groq or Gemini keys, or fully offline with Ollama. Embeddings run locally.

Stack: **Python 3.12, FastAPI, LangChain, PostgreSQL + pgvector, FastEmbed, Next.js 16, Tailwind CSS 4, Docker, GitHub Actions.**

---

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

1. **Extract** (LangChain structured output): the job post becomes 5 to 12 requirements, each `must` or `nice`.
2. **Index**: the resume is split one bullet per chunk and embedded with a free local model (`BAAI/bge-small-en-v1.5`). Stored in pgvector, keyed by a hash of the resume, so the same resume is embedded **once** no matter how many jobs you check.
3. **Retrieve**: for each requirement, the top `k` most similar resume lines (the "R" in RAG).
4. **Judge** (LangChain structured output): one call sees every requirement with its retrieved lines and returns `yes / partial / no` plus an exact quote.
5. **Verify**: each quote must appear in the resume (case and spacing ignored). A missing quote turns the verdict into `no`. Rewritten bullets whose "before" text isn't in the resume are dropped.
6. **Score**: `must` = 3 points, `nice` = 1. `yes` = full, `partial` = half. If any required skill is missing, the score is capped at 69.

Two LLM calls per analysis, however many requirements the job has.

## Design decisions

| Decision | Why |
|---|---|
| Score in code, AI only judges evidence | LLM numbers drift between runs. A formula is stable, testable (`tests/test_domain.py`) and explainable in the UI |
| Quote verification | Turns hallucination from a silent bug into a visible, handled case ("AI claimed a match but its quote isn't in your resume") |
| One chunk per bullet | One requirement should retrieve one precise line, which the judge can quote and we can check |
| pgvector in the same PostgreSQL | One database to run and back up. No separate vector service |
| Content-hash cache | The same resume + job + model + prompt version never pays for AI twice |
| Atomic daily limit (`INSERT ... ON CONFLICT DO UPDATE ... WHERE count < limit`) | Protects your API quota. Tested: 20 parallel requests with limit 10 give exactly 10 credits |
| Credit given back on AI failure | Users never pay for a provider outage |
| Ports, not frameworks, in the service | `Analyzer` takes chains, an index and a store as arguments. The whole flow is unit tested with fakes, no network |
| Provider factory | Groq, Gemini, Ollama, Anthropic or OpenAI is a `.env` change |
| Next.js route as a backend-for-frontend | The API URL stays server-side and the anonymous client id lives in an httpOnly cookie |

## Project structure

```
backend/
  app/
    config.py              settings, fails fast on a missing key
    main.py                FastAPI routes and wiring
    domain/                models, scoring, evidence check (pure Python)
    rag/chunking.py        resume -> bullet chunks
    rag/index.py           pgvector index (LangChain PGVector) + local embeddings
    llm/factory.py         Groq / Gemini / Ollama / Anthropic / OpenAI
    llm/chains.py          extract + judge prompts with structured output
    services/analyzer.py   the use case: cache, limit, RAG, verify, score
    storage/repository.py  PostgreSQL (psycopg 3), atomic SQL
  tests/                   25 tests: domain, service (fakes), API, real Postgres
frontend/
  src/app/                 /, /a/[id] result, /history, /api/analyze (BFF)
docker-compose.yml         pgvector + API + web
```

## Run it

### With Docker

```bash
cp backend/.env.example backend/.env   # add a free GROQ_API_KEY (or use Ollama)
docker compose up --build              # http://localhost:3000
```

### Without Docker

```bash
# 1. PostgreSQL with pgvector, e.g.
docker run -d -p 5432:5432 -e POSTGRES_USER=fitscore -e POSTGRES_PASSWORD=fitscore -e POSTGRES_DB=fitscore pgvector/pgvector:pg16

# 2. API
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env                                 # add GROQ_API_KEY
uvicorn app.main:app --reload                        # http://localhost:8000/docs

# 3. Web
cd ../frontend
npm install
cp .env.example .env.local
npm run dev                                          # http://localhost:3000
```

### Free AI options

| Provider | Cost | Setup |
|---|---|---|
| Groq (default) | free tier | key from [console.groq.com/keys](https://console.groq.com/keys), `LLM_PROVIDER=groq` |
| Gemini | free tier | key from [aistudio.google.com](https://aistudio.google.com/apikey), `pip install -e ".[gemini]"`, `LLM_PROVIDER=gemini` |
| Ollama | free, offline | `ollama pull qwen2.5:7b`, `pip install -e ".[ollama]"`, `LLM_PROVIDER=ollama` |

## API

| Method | Path | Notes |
|---|---|---|
| `POST` | `/api/analyses` | body `{resume, job}`, header `X-Client-Id`. `201` analysis, `422` invalid input, `429` daily limit, `502` AI failed (not charged) |
| `GET` | `/api/analyses/{id}` | one analysis |
| `GET` | `/api/analyses` | your history (`X-Client-Id`) |
| `GET` | `/api/health` | status and active model |

Interactive docs at `http://localhost:8000/docs`.

## Tests

```bash
cd backend
TEST_DATABASE_URL=postgresql://fitscore:fitscore@localhost:5432/fitscore pytest
```

- `test_domain.py`: scoring rules, cap, quote check, chunking
- `test_service.py`: invented evidence is rejected, cache is free, a resume is embedded once, the limit holds, AI failure refunds the credit
- `test_api.py`: status codes for every path
- `test_postgres.py` (real pgvector): 20 concurrent requests with limit 10 give exactly 10 credits, vector search never leaks another resume

CI runs lint, tests (with a pgvector service), and the frontend build on every push.

## Limits and next steps

- Plain text input only. PDF upload (with `pypdf`) is the next feature.
- Anonymous per-browser history. Accounts would be needed to sync across devices.
- Retrieval is pure vector search. Adding BM25 (hybrid search) would help with exact tool names like "K8s".

## License

MIT. Built by [Osama Ayub](https://github.com/osamaayub) · tutorials on [YouTube @osamaayubdev](https://www.youtube.com/@osamaayubdev)
