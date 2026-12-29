from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from ..journal_metrics import get_journal_metrics_service


class JournalIssnPickerDialog(QDialog):
    """Quick offline search picker to find a journal's ISSN + IF/JCR/XinRui from local DB."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("SettingsDialog")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setWindowTitle("查询期刊 ISSN（离线 2.3 万刊库）")
        self.resize(560, 400)
        self._selected: dict[str, str] | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        hint = QLabel(
            "支持英文全称、期刊简写或 ISSN（如 TMI / MedIA / IEEE Trans Med Imaging / Nat Biomed Eng / JBO / 0278-0062），双击快速添加："
        )
        hint.setObjectName("MutedLabel")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("输入期刊全称、简写（如 TMI / JBO / Nat Biomed Eng）或 ISSN...")
        self.search_edit.textChanged.connect(self._on_search)
        layout.addWidget(self.search_edit)

        self.result_list = QListWidget()
        self.result_list.itemDoubleClicked.connect(self._on_accept)
        layout.addWidget(self.result_list, 1)

        btn_row = QHBoxLayout()
        self.count_lbl = QLabel("输入至少 2 个字符开始检索")
        self.count_lbl.setObjectName("MutedLabel")
        btn_row.addWidget(self.count_lbl, 1)

        cancel_btn = QPushButton("取消")
        cancel_btn.setObjectName("SecondaryBtn")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        add_btn = QPushButton("添加所选 ISSN")
        add_btn.setObjectName("PrimaryBtn")
        add_btn.clicked.connect(self._on_accept)
        btn_row.addWidget(add_btn)
        layout.addLayout(btn_row)

        self.search_edit.setFocus()

    def _on_search(self, text: str) -> None:
        self.result_list.clear()
        q = text.strip()
        if len(q) < 2:
            self.count_lbl.setText("输入至少 2 个字符开始检索")
            return
        matches = get_journal_metrics_service().search_journals(q, limit=40)
        for row in matches:
            issn = row["issn"]
            if not issn:
                continue
            badges = []
            if row["impact_factor"]:
                badges.append(f"IF {row['impact_factor']}")
            if row["jcr_quartile"]:
                badges.append(f"JCR {row['jcr_quartile']}")
            if row["xr_rank"]:
                badges.append(f"新锐{row['xr_rank']}")
            badge_txt = f"  [{' · '.join(badges)}]" if badges else ""
            item = QListWidgetItem(f"{row['name']}   |   ISSN: {issn}{badge_txt}")
            item.setData(Qt.ItemDataRole.UserRole, row)
            self.result_list.addItem(item)
        self.count_lbl.setText(f"找到 {self.result_list.count()} 本匹配期刊")
        if self.result_list.count() > 0:
            self.result_list.setCurrentRow(0)

    def _on_accept(self) -> None:
        item = self.result_list.currentItem()
        if item is None:
            return
        self._selected = item.data(Qt.ItemDataRole.UserRole)
        self.accept()

    def selected_journal(self) -> dict[str, str] | None:
        return self._selected
