# -*- coding: utf-8 -*-
"""Custom quotes loader module supporting TXT, Markdown, and JSON files."""
from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any

from app.hitokoto_api import Quote

LOGGER = logging.getLogger(__name__)

_CACHE_PATH: str = ""
_CACHE_MTIME: float = 0.0
_CACHE_QUOTES: list[Quote] = []


def parse_custom_quote_line(line: str) -> Quote | None:
    """Parse a single line into a Quote object."""
    clean = line.strip()
    if not clean or clean.startswith("#") or clean.startswith("//"):
        return None

    patterns = [
        r'^(?P<text>.+?)\s*[—\-–]{2,}\s*(?P<author>[^《<]+?)\s*[《<](?P<source>.+?)[》>]$',
        r'^(?P<text>.+?)\s*[—\-–]{2,}\s*(?P<author>[^/]+?)\s*/\s*(?P<source>.+)$',
        r'^(?P<text>.+?)\s*[—\-–]{2,}\s*(?P<author>.+)$',
        r'^(?P<text>.+?)\s*[《<](?P<source>.+?)[》>]$',
    ]

    for p in patterns:
        m = re.match(p, clean)
        if m:
            gd = m.groupdict()
            t = gd.get("text", "").strip().strip('"\'')
            a = gd.get("author", "").strip() if gd.get("author") else ""
            s = gd.get("source", "").strip() if gd.get("source") else ""
            if t:
                return Quote(text=t, author=a, source=s)

    return Quote(text=clean, author="", source="")


def load_custom_quotes(file_path: str) -> list[Quote]:
    """Load quotes from a user-specified file (.txt, .md, .json) with caching."""
    global _CACHE_PATH, _CACHE_MTIME, _CACHE_QUOTES

    if not file_path or not os.path.isfile(file_path):
        return []

    try:
        mtime = os.path.getmtime(file_path)
        if file_path == _CACHE_PATH and mtime == _CACHE_MTIME and _CACHE_QUOTES:
            return _CACHE_QUOTES
    except OSError:
        return []

    quotes: list[Quote] = []
    ext = os.path.splitext(file_path)[1].lower()

    content = ""
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk", "utf-16"):
        try:
            with open(file_path, "r", encoding=enc) as f:
                content = f.read()
            break
        except (UnicodeDecodeError, OSError):
            continue

    if not content:
        LOGGER.warning("Could not read custom quotes file with known encodings: %s", file_path)
        return []

    if ext == ".json":
        try:
            data = json.loads(content)
            items = []
            if isinstance(data, list):
                items = data
            elif isinstance(data, dict):
                for k in ("quotes", "data", "list", "items"):
                    if isinstance(data.get(k), list):
                        items = data[k]
                        break
            for item in items:
                if isinstance(item, str) and item.strip():
                    q = parse_custom_quote_line(item)
                    if q:
                        quotes.append(q)
                elif isinstance(item, dict):
                    t = str(item.get("hitokoto") or item.get("text") or item.get("quote") or item.get("content") or "").strip()
                    a = str(item.get("from_who") or item.get("author") or "").strip()
                    s = str(item.get("from") or item.get("source") or "").strip()
                    tr = str(item.get("translation") or "").strip()
                    if t:
                        quotes.append(Quote(text=t, author=a, source=s, translation=tr))
        except Exception as exc:
            LOGGER.warning("Failed to parse JSON custom quotes: %s", exc)
    else:
        for line in content.splitlines():
            q = parse_custom_quote_line(line)
            if q:
                quotes.append(q)

    # Deduplicate
    unique_quotes: list[Quote] = []
    seen = set()
    for q in quotes:
        key = (q.text.strip(), q.author.strip(), q.source.strip())
        if key not in seen and q.text.strip():
            seen.add(key)
            unique_quotes.append(q)

    _CACHE_PATH = file_path
    _CACHE_MTIME = mtime
    _CACHE_QUOTES = unique_quotes
    LOGGER.info("Loaded %d custom quotes from %s", len(unique_quotes), file_path)
    return unique_quotes
