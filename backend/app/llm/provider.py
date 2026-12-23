"""Connections to a language model: Ollama on this computer, or Groq if it is switched on."""

import abc
import asyncio
import hashlib
import json
import random
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from app.config import settings
from app.logging import get_logger

logger = get_logger("llm.provider")

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class LLMUnavailableError(RuntimeError):
    """No answer from the model. The caller uses its own template instead."""


@dataclass
class LLMResponse:
    content: str
    tokens: int = 0
    model: str = ""


class LLMCache:
    """Answers that were already paid for, kept in a small SQLite file."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or settings.data_dir / "llm_cache.sqlite"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._open() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS answers (key TEXT PRIMARY KEY, content TEXT NOT NULL)"
            )

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.db_path)) as db, db:
            yield db

    @staticmethod
    def key(*parts: str) -> str:
        return hashlib.sha256(json.dumps(parts).encode()).hexdigest()

    def get(self, key: str) -> str | None:
        with self._open() as db:
            row = db.execute("SELECT content FROM answers WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def set(self, key: str, content: str) -> None:
        with self._open() as db:
            db.execute("INSERT OR REPLACE INTO answers VALUES (?, ?)", (key, content))

    def clear(self) -> None:
        """Remove every saved answer, and the space it took in the file."""
        with self._open() as db:
            db.execute("DELETE FROM answers")
            # Used by versions before this one.
            db.execute("DROP TABLE IF EXISTS response_cache")
            db.commit()
            db.execute("VACUUM")


class LLMProvider(abc.ABC):
    """Answers a prompt with JSON that follows the given schema."""

    name: str
    # A model outside this computer uses up a daily allowance.
    is_external: bool

    @abc.abstractmethod
    async def complete(
        self, system: str, prompt: str, schema: dict[str, Any], max_tokens: int = 1200
    ) -> LLMResponse: ...


class OllamaProvider(LLMProvider):
    name = "ollama"
    is_external = False

    async def complete(
        self, system: str, prompt: str, schema: dict[str, Any], max_tokens: int = 1200
    ) -> LLMResponse:
        payload = {
            "model": settings.OLLAMA_MODEL,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "format": schema,
            "options": {"temperature": 0, "num_predict": max_tokens, "num_ctx": 8192},
        }
        try:
            # Reaching Ollama is quick; writing on a normal processor is not.
            timeout = httpx.Timeout(settings.OLLAMA_TIMEOUT_SECONDS, connect=2.0)
            async with httpx.AsyncClient(timeout=timeout) as client:
                res = await client.post(
                    f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/chat", json=payload
                )
                res.raise_for_status()
                data = res.json()
        except (httpx.HTTPError, ValueError) as e:
            raise LLMUnavailableError(f"Ollama did not answer: {type(e).__name__}") from e
        tokens = data.get("prompt_eval_count", 0) + data.get("eval_count", 0)
        return LLMResponse(data["message"]["content"], tokens, settings.OLLAMA_MODEL)


class GroqProvider(LLMProvider):
    name = "groq"
    is_external = True

    async def complete(
        self, system: str, prompt: str, schema: dict[str, Any], max_tokens: int = 1200
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": settings.GROQ_MODEL,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0,
            "max_completion_tokens": max_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            },
        }
        headers = {"Authorization": f"Bearer {settings.GROQ_API_KEY}"}
        problem = "no attempt was made"
        async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS) as client:
            for attempt in range(settings.LLM_MAX_RETRIES + 1):
                try:
                    res = await client.post(GROQ_URL, headers=headers, json=payload)
                except httpx.HTTPError as e:
                    problem, wait = type(e).__name__, 2.0**attempt
                else:
                    if res.status_code == 200:
                        data = res.json()
                        return LLMResponse(
                            data["choices"][0]["message"]["content"] or "",
                            data.get("usage", {}).get("total_tokens", 0),
                            payload["model"],
                        )
                    problem = f"status {res.status_code}"
                    if res.status_code in (400, 404):
                        # The model was withdrawn or cannot follow a schema.
                        if payload["model"] == settings.GROQ_FALLBACK_MODEL:
                            break
                        payload["model"] = settings.GROQ_FALLBACK_MODEL
                        continue
                    if res.status_code not in (429, 500, 502, 503):
                        break
                    wait = float(res.headers.get("retry-after", 2.0**attempt))
                if attempt < settings.LLM_MAX_RETRIES:
                    await asyncio.sleep(min(15.0, wait) * random.uniform(1.0, 1.3))
        raise LLMUnavailableError(f"Groq did not answer: {problem}")


def get_provider() -> LLMProvider | None:
    """The model chosen in the settings, or None when writing with AI is off."""
    if settings.LLM_PROVIDER == "groq" and settings.GROQ_API_KEY.strip():
        return GroqProvider()
    return OllamaProvider() if settings.LLM_PROVIDER == "ollama" else None
