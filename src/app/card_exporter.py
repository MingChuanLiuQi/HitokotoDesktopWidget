# -*- coding: utf-8 -*-
"""High-resolution poem/quote card and bookmark generator."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QGradient,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.i18n import tr

if TYPE_CHECKING:
    from app.hitokoto_api import Quote


def draw_seal(painter: QPainter, x: float, y: float, size: float, text: str = "一言") -> None:
    """Draw a traditional Chinese red seal (印章)."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    rect = QRectF(x, y, size, size)

    # Rounded outer border with vermilion color
    seal_color = QColor(186, 45, 34)
    pen = QPen(seal_color, size * 0.08)
    painter.setPen(pen)
    painter.setBrush(QBrush(QColor(186, 45, 34, 25)))
    painter.drawRoundedRect(rect, size * 0.2, size * 0.2)

    # Seal text
    painter.setPen(seal_color)
    seal_font = QFont("STKaiti", int(size * 0.38), QFont.Weight.Bold)
    seal_font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    painter.setFont(seal_font)
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
    painter.restore()


def render_card_image(quote: Quote, style: str = "xuan_paper") -> QImage:
    """Render a high-resolution 1080x1350 image card for the given quote."""
    width = 1080
    height = 1350
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

    text = quote.text.strip()
    attr = quote.attribution()

    if style == "xuan_paper":
        # Style 1: 古典宣纸水墨风 (Warm Xuan paper, calligraphy font, red seal)
        painter.fillRect(0, 0, width, height, QColor(246, 243, 235))

        # Delicate double borders
        border_pen = QPen(QColor(190, 180, 165), 3)
        painter.setPen(border_pen)
        painter.drawRect(40, 40, width - 80, height - 80)
        border_pen_inner = QPen(QColor(215, 205, 190), 1)
        painter.setPen(border_pen_inner)
        painter.drawRect(52, 52, width - 104, height - 104)

        # Header watermark
        painter.setPen(QColor(160, 150, 135, 120))
        header_font = QFont("KaiTi", 24)
        header_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 6)
        painter.setFont(header_font)
        painter.drawText(QRectF(80, 80, width - 160, 60), Qt.AlignmentFlag.AlignHCenter, "· 岁 月 雅 鉴 ·")

        # Main quote text
        main_font = QFont("KaiTi", 46, QFont.Weight.Bold)
        main_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 4)
        painter.setFont(main_font)
        painter.setPen(QColor(44, 38, 33))

        text_rect = QRectF(120, 260, width - 240, height - 560)
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            text,
        )

        # Attribution
        if attr:
            attr_font = QFont("KaiTi", 30)
            painter.setFont(attr_font)
            painter.setPen(QColor(110, 100, 90))
            attr_rect = QRectF(120, height - 320, width - 240, 70)
            painter.drawText(attr_rect, Qt.AlignmentFlag.AlignCenter, attr)

        # Red Seal
        draw_seal(painter, width - 200, height - 200, 84, "雅鉴")

    elif style == "modern_dark":
        # Style 2: 现代暗夜极简风 (Deep space gradient, clean typography)
        grad = QLinearGradient(0, 0, width, height)
        grad.setColorAt(0.0, QColor(15, 23, 42))
        grad.setColorAt(1.0, QColor(30, 27, 75))
        painter.fillRect(0, 0, width, height, grad)

        # Glass card container
        card_rect = QRectF(70, 70, width - 140, height - 140)
        path = QPainterPath()
        path.addRoundedRect(card_rect, 32, 32)
        painter.fillPath(path, QColor(255, 255, 255, 14))
        painter.strokePath(path, QPen(QColor(255, 255, 255, 40), 2))

        # Decorative quotation mark
        painter.setPen(QColor(255, 255, 255, 30))
        quote_mark_font = QFont("Georgia", 160)
        painter.setFont(quote_mark_font)
        painter.drawText(QRectF(120, 120, 200, 160), Qt.AlignmentFlag.AlignLeft, "“")

        # Main quote text
        main_font = QFont("Microsoft YaHei", 42, QFont.Weight.Medium)
        painter.setFont(main_font)
        painter.setPen(QColor(248, 250, 252))

        text_rect = QRectF(140, 320, width - 280, height - 600)
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            text,
        )

        # Attribution
        if attr:
            attr_font = QFont("Microsoft YaHei", 26)
            painter.setFont(attr_font)
            painter.setPen(QColor(148, 163, 184))
            attr_rect = QRectF(140, height - 280, width - 280, 60)
            painter.drawText(attr_rect, Qt.AlignmentFlag.AlignCenter, attr)

        # Footer branding
        painter.setPen(QColor(100, 116, 139))
        brand_font = QFont("Segoe UI", 20)
        painter.setFont(brand_font)
        painter.drawText(QRectF(140, height - 150, width - 280, 40), Qt.AlignmentFlag.AlignCenter, "Hitokoto Desktop")

    else:
        # Style 3: 莫兰迪雅致书签风 (Morandi Warm Bookmark)
        painter.fillRect(0, 0, width, height, QColor(234, 231, 220))

        # Inner border
        painter.setPen(QPen(QColor(216, 195, 165), 4))
        painter.drawRoundedRect(QRectF(60, 60, width - 120, height - 120), 20, 20)

        # Header motif
        painter.setPen(QColor(142, 141, 138))
        top_font = QFont("STSong", 26)
        painter.setFont(top_font)
        painter.drawText(QRectF(100, 110, width - 200, 50), Qt.AlignmentFlag.AlignCenter, "✦   一 言 · 随 心   ✦")

        # Main quote text
        main_font = QFont("STSong", 44, QFont.Weight.DemiBold)
        main_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 3)
        painter.setFont(main_font)
        painter.setPen(QColor(60, 55, 50))

        text_rect = QRectF(130, 280, width - 260, height - 560)
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            text,
        )

        # Attribution
        if attr:
            attr_font = QFont("STSong", 28)
            painter.setFont(attr_font)
            painter.setPen(QColor(115, 105, 95))
            attr_rect = QRectF(130, height - 290, width - 260, 60)
            painter.drawText(attr_rect, Qt.AlignmentFlag.AlignCenter, attr)

        draw_seal(painter, 120, height - 180, 72, "随喜")

    painter.end()
    return image


class QuoteCardDialog(QDialog):
    def __init__(self, quote: Quote, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._quote = quote
        self._current_style = "xuan_paper"
        self._rendered_image: QImage | None = None

        self.setWindowTitle("生成精美诗词卡片 / 书签")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.resize(520, 720)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Style Selection Bar
        style_box = QHBoxLayout()
        style_group = QButtonGroup(self)

        self.rb_xuan = QRadioButton("水墨宣纸风")
        self.rb_xuan.setChecked(True)
        self.rb_dark = QRadioButton("暗夜极简风")
        self.rb_morandi = QRadioButton("莫兰迪书签")

        style_group.addButton(self.rb_xuan)
        style_group.addButton(self.rb_dark)
        style_group.addButton(self.rb_morandi)

        self.rb_xuan.toggled.connect(lambda c: c and self._set_style("xuan_paper"))
        self.rb_dark.toggled.connect(lambda c: c and self._set_style("modern_dark"))
        self.rb_morandi.toggled.connect(lambda c: c and self._set_style("morandi"))

        style_box.addWidget(QLabel("选择风格："))
        style_box.addWidget(self.rb_xuan)
        style_box.addWidget(self.rb_dark)
        style_box.addWidget(self.rb_morandi)
        style_box.addStretch()
        layout.addLayout(style_box)

        # Preview Area
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label = QLabel()
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll.setWidget(self.preview_label)
        layout.addWidget(self.scroll)

        # Action Buttons
        btn_layout = QHBoxLayout()
        self.btn_copy = QPushButton("复制图片到剪贴板")
        self.btn_copy.clicked.connect(self._copy_image)
        self.btn_save = QPushButton("保存高清图片 (.png)")
        self.btn_save.clicked.connect(self._save_image)
        self.btn_close = QPushButton("关闭")
        self.btn_close.clicked.connect(self.accept)

        btn_layout.addWidget(self.btn_copy)
        btn_layout.addWidget(self.btn_save)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_close)
        layout.addLayout(btn_layout)

        self._update_preview()

    def _set_style(self, style: str) -> None:
        self._current_style = style
        self._update_preview()

    def _update_preview(self) -> None:
        self._rendered_image = render_card_image(self._quote, self._current_style)
        # Scaled pixmap for smooth preview
        pixmap = QPixmap.fromImage(self._rendered_image).scaled(
            420, 525,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.preview_label.setPixmap(pixmap)

    def _copy_image(self) -> None:
        if self._rendered_image:
            QApplication.clipboard().setImage(self._rendered_image)
            self.btn_copy.setText("已复制到剪贴板！")

    def _save_image(self) -> None:
        if not self._rendered_image:
            return
        default_name = f"Hitokoto_Card_{self._quote.author or 'Quote'}.png"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "保存诗词卡片图片",
            default_name,
            "PNG Image (*.png);;JPEG Image (*.jpg)",
        )
        if path:
            if self._rendered_image.save(path):
                QMessageBox.information(self, "保存成功", f"卡片已成功保存至：\n{path}")
            else:
                QMessageBox.warning(self, "保存失败", "无法保存图片，请检查目录写入权限。")
