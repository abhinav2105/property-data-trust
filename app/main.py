"""API and web app entry point."""

import logging
from pathlib import Path

import psycopg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.db import DatabaseNotConfigured, connect

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"

logger = logging.getLogger(__name__)
app = FastAPI(title="Property Data Trust")


@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(DatabaseNotConfigured)
def database_unavailable(_: Request, exc: Exception) -> JSONResponse:
    # Log only the error type: the full message can contain connection details.
    logger.error("Database unavailable: %s", type(exc).__name__)
    return JSONResponse({"detail": "The database is unavailable."}, status_code=503)


# Step 1 only: proves that data survives a redeploy. Replaced by the real app.
@app.get("/api/checks")
def list_checks() -> dict:
    with connect() as conn:
        total = conn.execute("SELECT count(*) AS n FROM deploy_checks").fetchone()["n"]
        rows = conn.execute(
            "SELECT id, created_at FROM deploy_checks ORDER BY id DESC LIMIT 5"
        ).fetchall()
    return {"total": total, "latest": rows}


@app.post("/api/checks", status_code=201)
def add_check() -> dict:
    with connect() as conn:
        return conn.execute(
            "INSERT INTO deploy_checks DEFAULT VALUES RETURNING id, created_at"
        ).fetchone()


# API routes always win over these files. check_dir=False lets the API and its
# tests run before the React app has been built.
app.frontend("/", directory=FRONTEND_DIR, check_dir=False)
