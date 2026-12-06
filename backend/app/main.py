"""FastAPI app: HTTP in, HTTP out. Wiring happens once at startup (lifespan)."""

import logging
import re
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.domain.models import Analysis, AnalyzeRequest
from app.security import OidcVerifier, Unauthorized, bearer, clean_ip
from app.services.analyzer import AIFailed, Analyzer, LimitReached

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
CLIENT_ID = re.compile(r"^[A-Za-z0-9-]{16,64}$")


def build_analyzer() -> Analyzer:
    from app.llm.chains import extract_chain, judge_chain
    from app.llm.factory import chat_model
    from app.rag.index import PgVectorIndex, local_embeddings
    from app.storage.repository import PgStore

    s = get_settings()
    llm = chat_model(s)
    return Analyzer(
        extract=extract_chain(llm),
        judge=judge_chain(llm),
        index=PgVectorIndex(s.sqlalchemy_url, local_embeddings(s.embedding_provider, s.embedding_model, s.ollama_base_url)),
        store=PgStore(s.psycopg_url),
        model=f"{s.llm_provider}:{s.model}",
        daily_limit=s.daily_limit,
        ip_daily_limit=s.ip_daily_limit,
        global_daily_limit=s.global_daily_limit,
        k=s.retrieve_k,
    )


def build_auth():
    s = get_settings()
    if s.oidc_issuer and s.oidc_audience and s.oidc_project:
        return OidcVerifier(issuer=s.oidc_issuer, audience=s.oidc_audience, project=s.oidc_project)
    logging.getLogger("fitscore").warning("OIDC_* not set: the API accepts requests from any caller (fine for local dev only)")
    return None


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not getattr(app.state, "analyzer", None):  # tests inject their own
        app.state.analyzer = build_analyzer()
    if not hasattr(app.state, "auth"):
        app.state.auth = build_auth()
    yield


app = FastAPI(title="FitScore API", version="1.1.0", lifespan=lifespan, docs_url="/docs" if not get_settings().oidc_issuer else None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",")],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Client-Id"],
)


def analyzer(request: Request) -> Analyzer:
    # Serverless hosts may skip the lifespan event: build on first use instead (once per warm instance).
    if not getattr(request.app.state, "analyzer", None):
        request.app.state.analyzer = build_analyzer()
    return request.app.state.analyzer


def caller(request: Request, authorization: Annotated[str | None, Header()] = None) -> None:
    """Only the FitScore frontend may call the analysis routes (when OIDC is configured)."""
    if not hasattr(request.app.state, "auth"):
        request.app.state.auth = build_auth()
    verify = request.app.state.auth
    if verify is None:
        return
    try:
        verify(bearer(authorization))
    except Unauthorized as e:
        raise HTTPException(401, "This API only accepts requests from the FitScore app") from e


def client_ip(x_client_ip: Annotated[str | None, Header()] = None) -> str | None:
    return clean_ip(x_client_ip)


def client_id(x_client_id: Annotated[str | None, Header()] = None) -> str:
    """Anonymous per-browser id (random UUID kept in a cookie by the frontend). Used for history and limits."""
    if not x_client_id or not CLIENT_ID.match(x_client_id):
        raise HTTPException(400, "Missing or invalid X-Client-Id header")
    return x_client_id


@app.get("/api/health")
def health(a: Annotated[Analyzer, Depends(analyzer)]) -> dict:
    return {"status": "ok", "model": a.model}


@app.post("/api/analyses", status_code=201, dependencies=[Depends(caller)])
async def create_analysis(
    body: AnalyzeRequest,
    a: Annotated[Analyzer, Depends(analyzer)],
    cid: Annotated[str, Depends(client_id)],
    ip: Annotated[str | None, Depends(client_ip)],
) -> Analysis:
    try:
        # LangChain + DB calls are blocking: run them off the event loop so the server stays responsive
        return await run_in_threadpool(a.analyze, cid, body, ip)
    except LimitReached as e:
        raise HTTPException(429, str(e)) from e
    except AIFailed as e:
        raise HTTPException(502, str(e)) from e


@app.get("/api/analyses", dependencies=[Depends(caller)])
def list_analyses(a: Annotated[Analyzer, Depends(analyzer)], cid: Annotated[str, Depends(client_id)]) -> list[dict]:
    return a.store.history(cid)


@app.get("/api/analyses/{analysis_id}", dependencies=[Depends(caller)])
def get_analysis(analysis_id: str, a: Annotated[Analyzer, Depends(analyzer)], cid: Annotated[str, Depends(client_id)]) -> Analysis:
    if not re.fullmatch(r"[0-9a-f-]{36}", analysis_id):
        raise HTTPException(404, "Not found")
    found = a.store.get(analysis_id, cid)  # owner-only; someone else's id looks exactly like a missing one
    if not found:
        raise HTTPException(404, "Not found")
    return found
