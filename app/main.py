"""API and web app entry point."""

import logging
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

import psycopg
from fastapi import FastAPI, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from app import ai, duplicates, houses, imports, opinions, reviews
from app.csv_file import FileRejected
from app.db import DatabaseNotConfigured, connect

# Vercel refuses request bodies over 4.5 MB.
MAX_FILE_BYTES = 4 * 1024 * 1024
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"

logger = logging.getLogger(__name__)
app = FastAPI(title="Property Data Trust")


@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(DatabaseNotConfigured)
def database_unavailable(_: Request, exc: Exception) -> JSONResponse:
    # Log only the error type: the full message can contain connection details.
    logger.error("Database unavailable: %s", type(exc).__name__)
    return JSONResponse({"detail": "The database is unavailable."}, status_code=503)


@app.exception_handler(FileRejected)
@app.exception_handler(reviews.DecisionRefused)
def cannot_use(_: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.exception_handler(imports.ImportNotFound)
@app.exception_handler(reviews.NotFound)
def not_found(_: Request, exc: LookupError) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=404)


@app.exception_handler(imports.ImportAlreadyHandled)
@app.exception_handler(reviews.AlreadyDecided)
def already_handled(_: Request, exc: RuntimeError) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=409)


@app.exception_handler(ai.AIUnavailable)
def ai_unavailable(_: Request, exc: ai.AIUnavailable) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=503)


@app.get("/api/imports")
def list_imports() -> list[dict]:
    with connect() as conn:
        return imports.list_imports(conn)


@app.post("/api/imports", status_code=201)
def upload_file(file: UploadFile) -> dict:
    content = file.file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise FileRejected("The file is larger than 4 MB. Split it into smaller files.")
    with connect() as conn:
        return {"id": imports.stage(conn, file.filename or "upload.csv", content)}


@app.get("/api/imports/{import_id}")
def get_import(import_id: int) -> dict:
    with connect() as conn:
        return imports.get_report(conn, import_id)


@app.post("/api/imports/{import_id}/commit")
def commit_import(import_id: int) -> dict:
    with connect() as conn:
        imports.commit(conn, import_id)
        duplicates.refresh(conn)
    return get_import(import_id)


@app.post("/api/imports/{import_id}/discard")
def discard_import(import_id: int) -> dict:
    with connect() as conn:
        imports.discard(conn, import_id)
    return get_import(import_id)


class Decision(BaseModel):
    value: str | None = Field(max_length=200)  # null: none of the options is right
    reviewer: str = Field(max_length=100)
    note: str = Field(default="", max_length=1000)


@app.get("/api/reviews")
def list_reviews() -> list[dict]:
    with connect() as conn:
        return reviews.list_open(conn)


@app.post("/api/reviews/{item_id}/decision")
def decide_review(item_id: int, decision: Decision) -> dict:
    with connect() as conn:
        return reviews.decide(
            conn, item_id, decision.value, decision.reviewer, decision.note
        )


@app.post("/api/reviews/{item_id}/reopen", status_code=201)
def reopen_review(item_id: int) -> dict:
    with connect() as conn:
        return {"id": reviews.reopen(conn, item_id)}


@app.post("/api/reviews/{item_id}/opinion")
def ask_for_opinion(item_id: int) -> dict:
    return opinions.get_opinion(item_id)


class PairDecision(BaseModel):
    keep_id: int | None  # null: they are different houses, or the address is unsure
    address_unsure: bool = False
    reviewer: str = Field(max_length=100)


@app.get("/api/duplicates")
def list_duplicates() -> list[dict]:
    with connect() as conn:
        return duplicates.list_open(conn)


@app.post("/api/duplicates/ask")
def ask_about_duplicates() -> list[dict]:
    duplicates.ask_about_pairs()
    return list_duplicates()


@app.post("/api/duplicates/{pair_id}/decision")
def decide_duplicate(pair_id: int, decision: PairDecision) -> dict:
    with connect() as conn:
        return duplicates.decide(
            conn, pair_id, decision.keep_id, decision.reviewer, decision.address_unsure
        )


@app.get("/api/properties")
def list_properties(
    status: Literal["", "ready", "warning", "blocked"] = "",
    search: Annotated[str, Query(max_length=100)] = "",
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
) -> dict:
    with connect() as conn:
        return houses.list_houses(conn, status, search, page)


@app.get("/api/export.csv")
def export_properties(include_gaps: bool = True) -> Response:
    with connect() as conn:
        content = houses.export_csv(conn, include_gaps)
    today = datetime.now(imports.TIME_ZONE).date()
    return Response(
        content.encode("utf-8-sig"),  # the marker makes Excel read accents correctly
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="clean-properties-{today}.csv"'},
    )


@app.get("/api/properties/{property_id}")
def get_property(property_id: int) -> dict:
    with connect() as conn:
        return reviews.get_property(conn, property_id)


# API routes always win over these files. check_dir=False lets the API and its
# tests run before the React app has been built.
app.frontend("/", directory=FRONTEND_DIR, check_dir=False)
