# -*- coding: utf-8 -*-
"""Small, dependency-free client for the Hitokoto API with offline fallback."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.offline_quotes import get_offline_quote


@dataclass(frozen=True, slots=True)
class Quote:
    text: str
    author: str = ""
    source: str = ""
    category: str = ""
    translation: str = ""

    def attribution(self) -> str:
        """Format the optional author/source without leaving dangling marks."""
        author = (self.author or "").strip()
        source = (self.source or "").strip()
        if author and source:
            if author == source:
                return f"—— {author}"
            return f"—— {author} · 《{source}》"
        if author:
            return f"—— {author}"
        if source:
            return f"—— 《{source}》"
        return ""


FALLBACK_QUOTE = Quote(
    text="行到水穷处，坐看云起时。",
    author="王维",
    source="终南别业",
    category="i",
)


class HitokotoError(Exception):
    def __init__(self, message: str, key: str = "error.network", detail: str = "") -> None:
        super().__init__(message)
        self.key = key
        self.detail = detail


def _parse_hitokoto_payload(payload: Any) -> Quote:
    if not isinstance(payload, dict):
        raise HitokotoError("Payload is not a JSON object", "error.json")
    text = payload.get("hitokoto")
    if not isinstance(text, str) or not text.strip():
        raise HitokotoError("Quote text is empty", "error.empty")
    author = payload.get("from_who")
    source = payload.get("from")
    cat = payload.get("type", "")
    return Quote(
        text=text.strip(),
        author=author.strip() if isinstance(author, str) else "",
        source=source.strip() if isinstance(source, str) else "",
        category=str(cat).strip(),
    )


def _parse_jinrishici_payload(payload: Any) -> Quote:
    if not isinstance(payload, dict):
        raise HitokotoError("Payload is not a JSON object", "error.json")
    content = payload.get("content")
    if not isinstance(content, str) or not content.strip():
        raise HitokotoError("Quote text is empty", "error.empty")
    author = payload.get("author")
    source = payload.get("origin")
    return Quote(
        text=content.strip(),
        author=author.strip() if isinstance(author, str) else "",
        source=source.strip() if isinstance(source, str) else "",
        category="i",
    )


def _parse_payload(payload: Any, kind: str) -> Quote:
    if kind == "jinrishici":
        return _parse_jinrishici_payload(payload)
    return _parse_hitokoto_payload(payload)


def _with_categories(url: str, categories: list[str] | None) -> str:
    """Append repeated c= parameters to the configured API URL."""
    if not categories:
        return url
    sep = "&" if "?" in url else "?"
    query = "&".join(f"c={c}" for c in categories)
    return f"{url}{sep}{query}"


def fetch_quote(
    url: str,
    timeout: int = 12,
    categories: list[str] | None = None,
    kind: str = "hitokoto",
) -> Quote:
    """Fetch and validate one quote from the given endpoint."""
    effective_url = _with_categories(url, categories)
    req = Request(
        effective_url,
        headers={"User-Agent": "HitokotoDesktopWidget/3.1.0"},
    )
    try:
        with urlopen(req, timeout=timeout) as response:
            raw = response.read()
    except HTTPError as exc:
        raise HitokotoError(f"HTTP {exc.code}", "error.http", str(exc.code)) from exc
    except URLError as exc:
        raise HitokotoError(f"Network error: {exc.reason}", "error.network", str(exc.reason)) from exc
    except TimeoutError as exc:
        raise HitokotoError("Request timed out", "error.timeout") from exc
    except OSError as exc:
        raise HitokotoError(f"I/O error: {exc}", "error.network", str(exc)) from exc

    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HitokotoError("Invalid JSON from API", "error.json") from exc

    return _parse_payload(data, kind)


def is_blocked(quote: Quote, blocked_words: list[str]) -> bool:
    """Return True when any block word appears in text, author or source."""
    if not blocked_words:
        return False
    lower_text = quote.text.lower()
    lower_author = quote.author.lower()
    lower_source = quote.source.lower()
    for word in blocked_words:
        w = word.strip().lower()
        if w and (w in lower_text or w in lower_author or w in lower_source):
            return True
    return False


def _preference_score(quote: Quote, preferred_words: list[str]) -> int:
    """Count how many distinct preferred words appear in a quote."""
    if not preferred_words:
        return 0
    lower_text = quote.text.lower()
    lower_author = quote.author.lower()
    lower_source = quote.source.lower()
    count = 0
    for word in preferred_words:
        w = word.strip().lower()
        if w and (w in lower_text or w in lower_author or w in lower_source):
            count += 1
    return count


def fetch_quote_filtered(
    url: str,
    timeout: int = 12,
    blocked_words: list[str] | None = None,
    categories: list[str] | None = None,
    kind: str = "hitokoto",
    max_attempts: int = 6,
) -> Quote:
    """Fetch until the quote does not hit the block list."""
    if kind in ("bilingual", "philosophy", "shici_full") or not url:
        return get_offline_quote(categories, blocked_words, source_kind=kind)

    last_err: HitokotoError | None = None
    for _ in range(max_attempts):
        try:
            quote = fetch_quote(url, timeout, categories, kind)
            if blocked_words and is_blocked(quote, blocked_words):
                continue
            return quote
        except HitokotoError as exc:
            last_err = exc
            break

    # Seamless offline fallback
    try:
        return get_offline_quote(categories, blocked_words, source_kind=kind)
    except Exception:
        pass

    if last_err:
        raise last_err
    raise HitokotoError("All fetched quotes were blocked", "error.blocked")


def fetch_quote_for_widget(
    url: str,
    timeout: int = 12,
    blocked_words: list[str] | None = None,
    preferred_words: list[str] | None = None,
    categories: list[str] | None = None,
    kind: str = "hitokoto",
    sample_size: int = 5,
    max_attempts: int = 10,
) -> Quote:
    """Fetch a quote that respects block list and preference weighting with offline fallback."""
    if not preferred_words:
        return fetch_quote_filtered(url, timeout, blocked_words, categories, kind, max_attempts)

    candidates: list[Quote] = []
    attempts = 0
    while len(candidates) < sample_size and attempts < max_attempts:
        attempts += 1
        try:
            quote = fetch_quote(url, timeout, categories, kind)
            if blocked_words and is_blocked(quote, blocked_words):
                continue
            score = _preference_score(quote, preferred_words)
            if score > 0:
                return quote
            candidates.append(quote)
        except HitokotoError:
            break

    if candidates:
        import random
        return random.choice(candidates)

    # Seamless offline fallback
    try:
        return get_offline_quote(categories, blocked_words, preferred_words)
    except Exception:
        pass

    return FALLBACK_QUOTE
