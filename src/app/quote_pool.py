# -*- coding: utf-8 -*-
"""Unified hidden quote pipeline pool.

One pool serves every background concern of the widget:
- a small cache of ready quotes (already filtered and pre-translated);
- the ring of last shown quotes (history);
- de-duplication: prevents immediate repeats.
"""
from __future__ import annotations

import random
from collections import deque

from app.config import FAVORITES_MODE_SEQUENCE, Settings
from app.history import HISTORY_SIZE, quote_key
from app.hitokoto_api import Quote

READY_SIZE = 5
NO_REPEAT_WINDOW = 3


def translate_active(settings: Settings) -> bool:
    return bool(settings.translate_enabled and settings.deepseek_api_key.strip())


class QuotePool:
    def __init__(self) -> None:
        self.ready: deque[Quote] = deque()
        self.history: deque[Quote] = deque(maxlen=HISTORY_SIZE)
        self._last_shown_key: str | None = None
        self._recent_keys: deque[str] = deque(maxlen=NO_REPEAT_WINDOW)
        self._fav_cursor: int = -1

    def add_ready(self, quote: Quote) -> bool:
        """Cache one quote if there is capacity and it is not redundant."""
        if len(self.ready) >= READY_SIZE:
            return False
        if not self.would_cache(quote):
            return False
        self.ready.append(quote)
        return True

    def would_cache(self, quote: Quote) -> bool:
        """Return True when this quote does not collide with recent entries."""
        key = quote_key(quote)
        if key == self._last_shown_key or key in self._recent_keys:
            return False
        if any(quote_key(existing) == key for existing in self.ready):
            return False
        if any(quote_key(existing) == key for existing in self.history):
            return False
        return True

    def take_ready(self) -> Quote | None:
        """Pop the next ready quote."""
        if not self.ready:
            return None
        return self.ready.popleft()

    def record(self, quote: Quote) -> None:
        """Append a shown quote to the history ring."""
        self.history.append(quote)

    def note_shown(self, quote: Quote) -> None:
        """Remember that a quote was displayed (drives no-repeat logic)."""
        key = quote_key(quote)
        self._last_shown_key = key
        self._recent_keys.append(key)

    def next_favorite(self, favorites: list[Quote], play_mode: str) -> Quote | None:
        """Pick the next favorites quote for the given playback mode."""
        if not favorites:
            return None
        if play_mode == FAVORITES_MODE_SEQUENCE:
            self._fav_cursor = (self._fav_cursor + 1) % len(favorites)
            return favorites[self._fav_cursor]

        candidates = [q for q in favorites if quote_key(q) not in self._recent_keys]
        if not candidates:
            candidates = list(favorites)
        return random.choice(candidates)

    def next_custom_quote(self, custom_quotes: list[Quote]) -> Quote | None:
        """Pick the next custom quote avoiding immediate repeats."""
        if not custom_quotes:
            return None
        candidates = [q for q in custom_quotes if quote_key(q) not in self._recent_keys]
        if not candidates:
            candidates = list(custom_quotes)
        return random.choice(candidates)

    def clear(self) -> None:
        """Drop cached quotes (used when settings change)."""
        self.ready.clear()
