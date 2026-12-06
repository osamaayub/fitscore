"""PostgreSQL storage with plain SQL (psycopg 3). Every write that must be safe under concurrency is a
single statement, so two requests can never both slip past the daily limit."""

import json
from typing import Protocol

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.domain.models import Analysis

DDL = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS resumes (
  id         text PRIMARY KEY,               -- sha256 of the normalised resume text
  chunks     integer NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS analyses (
  id         uuid PRIMARY KEY,
  cache_key  text NOT NULL UNIQUE,           -- same resume + job + model + prompt = same answer, no second AI bill
  client_id  text NOT NULL,
  resume_id  text NOT NULL REFERENCES resumes(id),
  score      integer NOT NULL,
  data       jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS analyses_client_created ON analyses (client_id, created_at DESC);
CREATE TABLE IF NOT EXISTS usage (
  client_id text NOT NULL,                   -- a limit key: "c:<browser id>", "ip:<address>" or "global"
  day       date NOT NULL,
  count     integer NOT NULL DEFAULT 0,
  PRIMARY KEY (client_id, day)
);
"""


class Store(Protocol):
    def find_cached(self, cache_key: str) -> Analysis | None: ...
    def save(self, a: Analysis, cache_key: str, client_id: str, resume_id: str) -> None: ...
    def get(self, analysis_id: str, client_id: str) -> Analysis | None: ...
    def history(self, client_id: str, limit: int = 20) -> list[dict]: ...
    def resume_indexed(self, resume_id: str) -> bool: ...
    def mark_indexed(self, resume_id: str, chunks: int) -> None: ...
    def take_credits(self, limits: list[tuple[str, int]]) -> bool: ...
    def give_credits(self, keys: list[str]) -> None: ...


class PgStore:
    def __init__(self, url: str):
        self.pool = ConnectionPool(url, min_size=1, max_size=5, kwargs={"row_factory": dict_row}, open=True)
        with self.pool.connection() as c:
            c.execute("SELECT pg_advisory_lock(7310001)")  # parallel cold starts don't race the DDL
            try:
                c.execute(DDL)
            finally:
                c.execute("SELECT pg_advisory_unlock(7310001)")

    def find_cached(self, cache_key: str) -> Analysis | None:
        with self.pool.connection() as c:
            row = c.execute("SELECT data FROM analyses WHERE cache_key = %s", (cache_key,)).fetchone()
        return Analysis.model_validate(row["data"]) if row else None

    def save(self, a: Analysis, cache_key: str, client_id: str, resume_id: str) -> None:
        with self.pool.connection() as c:
            c.execute(
                "INSERT INTO analyses (id, cache_key, client_id, resume_id, score, data) VALUES (%s, %s, %s, %s, %s, %s)"
                " ON CONFLICT (cache_key) DO NOTHING",
                (a.id, cache_key, client_id, resume_id, a.score, json.dumps(a.model_dump())),
            )

    def get(self, analysis_id: str, client_id: str) -> Analysis | None:
        """Owner-only: an analysis quotes the person's resume, so only the browser that made it can read it."""
        with self.pool.connection() as c:
            row = c.execute("SELECT data FROM analyses WHERE id = %s AND client_id = %s", (analysis_id, client_id)).fetchone()
        return Analysis.model_validate(row["data"]) if row else None

    def history(self, client_id: str, limit: int = 20) -> list[dict]:
        with self.pool.connection() as c:
            rows = c.execute(
                "SELECT id::text, data->>'title' AS title, score, created_at FROM analyses WHERE client_id = %s ORDER BY created_at DESC LIMIT %s",
                (client_id, limit),
            ).fetchall()
        return [{**r, "created_at": r["created_at"].isoformat()} for r in rows]

    def resume_indexed(self, resume_id: str) -> bool:
        with self.pool.connection() as c:
            return c.execute("SELECT 1 FROM resumes WHERE id = %s", (resume_id,)).fetchone() is not None

    def mark_indexed(self, resume_id: str, chunks: int) -> None:
        with self.pool.connection() as c:
            c.execute("INSERT INTO resumes (id, chunks) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING", (resume_id, chunks))

    def take_credits(self, limits: list[tuple[str, int]]) -> bool:
        """All-or-nothing: one credit from every (key, limit) pair inside one transaction.

        Each step is an atomic insert-or-increment that only succeeds while under its limit. If any key is
        full, the whole transaction rolls back, so no counter moves. Keys are always taken in the same order
        (browser, IP, global), so two requests can't deadlock."""
        try:
            with self.pool.connection() as c, c.transaction():
                for key, limit in limits:
                    row = c.execute(
                        "INSERT INTO usage (client_id, day, count) VALUES (%s, (now() AT TIME ZONE 'utc')::date, 1)"
                        " ON CONFLICT (client_id, day) DO UPDATE SET count = usage.count + 1 WHERE usage.count < %s"
                        " RETURNING count",
                        (key, limit),
                    ).fetchone()
                    if row is None:
                        raise _LimitHit
        except _LimitHit:
            return False
        return True

    def give_credits(self, keys: list[str]) -> None:
        with self.pool.connection() as c:
            c.execute(
                "UPDATE usage SET count = GREATEST(count - 1, 0) WHERE client_id = ANY(%s) AND day = (now() AT TIME ZONE 'utc')::date",
                (keys,),
            )


class _LimitHit(Exception):
    pass
