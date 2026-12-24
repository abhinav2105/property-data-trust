"""Talk to Gemini, and check what it says before anyone sees it."""

import hashlib
import json
import logging
import os
import re

import httpx
from psycopg.types.json import Jsonb

from app.db import connect

# The second model answers when the first is over its limit or unavailable.
MODELS = ("gemini-3.8-flash", "gemini-3.5-flash-lite")
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
TIMEOUT_SECONDS = 40
# The site is public, so this caps what visitors can use in a day.
DAILY_LIMIT = 200

logger = logging.getLogger(__name__)


class AIUnavailable(RuntimeError):
    """No usable answer. The message is shown to the reviewer."""


class AnswerRefused(ValueError):
    """The AI answered, but the answer failed one of our checks."""


def request_answer(instructions: str, facts: dict, schema: dict) -> tuple[dict, str]:
    """Ask Gemini for JSON that fits a schema. Return the answer and the model used."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise AIUnavailable("The AI isn't set up on this site. Everything else still works.")
    body = {
        "systemInstruction": {"parts": [{"text": instructions}]},
        "contents": [{"role": "user", "parts": [{"text": json.dumps(facts, default=str)}]}],
        "generationConfig": {
            # Google's own name for JSON here. "application/json" is refused with a 400.
            "responseFormat": {"text": {"mimeType": "APPLICATION_JSON", "schema": schema}}
        },
    }
    refused = False
    for model in MODELS:
        try:
            response = httpx.post(
                URL.format(model=model), json=body, headers={"x-goog-api-key": key},
                timeout=TIMEOUT_SECONDS,
            )
        except httpx.HTTPError as error:
            logger.warning("Gemini %s failed: %s", model, type(error).__name__)
            continue
        if response.status_code != 200:
            logger.warning(
                "Gemini %s answered %s: %s", model, response.status_code, _error_message(response)
            )
            # 429 means over the limit. Other 4xx codes won't fix themselves by waiting.
            refused = 400 <= response.status_code < 500 and response.status_code != 429
            continue
        try:
            parts = response.json()["candidates"][0]["content"]["parts"]
            text = "".join(part.get("text", "") for part in parts if not part.get("thought"))
            answer = json.loads(text)
        except (KeyError, IndexError, TypeError, ValueError):
            logger.warning("Gemini %s sent an answer we couldn't read", model)
            continue
        if isinstance(answer, dict):
            return answer, model
    if refused:
        raise AIUnavailable("The AI isn't set up correctly on this site. Decide without it for now.")
    raise AIUnavailable("The AI is busy right now. Try again in a minute, or decide without it.")


def _error_message(response: httpx.Response) -> str:
    """Google's explanation, for the server log only."""
    try:
        return str(response.json()["error"]["message"])[:300]
    except (KeyError, TypeError, ValueError):
        return "no explanation given"


def ask(kind: str, instructions: str, facts: dict, schema: dict, check) -> dict:
    """Get a checked answer, reusing a saved one when nothing has changed.

    No database connection is held while waiting for the AI.
    """
    fingerprint = json.dumps([instructions, facts, schema], sort_keys=True, default=str)
    input_hash = hashlib.sha256(fingerprint.encode()).hexdigest()
    with connect() as conn:
        saved = conn.execute(
            "SELECT answer, model FROM ai_answers WHERE input_hash = %s"
            " AND refused_reason IS NULL ORDER BY id DESC LIMIT 1", (input_hash,),
        ).fetchone()
        if saved:
            return saved["answer"] | {"model": saved["model"]}
        used = conn.execute(
            "SELECT count(*) AS n FROM ai_answers WHERE created_at > now() - interval '1 day'"
        ).fetchone()["n"]
    if used >= DAILY_LIMIT:
        raise AIUnavailable("This site has reached its daily AI limit. Decide without it for now.")

    answer, model = request_answer(instructions, facts, schema)
    refused = None
    try:
        check(answer)
    except AnswerRefused as error:
        refused = str(error)
    with connect() as conn:
        conn.execute(
            "INSERT INTO ai_answers (kind, input_hash, model, answer, refused_reason)"
            " VALUES (%s, %s, %s, %s, %s)", (kind, input_hash, model, Jsonb(answer), refused),
        )
    if refused:
        raise AIUnavailable(
            f"The AI's answer failed our check, so we're not showing it. {refused}"
        )
    return answer | {"model": model}


_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> set[float]:
    return {float(match.replace(",", "")) for match in _NUMBER.findall(text)}


def check_numbers(text: str, facts: dict) -> None:
    """Refuse text that quotes a figure we never gave it. Small counts are fine."""
    invented = {
        n for n in _numbers(text) - _numbers(json.dumps(facts, default=str)) if n >= 100
    }
    if invented:
        raise AnswerRefused("It quoted a number that isn't in the records.")
