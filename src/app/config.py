# -*- coding: utf-8 -*-
"""Persistent settings for the desktop widget.

The application deliberately keeps configuration small and human-editable.  A
bad or partially written config file never prevents the widget from starting;
the defaults are used instead and the file is repaired on the next save.
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from app.i18n import LANGUAGES

LOGGER = logging.getLogger(__name__)

APP_DIR_NAME = "HitokotoDesktopWidget"
CONFIG_FILE_NAME = "config.json"
APP_DATA_DIR = Path(os.environ.get("APPDATA", Path.home())) / APP_DIR_NAME
CONFIG_PATH = APP_DATA_DIR / CONFIG_FILE_NAME

REFRESH_PRESETS: tuple[tuple[int, str], ...] = (
    (15, "15 秒"),
    (30, "30 秒"),
    (60, "1 分钟"),
    (300, "5 分钟"),
    (600, "10 分钟"),
    (1800, "30 分钟"),
)
REFRESH_MIN_SECONDS = 10
REFRESH_MAX_SECONDS = 86400
DEFAULT_REFRESH_SECONDS = 60
DEFAULT_FONT_FAMILY = "KaiTi"
DEFAULT_BOTTOM_MARGIN = 32
DEFAULT_API_URL = "https://v1.hitokoto.cn/?encode=json"

SOURCES: tuple[tuple[str, str, str, str], ...] = (
    ("hitokoto", "一言（官方）", "https://v1.hitokoto.cn/?encode=json", "hitokoto"),
    ("hitokoto-intl", "一言（国际镜像）", "https://international.v1.hitokoto.cn/?encode=json", "hitokoto"),
    ("jinrishici", "今日诗词", "https://v1.jinrishici.com/all.json", "jinrishici"),
    ("bilingual", "每日双语名著", "", "bilingual"),
    ("philosophy", "中西哲学名著", "", "philosophy"),
    ("favorites", "我的收藏夹", "", "favorites"),
)
SOURCE_DEFAULT = "hitokoto"
FAVORITES_MODE_RANDOM = "random"
FAVORITES_MODE_SEQUENCE = "sequence"

QUOTE_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("a", "动画"),
    ("b", "漫画"),
    ("c", "游戏"),
    ("d", "文学"),
    ("e", "原创"),
    ("f", "来自网络"),
    ("g", "其他"),
    ("h", "影视"),
    ("i", "诗词"),
    ("j", "网易云"),
    ("k", "哲学"),
    ("l", "抖机灵"),
)


@dataclass(slots=True)
class Settings:
    refresh_seconds: int = DEFAULT_REFRESH_SECONDS
    bottom_margin: int = DEFAULT_BOTTOM_MARGIN
    max_width: int = 980
    font_size: int = 16
    font_family: str = DEFAULT_FONT_FAMILY
    api_url: str = DEFAULT_API_URL
    timeout_seconds: int = 12
    show_tray_icon: bool = True
    autostart: bool = False
    vertical_offset: int = 0
    fade_enabled: bool = True
    fade_duration_ms: int = 600
    blocked_words: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    letter_spacing: int = 0
    preferred_words: list[str] = field(default_factory=list)
    source: str = SOURCE_DEFAULT
    language: str = "zh"
    favorites_play_mode: str = FAVORITES_MODE_RANDOM
    translate_enabled: bool = False
    translate_language: str = "en"
    deepseek_api_key: str = ""
    hotkeys_enabled: bool = True
    text_color: str = "#FFFFFF"
    attr_color: str = "#DCDCE6"
    font_weight: str = "Normal"
    custom_quotes_file: str = ""
    custom_quotes_mode: str = "disabled"
    quote_mode: str = "interval"
    daily_quote_date: str = ""
    screen_index: int = 0
    night_mode_enabled: bool = False
    night_start_hour: int = 23
    night_end_hour: int = 7
    night_opacity: float = 0.55
    auto_palette: bool = False

    def normalised(self) -> Settings:
        """Return a cleaned copy where every field is guaranteed to be within bounds."""
        valid_cats = {code for code, _ in QUOTE_CATEGORIES}
        valid_langs = {code for code, _ in LANGUAGES}
        valid_sources = {s[0] for s in SOURCES}

        ref_sec = max(REFRESH_MIN_SECONDS, min(self.refresh_seconds, REFRESH_MAX_SECONDS))
        bm = max(0, min(self.bottom_margin, 600))
        mw = max(300, min(self.max_width, 3840))
        fs = max(10, min(self.font_size, 72))
        ff = self.font_family.strip() if self.font_family else DEFAULT_FONT_FAMILY
        to = max(3, min(self.timeout_seconds, 60))
        vo = max(-1000, min(self.vertical_offset, 1000))
        fd = max(100, min(self.fade_duration_ms, 3000))
        ls = max(0, min(self.letter_spacing, 50))
        src = self.source if self.source in valid_sources else SOURCE_DEFAULT
        lang = self.language if self.language in valid_langs else "zh"
        fav_mode = self.favorites_play_mode if self.favorites_play_mode in (FAVORITES_MODE_RANDOM, FAVORITES_MODE_SEQUENCE) else FAVORITES_MODE_RANDOM
        fw = self.font_weight if self.font_weight in ("Light", "Normal", "Bold") else "Normal"
        cq_mode = self.custom_quotes_mode if self.custom_quotes_mode in ("disabled", "mixed", "only") else "disabled"
        q_mode = self.quote_mode if self.quote_mode in ("interval", "daily") else "interval"
        scr_idx = max(0, min(self.screen_index, 16))
        n_start = max(0, min(self.night_start_hour, 23))
        n_end = max(0, min(self.night_end_hour, 23))
        n_op = max(0.1, min(self.night_opacity, 1.0))

        return Settings(
            refresh_seconds=ref_sec,
            bottom_margin=bm,
            max_width=mw,
            font_size=fs,
            font_family=ff,
            api_url=source_url(src),
            timeout_seconds=to,
            show_tray_icon=bool(self.show_tray_icon),
            autostart=bool(self.autostart),
            vertical_offset=vo,
            fade_enabled=bool(self.fade_enabled),
            fade_duration_ms=fd,
            blocked_words=_clean_blocked_words(self.blocked_words),
            categories=_clean_categories(self.categories, list(valid_cats)),
            letter_spacing=ls,
            preferred_words=_clean_blocked_words(self.preferred_words),
            source=src,
            language=lang,
            favorites_play_mode=fav_mode,
            translate_enabled=bool(self.translate_enabled),
            translate_language=self.translate_language if self.translate_language else "en",
            deepseek_api_key=self.deepseek_api_key.strip(),
            hotkeys_enabled=bool(self.hotkeys_enabled),
            text_color=self.text_color.strip() if self.text_color else "#FFFFFF",
            attr_color=self.attr_color.strip() if self.attr_color else "#DCDCE6",
            font_weight=fw,
            custom_quotes_file=self.custom_quotes_file.strip(),
            custom_quotes_mode=cq_mode,
            quote_mode=q_mode,
            daily_quote_date=self.daily_quote_date.strip(),
            screen_index=scr_idx,
            night_mode_enabled=bool(self.night_mode_enabled),
            night_start_hour=n_start,
            night_end_hour=n_end,
            night_opacity=n_op,
            auto_palette=bool(self.auto_palette),
        )


def default_settings() -> Settings:
    return Settings()


def source_url(source_id: str) -> str:
    for sid, _name, url, _kind in SOURCES:
        if sid == source_id:
            return url
    return DEFAULT_API_URL


def source_kind(source_id: str) -> str:
    for sid, _name, _url, kind in SOURCES:
        if sid == source_id:
            return kind
    return "hitokoto"


def _clean_blocked_words(words: Any) -> list[str]:
    if not isinstance(words, (list, tuple)):
        return []
    cleaned: list[str] = []
    seen = set()
    for w in words:
        if isinstance(w, str):
            s = w.strip()
            if s and s.lower() not in seen:
                seen.add(s.lower())
                cleaned.append(s)
    return cleaned


def _clean_categories(categories: Any, valid: list[str]) -> list[str]:
    if not isinstance(categories, (list, tuple)):
        return []
    valid_set = set(valid)
    return [str(c).strip() for c in categories if str(c).strip() in valid_set]


def _coerce(raw: dict[str, Any]) -> Settings:
    defaults = default_settings()
    data: dict[str, Any] = {}
    for field_name, default_val in asdict(defaults).items():
        if field_name in raw:
            val = raw[field_name]
            if isinstance(default_val, bool):
                data[field_name] = bool(val)
            elif isinstance(default_val, int) and not isinstance(default_val, bool):
                try:
                    data[field_name] = int(val)
                except (ValueError, TypeError):
                    data[field_name] = default_val
            elif isinstance(default_val, str):
                data[field_name] = str(val)
            elif isinstance(default_val, list):
                data[field_name] = list(val) if isinstance(val, (list, tuple)) else []
            else:
                data[field_name] = val
        else:
            data[field_name] = default_val
    return Settings(**data).normalised()


def load_settings(path: Path | None = None) -> Settings:
    target = path or CONFIG_PATH
    if not target.exists():
        return default_settings()
    try:
        with open(target, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            return _coerce(raw)
    except Exception as exc:
        LOGGER.warning("Could not read config from %s: %s; using defaults", target, exc)
    return default_settings()


def save_settings(settings: Settings, path: Path | None = None) -> None:
    target = path or CONFIG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    normalised = settings.normalised()
    try:
        tmp_file = target.with_suffix(".tmp")
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(asdict(normalised), f, ensure_ascii=False, indent=2)
        tmp_file.replace(target)
    except Exception as exc:
        LOGGER.error("Failed to save settings to %s: %s", target, exc)
