"""
Gemini API client with token-bucket rate limiting.

Sends structured prompts to gemini-2.5-flash and parses the JSON
response into a validated GeminiAnalysis model.
"""

from __future__ import annotations

import json
import re
import time
import threading
from typing import Optional

import httpx

from config import (
    GEMINI_API_KEY,
    GEMINI_MAX_REQUESTS_PER_MINUTE,
    GEMINI_MODEL,
    GEMINI_RETRY_COUNT,
    GEMINI_TEMPERATURE,
    GEMINI_TIMEOUT_SECONDS,
)
from logger_setup import get_logger
from models import GeminiAnalysis

log = get_logger(__name__)

# ─── Rate limiter (simple token bucket) ──────────────────────────────────────

class _RateLimiter:
    """Thread-safe token-bucket rate limiter."""

    def __init__(self, max_per_minute: int):
        self._interval = 60.0 / max_per_minute
        self._lock = threading.Lock()
        self._last_call: float = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_call
            if elapsed < self._interval:
                sleep_for = self._interval - elapsed
                log.debug("Rate limiter: sleeping %.2fs", sleep_for)
                time.sleep(sleep_for)
            self._last_call = time.monotonic()


_limiter = _RateLimiter(GEMINI_MAX_REQUESTS_PER_MINUTE)

# ─── Prompt template ────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """\
You are a B2B sales research analyst. Your job is to evaluate whether a
company is a good fit for a **customer support automation product** (AI
chatbots, ticket routing, self-service portals, workflow automation).

SCORING CRITERIA (each signal adds points):
1. Industry: ecommerce, logistics, SaaS, fintech, travel, food delivery,
   or consumer services.                                        (+2)
2. Large customer base (hundreds of thousands or millions).      (+2)
3. Likely receives frequent customer support queries.            (+1)
4. Public signs of support activity: help centres, support pages,
   FAQs, contact forms, app reviews, complaint pages.           (+2)
5. Growing or hiring (career pages, recent funding rounds).      (+1)
6. Repetitive operational workflows that benefit from automation.(+2)

RULES:
• Base reasoning ONLY on evidence found in the provided text.
• NEVER invent or assume signals — if information is missing, list it
  in "missing_info".
• The "fit" field must be one of: strong_fit, possible_fit, weak_fit.
• The "confidence" field must be one of: high, medium, low.
• The "score" field must be an integer 0–10.

Return a JSON object with EXACTLY these fields:
{
  "industry": "<string>",
  "fit": "<strong_fit | possible_fit | weak_fit>",
  "score": <int 0-10>,
  "evidence": ["<bullet1>", "<bullet2>", ...],
  "missing_info": ["<item1>", ...],
  "confidence": "<high | medium | low>",
  "reasoning": "<one paragraph>"
}

Return ONLY the JSON object, no markdown fences, no extra text.
"""


def _build_user_prompt(name: str, description: str, scraped_text: str) -> str:
    parts = [f"Company: {name}"]
    if description:
        parts.append(f"Description: {description}")
    if scraped_text:
        parts.append(f"Website content:\n{scraped_text}")
    else:
        parts.append("(No website content available — evaluate based on description only.)")
    return "\n\n".join(parts)


# ─── API call ────────────────────────────────────────────────────────────────

_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"


def _call_gemini(user_prompt: str) -> str:
    """Make a single Gemini API call and return the raw text response."""
    url = _API_URL.format(model=GEMINI_MODEL, key=GEMINI_API_KEY)
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [{"text": _SYSTEM_PROMPT + "\n\n" + user_prompt}],
            }
        ],
        "generationConfig": {
            "temperature": GEMINI_TEMPERATURE,
            "responseMimeType": "application/json",
        },
    }

    _limiter.wait()
    log.debug("Calling Gemini API …")

    with httpx.Client(timeout=GEMINI_TIMEOUT_SECONDS) as client:
        resp = client.post(url, json=payload)
        resp.raise_for_status()

    data = resp.json()
    # Navigate Gemini response structure
    try:
        text = data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError) as exc:
        log.error("Unexpected Gemini response structure: %s", exc)
        raise ValueError(f"Cannot parse Gemini response: {data}") from exc

    return text


def _parse_json(raw: str) -> dict:
    """
    Attempt to parse JSON from Gemini's raw text output.
    Handles cases where the model wraps JSON in markdown fences.
    """
    # Strip markdown code fences if present
    cleaned = re.sub(r"^```(?:json)?\s*", "", raw.strip())
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


# ─── Public interface ────────────────────────────────────────────────────────

def analyse_company(
    name: str,
    description: str,
    scraped_text: str,
) -> Optional[GeminiAnalysis]:
    """
    Send company data to Gemini and return a validated GeminiAnalysis,
    or None on unrecoverable failure.

    Retries once on JSON parse errors (as specified).
    """
    if not GEMINI_API_KEY:
        log.error("GEMINI_API_KEY is not set. Cannot call Gemini.")
        return None

    user_prompt = _build_user_prompt(name, description, scraped_text)
    last_error: Exception | None = None

    for attempt in range(1, GEMINI_RETRY_COUNT + 2):  # 1 initial + N retries
        try:
            raw = _call_gemini(user_prompt)
            log.debug("Gemini raw response (attempt %d): %s", attempt, raw[:500])
            parsed = _parse_json(raw)
            analysis = GeminiAnalysis(**parsed)
            log.info("Gemini analysis for '%s': score=%d fit=%s", name, analysis.score, analysis.fit)
            return analysis

        except (json.JSONDecodeError, ValueError) as exc:
            log.warning(
                "JSON parse failure for '%s' (attempt %d/%d): %s",
                name, attempt, GEMINI_RETRY_COUNT + 1, exc,
            )
            last_error = exc

        except httpx.HTTPStatusError as exc:
            log.error("Gemini HTTP error for '%s': %s", name, exc)
            last_error = exc
            break  # don't retry HTTP errors

        except httpx.RequestError as exc:
            log.error("Gemini request error for '%s': %s", name, exc)
            last_error = exc
            break

    log.error("All Gemini attempts exhausted for '%s'. Last error: %s", name, last_error)
    return None
