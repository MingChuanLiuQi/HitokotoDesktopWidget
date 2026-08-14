# -*- coding: utf-8 -*-
"""Recent quotes history and favorites: a dialog with copy, export and import actions.

Favorites persist in %APPDATA%\\HitokotoDesktopWidget\\favorites.json so
they survive restarts; a broken file simply starts with an empty list.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import APP_DATA_DIR
from app.hitokoto_api import Quote
from app.i18n import tr

FAVORITES_FILE_NAME = "favorites.json"
FAVORITES_PATH = APP_DATA_DIR / FAVORITES_FILE_NAME
HISTORY_SIZE = 100


def _quote_to_dict(quote: Quote) -> dict[str, str]:
    return {
        "text": quote.text,
        "author": quote.author,
        "source": quote.source,
        "category": quote.category,
        "translation": quote.translation,
    }


def _dict_to_quote(raw: Any) -> Quote | None:
    if not isinstance(raw, dict):
        return None
    text = raw.get("text")
    if not isinstance(text, str) or not text.strip():
        return None
    return Quote(
        text=text.strip(),
        author=str(raw.get("author") or "").strip(),
        source=str(raw.get("source") or "").strip(),
        category=str(raw.get("category") or "").strip(),
        translation=str(raw.get("translation") or "").strip(),
    )


def load_favorites(path: Path | None = None) -> list[Quote]:
    """Load saved favorites; never raises."""
    target = path or FAVORITES_PATH
    if not target.exists():
        return []
    try:
        with open(target, "r", encoding="utf-8-sig") as f:
            raw = json.load(f)
        if isinstance(raw, list):
            quotes: list[Quote] = []
            for item in raw:
                q = _dict_to_quote(item)
                if q:
                    quotes.append(q)
            return quotes
    except Exception:
        pass
    return []


def save_favorites(favorites: list[Quote], path: Path | None = None) -> None:
    """Persist favorites atomically enough for a desktop utility."""
    target = path or FAVORITES_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        tmp_file = target.with_suffix(".tmp")
        payload = [_quote_to_dict(q) for q in favorites]
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        tmp_file.replace(target)
    except Exception:
        pass


def quote_key(quote: Quote) -> str:
    """Identity used for favourite deduplication (the body text)."""
    return quote.text.strip().lower()


def _without_translation(quote: Quote) -> Quote:
    return Quote(
        text=quote.text,
        author=quote.author,
        source=quote.source,
        category=quote.category,
        translation="",
    )


def quote_display(quote: Quote) -> str:
    """List-entry text: the translated body (when present) plus the original."""
    attr = quote.attribution()
    if quote.translation:
        line1 = f"{quote.translation} {attr}".strip()
        line2 = quote.text
        return f"{line1}\n  ({line2})"
    if attr:
        return f"{quote.text}  {attr}"
    return quote.text


def quote_plain(quote: Quote) -> str:
    """Clipboard text: translation first, then original as a second line."""
    attr = quote.attribution()
    if quote.translation:
        if attr:
            return f"{quote.translation} {attr}\n{quote.text} {attr}"
        return f"{quote.translation}\n{quote.text}"
    if attr:
        return f"{quote.text} {attr}"
    return quote.text


def export_favorites_file(favorites: list[Quote], filepath: Path) -> bool:
    """Export favorites to a file in TXT, Markdown, or JSON format."""
    try:
        suffix = filepath.suffix.lower()
        if suffix == ".json":
            payload = [_quote_to_dict(q) for q in favorites]
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        elif suffix in (".md", ".markdown"):
            with open(filepath, "w", encoding="utf-8") as f:
                f.write("# 🌟 我的名句收藏 (Hitokoto Favorites)\n\n")
                for i, q in enumerate(favorites, 1):
                    attr = q.attribution()
                    f.write(f"> **{i}. 「{q.text}」**  \n")
                    if q.translation:
                        f.write(f"> *{q.translation}*  \n")
                    if attr:
                        f.write(f"> {attr}\n\n")
                    else:
                        f.write("\n")
        else:
            with open(filepath, "w", encoding="utf-8") as f:
                for q in favorites:
                    attr = q.attribution()
                    line = f"「{q.text}」 {attr}".strip()
                    if q.translation:
                        line += f"\n   [译] {q.translation}"
                    f.write(line + "\n\n")
        return True
    except Exception:
        return False


def import_favorites_file(filepath: Path) -> list[Quote]:
    """Import quotes from an external JSON or TXT file."""
    quotes: list[Quote] = []
    try:
        suffix = filepath.suffix.lower()
        if suffix == ".json":
            with open(filepath, "r", encoding="utf-8-sig") as f:
                raw = json.load(f)
            if isinstance(raw, list):
                for item in raw:
                    q = _dict_to_quote(item)
                    if q:
                        quotes.append(q)
        else:
            with open(filepath, "r", encoding="utf-8-sig", errors="ignore") as f:
                for line in f:
                    text = line.strip()
                    if text and not text.startswith("#"):
                        quotes.append(Quote(text=text))
    except Exception:
        pass
    return quotes


class HistoryDialog(QDialog):
    def __init__(
        self,
        history: list[Quote],
        favorites: list[Quote],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("history.title"))
        self.setMinimumSize(560, 480)
        self.resize(640, 520)

        self._history_quotes = list(reversed(history))
        self._favorites_quotes = list(favorites)

        self._build_ui()

    def _build_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        self._tabs = QTabWidget(self)
        self._recent_list = QListWidget()
        self._fav_list = QListWidget()

        self._recent_tab = self._wrap_list(self._recent_list)
        self._fav_tab = self._wrap_list(self._fav_list)

        self._tabs.addTab(self._recent_tab, "")
        self._tabs.addTab(self._fav_tab, "")
        self._update_tab_titles()

        self._fill_list(self._recent_list, self._history_quotes)
        self._fill_list(self._fav_list, self._favorites_quotes)

        self._tabs.currentChanged.connect(self._sync_button)
        self._recent_list.itemSelectionChanged.connect(self._sync_button)
        self._fav_list.itemSelectionChanged.connect(self._sync_button)

        main_layout.addWidget(self._tabs)

        hint = QLabel(tr("history.hint"))
        hint.setStyleSheet("color: gray;")
        main_layout.addWidget(hint)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)

        self._fav_btn = QPushButton(tr("history.favorite"))
        self._fav_btn.clicked.connect(self._toggle_favorite)
        btn_layout.addWidget(self._fav_btn)

        self._copy_sel_btn = QPushButton(tr("history.copy_selected"))
        self._copy_sel_btn.clicked.connect(self._copy_selected)
        btn_layout.addWidget(self._copy_sel_btn)

        self._copy_all_btn = QPushButton(tr("history.copy_all"))
        self._copy_all_btn.clicked.connect(self._copy_all)
        btn_layout.addWidget(self._copy_all_btn)

        # Stage 1: Export / Import / Clear History
        self._export_btn = QPushButton(tr("history.export"))
        self._export_btn.clicked.connect(self._export_favorites)
        btn_layout.addWidget(self._export_btn)

        self._import_btn = QPushButton(tr("history.import"))
        self._import_btn.clicked.connect(self._import_favorites)
        btn_layout.addWidget(self._import_btn)

        btn_layout.addStretch()

        self._close_btn = QPushButton(tr("history.close"))
        self._close_btn.clicked.connect(self.accept)
        btn_layout.addWidget(self._close_btn)

        main_layout.addLayout(btn_layout)
        self._sync_button()

    def _wrap_list(self, list_widget: QListWidget) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 8, 0, 0)
        list_widget.setWordWrap(True)
        list_widget.setSpacing(4)
        layout.addWidget(list_widget)
        return container

    def _fill_list(self, list_widget: QListWidget, quotes: list[Quote]) -> None:
        list_widget.clear()
        for q in quotes:
            item = QListWidgetItem(quote_display(q))
            item.setData(Qt.ItemDataRole.UserRole, q)
            list_widget.addItem(item)

    def _current_list(self) -> QListWidget:
        return self._recent_list if self._tabs.currentIndex() == 0 else self._fav_list

    def _selected_quote(self) -> Quote | None:
        current_list = self._current_list()
        item = current_list.currentItem()
        if item:
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, Quote):
                return data
        return None

    def _selected_quote_key(self) -> str | None:
        q = self._selected_quote()
        return quote_key(q) if q else None

    def _toggle_favorite(self) -> None:
        q = self._selected_quote()
        if not q:
            return
        key = quote_key(q)
        fav_keys = {quote_key(f): i for i, f in enumerate(self._favorites_quotes)}
        if key in fav_keys:
            idx = fav_keys[key]
            self._favorites_quotes.pop(idx)
        else:
            self._favorites_quotes.append(_without_translation(q))

        save_favorites(self._favorites_quotes)
        self._fill_list(self._fav_list, self._favorites_quotes)
        self._update_tab_titles()
        self._sync_button()

    def _copy_selected(self) -> None:
        q = self._selected_quote()
        if q:
            clipboard = QGuiApplication.clipboard()
            if clipboard:
                clipboard.setText(quote_plain(q))
                self._flash_copied()

    def _copy_all(self) -> None:
        quotes = self._history_quotes if self._tabs.currentIndex() == 0 else self._favorites_quotes
        if quotes:
            clipboard = QGuiApplication.clipboard()
            if clipboard:
                text = "\n\n".join(quote_plain(q) for q in quotes)
                clipboard.setText(text)
                self._flash_copied()

    def _flash_copied(self) -> None:
        orig = self._copy_sel_btn.text()
        self._copy_sel_btn.setText(tr("history.copied_title"))
        self._copy_sel_btn.setEnabled(False)
        QTimer.singleShot(1200, lambda: (self._copy_sel_btn.setText(orig), self._sync_button()))

    def _export_favorites(self) -> None:
        if not self._favorites_quotes:
            QMessageBox.information(self, tr("app.title"), tr("error.favorites_empty"))
            return
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            tr("history.export"),
            "Hitokoto_Favorites.md",
            "Markdown (*.md);;Text (*.txt);;JSON (*.json);;All Files (*.*)",
        )
        if file_path:
            if export_favorites_file(self._favorites_quotes, Path(file_path)):
                QMessageBox.information(self, tr("app.title"), tr("history.export_success"))

    def _import_favorites(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            tr("history.import"),
            "",
            "JSON (*.json);;Text (*.txt);;All Files (*.*)",
        )
        if file_path:
            imported = import_favorites_file(Path(file_path))
            if imported:
                existing_keys = {quote_key(q) for q in self._favorites_quotes}
                added_count = 0
                for q in imported:
                    k = quote_key(q)
                    if k not in existing_keys:
                        self._favorites_quotes.append(_without_translation(q))
                        existing_keys.add(k)
                        added_count += 1
                if added_count > 0:
                    save_favorites(self._favorites_quotes)
                    self._fill_list(self._fav_list, self._favorites_quotes)
                    self._update_tab_titles()
                    self._sync_button()
                QMessageBox.information(
                    self,
                    tr("app.title"),
                    tr("history.import_success", count=added_count),
                )

    def _update_tab_titles(self) -> None:
        self._tabs.setTabText(0, f"{tr('history.tab_recent')} ({len(self._history_quotes)})")
        self._tabs.setTabText(1, f"{tr('history.tab_favorites')} ({len(self._favorites_quotes)})")

    def _sync_button(self) -> None:
        q = self._selected_quote()
        has_sel = q is not None
        self._copy_sel_btn.setEnabled(has_sel)
        quotes = self._history_quotes if self._tabs.currentIndex() == 0 else self._favorites_quotes
        self._copy_all_btn.setEnabled(bool(quotes))

        if has_sel and q:
            key = quote_key(q)
            is_fav = any(quote_key(f) == key for f in self._favorites_quotes)
            self._fav_btn.setEnabled(True)
            self._fav_btn.setText(tr("history.unfavorite") if is_fav else tr("history.favorite"))
        else:
            self._fav_btn.setEnabled(False)
            self._fav_btn.setText(tr("history.favorite"))

    def favorites(self) -> list[Quote]:
        return list(self._favorites_quotes)
