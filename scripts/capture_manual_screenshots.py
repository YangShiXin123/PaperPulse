"""Capture clean high-DPI screenshots of PaperPulse UI for the illustrated user manual."""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from paper_pulse.models import (  # noqa: E402
    AISettings,
    AppSettings,
    DESKTOP_MODE_DESKTOP,
    Paper,
    SOURCE_ARXIV,
    SOURCE_CROSSREF,
    SOURCE_OPENALEX,
    SOURCE_PUBMED,
    SOURCE_RSS,
    TopicSubscription,
)
from paper_pulse.storage import PaperStorage  # noqa: E402
from paper_pulse.ui.issn_picker import JournalIssnPickerDialog  # noqa: E402
from paper_pulse.ui.journal_presets import TopJournalPresetDialog  # noqa: E402
from paper_pulse.ui.main_widget import PaperPulseWidget  # noqa: E402
from paper_pulse.ui.settings_dialog import SettingsDialog  # noqa: E402
from paper_pulse.ui.theme import THEME_SPECS, build_stylesheet  # noqa: E402


def _grab_with_backdrop(
    widget: QWidget,
    out_path: Path,
    *,
    pad: int = 24,
    light_backdrop: bool = False,
) -> None:
    """Capture a widget; composite onto a clean gradient backdrop."""
    widget.repaint()
    QApplication.processEvents()
    fg = widget.grab()
    dpr = fg.devicePixelRatio()
    w_px = fg.width()
    h_px = fg.height()
    p_px = int(round(pad * dpr))

    canvas = QPixmap(w_px + p_px * 2, h_px + p_px * 2)
    canvas.setDevicePixelRatio(dpr)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    grad = QLinearGradient(0, 0, canvas.width() / dpr, canvas.height() / dpr)
    if light_backdrop:
        grad.setColorAt(0.0, QColor("#E2E8F0"))
        grad.setColorAt(0.5, QColor("#DBEAFE"))
        grad.setColorAt(1.0, QColor("#E0E7FF"))
    else:
        grad.setColorAt(0.0, QColor("#0B1120"))
        grad.setColorAt(0.5, QColor("#172554"))
        grad.setColorAt(1.0, QColor("#0F172A"))
    painter.fillRect(QRect(0, 0, int(canvas.width() / dpr), int(canvas.height() / dpr)), grad)
    painter.drawPixmap(pad, pad, fg)
    painter.end()
    canvas.save(str(out_path), "PNG")


def _grab_dialog(widget: QWidget, out_path: Path) -> None:
    widget.repaint()
    QApplication.processEvents()
    pm = widget.grab()
    pm.save(str(out_path), "PNG")


def _seed_demo_storage(db_path: Path) -> tuple[PaperStorage, list[TopicSubscription], Paper]:
    store = PaperStorage(db_path)
    t1 = TopicSubscription(
        topic_id="demo_tls",
        name="肿瘤免疫 & 病理",
        query="三级淋巴结构、多重免疫组织化学",
        query_en="tertiary lymphoid structures, multiplex immunohistochemistry, mIHC",
        exclude_terms="encryption, handshake, protocol",
        sources=[SOURCE_ARXIV, SOURCE_OPENALEX, SOURCE_PUBMED, SOURCE_CROSSREF, SOURCE_RSS],
        max_results=10,
        enabled=True,
        color="#A67BFF",
        issns=["0278-0062", "1361-8415"],
        rss_urls=["https://www.nature.com/nature.rss", "https://www.nature.com/natbiomedeng.rss"],
    )
    t2 = TopicSubscription(
        topic_id="demo_stain",
        name="虚拟染色 AI",
        query="免疫标志物虚拟染色",
        query_en="immune marker virtual staining, multiplex immunofluorescence",
        sources=[SOURCE_ARXIV, SOURCE_OPENALEX, SOURCE_PUBMED, SOURCE_CROSSREF],
        max_results=10,
        enabled=True,
        color="#2CC59B",
    )
    t3 = TopicSubscription(
        topic_id="demo_medimg",
        name="医学影像基础模型",
        query="medical image foundation model",
        sources=[SOURCE_ARXIV, SOURCE_OPENALEX, SOURCE_PUBMED],
        max_results=10,
        enabled=True,
        color="#5B8CFF",
    )
    store.save_topics([t1, t2, t3])

    settings = AppSettings(
        desktop_mode=DESKTOP_MODE_DESKTOP,
        opacity=0.95,
        theme="paper",
        refresh_interval_minutes=60,
        lookback_days=180,
        edge_snap=True,
        edge_auto_hide=False,
        notify_new_papers=True,
        bilingual_titles=True,
        ai=AISettings(
            provider_preset="DeepSeek",
            base_url="https://api.deepseek.com/v1",
            api_key="sk-demo-placeholder-key",
            model="deepseek-chat",
        ),
    )
    store.save_settings(settings)

    p1 = Paper(
        paper_id="doi:10.1038/s41551-026-01428-x",
        title="Spatial Profiling of Tertiary Lymphoid Structures Predicts Immunotherapy Response via Multiplex IHC Foundation Models",
        title_zh="基于多重免疫组化基础模型的三级淋巴结构空间图谱预测免疫治疗疗效",
        authors=["Lin Chen", "Wei Zhang", "Hao Liu", "Sarah Miller"],
        abstract=(
            "Tertiary lymphoid structures (TLS) within the tumor microenvironment are strongly associated "
            "with favorable response to immune checkpoint blockade, yet standardized quantification across "
            "whole-slide multiplex immunohistochemistry (mIHC) remains challenging. Here we introduce a "
            "multimodal spatial foundation model trained on 12,400 mIHC and H&E slides across eight solid "
            "tumor cohorts, achieving an AUROC of 0.91 for predicting anti-PD-1 response while providing "
            "interpretable cellular neighborhood biomarkers."
        ),
        abstract_zh=(
            "肿瘤微环境中的三级淋巴结构（TLS）与免疫检查点阻断治疗的良好疗效高度相关，但在全切片多重免疫组化（mIHC）图像中实现标准化量化仍具挑战。"
            "本文提出一种基于 8 个实体瘤队列、共 12,400 张 mIHC 与 H&E 全切片训练的多模态空间基础模型，在抗 PD-1 免疫疗效预测中取得 0.91 的 AUROC，并输出具备可解释性的细胞邻域生物标志物。"
        ),
        published_date="2026-12-26",
        source=SOURCE_RSS,
        sources=[SOURCE_RSS, SOURCE_PUBMED],
        url="https://doi.org/10.1038/s41551-026-01428-x",
        pdf_url="https://www.nature.com/articles/s41551-026-01428-x.pdf",
        doi="10.1038/s41551-026-01428-x",
        venue="Nature Biomedical Engineering",
        issn="2157-846X",
        impact_factor="26.6",
        jcr_quartile="Q1",
        xr_rank="1区",
        xr_category="医学",
        citation_count=18,
        topic_ids=[t1.topic_id],
        is_starred=True,
        is_new=True,
        ai_summary=(
            "### 中文标题\n"
            "基于多重免疫组化基础模型的三级淋巴结构空间图谱预测免疫治疗疗效\n\n"
            "### 一句话总结\n"
            "提出面向多重免疫组化（mIHC）全切片的空间基础模型，精准量化肿瘤微环境中的三级淋巴结构（TLS）并实现跨癌种免疫治疗疗效预测（AUROC 0.91）。\n\n"
            "### 核心创新点\n"
            "- **跨模态空间预训练**：融合 8 种实体瘤、12,400 张 mIHC 与 H&E 配对全切片构建统一表征。\n"
            "- **自动化 TLS 成熟度分级**：无需手工勾画即可识别生发中心 B/T 细胞邻域拓扑结构。\n"
            "- **强临床可解释性**：输出细胞邻域生物标志物热图，辅助病理医生验证免疫应答机制。\n\n"
            "### 适合关注的场景\n"
            "数字病理、空间多组学分析、肿瘤免疫微环境与临床疗效预测建模。"
        ),
    )

    p2 = Paper(
        paper_id="doi:10.1109/tmi.2026.3401928",
        title="Deep Generative Virtual Multiplex Immunofluorescence Staining from Label-Free H&E Histopathology",
        title_zh="从无标记 H&E 组织病理切片生成深度虚拟多重免疫荧光染色",
        authors=["Ming Wang", "Yue Li"],
        abstract=(
            "We propose a structure-preserving diffusion architecture that translates routine H&E stained "
            "histopathology images into six-channel virtual multiplex immunofluorescence panels (CD3, CD8, "
            "CD20, FOXP3, PD-L1, PanCK), preserving cellular morphology and downstream spatial statistics."
        ),
        published_date="2026-12-22",
        source=SOURCE_CROSSREF,
        sources=[SOURCE_CROSSREF, SOURCE_OPENALEX],
        url="https://doi.org/10.1109/tmi.2026.3401928",
        pdf_url="https://ieeexplore.ieee.org/stamp/stamp.jsp?tp=&arnumber=10899123",
        doi="10.1109/tmi.2026.3401928",
        venue="IEEE Transactions on Medical Imaging",
        issn="0278-0062",
        impact_factor="9.8",
        jcr_quartile="Q1",
        xr_rank="1区",
        xr_category="工程技术",
        citation_count=9,
        topic_ids=[t1.topic_id, t2.topic_id],
        is_new=True,
    )

    p3 = Paper(
        paper_id="doi:10.1016/j.media.2026.103244",
        title="Hierarchical Graph Attention for Whole-Slide Pathology Biomarker Discovery Across Multi-Center Cohorts",
        title_zh="面向多中心全切片病理生物标志物发现的层次化图注意力网络",
        authors=["Jie Zhou", "Kai Sun"],
        abstract="A multi-scale graph transformer leveraging tissue micro-architecture for robust multi-center generalization.",
        published_date="2026-12-18",
        source=SOURCE_PUBMED,
        sources=[SOURCE_PUBMED],
        url="https://pubmed.ncbi.nlm.nih.gov/41234567/",
        doi="10.1016/j.media.2026.103244",
        pmid="41234567",
        venue="Medical Image Analysis",
        issn="1361-8415",
        impact_factor="11.8",
        jcr_quartile="Q1",
        xr_rank="1区",
        xr_category="计算机科学",
        citation_count=6,
        topic_ids=[t1.topic_id, t3.topic_id],
    )

    p4 = Paper(
        paper_id="arxiv:2612.14892",
        title="OmniPath-V2: Scaling Vision-Language Foundation Models for Pan-Cancer Computational Pathology",
        title_zh="OmniPath-V2：面向泛癌种计算病理的视觉语言基础模型扩展研究",
        authors=["Chen Yang", "Rui Zhao"],
        abstract="We scale vision-language pretraining over 1.2M pathology image-caption pairs with strong zero-shot transfer.",
        published_date="2026-12-15",
        source=SOURCE_ARXIV,
        sources=[SOURCE_ARXIV],
        url="https://arxiv.org/abs/2612.14892",
        pdf_url="https://arxiv.org/pdf/2612.14892.pdf",
        arxiv_id="2612.14892",
        venue="arXiv:cs.CV",
        citation_count=4,
        topic_ids=[t3.topic_id],
    )

    store.upsert_papers([p1, p2, p3, p4], reset_new_flags=False)
    store.set_meta("last_sync_at", "16:20")
    return store, [t1, t2, t3], p1


def main() -> int:
    app = QApplication(sys.argv)
    out_docs = PROJECT_ROOT / "docs" / "images"
    out_docs.mkdir(parents=True, exist_ok=True)
    mirror_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if mirror_dir is not None:
        mirror_dir.mkdir(parents=True, exist_ok=True)

    tmp_dir = Path(tempfile.mkdtemp(prefix="pp_manual_cap_"))
    store, topics, featured_paper = _seed_demo_storage(tmp_dir / "demo.db")
    try:
        # 1. Main widget (Warm Paper theme, showing unread bar, multi-select sources, Top-Journal & IF sort)
        widget = PaperPulseWidget(storage=store, auto_sync=False)
        widget.resize(450, 740)
        widget.move(80, 60)
        widget.show()
        app.processEvents()
        app.processEvents()
        widget.status_lbl.setText("同步完成 (16:20) · 显示 4 / 共 4 篇")
        _grab_with_backdrop(widget, out_docs / "01_main_widget.png", pad=22, light_backdrop=True)

        # 2. Detail panel (Chinese abstract on top + AI summary below)
        widget._on_paper_clicked(featured_paper.paper_id)
        widget.detail_win.resize(485, 690)
        widget.detail_win.move(550, 60)
        app.processEvents()
        app.processEvents()
        _grab_with_backdrop(widget.detail_win, out_docs / "02_detail_panel.png", pad=22, light_backdrop=True)
        widget.detail_win.hide()

        # 8. 5-theme comparison showcase strip
        widget.resize(430, 560)
        snaps = []
        for spec in THEME_SPECS:
            widget._on_theme_preview(spec["key"])
            app.processEvents()
            app.processEvents()
            snaps.append(widget.grab())
        gap = 16
        cw, ch = snaps[0].width(), snaps[0].height()
        dpr = snaps[0].devicePixelRatio()
        strip = QPixmap(cw * len(snaps) + int(round(gap * dpr)) * (len(snaps) + 1), ch + int(round(gap * dpr)) * 2)
        strip.setDevicePixelRatio(dpr)
        strip.fill(QColor("#E2E8F0"))
        p = QPainter(strip)
        cw_l = int(round(cw / dpr))
        for i, pm in enumerate(snaps):
            p.drawPixmap(gap + i * (cw_l + gap), gap, pm)
        p.end()
        strip.save(str(out_docs / "08_themes_showcase.png"), "PNG")

        # 3. Settings Tab 0 (Topics + editable query_en + exclude_terms + stepper spinbox)
        dlg = SettingsDialog(
            topics,
            widget.settings,
            initial_tab=0,
            current_data_dir=r"D:\PaperPulse\user_data",
            migrate_data_dir_fn=lambda d, l: (True, d),
        )
        dlg.setStyleSheet(build_stylesheet("paper"))
        dlg.resize(830, 710)
        dlg.move(120, 40)
        dlg.show()
        app.processEvents()
        dlg.topic_query_en_edit.setCursorPosition(0)
        dlg.topic_issns_edit.setCursorPosition(0)
        app.processEvents()
        _grab_dialog(dlg, out_docs / "03_settings_topics.png")

        # 4. Offline ISSN Picker searching abbreviation "TMI"
        picker = JournalIssnPickerDialog(dlg)
        picker.setStyleSheet(build_stylesheet("paper"))
        picker.resize(620, 440)
        picker.show()
        picker.search_edit.setText("TMI")
        app.processEvents()
        if picker.result_list.count() > 0:
            picker.result_list.setCurrentRow(0)
        app.processEvents()
        _grab_dialog(picker, out_docs / "04_issn_picker.png")
        picker.close()

        # 5. Top Journal Multi-select Presets
        presets = TopJournalPresetDialog(dlg)
        presets.setStyleSheet(build_stylesheet("paper"))
        presets.resize(670, 500)
        presets.show()
        app.processEvents()
        for idx in (0, 1, 6, 9):
            if idx < len(presets._checkboxes):
                presets._checkboxes[idx][0].setChecked(True)
        app.processEvents()
        _grab_dialog(presets, out_docs / "05_journal_presets.png")
        presets.close()

        # 6. Settings Tab 1 (5 Visual Theme Cards, Desktop, Refresh, Cache Dir)
        dlg.tabs.setCurrentIndex(1)
        app.processEvents()
        _grab_dialog(dlg, out_docs / "06_settings_desktop.png")

        # 7. Settings Tab 2 (AI Summary)
        dlg.tabs.setCurrentIndex(2)
        app.processEvents()
        _grab_dialog(dlg, out_docs / "07_settings_ai.png")

        # 9. Settings Tab 3 (Help, Update Check, Author Credits)
        dlg.tabs.setCurrentIndex(3)
        app.processEvents()
        _grab_dialog(dlg, out_docs / "09_settings_help.png")

        dlg.close()
        widget.hide_to_tray()
        widget.tray.hide()
        widget.close()

        for img in sorted(out_docs.glob("*.png")):
            if mirror_dir is not None:
                shutil.copy2(img, mirror_dir / img.name)
            print(f"Captured {img.name} ({img.stat().st_size:,} bytes)")
    finally:
        store.close()
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
