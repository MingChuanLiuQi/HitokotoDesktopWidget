# -*- coding: utf-8 -*-
"""Settings dialog: display, refresh, category, source, night mode and filtering controls."""
from __future__ import annotations

import re
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import (
    DEFAULT_BOTTOM_MARGIN,
    FAVORITES_MODE_RANDOM,
    FAVORITES_MODE_SEQUENCE,
    QUOTE_CATEGORIES,
    REFRESH_MAX_SECONDS,
    REFRESH_MIN_SECONDS,
    REFRESH_PRESETS,
    SOURCES,
    Settings,
    default_settings,
)
from app.i18n import LANGUAGES, tr
from app.wallpaper_util import suggest_palette_for_wallpaper

COLOR_THEME_PRESETS = [
    ("settings.preset_white", "#FFFFFF", "#DCDCE6"),
    ("settings.preset_gold", "#FFE082", "#FFEBB2"),
    ("settings.preset_green", "#A7F3D0", "#D1FAE5"),
    ("settings.preset_dark", "#1F2937", "#4B5563"),
    ("settings.preset_pink", "#FBCFE8", "#FCE7F3"),
    ("settings.preset_blue", "#BAE6FD", "#E0F2FE"),
]


def parse_words_text(text: str) -> list[str]:
    """Split word-list content on any whitespace (space, tab, newline)."""
    return [w for w in re.split(r"[\s,;，；]+", text.strip()) if w]


class BlockWordsEditor(QWidget):
    def __init__(
        self,
        words: list[str],
        placeholder: str,
        add_label: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._words = list(words)
        self._placeholder = placeholder
        self._add_label = add_label

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)

        self._rows_container = QWidget()
        self._rows_layout = QVBoxLayout(self._rows_container)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        self._rows_layout.setSpacing(4)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setWidget(self._rows_container)
        self._scroll.setMaximumHeight(140)
        self._layout.addWidget(self._scroll)

        for w in self._words:
            self.add_row(w)
        if not self._words:
            self.add_row("")

        btn_add = QPushButton(self._add_label)
        btn_add.clicked.connect(lambda: self.add_row(""))
        self._layout.addWidget(btn_add)

    def add_row(self, word: str) -> None:
        row = QWidget()
        h_layout = QHBoxLayout(row)
        h_layout.setContentsMargins(0, 0, 0, 0)
        h_layout.setSpacing(6)

        line_edit = QLineEdit(word)
        line_edit.setPlaceholderText(self._placeholder)
        h_layout.addWidget(line_edit)

        btn_del = QPushButton(tr("block.remove"))
        btn_del.setFixedWidth(50)

        def on_delete():
            self._rows_layout.removeWidget(row)
            row.deleteLater()

        btn_del.clicked.connect(on_delete)
        h_layout.addWidget(btn_del)
        self._rows_layout.addWidget(row)

    def words(self) -> list[str]:
        result = []
        for i in range(self._rows_layout.count()):
            item = self._rows_layout.itemAt(i)
            if item and item.widget():
                line_edit = item.widget().findChild(QLineEdit)
                if line_edit and line_edit.text().strip():
                    result.append(line_edit.text().strip())
        return result

    def set_words(self, words: list[str]) -> None:
        while self._rows_layout.count():
            item = self._rows_layout.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()
        for w in words:
            self.add_row(w)
        if not words:
            self.add_row("")

    def append_words(self, words: list[str]) -> int:
        existing = set(self.words())
        added = 0
        for w in words:
            if w not in existing:
                self.add_row(w)
                existing.add(w)
                added += 1
        return added


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._initial = settings
        self.setWindowTitle(tr("settings.title"))
        self.setMinimumWidth(580)
        self.setMinimumHeight(600)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(12)

        self._tabs = QTabWidget(self)
        self._tabs.addTab(self._build_display_tab(), tr("settings.tab.display"))
        self._tabs.addTab(self._build_source_tab(), tr("settings.tab.source"))
        self._tabs.addTab(self._build_refresh_tab(), tr("settings.tab.refresh"))
        self._tabs.addTab(self._build_category_tab(), tr("settings.tab.category"))
        self._tabs.addTab(self._build_translate_tab(), tr("settings.tab.translate"))
        self._tabs.addTab(self._build_advanced_tab(), tr("settings.tab.advanced"))
        main_layout.addWidget(self._tabs)

        self._button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        self._button_box.button(QDialogButtonBox.StandardButton.Ok).setText(tr("settings.ok"))
        self._button_box.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("settings.cancel"))
        self._button_box.accepted.connect(self.accept)
        self._button_box.rejected.connect(self.reject)
        main_layout.addWidget(self._button_box)

    def _build_display_tab(self) -> QWidget:
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        # Font group
        font_group = QGroupBox(tr("settings.font_group"))
        font_form = QFormLayout(font_group)
        font_form.setSpacing(10)

        self._font_combo = QComboBox()
        self._populate_font_families()
        self._font_combo.setCurrentText(self._initial.font_family)
        self._font_combo.currentTextChanged.connect(self._refresh_preview)
        font_form.addRow(tr("settings.font"), self._font_combo)

        self._font_size_spin = QSpinBox()
        self._font_size_spin.setRange(10, 72)
        self._font_size_spin.setValue(self._initial.font_size)
        self._font_size_spin.valueChanged.connect(self._refresh_preview)
        font_form.addRow(tr("settings.font_size"), self._font_size_spin)

        self._font_weight_combo = QComboBox()
        self._font_weight_combo.addItem("常规 (Normal)", "Normal")
        self._font_weight_combo.addItem("粗体 (Bold)", "Bold")
        self._font_weight_combo.addItem("细体 (Light)", "Light")
        fw = self._initial.font_weight
        idx = 0 if fw == "Normal" else (1 if fw == "Bold" else 2)
        self._font_weight_combo.setCurrentIndex(idx)
        self._font_weight_combo.currentIndexChanged.connect(self._refresh_preview)
        font_form.addRow(tr("settings.font_weight"), self._font_weight_combo)

        spacing_box = QHBoxLayout()
        self._spacing_spin = QSpinBox()
        self._spacing_spin.setRange(0, 50)
        self._spacing_spin.setValue(self._initial.letter_spacing)
        self._spacing_spin.valueChanged.connect(self._refresh_preview)
        spacing_box.addWidget(self._spacing_spin)

        reset_spacing_btn = QPushButton(tr("settings.spacing_reset"))
        reset_spacing_btn.clicked.connect(lambda: self._spacing_spin.setValue(0))
        spacing_box.addWidget(reset_spacing_btn)
        font_form.addRow(tr("settings.letter_spacing"), spacing_box)

        layout.addWidget(font_group)

        # Color & Styling group
        color_group = QGroupBox(tr("settings.color_group"))
        color_form = QFormLayout(color_group)
        color_form.setSpacing(10)

        self._theme_preset_combo = QComboBox()
        self._theme_preset_combo.addItem("自定义配色…", ("", ""))
        for pkey, ptext, pattr in COLOR_THEME_PRESETS:
            self._theme_preset_combo.addItem(tr(pkey), (ptext, pattr))
        self._theme_preset_combo.currentIndexChanged.connect(self._on_theme_preset_selected)
        color_form.addRow(tr("settings.color_preset"), self._theme_preset_combo)

        # Auto wallpaper matching button
        btn_auto_pal = QPushButton(tr("settings.auto_palette_btn"))
        btn_auto_pal.clicked.connect(self._auto_match_wallpaper)
        color_form.addRow("", btn_auto_pal)

        # Text color
        text_col_box = QHBoxLayout()
        self._text_color_edit = QLineEdit(self._initial.text_color)
        self._text_color_edit.textChanged.connect(self._refresh_preview)
        text_col_box.addWidget(self._text_color_edit)
        btn_pick_text = QPushButton("拾色…")
        btn_pick_text.clicked.connect(lambda: self._pick_color(self._text_color_edit))
        text_col_box.addWidget(btn_pick_text)
        color_form.addRow(tr("settings.text_color"), text_col_box)

        # Attr color
        attr_col_box = QHBoxLayout()
        self._attr_color_edit = QLineEdit(self._initial.attr_color)
        self._attr_color_edit.textChanged.connect(self._refresh_preview)
        attr_col_box.addWidget(self._attr_color_edit)
        btn_pick_attr = QPushButton("拾色…")
        btn_pick_attr.clicked.connect(lambda: self._pick_color(self._attr_color_edit))
        attr_col_box.addWidget(btn_pick_attr)
        color_form.addRow(tr("settings.attr_color"), attr_col_box)

        layout.addWidget(color_group)

        # Position & Screen group
        pos_group = QGroupBox(tr("settings.position"))
        pos_form = QFormLayout(pos_group)
        pos_form.setSpacing(10)

        self._screen_combo = QComboBox()
        screens = QApplication.screens()
        self._screen_combo.addItem(tr("settings.screen_primary"), 0)
        for i, s in enumerate(screens):
            if i > 0:
                geo = s.geometry()
                self._screen_combo.addItem(
                    tr("settings.screen_item", index=i + 1, width=geo.width(), height=geo.height()),
                    i,
                )
        if 0 <= self._initial.screen_index < self._screen_combo.count():
            self._screen_combo.setCurrentIndex(self._initial.screen_index)
        pos_form.addRow(tr("settings.screen_group"), self._screen_combo)

        self._max_width_spin = QSpinBox()
        self._max_width_spin.setRange(300, 3840)
        self._max_width_spin.setValue(self._initial.max_width)
        self._max_width_spin.setSingleStep(20)
        pos_form.addRow("最大宽度 (px):", self._max_width_spin)

        self._bottom_margin_spin = QSpinBox()
        self._bottom_margin_spin.setRange(0, 600)
        self._bottom_margin_spin.setValue(self._initial.bottom_margin)
        pos_form.addRow("底部边距 (px):", self._bottom_margin_spin)

        self._vert_offset_spin = QSpinBox()
        self._vert_offset_spin.setRange(-1000, 1000)
        self._vert_offset_spin.setValue(self._initial.vertical_offset)
        pos_form.addRow(tr("settings.vertical_offset"), self._vert_offset_spin)

        reset_pos_btn = QPushButton(tr("settings.position_reset"))
        reset_pos_btn.clicked.connect(self._reset_position)
        pos_form.addRow("", reset_pos_btn)

        layout.addWidget(pos_group)

        # Night Mode Dimming Group
        night_group = QGroupBox(tr("settings.night_group"))
        night_form = QFormLayout(night_group)
        night_form.setSpacing(10)

        self._night_enable_cb = QCheckBox(tr("settings.night_enable"))
        self._night_enable_cb.setChecked(self._initial.night_mode_enabled)
        night_form.addRow("", self._night_enable_cb)

        hours_box = QHBoxLayout()
        self._night_start_spin = QSpinBox()
        self._night_start_spin.setRange(0, 23)
        self._night_start_spin.setValue(self._initial.night_start_hour)
        self._night_start_spin.setSuffix(":00")
        hours_box.addWidget(QLabel("从"))
        hours_box.addWidget(self._night_start_spin)

        self._night_end_spin = QSpinBox()
        self._night_end_spin.setRange(0, 23)
        self._night_end_spin.setValue(self._initial.night_end_hour)
        self._night_end_spin.setSuffix(":00")
        hours_box.addWidget(QLabel("至"))
        hours_box.addWidget(self._night_end_spin)
        hours_box.addStretch()
        night_form.addRow(tr("settings.night_hours"), hours_box)

        self._night_opacity_spin = QSpinBox()
        self._night_opacity_spin.setRange(10, 100)
        self._night_opacity_spin.setValue(int(self._initial.night_opacity * 100))
        self._night_opacity_spin.setSuffix("%")
        night_form.addRow(tr("settings.night_opacity"), self._night_opacity_spin)

        layout.addWidget(night_group)

        # Preview
        preview_group = QGroupBox(tr("settings.preview"))
        preview_layout = QVBoxLayout(preview_group)
        self._preview_label = QLabel("行到水穷处，坐看云起时。 —— 王维")
        self._preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_label.setStyleSheet("padding: 12px; background: rgba(128,128,128,0.2); border-radius: 6px;")
        preview_layout.addWidget(self._preview_label)
        layout.addWidget(preview_group)

        self._refresh_preview()
        layout.addStretch()

        scroll_area.setWidget(tab)
        return scroll_area

    def _auto_match_wallpaper(self) -> None:
        p_name, text_col, attr_col = suggest_palette_for_wallpaper()
        self._text_color_edit.setText(text_col)
        self._attr_color_edit.setText(attr_col)
        QMessageBox.information(
            self,
            "壁纸智能取色",
            f"{tr('settings.auto_palette_applied')}\n推荐配色：{tr(p_name)}",
        )

    def _on_theme_preset_selected(self, index: int) -> None:
        data = self._theme_preset_combo.itemData(index)
        if data and isinstance(data, (tuple, list)) and data[0]:
            self._text_color_edit.setText(data[0])
            self._attr_color_edit.setText(data[1])

    def _pick_color(self, target_edit: QLineEdit) -> None:
        curr = QColor(target_edit.text().strip())
        if not curr.isValid():
            curr = QColor("#FFFFFF")
        col = QColorDialog.getColor(curr, self, "选择颜色")
        if col.isValid():
            target_edit.setText(col.name(QColor.NameFormat.HexRgb).upper())

    def _populate_font_families(self) -> None:
        db = QFontDatabase()
        families = db.families()
        common = ["KaiTi", "SimSun", "SimHei", "Microsoft YaHei", "FangSong", "STKaiti", "STSong"]
        seen = set()
        for f in common:
            if f in families:
                self._font_combo.addItem(f)
                seen.add(f)
        for f in sorted(families):
            if f not in seen:
                self._font_combo.addItem(f)

    def _refresh_preview(self) -> None:
        weight = QFont.Weight.Normal
        fw_data = self._font_weight_combo.currentData()
        if fw_data == "Bold":
            weight = QFont.Weight.Bold
        elif fw_data == "Light":
            weight = QFont.Weight.Light

        font = QFont(self._font_combo.currentText(), self._font_size_spin.value(), weight)
        if self._spacing_spin.value() > 0:
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, self._spacing_spin.value())
        self._preview_label.setFont(font)

        tc = self._text_color_edit.text().strip() or "#FFFFFF"
        self._preview_label.setStyleSheet(
            f"padding: 12px; background: rgba(30,30,30,0.5); border-radius: 6px; color: {tc};"
        )

    def _reset_position(self) -> None:
        self._bottom_margin_spin.setValue(DEFAULT_BOTTOM_MARGIN)
        self._vert_offset_spin.setValue(0)
        self._max_width_spin.setValue(980)

    def _build_source_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        # Online source Group
        src_group = QGroupBox(tr("settings.source"))
        src_layout = QVBoxLayout(src_group)
        self._src_radios: dict[str, QRadioButton] = {}
        for sid, sname, _url, _kind in SOURCES:
            rb = QRadioButton(sname)
            if sid == self._initial.source:
                rb.setChecked(True)
            rb.toggled.connect(self._refresh_source_hint)
            self._src_radios[sid] = rb
            src_layout.addWidget(rb)

        self._src_hint = QLabel("")
        self._src_hint.setStyleSheet("color: gray;")
        src_layout.addWidget(self._src_hint)
        layout.addWidget(src_group)

        # Favorites play mode
        self._fav_mode_group = QGroupBox(tr("settings.fav_mode_group"))
        fav_mode_layout = QVBoxLayout(self._fav_mode_group)
        self._fav_random_rb = QRadioButton(tr("settings.fav_mode_random"))
        self._fav_seq_rb = QRadioButton(tr("settings.fav_mode_sequence"))
        if self._initial.favorites_play_mode == FAVORITES_MODE_SEQUENCE:
            self._fav_seq_rb.setChecked(True)
        else:
            self._fav_random_rb.setChecked(True)
        fav_mode_layout.addWidget(self._fav_random_rb)
        fav_mode_layout.addWidget(self._fav_seq_rb)
        layout.addWidget(self._fav_mode_group)

        # Custom local quotes
        custom_group = QGroupBox(tr("settings.custom_quotes_group"))
        custom_form = QFormLayout(custom_group)
        custom_form.setSpacing(10)

        file_h = QHBoxLayout()
        self._custom_file_edit = QLineEdit(self._initial.custom_quotes_file)
        file_h.addWidget(self._custom_file_edit)
        btn_browse = QPushButton(tr("settings.custom_quotes_browse"))
        btn_browse.clicked.connect(self._browse_custom_quotes)
        file_h.addWidget(btn_browse)
        custom_form.addRow(tr("settings.custom_quotes_file"), file_h)

        self._custom_mode_combo = QComboBox()
        self._custom_mode_combo.addItem(tr("settings.custom_mode_disabled"), "disabled")
        self._custom_mode_combo.addItem(tr("settings.custom_mode_mixed"), "mixed")
        self._custom_mode_combo.addItem(tr("settings.custom_mode_only"), "only")
        cq_mode = self._initial.custom_quotes_mode
        cidx = 0 if cq_mode == "disabled" else (1 if cq_mode == "mixed" else 2)
        self._custom_mode_combo.setCurrentIndex(cidx)
        custom_form.addRow("启用模式", self._custom_mode_combo)

        layout.addWidget(custom_group)

        self._refresh_source_hint()
        layout.addStretch()
        return tab

    def _browse_custom_quotes(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择本地语录文件",
            self._custom_file_edit.text().strip(),
            "Quote Files (*.txt *.json *.md);;All Files (*.*)",
        )
        if path:
            self._custom_file_edit.setText(path)

    def _build_refresh_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        # Quote Mode (Interval vs Daily)
        mode_group = QGroupBox(tr("settings.quote_mode_group"))
        mode_layout = QVBoxLayout(mode_group)
        self._quote_mode_interval_rb = QRadioButton(tr("settings.quote_mode_interval"))
        self._quote_mode_daily_rb = QRadioButton(tr("settings.quote_mode_daily"))
        if self._initial.quote_mode == "daily":
            self._quote_mode_daily_rb.setChecked(True)
        else:
            self._quote_mode_interval_rb.setChecked(True)
        mode_layout.addWidget(self._quote_mode_interval_rb)
        mode_layout.addWidget(self._quote_mode_daily_rb)
        layout.addWidget(mode_group)

        # Refresh interval group
        ref_group = QGroupBox(tr("settings.refresh_group"))
        ref_layout = QVBoxLayout(ref_group)
        self._preset_radios: list[tuple[int, QRadioButton]] = []

        is_custom = True
        grid = QGridLayout()
        row = 0
        col = 0
        for sec, label in REFRESH_PRESETS:
            rb = QRadioButton(label)
            if sec == self._initial.refresh_seconds:
                rb.setChecked(True)
                is_custom = False
            self._preset_radios.append((sec, rb))
            grid.addWidget(rb, row, col)
            col += 1
            if col > 2:
                col = 0
                row += 1
        ref_layout.addLayout(grid)

        custom_h = QHBoxLayout()
        self._custom_rb = QRadioButton(tr("settings.custom_seconds"))
        if is_custom:
            self._custom_rb.setChecked(True)
        custom_h.addWidget(self._custom_rb)

        self._custom_sec_spin = QSpinBox()
        self._custom_sec_spin.setRange(REFRESH_MIN_SECONDS, REFRESH_MAX_SECONDS)
        self._custom_sec_spin.setValue(self._initial.refresh_seconds)
        self._custom_sec_spin.setSuffix(f" {tr('settings.seconds_suffix')}")
        custom_h.addWidget(self._custom_sec_spin)
        custom_h.addStretch()
        ref_layout.addLayout(custom_h)
        layout.addWidget(ref_group)

        # Fade group
        fade_group = QGroupBox(tr("settings.fade"))
        fade_layout = QVBoxLayout(fade_group)
        self._fade_cb = QCheckBox(tr("settings.fade_enable"))
        self._fade_cb.setChecked(self._initial.fade_enabled)
        fade_layout.addWidget(self._fade_cb)

        fade_dur_h = QHBoxLayout()
        fade_dur_h.addWidget(QLabel(tr("settings.fade_duration")))
        self._fade_dur_spin = QSpinBox()
        self._fade_dur_spin.setRange(100, 3000)
        self._fade_dur_spin.setValue(self._initial.fade_duration_ms)
        self._fade_dur_spin.setSingleStep(100)
        self._fade_dur_spin.setSuffix(" ms")
        fade_dur_h.addWidget(self._fade_dur_spin)
        fade_dur_h.addStretch()
        fade_layout.addLayout(fade_dur_h)
        layout.addWidget(fade_group)

        layout.addStretch()
        return tab

    def _refresh_source_hint(self) -> None:
        sel = self._selected_source()
        if sel == "favorites":
            self._src_hint.setText(tr("settings.source_hint_favorites"))
            self._fav_mode_group.setVisible(True)
        elif sel in ("jinrishici", "bilingual", "philosophy"):
            self._src_hint.setText(tr("settings.source_hint_poem"))
            self._fav_mode_group.setVisible(False)
        else:
            self._src_hint.setText(tr("settings.source_hint_hitokoto"))
            self._fav_mode_group.setVisible(False)

    def _selected_source(self) -> str:
        for sid, rb in self._src_radios.items():
            if rb.isChecked():
                return sid
        return "hitokoto"

    def _build_category_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        cat_group = QGroupBox(tr("settings.category_group"))
        cat_layout = QVBoxLayout(cat_group)

        self._unlimited_cb = QCheckBox(tr("settings.category_unlimited"))
        self._unlimited_cb.toggled.connect(self._set_unlimited)
        cat_layout.addWidget(self._unlimited_cb)

        grid = QGridLayout()
        self._cat_checkboxes: dict[str, QCheckBox] = {}
        curr_cats = set(self._initial.categories)
        is_all = len(curr_cats) == 0 or len(curr_cats) == len(QUOTE_CATEGORIES)

        r = 0
        c = 0
        for code, label in QUOTE_CATEGORIES:
            cb = QCheckBox(label)
            if not is_all and code in curr_cats:
                cb.setChecked(True)
            elif is_all:
                cb.setChecked(True)
            self._cat_checkboxes[code] = cb
            grid.addWidget(cb, r, c)
            c += 1
            if c > 3:
                c = 0
                r += 1

        cat_layout.addLayout(grid)
        self._unlimited_cb.setChecked(is_all)
        layout.addWidget(cat_group)

        hint = QLabel(tr("settings.category_hint"))
        hint.setStyleSheet("color: gray;")
        layout.addWidget(hint)
        layout.addStretch()
        return tab

    def _set_unlimited(self, unlimited: bool) -> None:
        if unlimited:
            for cb in self._cat_checkboxes.values():
                cb.setChecked(True)

    def _build_translate_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        trans_group = QGroupBox(tr("settings.translate_group"))
        trans_form = QFormLayout(trans_group)
        trans_form.setSpacing(10)

        self._trans_enable_cb = QCheckBox(tr("settings.translate_enable"))
        self._trans_enable_cb.setChecked(self._initial.translate_enabled)
        trans_form.addRow("", self._trans_enable_cb)

        self._trans_lang_combo = QComboBox()
        for code, label in LANGUAGES:
            self._trans_lang_combo.addItem(f"{label} ({code})", code)
            if code == self._initial.translate_language:
                self._trans_lang_combo.setCurrentIndex(self._trans_lang_combo.count() - 1)
        trans_form.addRow(tr("settings.translate_target"), self._trans_lang_combo)

        self._api_key_edit = QLineEdit(self._initial.deepseek_api_key)
        self._api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        trans_form.addRow(tr("settings.translate_key"), self._api_key_edit)

        layout.addWidget(trans_group)

        hint = QLabel(tr("settings.translate_key_hint"))
        hint.setStyleSheet("color: gray;")
        layout.addWidget(hint)
        layout.addStretch()
        return tab

    def _build_advanced_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        # Hotkeys (Stage 1)
        hotkeys_group = QGroupBox(tr("settings.hotkeys_group"))
        hotkeys_layout = QVBoxLayout(hotkeys_group)
        self._hotkeys_cb = QCheckBox(tr("settings.hotkeys_enable"))
        self._hotkeys_cb.setChecked(self._initial.hotkeys_enabled)
        hotkeys_layout.addWidget(self._hotkeys_cb)
        layout.addWidget(hotkeys_group)

        # Autostart & Language
        sys_group = QGroupBox(tr("settings.autostart_group"))
        sys_form = QFormLayout(sys_group)
        self._autostart_cb = QCheckBox(tr("settings.autostart_enable"))
        self._autostart_cb.setChecked(self._initial.autostart)
        sys_form.addRow("", self._autostart_cb)

        self._lang_combo = QComboBox()
        for code, label in LANGUAGES:
            self._lang_combo.addItem(f"{label} ({code})", code)
            if code == self._initial.language:
                self._lang_combo.setCurrentIndex(self._lang_combo.count() - 1)
        sys_form.addRow(tr("settings.language"), self._lang_combo)
        layout.addWidget(sys_group)

        # Word filters
        block_group = QGroupBox(tr("settings.blocked_group"))
        block_layout = QVBoxLayout(block_group)
        self._blocked_editor = BlockWordsEditor(
            self._initial.blocked_words,
            tr("block.editor_placeholder"),
            tr("block.add"),
        )
        block_layout.addWidget(self._blocked_editor)

        import_block_btn = QPushButton(tr("block.import"))
        import_block_btn.clicked.connect(lambda: self._import_words(self._blocked_editor))
        block_layout.addWidget(import_block_btn)
        layout.addWidget(block_group)

        # Restore defaults
        restore_btn = QPushButton(tr("settings.reset_button"))
        restore_btn.clicked.connect(self._restore_defaults)
        layout.addWidget(restore_btn)

        layout.addStretch()
        return tab

    def _import_words(self, editor: BlockWordsEditor) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("block.import_title"),
            "",
            "Text Files (*.txt);;All Files (*.*)",
        )
        if path:
            try:
                with open(path, "r", encoding="utf-8-sig", errors="ignore") as f:
                    words = parse_words_text(f.read())
                added = editor.append_words(words)
                QMessageBox.information(
                    self,
                    tr("block.import_title"),
                    tr("block.import_ok", count=added),
                )
            except Exception as exc:
                QMessageBox.warning(
                    self,
                    tr("block.import_title"),
                    tr("block.import_failed", error=str(exc)),
                )

    def _restore_defaults(self) -> None:
        res = QMessageBox.question(
            self,
            tr("settings.reset_confirm_title"),
            tr("settings.reset_confirm_text"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if res == QMessageBox.StandardButton.Yes:
            defaults = default_settings()
            self._font_combo.setCurrentText(defaults.font_family)
            self._font_size_spin.setValue(defaults.font_size)
            self._font_weight_combo.setCurrentIndex(0)
            self._spacing_spin.setValue(defaults.letter_spacing)
            self._text_color_edit.setText(defaults.text_color)
            self._attr_color_edit.setText(defaults.attr_color)
            self._max_width_spin.setValue(defaults.max_width)
            self._bottom_margin_spin.setValue(defaults.bottom_margin)
            self._vert_offset_spin.setValue(defaults.vertical_offset)
            self._screen_combo.setCurrentIndex(0)
            self._blocked_editor.set_words([])
            self._unlimited_cb.setChecked(True)
            self._fade_cb.setChecked(defaults.fade_enabled)
            self._fade_dur_spin.setValue(defaults.fade_duration_ms)
            self._hotkeys_cb.setChecked(True)
            self._custom_file_edit.setText("")
            self._custom_mode_combo.setCurrentIndex(0)
            self._quote_mode_interval_rb.setChecked(True)
            self._night_enable_cb.setChecked(False)
            self._night_start_spin.setValue(23)
            self._night_end_spin.setValue(7)
            self._night_opacity_spin.setValue(55)

    def result_settings(self) -> Settings:
        src = self._selected_source()
        fav_mode = FAVORITES_MODE_SEQUENCE if self._fav_seq_rb.isChecked() else FAVORITES_MODE_RANDOM
        lang = self._lang_combo.currentData() or "zh"
        trans_lang = self._trans_lang_combo.currentData() or "en"
        fw = self._font_weight_combo.currentData() or "Normal"
        screen_idx = self._screen_combo.currentData() or 0
        cq_mode = self._custom_mode_combo.currentData() or "disabled"
        q_mode = "daily" if self._quote_mode_daily_rb.isChecked() else "interval"

        return Settings(
            refresh_seconds=self._result_refresh_seconds(),
            bottom_margin=self._bottom_margin_spin.value(),
            max_width=self._max_width_spin.value(),
            font_size=self._font_size_spin.value(),
            font_family=self._font_combo.currentText(),
            api_url=self._initial.api_url,
            timeout_seconds=self._initial.timeout_seconds,
            show_tray_icon=self._initial.show_tray_icon,
            autostart=self._autostart_cb.isChecked(),
            vertical_offset=self._vert_offset_spin.value(),
            fade_enabled=self._fade_cb.isChecked(),
            fade_duration_ms=self._fade_dur_spin.value(),
            blocked_words=self._blocked_editor.words(),
            categories=self._result_categories(),
            letter_spacing=self._spacing_spin.value(),
            preferred_words=self._initial.preferred_words,
            source=src,
            language=lang,
            favorites_play_mode=fav_mode,
            translate_enabled=self._trans_enable_cb.isChecked(),
            translate_language=trans_lang,
            deepseek_api_key=self._api_key_edit.text().strip(),
            hotkeys_enabled=self._hotkeys_cb.isChecked(),
            text_color=self._text_color_edit.text().strip() or "#FFFFFF",
            attr_color=self._attr_color_edit.text().strip() or "#DCDCE6",
            font_weight=fw,
            custom_quotes_file=self._custom_file_edit.text().strip(),
            custom_quotes_mode=cq_mode,
            quote_mode=q_mode,
            daily_quote_date=self._initial.daily_quote_date,
            screen_index=screen_idx,
            night_mode_enabled=self._night_enable_cb.isChecked(),
            night_start_hour=self._night_start_spin.value(),
            night_end_hour=self._night_end_spin.value(),
            night_opacity=float(self._night_opacity_spin.value()) / 100.0,
            auto_palette=self._initial.auto_palette,
        ).normalised()

    def _result_refresh_seconds(self) -> int:
        if self._custom_rb.isChecked():
            return self._custom_sec_spin.value()
        for sec, rb in self._preset_radios:
            if rb.isChecked():
                return sec
        return 60

    def _result_categories(self) -> list[str]:
        if self._unlimited_cb.isChecked():
            return []
        return [code for code, cb in self._cat_checkboxes.items() if cb.isChecked()]
