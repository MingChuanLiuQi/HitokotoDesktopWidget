# -*- coding: utf-8 -*-
"""Application entry point and lifecycle controller."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from collections import deque
from datetime import datetime
import logging
import random
import sys
from typing import Any

from PySide6.QtCore import QObject, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QSystemTrayIcon,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.autostart import autostart_enabled, set_autostart
from app.card_exporter import QuoteCardDialog
from app.config import (
    APP_DATA_DIR,
    DEFAULT_API_URL,
    REFRESH_PRESETS,
    SOURCES,
    Settings,
    load_settings,
    save_settings,
    source_kind,
    source_url,
)
from app.custom_quotes import load_custom_quotes
from app.desktop_host import (
    DesktopHost,
    NamedMutex,
    enable_per_monitor_dpi_awareness,
    taskbar_created_message,
)
from app.history import (
    HistoryDialog,
    _without_translation,
    load_favorites,
    quote_key,
    quote_plain,
    save_favorites,
)
from app.hitokoto_api import (
    FALLBACK_QUOTE,
    HitokotoError,
    Quote,
    fetch_quote_for_widget,
)
from app.i18n import (
    current_language,
    language_label,
    set_language,
    tr,
)
from app.offline_quotes import get_full_poem
from app.quote_pool import READY_SIZE, QuotePool, translate_active
from app.settings_dialog import SettingsDialog
from app.theme import app_icon
from app.translate import (
    TranslateError,
    fetch_ai_insight,
    is_chinese,
    translate_quote_text,
)
from app.widget import QuoteWidget

LOGGER = logging.getLogger(__name__)

WM_SETTINGCHANGE = 0x001A
WM_DISPLAYCHANGE = 0x007E
WM_DPICHANGED = 0x02E0
WM_HOTKEY = 0x0312

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000

HOTKEY_NEXT = 1001
HOTKEY_FAV = 1002
HOTKEY_COPY = 1003

user32 = ctypes.windll.user32


def configure_logging() -> None:
    log_dir = APP_DATA_DIR
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "widget.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(str(log_file), encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def _describe_error(exc: HitokotoError) -> str:
    return tr(exc.key) if exc.key else str(exc)


class QuoteFetchThread(QThread):
    quote_ready = Signal(object)
    fetch_failed = Signal(str)
    finished_fetch = Signal()

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self._settings = settings

    def run(self) -> None:
        custom_quotes = []
        if self._settings.custom_quotes_mode != "disabled" and self._settings.custom_quotes_file:
            custom_quotes = load_custom_quotes(self._settings.custom_quotes_file)

        if self._settings.custom_quotes_mode == "only" and custom_quotes:
            quote = random.choice(custom_quotes)
            self.quote_ready.emit(quote)
            self.finished_fetch.emit()
            return

        if self._settings.custom_quotes_mode == "mixed" and custom_quotes:
            if random.random() < 0.5:
                quote = random.choice(custom_quotes)
                self.quote_ready.emit(quote)
                self.finished_fetch.emit()
                return

        url = source_url(self._settings.source)
        kind = source_kind(self._settings.source)
        try:
            quote = fetch_quote_for_widget(
                url=url,
                timeout=self._settings.timeout_seconds,
                blocked_words=self._settings.blocked_words,
                preferred_words=self._settings.preferred_words,
                categories=self._settings.categories,
                kind=kind,
            )
            self.quote_ready.emit(quote)
        except HitokotoError as exc:
            self.fetch_failed.emit(_describe_error(exc))
        except Exception as exc:
            self.fetch_failed.emit(str(exc))
        finally:
            self.finished_fetch.emit()


class TranslateThread(QThread):
    translate_ready = Signal(str, str)
    translate_failed = Signal(str)
    finished_translate = Signal()

    def __init__(self, text: str, target_language: str, api_key: str) -> None:
        super().__init__()
        self._text = text
        self._target_language = target_language
        self._api_key = api_key

    def run(self) -> None:
        try:
            translated = translate_quote_text(
                self._text,
                self._target_language,
                self._api_key,
            )
            self.translate_ready.emit(translated, self._text)
        except TranslateError as exc:
            self.translate_failed.emit(str(exc))
        except Exception as exc:
            self.translate_failed.emit(str(exc))
        finally:
            self.finished_translate.emit()


class AIInsightWorker(QThread):
    result_ready = Signal(str)
    error_occurred = Signal(str)

    def __init__(self, quote: Quote, api_key: str) -> None:
        super().__init__()
        self._quote = quote
        self._api_key = api_key

    def run(self) -> None:
        try:
            insight = fetch_ai_insight(
                self._quote.text,
                self._quote.author,
                self._quote.source,
                self._api_key,
            )
            self.result_ready.emit(insight)
        except Exception as exc:
            self.error_occurred.emit(str(exc))


class QuoteInsightDialog(QDialog):
    def __init__(self, quote: Quote, api_key: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("ai.title"))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.resize(540, 480)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        quote_box = QGroupBox("当前名句")
        qb_layout = QVBoxLayout(quote_box)
        lbl_text = QLabel(quote.text)
        lbl_text.setWordWrap(True)
        lbl_text.setStyleSheet("font-size: 15px; font-weight: bold; color: #1E293B;")
        qb_layout.addWidget(lbl_text)
        if quote.attribution():
            lbl_attr = QLabel(quote.attribution())
            lbl_attr.setStyleSheet("color: #64748B; font-size: 13px;")
            qb_layout.addWidget(lbl_attr)
        layout.addWidget(quote_box)

        self.text_view = QTextEdit()
        self.text_view.setReadOnly(True)
        self.text_view.setPlaceholderText(tr("ai.loading"))
        self.text_view.setStyleSheet("font-size: 14px; line-height: 1.6; padding: 8px;")
        layout.addWidget(self.text_view)

        btn_layout = QHBoxLayout()
        self.btn_copy = QPushButton("复制赏析")
        self.btn_copy.clicked.connect(self._copy_content)
        self.btn_close = QPushButton("关闭")
        self.btn_close.clicked.connect(self.accept)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_copy)
        btn_layout.addWidget(self.btn_close)
        layout.addLayout(btn_layout)

        self._worker: AIInsightWorker | None = AIInsightWorker(quote, api_key)
        self._worker.result_ready.connect(self._on_result)
        self._worker.error_occurred.connect(self._on_error)
        self._worker.start()

    def _on_result(self, text: str) -> None:
        self.text_view.setPlainText(text)

    def _on_error(self, err: str) -> None:
        self.text_view.setPlainText(tr("ai.failed", error=err))

    def _copy_content(self) -> None:
        text = self.text_view.toPlainText()
        if text:
            QApplication.clipboard().setText(text)
            self.btn_copy.setText("已复制！")

    def closeEvent(self, event) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.requestInterruption()
            self._worker.wait(500)
        super().closeEvent(event)


class FullPoemDialog(QDialog):
    def __init__(self, quote: Quote, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("poem.title"))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.resize(540, 520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        lbl_header = QLabel(f"出处：{quote.attribution() or quote.source or '古诗文名篇'}")
        lbl_header.setStyleSheet("font-size: 15px; font-weight: bold; color: #1E293B;")
        layout.addWidget(lbl_header)

        self.text_view = QTextEdit()
        self.text_view.setReadOnly(True)
        self.text_view.setStyleSheet(
            "font-size: 15px; line-height: 1.8; font-family: 'KaiTi', 'SimSun', sans-serif; padding: 12px;"
        )

        full_text = get_full_poem(quote)
        if full_text:
            self.text_view.setPlainText(full_text)
        else:
            self.text_view.setPlainText(
                f"当前名句：\n{quote.text}\n\n—— {quote.attribution()}\n\n{tr('poem.not_found')}"
            )

        layout.addWidget(self.text_view)

        btn_layout = QHBoxLayout()
        self.btn_copy = QPushButton("复制全文")
        self.btn_copy.clicked.connect(self._copy_poem)
        self.btn_close = QPushButton("关闭")
        self.btn_close.clicked.connect(self.accept)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_copy)
        btn_layout.addWidget(self.btn_close)
        layout.addLayout(btn_layout)

    def _copy_poem(self) -> None:
        text = self.text_view.toPlainText()
        if text:
            QApplication.clipboard().setText(text)
            self.btn_copy.setText("已复制！")


class PoolFillThread(QThread):
    quote_ready = Signal(object)
    pool_failed = Signal(str)
    finished_fill = Signal()

    def __init__(self, settings: Settings, pre_picked: Quote | None = None) -> None:
        super().__init__()
        self._settings = settings
        self._pre_picked = pre_picked

    def run(self) -> None:
        try:
            quote = self._pre_picked
            if not quote:
                custom_quotes = []
                if self._settings.custom_quotes_mode != "disabled" and self._settings.custom_quotes_file:
                    custom_quotes = load_custom_quotes(self._settings.custom_quotes_file)

                if self._settings.custom_quotes_mode == "only" and custom_quotes:
                    quote = random.choice(custom_quotes)
                elif self._settings.custom_quotes_mode == "mixed" and custom_quotes and random.random() < 0.5:
                    quote = random.choice(custom_quotes)
                else:
                    url = source_url(self._settings.source)
                    kind = source_kind(self._settings.source)
                    quote = fetch_quote_for_widget(
                        url=url,
                        timeout=self._settings.timeout_seconds,
                        blocked_words=self._settings.blocked_words,
                        preferred_words=self._settings.preferred_words,
                        categories=self._settings.categories,
                        kind=kind,
                    )
            if translate_active(self._settings) and is_chinese(quote.text) and not quote.translation:
                try:
                    trans = translate_quote_text(
                        quote.text,
                        self._settings.translate_language,
                        self._settings.deepseek_api_key,
                    )
                    quote = Quote(
                        text=quote.text,
                        author=quote.author,
                        source=quote.source,
                        category=quote.category,
                        translation=trans,
                    )
                except Exception as exc:
                    LOGGER.debug("Pool fill translation failed: %s", exc)

            self.quote_ready.emit(quote)
        except Exception as exc:
            self.pool_failed.emit(str(exc))
        finally:
            self.finished_fill.emit()


class ShellMessageWatcher(QWidget):
    shell_changed = Signal()
    hotkey_triggered = Signal(int)

    def __init__(self) -> None:
        super().__init__(None)
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self._taskbar_msg = taskbar_created_message()

    def nativeEvent(self, event_type, message):
        if sys.platform == "win32":
            try:
                msg = wintypes.MSG.from_address(int(message))
                if msg.message in (WM_SETTINGCHANGE, WM_DISPLAYCHANGE, WM_DPICHANGED):
                    self.shell_changed.emit()
                elif self._taskbar_msg and msg.message == self._taskbar_msg:
                    self.shell_changed.emit()
                elif msg.message == WM_HOTKEY:
                    self.hotkey_triggered.emit(int(msg.wParam))
            except (TypeError, ValueError, OSError):
                pass
        return super().nativeEvent(event_type, message)


class WidgetController(QObject):
    RETRY_DELAYS_MS = (500, 1000, 2000, 5000)

    def __init__(self, app: QApplication, settings: Settings) -> None:
        super().__init__()
        self._app = app
        self.settings = settings
        set_language(self.settings.language)

        self.pool = QuotePool()
        self.favorites: list[Quote] = load_favorites()
        self.current_quote: Quote = FALLBACK_QUOTE

        self.fetch_thread: QuoteFetchThread | None = None
        self.translate_thread: TranslateThread | None = None
        self.pool_fill_thread: PoolFillThread | None = None

        self.watcher = ShellMessageWatcher()
        self.watcher.shell_changed.connect(self.schedule_reattach)
        self.watcher.hotkey_triggered.connect(self._on_hotkey)

        self.widget = QuoteWidget(self.settings)
        self.host = DesktopHost(lambda: int(self.widget.winId()))
        self.widget.set_host(self.host)

        self.attach_attempt = 0
        self.attach_timer = QTimer(self)
        self.attach_timer.setSingleShot(True)
        self.attach_timer.timeout.connect(self._try_attach)

        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self._on_timer)

        self.health_timer = QTimer(self)
        self.health_timer.setInterval(5000)
        self.health_timer.timeout.connect(self._health_check)
        self.health_timer.start()

        self.pool_refill_timer = QTimer(self)
        self.pool_refill_timer.setSingleShot(True)
        self.pool_refill_timer.setInterval(500)
        self.pool_refill_timer.timeout.connect(self._top_up_pool)

        self.tray: QSystemTrayIcon | None = None
        self._create_tray_icon()
        self._register_hotkeys()

        self._try_attach()
        self.refresh_quote()
        self._set_refresh_interval(self.settings.refresh_seconds)

    def _register_hotkeys(self) -> None:
        self._unregister_hotkeys()
        if not self.settings.hotkeys_enabled:
            return
        hwnd = int(self.watcher.winId())
        if not hwnd:
            return
        user32.RegisterHotKey(hwnd, HOTKEY_NEXT, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x4E)
        user32.RegisterHotKey(hwnd, HOTKEY_FAV, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x46)
        user32.RegisterHotKey(hwnd, HOTKEY_COPY, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x43)

    def _unregister_hotkeys(self) -> None:
        hwnd = int(self.watcher.winId())
        if hwnd:
            user32.UnregisterHotKey(hwnd, HOTKEY_NEXT)
            user32.UnregisterHotKey(hwnd, HOTKEY_FAV)
            user32.UnregisterHotKey(hwnd, HOTKEY_COPY)

    def _on_hotkey(self, hotkey_id: int) -> None:
        if hotkey_id == HOTKEY_NEXT:
            self.refresh_quote()
        elif hotkey_id == HOTKEY_FAV:
            self._hotkey_favorite()
        elif hotkey_id == HOTKEY_COPY:
            self._hotkey_copy()

    def _hotkey_favorite(self) -> None:
        if not self.current_quote:
            return
        key = quote_key(self.current_quote)
        if not any(quote_key(f) == key for f in self.favorites):
            self.favorites.append(_without_translation(self.current_quote))
            save_favorites(self.favorites)
            if self.tray and self.tray.isVisible():
                self.tray.showMessage(
                    tr("app.title"),
                    tr("tray.hotkey_fav_success"),
                    QSystemTrayIcon.MessageIcon.Information,
                    2000,
                )

    def _hotkey_copy(self) -> None:
        if not self.current_quote:
            return
        cb = QGuiApplication.clipboard()
        if cb:
            cb.setText(quote_plain(self.current_quote))
            if self.tray and self.tray.isVisible():
                self.tray.showMessage(
                    tr("app.title"),
                    tr("tray.hotkey_copy_success"),
                    QSystemTrayIcon.MessageIcon.Information,
                    2000,
                )

    def _create_tray_icon(self) -> None:
        if self.tray is not None:
            self.tray.hide()
            self.tray.deleteLater()

        self.tray = QSystemTrayIcon(app_icon(), self)
        self._rebuild_tray()
        self.tray.activated.connect(self._tray_activated)
        if self.settings.show_tray_icon:
            self.tray.show()

    def _rebuild_tray(self) -> None:
        if not self.tray:
            return
        menu = QMenu()

        act_refresh = menu.addAction(f"{tr('tray.refresh')} (Ctrl+Alt+N)")
        act_refresh.triggered.connect(self.refresh_quote)

        act_ai = menu.addAction(tr("tray.ai_insight"))
        act_ai.triggered.connect(self._open_ai_insight)

        act_poem = menu.addAction(tr("tray.full_poem"))
        act_poem.triggered.connect(self._open_full_poem)

        act_card = menu.addAction(tr("tray.export_card"))
        act_card.triggered.connect(self._open_export_card)

        menu.addSeparator()

        int_menu = menu.addMenu(tr("tray.interval"))
        group = QActionGroup(int_menu)
        for sec, label in REFRESH_PRESETS:
            act = int_menu.addAction(label)
            act.setCheckable(True)
            if sec == self.settings.refresh_seconds:
                act.setChecked(True)
            act.triggered.connect(lambda _, s=sec: self._set_refresh_interval(s))
            group.addAction(act)

        menu.addSeparator()

        act_history = menu.addAction(tr("tray.history"))
        act_history.triggered.connect(self._open_history)

        act_settings = menu.addAction(tr("tray.settings"))
        act_settings.triggered.connect(self._open_settings)

        act_autostart = menu.addAction(tr("tray.autostart"))
        act_autostart.setCheckable(True)
        act_autostart.setChecked(autostart_enabled())
        act_autostart.toggled.connect(self._toggle_autostart)

        menu.addSeparator()

        act_quit = menu.addAction(tr("tray.quit"))
        act_quit.triggered.connect(self.cleanup)

        self.tray.setContextMenu(menu)
        self.tray.setToolTip(tr("app.title"))

    def _tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.refresh_quote()

    def _set_refresh_interval(self, seconds: int) -> None:
        self.settings.refresh_seconds = seconds
        save_settings(self.settings)
        self.refresh_timer.stop()
        self.refresh_timer.setInterval(seconds * 1000)
        self.refresh_timer.start()
        self._rebuild_tray()

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self.settings)
        if dlg.exec():
            new_settings = dlg.result_settings()
            self.settings = new_settings
            save_settings(self.settings)
            set_language(self.settings.language)
            set_autostart(self.settings.autostart)

            self.pool.clear()
            self.widget.apply_settings(self.settings)
            self._register_hotkeys()
            self._set_refresh_interval(self.settings.refresh_seconds)
            self._rebuild_tray()
            self.refresh_quote()

    def _open_history(self) -> None:
        dlg = HistoryDialog(list(self.pool.history), self.favorites)
        if dlg.exec():
            self.favorites = dlg.favorites()
            save_favorites(self.favorites)

    def _open_ai_insight(self) -> None:
        if not self.current_quote:
            return
        if not self.settings.deepseek_api_key.strip():
            QMessageBox.warning(
                None,
                tr("ai.title"),
                tr("ai.need_key"),
            )
            return
        dlg = QuoteInsightDialog(self.current_quote, self.settings.deepseek_api_key)
        dlg.exec()

    def _open_full_poem(self) -> None:
        if not self.current_quote:
            return
        dlg = FullPoemDialog(self.current_quote)
        dlg.exec()

    def _open_export_card(self) -> None:
        if not self.current_quote:
            return
        dlg = QuoteCardDialog(self.current_quote)
        dlg.exec()

    def _toggle_autostart(self, enabled: bool) -> None:
        set_autostart(enabled)
        self.settings.autostart = enabled
        save_settings(self.settings)

    def _on_timer(self) -> None:
        if self.settings.quote_mode == "daily":
            today = datetime.now().strftime("%Y-%m-%d")
            if self.settings.daily_quote_date == today:
                return
            self.settings.daily_quote_date = today
            save_settings(self.settings)
        self.refresh_quote()

    def refresh_quote(self) -> None:
        if self.settings.source == "favorites":
            fav_quote = self.pool.next_favorite(self.favorites, self.settings.favorites_play_mode)
            if fav_quote:
                self._show_quote(fav_quote)
            else:
                self._show_quote(Quote(text=tr("error.favorites_empty")))
            return

        ready = self.pool.take_ready()
        if ready:
            self._show_quote(ready, pooled=True)
            self.pool_refill_timer.start(200)
            return

        if self.fetch_thread and self.fetch_thread.isRunning():
            return

        self.fetch_thread = QuoteFetchThread(self.settings)
        self.fetch_thread.quote_ready.connect(self._on_quote_ready)
        self.fetch_thread.fetch_failed.connect(self._on_fetch_failed)
        self.fetch_thread.finished_fetch.connect(self._on_fetch_finished)
        self.fetch_thread.start()

    def _show_quote(self, quote: Quote, pooled: bool = False) -> None:
        self.current_quote = quote
        self.pool.record(quote)
        self.pool.note_shown(quote)
        self.widget.swap_quote_fade(quote)

    def _top_up_pool(self) -> None:
        if len(self.pool.ready) >= READY_SIZE:
            return
        if self.pool_fill_thread and self.pool_fill_thread.isRunning():
            return
        if self.settings.source == "favorites":
            return

        self.pool_fill_thread = PoolFillThread(self.settings)
        self.pool_fill_thread.quote_ready.connect(self._on_pool_quote_ready)
        self.pool_fill_thread.pool_failed.connect(self._on_pool_failed)
        self.pool_fill_thread.finished_fill.connect(self._on_pool_finished)
        self.pool_fill_thread.start()

    def _on_pool_quote_ready(self, quote: Quote) -> None:
        self.pool.add_ready(quote)
        self.pool_refill_timer.start(300)

    def _on_pool_failed(self, message: str) -> None:
        LOGGER.debug("Background pool fill failed: %s", message)

    def _on_pool_finished(self) -> None:
        self.pool_fill_thread = None

    def _on_quote_ready(self, quote: Quote) -> None:
        if translate_active(self.settings) and is_chinese(quote.text) and not quote.translation:
            self._maybe_translate(quote)
        else:
            self._show_quote(quote)
            self.pool_refill_timer.start(500)

    def _maybe_translate(self, quote: Quote) -> None:
        if self.translate_thread and self.translate_thread.isRunning():
            self._show_quote(quote)
            return

        self.translate_thread = TranslateThread(
            quote.text,
            self.settings.translate_language,
            self.settings.deepseek_api_key,
        )
        orig_quote = quote

        def on_ready(trans: str, _orig: str):
            translated_quote = Quote(
                text=orig_quote.text,
                author=orig_quote.author,
                source=orig_quote.source,
                category=orig_quote.category,
                translation=trans,
            )
            self._show_quote(translated_quote)
            self.pool_refill_timer.start(500)

        def on_fail(_msg: str):
            self._show_quote(orig_quote)
            self.pool_refill_timer.start(500)

        self.translate_thread.translate_ready.connect(on_ready)
        self.translate_thread.translate_failed.connect(on_fail)
        self.translate_thread.finished_translate.connect(self._on_translate_finished)
        self.translate_thread.start()

    def _on_translate_finished(self) -> None:
        self.translate_thread = None

    def _on_fetch_failed(self, message: str) -> None:
        LOGGER.warning("Fetch failed: %s", message)

    def _on_fetch_finished(self) -> None:
        self.fetch_thread = None

    def schedule_reattach(self) -> None:
        self.attach_timer.start(400)

    def _try_attach(self) -> None:
        if self.host.attach():
            self.attach_attempt = 0
            self.widget.refresh_geometry()
            self.widget.fade_in()
            return
        self.widget.hide()
        delay = self.RETRY_DELAYS_MS[min(self.attach_attempt, len(self.RETRY_DELAYS_MS) - 1)]
        self.attach_attempt += 1
        self.attach_timer.start(delay)

    def _health_check(self) -> None:
        if self.host.shell_changed():
            self.schedule_reattach()
            return
        if self.widget.isVisible():
            self.widget.place_on_primary_screen()

    def cleanup(self) -> None:
        self.refresh_timer.stop()
        self.health_timer.stop()
        self.attach_timer.stop()
        self.pool_refill_timer.stop()
        self._unregister_hotkeys()
        if self.tray:
            self.tray.hide()
        if self.fetch_thread and self.fetch_thread.isRunning():
            self.fetch_thread.requestInterruption()
            self.fetch_thread.wait(1500)
        if self.translate_thread and self.translate_thread.isRunning():
            self.translate_thread.wait(1500)
        if self.pool_fill_thread and self.pool_fill_thread.isRunning():
            self.pool_fill_thread.requestInterruption()
            self.pool_fill_thread.wait(1500)
        self.widget.close()
        self.watcher.close()
        self._app.quit()


def main() -> int:
    enable_per_monitor_dpi_awareness()
    configure_logging()

    mutex = NamedMutex("Local\\HitokotoDesktopWidget_SingleInstance")
    if not mutex.acquired:
        LOGGER.warning("Another instance is already running; exiting")
        return 0

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(app_icon())

    settings = load_settings()
    controller = WidgetController(app, settings)

    exit_code = app.exec()
    mutex.close()
    return exit_code
