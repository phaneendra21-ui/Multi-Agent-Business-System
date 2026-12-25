import json
from functools import lru_cache
from threading import BoundedSemaphore
from time import sleep
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Iterator
from google import genai
from app.config import settings

_request_slots = BoundedSemaphore(2)

@lru_cache(maxsize=4)
def _client(api_key: str):
    return genai.Client(api_key=api_key, http_options={"timeout": settings.gemini_timeout_ms})

class ProviderFailure(RuntimeError):
    """A concise operational error suitable for display to the user."""

def _retry_after(exc):
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", {}) or {}
    value = headers.get("retry-after") or headers.get("Retry-After")
    if value is None: return None
    try: return max(0, float(value))
    except (TypeError, ValueError):
        try: return max(0, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError): return None

def _generate(client, **kwargs):
    for attempt in range(settings.gemini_max_attempts):
        try:
            with _request_slots:
                return client.models.generate_content(**kwargs)
        except Exception as exc:
            code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
            transient = code in (429, 500, 502, 503, 504)
            retry_after = _retry_after(exc)
            if transient and attempt + 1 < settings.gemini_max_attempts and (retry_after is None or retry_after <= 60):
                delay = retry_after if retry_after is not None else (min(15 * 2 ** attempt, 60) if code == 429 else min(2 ** attempt, 8))
                sleep(delay)
                continue
            if code == 429:
                raise ProviderFailure("Gemini rejected the request due to a quota or rate limit. Check the provider quota and try again later.") from None
            if code in (500, 502, 503, 504):
                raise ProviderFailure("Gemini is temporarily unavailable. Your inputs are preserved. Try again later.") from None
            raise ProviderFailure("Gemini could not complete the request. Check the model configuration and connection before retrying.") from None
    raise ProviderFailure("Gemini retry limit reached.")

def generate_json(system_instruction: str, payload: dict) -> dict:
    if not settings.gemini_api_key:
        raise RuntimeError("Gemini mode requires GEMINI_API_KEY. Switch to Demo mode or configure the server key.")
    client = _client(settings.gemini_api_key)
    instruction = system_instruction
    last_error = None
    for attempt in range(2):
        response = _generate(client,
            model=settings.gemini_model,
            contents=json.dumps(payload, ensure_ascii=False),
            config={"system_instruction": instruction, "response_mime_type": "application/json", "temperature": 0.1, "max_output_tokens": 4096},
        )
        try:
            if not response.text:
                raise ValueError("Gemini returned an empty response.")
            parsed = json.loads(response.text)
            if not isinstance(parsed, dict):
                raise ValueError("Gemini response must be a JSON object.")
            return parsed
        except (json.JSONDecodeError, ValueError) as exc:
            last_error = exc
            if attempt == 0:
                instruction += " Keep fields concise. Return one complete JSON object only, with no markdown or surrounding text."
    raise last_error


def stream_text(system_instruction: str, payload: dict, extra_parts: list | None = None) -> Iterator[str]:
    """Stream natural Markdown text chunks from Gemini without silent demo fallback."""
    if not settings.gemini_api_key:
        raise ProviderFailure("Gemini mode requires GEMINI_API_KEY to be configured on the server.")
    client = _client(settings.gemini_api_key)
    text_body = json.dumps(payload, ensure_ascii=False)
    if extra_parts:
        from google.genai import types
        contents: object = [types.Part.from_text(text=text_body), *extra_parts]
    else:
        contents = text_body
    try:
        with _request_slots:
            stream = client.models.generate_content_stream(
                model=settings.gemini_model,
                contents=contents,
                config={
                    "system_instruction": system_instruction,
                    "temperature": 0.35,
                    "max_output_tokens": 4096,
                },
            )
            emitted = False
            for chunk in stream:
                delta = getattr(chunk, "text", None) or ""
                if delta:
                    emitted = True
                    yield delta
            if not emitted:
                raise ValueError("Gemini returned an empty response.")
    except ProviderFailure:
        raise
    except Exception as exc:
        code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
        if code == 429:
            raise ProviderFailure("Gemini rejected the request due to a quota or rate limit. Check the provider quota and try again later.") from None
        if code in (500, 502, 503, 504):
            raise ProviderFailure("Gemini is temporarily unavailable. Your inputs are preserved. Try again later.") from None
        if isinstance(exc, ValueError):
            raise
        raise ProviderFailure("Gemini could not complete the request. Check the model configuration and connection before retrying.") from None
