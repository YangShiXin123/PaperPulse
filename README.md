# PaperPulse — Windows 桌面最新文献追踪小组件

<p align="center">
  <img src="paper_pulse/data/paper_pulse.png" width="76" alt="PaperPulse Icon" />
</p>

基于 Python + PySide6 开发的轻量化 Windows 桌面悬浮 / 贴壁文献追踪小组件，支持 **arXiv / OpenAlex / PubMed / Crossref / 通用 RSS** 五源并发检索、跨源去重、**中英双语标题**、**2.3 万刊离线 IF / JCR / 2026 新锐分区**、**AI 中文速读**与 **Zotero BibTeX 导出**。

<p align="center">
  <img src="docs/images/01_main_widget.png" width="380" alt="PaperPulse 主界面" />
</p>

> 📖 **完整图文教程**：查看 [docs/PaperPulse使用说明书.md](docs/PaperPulse使用说明书.md)（或从 Releases 下载离线单文件网页版 `PaperPulse使用说明书.html`）。

## 下载安装（普通用户推荐）

前往右侧 **[Releases](https://github.com/YangShiXin123/PaperPulse/releases)** 下载最新版 **`PaperPulse-Setup-x.x.x.exe`**，双击按向导安装即可：
- 无需安装 Python 或任何运行库，免管理员权限。
- 安装时可自由选择安装目录（默认避开 C 盘），**所有运行数据与文献缓存默认保存在 `<安装目录>\user_data\paper_pulse.db`**，并在设置页支持一键打开/热迁移缓存目录。

## 核心功能

- **五大文献源并发聚合（arXiv / OpenAlex / PubMed / Crossref / 通用 RSS）**：
  - **中文关键词自动转英文且可修改**：支持直接输入中文方向（空格 = AND，顿号「、」/逗号「,」= OR），自动生成英文检索式并支持在设置页直接微调补充缩写（如 `TLS`、`mIHC`）。
  - **指定期刊追更**：内置 22,980 本期刊离线库，点击「🔍 查期刊ISSN」支持全称/常用简写（如 `TMI`、`MedIA`、`JBO`、`Nat Biomed Eng`）秒查 ISSN；点击「⭐ 顶刊预设」支持多选一键订阅 Nature / IEEE / Optica / SPIE / Elsevier，亦可粘贴 Web of Science (WoS) 检索式 RSS。
  - **顶部即搜快捷方式**：在顶部搜索框输入中英文关键词、8 位 ISSN 号或 RSS 链接按回车即可即时全网检索并一键订阅。
- **中英双语显示（免 Key）**：英文文献标题自动译为中文并缓存本地，卡片中文在上、英文在下，支持中文检索本地缓存。
- **离线期刊指标标注**：自动匹配 **JCR 2025 影响因子 / Q1–Q4 分区** 与 **2026 新锐分区 / 预警**（纯预印本不误标），同时支持选填 EasyScholar Key 在线补充。
- **Windows 桌面深度适配**：支持 **📌 贴壁底层 / 🪟 常规悬浮 / ⬆️ 始终置顶**、深色毛玻璃 / 浅色磨砂主题、不透明度调节、边缘吸附与自动隐藏、系统托盘常驻及开机自启。
- **AI 中文速读 & Zotero 联动**：兼容 OpenAI 协议接口（内置 DeepSeek / OpenAI / 硅基流动 / 阿里云百炼 / 本地 Ollama 预设），速读结果本地缓存；支持单篇复制 BibTeX 及批量导出 `.bib`。

## 开发者快速启动

```powershell
git clone https://github.com/YangShiXin123/PaperPulse.git
cd PaperPulse
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe run_widget.py
```

- 静默后台启动（无黑框）：双击 `start_widget.vbs`
- 运行测试：`.\.venv\Scripts\python.exe -m pytest -v`

## 本地打包安装程序

```powershell
# 生成带向导、可选安装路径的 Windows 安装程序（dist\PaperPulse-Setup-*.exe）
powershell -ExecutionPolicy Bypass -File build_installer.ps1

# 或生成单文件绿色便携版（dist\PaperPulse.exe）
powershell -ExecutionPolicy Bypass -File build_exe.ps1
```

## 参与贡献与开源协议

- 欢迎提交 Issue 或 Pull Request，详见 [CONTRIBUTING.md](CONTRIBUTING.md)。
- 本项目基于 [MIT License](LICENSE) 开源；内置离线期刊指标库数据源自 MIT 协议项目 `lcpmgh/journal`。
