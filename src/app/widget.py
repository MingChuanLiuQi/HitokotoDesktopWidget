# -*- coding: utf-8 -*-
"""Transparent Qt widget used to paint the quote and its attribution."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import sys
from typing import Callable

from PySide6.QtCore import QRect, Qt, QVariantAnimation
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QPaintEvent,
    QPainter,
)
from PySide6.QtWidgets import QApplication, QWidget

from app.config import Settings
from app.desktop_host import DesktopHost
from app.hitokoto_api import FALLBACK_QUOTE, Quote

WM_NCHITTEST = 0x0084
HTTRANSPARENT = -1


class QuoteWidget(QWidget):
    MAX_QUOTE_CHARS = 132

    def __init__(self, settings: Settings) -> None:
        super().__init__(None)
        self.settings = settings
        self.host: DesktopHost | None = None
        self.quote: Quote = FALLBACK_QUOTE
        self._fade_alpha = 1.0
        self._quote_font = QFont()
        self._attribution_font = QFont()
        self._quote_layout_rect = QRect()
        self._attr_layout_rect = QRect()
        self._render_buffer: QImage | None = None
        self._fade_buffer: QImage | None = None

        self._build_fonts(settings)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )

        self._animator = FadeAnimator(self, self.host, settings)
        self._update_layout()

    def _build_fonts(self, settings: Settings) -> None:
        family = settings.font_family or "KaiTi"
        size = settings.font_size
        weight = QFont.Weight.Normal
        if settings.font_weight == "Bold":
            weight = QFont.Weight.Bold
        elif settings.font_weight == "Light":
            weight = QFont.Weight.Light

        self._quote_font = QFont(family, size, weight)
        if settings.letter_spacing > 0:
            self._quote_font.setLetterSpacing(
                QFont.SpacingType.AbsoluteSpacing,
                float(settings.letter_spacing),
            )

        attr_size = max(9, int(size * 0.82))
        self._attribution_font = QFont(family, attr_size, weight)
        if settings.letter_spacing > 0:
            self._attribution_font.setLetterSpacing(
                QFont.SpacingType.AbsoluteSpacing,
                float(settings.letter_spacing * 0.8),
            )

    def apply_settings(self, settings: Settings) -> None:
        self.settings = settings
        self._build_fonts(settings)
        self._animator.apply_settings(settings)
        self.refresh_geometry()

    def set_host(self, host: DesktopHost) -> None:
        self.host = host
        self._animator.set_host(host)

    def set_quote(self, quote: Quote) -> None:
        self.quote = quote
        self.refresh_geometry()

    def swap_quote_fade(self, quote: Quote) -> None:
        self._animator.swap(quote)

    def fade_in(self) -> None:
        self._animator.fade_in()

    def set_fade_alpha(self, alpha: float) -> None:
        self._fade_alpha = max(0.0, min(1.0, float(alpha)))
        if self.host and self.host.is_attached():
            dpr = float(self.devicePixelRatioF() or 1.0)
            image = self.render_layer(dpr)
            self.host.present(image)
        else:
            self.update()

    def fade_in_factor(self) -> float:
        return 0.0 if self.settings.fade_enabled else 1.0

    def refresh_geometry(self) -> None:
        self._update_layout()
        self.place_on_primary_screen()

    def _display_quote(self) -> str:
        text = self.quote.translation if self.quote.translation else self.quote.text
        if len(text) > self.MAX_QUOTE_CHARS:
            return text[: self.MAX_QUOTE_CHARS].rstrip() + "…"
        return text

    def _update_layout(self) -> None:
        display_text = self._display_quote()
        attr_text = self.quote.attribution()

        fm_q = QFontMetrics(self._quote_font)
        fm_attr = QFontMetrics(self._attribution_font)

        padding_h = 32
        padding_v = 20
        gap = 12

        max_content_w = max(200, self.settings.max_width - padding_h * 2)

        rect_q = fm_q.boundingRect(
            0,
            0,
            max_content_w,
            1000,
            Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignHCenter,
            display_text,
        )

        q_w = min(max_content_w, rect_q.width() + 16)
        q_h = rect_q.height() + 8

        attr_w = 0
        attr_h = 0
        if attr_text:
            rect_attr = fm_attr.boundingRect(0, 0, max_content_w, 200, 0, attr_text)
            attr_w = rect_attr.width() + 16
            attr_h = rect_attr.height() + 4

        content_w = max(q_w, attr_w)
        total_w = content_w + padding_h * 2
        total_h = q_h + (gap + attr_h if attr_text else 0) + padding_v * 2

        self._quote_layout_rect = QRect(
            padding_h + (content_w - q_w) // 2,
            padding_v,
            q_w,
            q_h,
        )

        if attr_text:
            self._attr_layout_rect = QRect(
                padding_h + (content_w - attr_w) // 2,
                padding_v + q_h + gap,
                attr_w,
                attr_h,
            )
        else:
            self._attr_layout_rect = QRect()

        self.resize(total_w, total_h)

    def place_on_primary_screen(self) -> None:
        screens = QApplication.screens()
        target_idx = getattr(self.settings, "screen_index", 0)
        screen = screens[target_idx] if (screens and 0 <= target_idx < len(screens)) else QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()

        x = geo.x() + (geo.width() - self.width()) // 2
        y = (
            geo.y()
            + geo.height()
            - self.height()
            - self.settings.bottom_margin
            + self.settings.vertical_offset
        )

        if self.host and self.host.is_attached():
            dpr = float(self.devicePixelRatioF() or 1.0)
            self.host.place(x, y, self.width(), self.height(), dpr)
            image = self.render_layer(dpr)
            self.host.present(image)
        else:
            self.move(x, y)
            self.update()

    @staticmethod
    def _draw_shadowed_text(
        painter: QPainter,
        rect: QRect,
        flags: int,
        text: str,
        color: QColor,
    ) -> None:
        shadow_color = QColor(0, 0, 0, int(95 * (color.alphaF())))
        for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1), (0, 1), (0, -1), (1, 0), (-1, 0)):
            painter.setPen(shadow_color)
            painter.drawText(rect.translated(dx, dy), flags, text)
        painter.setPen(color)
        painter.drawText(rect, flags, text)

    def _paint_contents(self, painter: QPainter) -> None:
        display_text = self._display_quote()
        attr_text = self.quote.attribution()

        opacity_mult = 1.0
        if self.settings.night_mode_enabled:
            from datetime import datetime
            curr_h = datetime.now().hour
            if self.settings.night_start_hour > self.settings.night_end_hour:
                is_night = curr_h >= self.settings.night_start_hour or curr_h < self.settings.night_end_hour
            else:
                is_night = self.settings.night_start_hour <= curr_h < self.settings.night_end_hour
            if is_night:
                opacity_mult = self.settings.night_opacity

        text_col = QColor(self.settings.text_color) if self.settings.text_color else QColor(255, 255, 255, 255)
        if not text_col.isValid():
            text_col = QColor(255, 255, 255, 255)
        text_col.setAlphaF(max(0.0, min(1.0, text_col.alphaF() * opacity_mult)))

        attr_col = QColor(self.settings.attr_color) if self.settings.attr_color else QColor(220, 220, 220, 230)
        if not attr_col.isValid():
            attr_col = QColor(220, 220, 220, 230)
        attr_col.setAlphaF(max(0.0, min(1.0, attr_col.alphaF() * opacity_mult)))

        painter.setFont(self._quote_font)
        self._draw_shadowed_text(
            painter,
            self._quote_layout_rect,
            Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            display_text,
            text_col,
        )

        if attr_text and not self._attr_layout_rect.isEmpty():
            painter.setFont(self._attribution_font)
            self._draw_shadowed_text(
                painter,
                self._attr_layout_rect,
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                attr_text,
                attr_col,
            )

    def render_layer(self, device_pixel_ratio: float) -> QImage:
        scale = max(1.0, float(device_pixel_ratio or 1.0))
        native_width = max(1, int(round(self.width() * scale)))
        native_height = max(1, int(round(self.height() * scale)))

        image = self._render_buffer
        if image is None or image.width() != native_width or image.height() != native_height:
            image = QImage(
                native_width,
                native_height,
                QImage.Format.Format_ARGB32_Premultiplied,
            )
            self._render_buffer = image

        image.fill(Qt.GlobalColor.transparent)

        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.scale(scale, scale)
        self._paint_contents(painter)
        painter.end()

        if self._fade_alpha < 0.999:
            faded = self._fade_buffer
            if faded is None or faded.width() != native_width or faded.height() != native_height:
                faded = QImage(
                    native_width,
                    native_height,
                    QImage.Format.Format_ARGB32_Premultiplied,
                )
                self._fade_buffer = faded

            faded.fill(Qt.GlobalColor.transparent)
            fade_painter = QPainter(faded)
            fade_painter.setOpacity(self._fade_alpha)
            fade_painter.drawImage(0, 0, image)
            fade_painter.end()
            return faded

        return image

    def paintEvent(self, event: QPaintEvent) -> None:
        del event
        painter = QPainter(self)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 0))
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        self._paint_contents(painter)
        painter.end()

    def nativeEvent(self, event_type, message):
        if sys.platform == "win32":
            try:
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == WM_NCHITTEST:
                    return True, HTTRANSPARENT
            except (TypeError, ValueError, OSError):
                pass
        return super().nativeEvent(event_type, message)


class FadeAnimator:
    def __init__(
        self,
        widget: QuoteWidget,
        host: DesktopHost | None,
        settings: Settings,
    ) -> None:
        self.widget = widget
        self.host = host
        self.settings = settings
        self._animation: QVariantAnimation | None = None
        self._pending_quote: Quote | None = None

    def set_host(self, host: DesktopHost) -> None:
        self.host = host

    def apply_settings(self, settings: Settings) -> None:
        self.settings = settings

    def _enabled(self) -> bool:
        return bool(self.settings.fade_enabled and self.settings.fade_duration_ms > 0)

    def _duration(self) -> int:
        return max(50, self.settings.fade_duration_ms)

    def _animate(
        self,
        start: float,
        end: float,
        on_finished: Callable[[], None],
    ) -> None:
        if self._animation:
            self._animation.stop()

        animation = QVariantAnimation(self.widget)
        animation.setStartValue(start)
        animation.setEndValue(end)
        animation.setDuration(self._duration())
        animation.valueChanged.connect(self.widget.set_fade_alpha)
        animation.finished.connect(on_finished)
        animation.start()
        self._animation = animation

    def fade_in(self) -> None:
        self.widget.set_fade_alpha(0.0)
        self._animate(0.0, 1.0, self._animation_finished)

    def swap(self, quote: Quote) -> None:
        if not self._enabled():
            self.widget.set_quote(quote)
            return

        self._pending_quote = quote
        if self._animation:
            self._animation.stop()

        self._animate(self.widget._fade_alpha, 0.0, self._swap_apply)

    def _swap_apply(self) -> None:
        if self._pending_quote is not None:
            pending = self._pending_quote
            self._pending_quote = None
            self.widget.set_quote(pending)
        self._animate(0.0, 1.0, self._animation_finished)

    def _animation_finished(self) -> None:
        self.widget.set_fade_alpha(1.0)
