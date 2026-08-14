# -*- coding: utf-8 -*-
"""DeepSeek-powered translation of the quote body.

The widget keeps its own rendering pipeline; translation only replaces the
*text* that is drawn.  A failed or malformed translation always falls back to
the original quote so the widget never shows nothing.
"""
from __future__ import annotations

import json
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-chat"
MAX_RESPONSE_TOKENS = 512

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def is_chinese(text: str) -> bool:
    """True when the text contains at least one CJK ideograph."""
    return bool(_CJK_RE.search(text))


class TranslateError(RuntimeError):
    pass


def build_prompt(text: str, target_language: str) -> str:
    """Assemble the prompt sent to the model."""
    return (
        f"You are a professional literary translator. Translate the following Chinese quote "
        f"into {target_language}. Maintain the poetic nuance, elegance and philosophical depth.\n"
        f"Output ONLY a raw JSON object with a single field 'translation':\n"
        f'{{"translation": "..."}}\n\n'
        f"Quote to translate:\n{text}"
    )


def _parse_response_content(content: Any) -> str:
    if not isinstance(content, str):
        raise TranslateError("Model response content is not a string")
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        cleaned = cleaned.strip()

    try:
        data = json.loads(cleaned)
        if isinstance(data, dict) and "translation" in data:
            result = data["translation"]
            if isinstance(result, str) and result.strip():
                return result.strip()
    except (json.JSONDecodeError, UnicodeDecodeError):
        pass

    # Fallback: regex search for "translation": "..."
    match = re.search(r'"translation"\s*:\s*"([^"\\]*(?:\\.[^"\\]*)*)"', cleaned)
    if match:
        try:
            return json.loads(f'"{match.group(1)}"')
        except Exception:
            return match.group(1)

    return cleaned


def translate_quote_text(
    text: str,
    target_language: str,
    api_key: str,
    timeout: int = 10,
) -> str:
    """Translate a Chinese quote body via the DeepSeek chat API."""
    if not api_key or not api_key.strip():
        raise TranslateError("DeepSeek API key is not configured")
    if not is_chinese(text):
        return text

    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": [
            {
                "role": "user",
                "content": build_prompt(text, target_language),
            }
        ],
        "max_tokens": MAX_RESPONSE_TOKENS,
        "temperature": 0.3,
    }

    req = Request(
        DEEPSEEK_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key.strip()}",
            "User-Agent": "HitokotoDesktopWidget/3.1.0",
        },
        method="POST",
    )

    try:
        with urlopen(req, timeout=timeout) as response:
            raw = response.read()
    except HTTPError as exc:
        raise TranslateError(f"HTTP {exc.code}") from exc
    except URLError as exc:
        raise TranslateError(f"Network error: {exc.reason}") from exc
    except TimeoutError as exc:
        raise TranslateError("Translation request timed out") from exc
    except OSError as exc:
        raise TranslateError(f"I/O error: {exc}") from exc

    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TranslateError("Invalid JSON from API") from exc

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise TranslateError("Malformed API response structure") from exc

    return _parse_response_content(content)


def fetch_ai_insight(
    text: str,
    author: str,
    source: str,
    api_key: str,
    timeout: int = 15,
) -> str:
    """Fetch literary appreciation and cultural background of a quote via DeepSeek."""
    if not api_key or not api_key.strip():
        raise TranslateError("DeepSeek API key is not configured")

    prompt = (
        "你是一位博学精深的古典文学与哲学赏析学者。请对以下名句进行简明典雅的解读与赏析。\n"
        "要求：\n"
        "1. 包含【出处背景】、【句意释析】、【哲思与意境】三个简明要点；\n"
        "2. 文风雅致凝练，总字数控制在 200~300 字左右；\n"
        "3. 排版清爽大方。\n\n"
        f"【名句】：{text}\n"
        f"【作者】：{author or '未知'}\n"
        f"【出处】：{source or '无'}\n"
    )

    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": [
            {
                "role": "user",
                "content": prompt,
            }
        ],
        "max_tokens": 1024,
        "temperature": 0.5,
    }

    req = Request(
        DEEPSEEK_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key.strip()}",
            "User-Agent": "HitokotoDesktopWidget/3.2.0",
        },
        method="POST",
    )

    try:
        with urlopen(req, timeout=timeout) as response:
            raw = response.read()
    except HTTPError as exc:
        raise TranslateError(f"HTTP {exc.code}") from exc
    except URLError as exc:
        raise TranslateError(f"Network error: {exc.reason}") from exc
    except TimeoutError as exc:
        raise TranslateError("AI 请求超时") from exc
    except OSError as exc:
        raise TranslateError(f"I/O 错误: {exc}") from exc

    try:
        data = json.loads(raw.decode("utf-8"))
        return str(data["choices"][0]["message"]["content"]).strip()
    except Exception as exc:
        raise TranslateError(f"解析 AI 响应失败: {exc}") from exc

