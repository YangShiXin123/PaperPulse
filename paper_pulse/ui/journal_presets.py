from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..models import SOURCE_CROSSREF, SOURCE_RSS


@dataclass(frozen=True)
class JournalPreset:
    group: str
    title: str
    mode: str  # SOURCE_RSS or SOURCE_CROSSREF
    value: str  # RSS URL or ISSN
    note: str


TOP_JOURNAL_PRESETS: tuple[JournalPreset, ...] = (
    # Nature official RDF/RSS (verified direct access)
    JournalPreset("Nature RSS", "Nature", SOURCE_RSS, "https://www.nature.com/nature.rss", "综合顶刊 · 直连 RSS"),
    JournalPreset("Nature RSS", "Nature Biomedical Engineering", SOURCE_RSS, "https://www.nature.com/natbiomedeng.rss", "生物医学工程 · 直连 RSS"),
    JournalPreset("Nature RSS", "Nature Methods", SOURCE_RSS, "https://www.nature.com/nmeth.rss", "方法学顶刊 · 直连 RSS"),
    JournalPreset("Nature RSS", "Nature Communications", SOURCE_RSS, "https://www.nature.com/ncomms.rss", "综合顶刊 · 直连 RSS"),
    JournalPreset("Nature RSS", "Nature Photonics", SOURCE_RSS, "https://www.nature.com/nphoton.rss", "光学顶刊 · 直连 RSS"),
    JournalPreset("Nature RSS", "Light: Science & Applications", SOURCE_RSS, "https://www.nature.com/lsa.rss", "光学顶刊 · 直连 RSS"),
    # IEEE Xplore official TOC RSS (verified direct access)
    JournalPreset("IEEE RSS", "IEEE Trans. Medical Imaging (TMI)", SOURCE_RSS, "https://ieeexplore.ieee.org/rss/TOC42.XML", "医学影像顶刊 · 直连 RSS"),
    JournalPreset("IEEE RSS", "IEEE Trans. Ultrasonics (TUFFC)", SOURCE_RSS, "https://ieeexplore.ieee.org/rss/TOC58.XML", "超声顶刊 · 直连 RSS"),
    JournalPreset("IEEE RSS", "IEEE Trans. Biomedical Engineering (TBME)", SOURCE_RSS, "https://ieeexplore.ieee.org/rss/TOC10.XML", "生物医学工程 · 直连 RSS"),
    JournalPreset("IEEE RSS", "IEEE TPAMI", SOURCE_RSS, "https://ieeexplore.ieee.org/rss/TOC34.XML", "CV/AI 顶刊 · 直连 RSS"),
    # Optica / SPIE / Elsevier via Crossref ISSN (avoids website WAF/CAPTCHA cleanly)
    JournalPreset("Optica ISSN", "Biomedical Optics Express (BOE)", SOURCE_CROSSREF, "2156-7085", "Optica 生物医学光学 · ISSN 2156-7085"),
    JournalPreset("Optica ISSN", "Optica", SOURCE_CROSSREF, "2334-2536", "Optica 旗舰刊 · ISSN 2334-2536"),
    JournalPreset("Optica ISSN", "Optics Express", SOURCE_CROSSREF, "1094-4087", "Optica 光学 · ISSN 1094-4087"),
    JournalPreset("Optica ISSN", "Optics Letters", SOURCE_CROSSREF, "0146-9592", "Optica 快报 · ISSN 0146-9592"),
    JournalPreset("SPIE ISSN", "Journal of Biomedical Optics (JBO)", SOURCE_CROSSREF, "1083-3668", "SPIE 生物医学光学 · ISSN 1083-3668"),
    JournalPreset("SPIE ISSN", "Journal of Medical Imaging (JMI)", SOURCE_CROSSREF, "2329-4302", "SPIE 医学影像 · ISSN 2329-4302"),
    JournalPreset("Elsevier ISSN", "Photoacoustics", SOURCE_CROSSREF, "2213-5979", "光声成像旗舰刊 · ISSN 2213-5979"),
    JournalPreset("Elsevier ISSN", "Medical Image Analysis (MedIA)", SOURCE_CROSSREF, "1361-8415", "医学图像分析顶刊 · ISSN 1361-8415"),
)


class TopJournalPresetDialog(QDialog):
    """Checkbox multi-select picker for verified Nature/IEEE RSS and Optica/SPIE/Elsevier Crossref ISSNs."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("SettingsDialog")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setWindowTitle("常用顶刊预设（可多选 · Nature / IEEE / Optica / SPIE / Elsevier）")
        self.resize(670, 480)
        self._selected: list[JournalPreset] = []
        self._checkboxes: list[tuple[QCheckBox, JournalPreset]] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        tip = QLabel(
            "直接点击复选框即可多选需要追更的顶刊（Nature / IEEE 走官方直连 RSS；"
            "Optica / SPIE / Elsevier 走 Crossref ISSN 追更，避免官网人机验证拦截）。\n"
            "提示：Web of Science (WoS) 检索式 RSS 可在 WoS 检索结果页点「创建跟踪服务 → RSS」复制后直接粘贴到 RSS 框。"
        )
        tip.setObjectName("MutedLabel")
        tip.setWordWrap(True)
        layout.addWidget(tip)

        # Scrollable checkbox list
        scroll_frame = QFrame()
        scroll_frame.setObjectName("AbstractBox")
        frame_layout = QVBoxLayout(scroll_frame)
        frame_layout.setContentsMargins(8, 8, 8, 8)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        container = QWidget()
        list_layout = QVBoxLayout(container)
        list_layout.setContentsMargins(4, 2, 4, 2)
        list_layout.setSpacing(6)

        last_group = ""
        for preset in TOP_JOURNAL_PRESETS:
            if preset.group != last_group:
                if last_group:
                    sep = QFrame()
                    sep.setObjectName("DividerLine")
                    list_layout.addWidget(sep)
                grp_lbl = QLabel(preset.group)
                grp_lbl.setStyleSheet("font-size: 11px; font-weight: 700; color: #60A5FA; padding-top: 2px;")
                list_layout.addWidget(grp_lbl)
                last_group = preset.group

            label = f"{preset.title}   —   {preset.note}".replace("&", "&&")
            cb = QCheckBox(label)
            cb.setCursor(Qt.CursorShape.PointingHandCursor)
            tag = "RSS" if preset.mode == SOURCE_RSS else "ISSN"
            cb.setToolTip(f"{tag}: {preset.value}")
            cb.setStyleSheet("QCheckBox { padding: 4px 6px; font-size: 12.5px; }")
            cb.stateChanged.connect(self._update_count)
            list_layout.addWidget(cb)
            self._checkboxes.append((cb, preset))

        list_layout.addStretch(1)
        scroll.setWidget(container)
        frame_layout.addWidget(scroll)
        layout.addWidget(scroll_frame, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        sel_all_btn = QPushButton("全选")
        sel_all_btn.setObjectName("SecondaryBtn")
        sel_all_btn.clicked.connect(lambda: self._set_all(True))
        btn_row.addWidget(sel_all_btn)

        clear_btn = QPushButton("清空")
        clear_btn.setObjectName("SecondaryBtn")
        clear_btn.clicked.connect(lambda: self._set_all(False))
        btn_row.addWidget(clear_btn)

        self.count_lbl = QLabel("已勾选 0 本期刊")
        self.count_lbl.setObjectName("MutedLabel")
        btn_row.addWidget(self.count_lbl)
        btn_row.addStretch(1)

        cancel_btn = QPushButton("取消")
        cancel_btn.setObjectName("SecondaryBtn")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        self.ok_btn = QPushButton("添加到当前订阅")
        self.ok_btn.setObjectName("PrimaryBtn")
        self.ok_btn.setEnabled(False)
        self.ok_btn.clicked.connect(self._on_accept)
        btn_row.addWidget(self.ok_btn)
        layout.addLayout(btn_row)

    def _set_all(self, checked: bool) -> None:
        for cb, _ in self._checkboxes:
            cb.blockSignals(True)
            cb.setChecked(checked)
            cb.blockSignals(False)
        self._update_count()

    def _update_count(self) -> None:
        n = sum(1 for cb, _ in self._checkboxes if cb.isChecked())
        self.count_lbl.setText(f"已勾选 {n} 本期刊")
        self.ok_btn.setText(f"添加到当前订阅 ({n})" if n > 0 else "添加到当前订阅")
        self.ok_btn.setEnabled(n > 0)

    def _on_accept(self) -> None:
        chosen = [preset for cb, preset in self._checkboxes if cb.isChecked()]
        if not chosen:
            return
        self._selected = chosen
        self.accept()

    def selected_presets(self) -> list[JournalPreset]:
        return self._selected
