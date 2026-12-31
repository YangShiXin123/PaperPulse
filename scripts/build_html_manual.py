"""Build a single-file, offline-ready, print-friendly HTML illustrated manual for PaperPulse."""

from __future__ import annotations

import base64
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from paper_pulse import AUTHOR_URL, REPO_URL, __version__  # noqa: E402

DOCS_DIR = PROJECT_ROOT / "docs"
IMAGES_DIR = DOCS_DIR / "images"


def _b64_img(path: Path) -> str:
    raw = path.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/png;base64,{b64}"


def main() -> int:
    icon_uri = _b64_img(PROJECT_ROOT / "paper_pulse" / "data" / "paper_pulse.png")
    imgs = {
        f"img{i}": _b64_img(IMAGES_DIR / name)
        for i, name in enumerate(
            [
                "01_main_widget.png",
                "02_detail_panel.png",
                "03_settings_topics.png",
                "04_issn_picker.png",
                "05_journal_presets.png",
                "06_settings_desktop.png",
                "07_settings_ai.png",
                "08_themes_showcase.png",
                "09_settings_help.png",
            ],
            start=1,
        )
    }

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>PaperPulse v{__version__} 使用说明书（图文版）</title>
<link rel="icon" type="image/png" href="{icon_uri}" />
<style>
  :root {{
    --bg: #f6f8fc;
    --card: #ffffff;
    --text: #0f172a;
    --muted: #475569;
    --border: #e2e8f0;
    --accent: #2563eb;
    --accent-soft: #eff6ff;
    --tip-bg: #ecfdf5;
    --tip-border: #10b981;
    --warn-bg: #fffbeb;
    --warn-border: #f59e0b;
    --code-bg: #f1f5f9;
  }}
  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: "Segoe UI", "Microsoft YaHei UI", "PingFang SC", -apple-system, sans-serif;
    line-height: 1.72;
    font-size: 15px;
  }}
  a {{ color: var(--accent); text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  .layout {{
    max-width: 1180px;
    margin: 0 auto;
    display: grid;
    grid-template-columns: 240px minmax(0, 1fr);
    gap: 28px;
    padding: 28px 24px 64px;
  }}
  .toc {{
    position: sticky;
    top: 24px;
    align-self: start;
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 18px 16px;
    box-shadow: 0 4px 16px rgba(15, 23, 42, 0.04);
  }}
  .toc-title {{
    font-weight: 700;
    font-size: 13px;
    color: var(--muted);
    letter-spacing: 0.04em;
    margin-bottom: 10px;
  }}
  .toc a {{
    display: block;
    color: var(--muted);
    text-decoration: none;
    padding: 6px 10px;
    border-radius: 8px;
    font-size: 13.5px;
    margin-bottom: 2px;
    transition: background 0.15s, color 0.15s;
  }}
  .toc a:hover {{
    background: var(--accent-soft);
    color: var(--accent);
    text-decoration: none;
  }}
  .print-btn {{
    margin-top: 14px;
    width: 100%;
    padding: 8px 12px;
    border-radius: 9px;
    border: 1px solid var(--border);
    background: var(--accent);
    color: #fff;
    font-weight: 600;
    font-size: 13px;
    cursor: pointer;
  }}
  .print-btn:hover {{ background: #1d4ed8; }}
  .main {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 18px;
    padding: 36px 42px;
    box-shadow: 0 8px 30px rgba(15, 23, 42, 0.05);
  }}
  .hero {{
    display: flex;
    align-items: center;
    gap: 18px;
    padding-bottom: 22px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 28px;
  }}
  .hero img {{
    width: 68px;
    height: 68px;
    border-radius: 16px;
    box-shadow: 0 6px 18px rgba(37, 99, 235, 0.18);
  }}
  .hero h1 {{
    margin: 0 0 6px;
    font-size: 28px;
    line-height: 1.25;
  }}
  .hero p {{
    margin: 0;
    color: var(--muted);
    font-size: 14.5px;
  }}
  .author-line {{
    margin-top: 8px;
    font-size: 13.5px;
    color: var(--muted);
  }}
  .badges {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 10px;
  }}
  .badge {{
    display: inline-block;
    font-size: 12px;
    font-weight: 600;
    padding: 3px 10px;
    border-radius: 999px;
    background: var(--accent-soft);
    color: var(--accent);
  }}
  h2 {{
    margin-top: 38px;
    margin-bottom: 14px;
    font-size: 20px;
    padding-bottom: 8px;
    border-bottom: 2px solid var(--accent-soft);
    color: #0f172a;
  }}
  h3 {{
    margin-top: 22px;
    margin-bottom: 8px;
    font-size: 16px;
    color: #1e293b;
  }}
  p {{ margin: 8px 0 12px; }}
  ul, ol {{ padding-left: 22px; margin: 8px 0 14px; }}
  li {{ margin-bottom: 6px; }}
  code {{
    background: var(--code-bg);
    padding: 2px 6px;
    border-radius: 5px;
    font-family: Consolas, "Cascadia Code", monospace;
    font-size: 0.9em;
    color: #0f172a;
  }}
  .callout {{
    padding: 13px 16px;
    border-radius: 10px;
    margin: 14px 0 18px;
    border-left: 4px solid var(--tip-border);
    background: var(--tip-bg);
    font-size: 14px;
  }}
  .callout.warn {{
    border-left-color: var(--warn-border);
    background: var(--warn-bg);
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 14px 0 20px;
    font-size: 14px;
  }}
  th, td {{
    border: 1px solid var(--border);
    padding: 10px 12px;
    text-align: left;
    vertical-align: top;
  }}
  th {{
    background: #f8fafc;
    font-weight: 700;
  }}
  figure {{
    margin: 18px 0 24px;
    text-align: center;
  }}
  figure img {{
    max-width: 100%;
    height: auto;
    border-radius: 14px;
    box-shadow: 0 12px 32px rgba(15, 23, 42, 0.14);
    border: 1px solid rgba(15, 23, 42, 0.08);
  }}
  figure.narrow img {{
    max-width: 440px;
  }}
  figcaption {{
    margin-top: 9px;
    font-size: 13px;
    color: var(--muted);
  }}
  .flow-wrap {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: center;
    gap: 8px;
    background: #f8fafc;
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 18px 14px;
    margin: 14px 0 22px;
  }}
  .flow-node {{
    background: #fff;
    border: 1px solid #cbd5e1;
    border-radius: 10px;
    padding: 10px 12px;
    min-width: 145px;
    text-align: center;
    box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
  }}
  .flow-node strong {{
    display: block;
    font-size: 13px;
    color: var(--accent);
    margin-bottom: 3px;
  }}
  .flow-node span {{
    font-size: 12px;
    color: var(--muted);
  }}
  .flow-arrow {{
    font-size: 18px;
    color: #94a3b8;
    font-weight: 700;
  }}
  .faq-item {{
    background: #f8fafc;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
    margin-bottom: 12px;
  }}
  .faq-item strong {{
    display: block;
    margin-bottom: 4px;
    color: #0f172a;
  }}
  @media (max-width: 860px) {{
    .layout {{ grid-template-columns: 1fr; padding: 14px; }}
    .toc {{ position: static; }}
    .main {{ padding: 22px 18px; }}
  }}
  @media print {{
    body {{ background: #fff; }}
    .layout {{ display: block; padding: 0; max-width: none; }}
    .toc {{ display: none; }}
    .main {{ border: none; box-shadow: none; padding: 0; }}
    figure {{ page-break-inside: avoid; }}
    h2 {{ page-break-after: avoid; }}
  }}
</style>
</head>
<body>
<div class="layout">
  <aside class="toc">
    <div class="toc-title">目录导航 · v{__version__}</div>
    <a href="#sec1">一、核心功能与流程</a>
    <a href="#sec2">二、安装与首次启动</a>
    <a href="#sec3">三、主界面功能总览</a>
    <a href="#sec4">四、方向订阅与排除词</a>
    <a href="#sec5">五、指定顶刊追更</a>
    <a href="#sec6">六、顶部全网即搜</a>
    <a href="#sec7">七、中文摘要与 AI 速读</a>
    <a href="#sec8">八、5 套主题与缓存目录</a>
    <a href="#sec9">九、帮助、更新与作者</a>
    <a href="#sec10">十、常见问题 FAQ</a>
    <button class="print-btn" onclick="window.print()">🖨️ 打印 / 另存为 PDF</button>
  </aside>

  <main class="main">
    <header class="hero">
      <img src="{icon_uri}" alt="PaperPulse Icon" />
      <div>
        <h1>PaperPulse 使用说明书（v{__version__}）</h1>
        <p>轻量化 Windows 桌面最新文献追踪小组件 · 5 套磨砂主题 · 标题双语与摘要默认中文 · 离线 2.3 万刊分区 · AI 速读 · Zotero 导出</p>
        <div class="author-line">
          <strong>作者：</strong>王宇州、<a href="{AUTHOR_URL}" target="_blank" rel="noopener">杨世鑫</a>
          &nbsp;·&nbsp;
          <strong>开源仓库：</strong><a href="{REPO_URL}" target="_blank" rel="noopener">YangShiXin123/PaperPulse</a>
        </div>
        <div class="badges">
          <span class="badge">arXiv · OpenAlex · PubMed · Crossref · RSS</span>
          <span class="badge">5 套精选主题即时预览</span>
          <span class="badge">绿色便携（不占 C 盘）</span>
        </div>
      </div>
    </header>

    <section id="sec1">
      <h2>一、核心功能与检索流程</h2>
      <div class="flow-wrap">
        <div class="flow-node"><strong>1. 方向配置</strong><span>中文词 / 英文式 / 排除词<br/>ISSN / RSS</span></div>
        <div class="flow-arrow">→</div>
        <div class="flow-node"><strong>2. 五源并发抓取</strong><span>arXiv · OpenAlex · PubMed<br/>Crossref · RSS</span></div>
        <div class="flow-arrow">→</div>
        <div class="flow-node"><strong>3. 相关过滤与增强</strong><span>整词相关过滤 · 2.3万刊分区<br/>免 Key 中文标题</span></div>
        <div class="flow-arrow">→</div>
        <div class="flow-node"><strong>4. 本地存储</strong><span>安装目录/user_data<br/>SQLite 离线缓存</span></div>
        <div class="flow-arrow">→</div>
        <div class="flow-node"><strong>5. 桌面高效研读</strong><span>5套主题 · 默认中文摘要<br/>AI速读 · Zotero .bib</span></div>
      </div>
      <table>
        <thead><tr><th style="width: 28%">核心特性</th><th>功能说明</th></tr></thead>
        <tbody>
          <tr><td><strong>五大数据源 + 多选并集筛选</strong></td><td>同时覆盖预印本（arXiv）、综合库（OpenAlex）、生物医学（PubMed）、出版商期刊目录（Crossref）与通用 RSS；主界面支持多选任意数据源组合筛选。</td></tr>
          <tr><td><strong>双语标题 + 摘要默认中文（免 Key）</strong></td><td>卡片采用 <strong>中文在上、英文在下</strong> 排版；点击文献打开详情页时，<strong>摘要默认自动后台免费译为中文并缓存到本地</strong>，右上角可随时切回英文原文。</td></tr>
          <tr><td><strong>2.3 万刊离线指标库 + 顶刊/IF 排序</strong></td><td>内置 JCR 2025 影响因子与 Q1–Q4、2026 新锐分区与预警提示；主界面支持一键「仅顶刊」（JCR Q1 / 新锐 1 区）及「按影响因子」数值排序。</td></tr>
          <tr><td><strong>中文自动译英 + 英文候选词 + 排除词</strong></td><td>输入中英文关键词自动生成可编辑检索式，下方提供流式<strong>英文候选词标签</strong>（支持「🌐 联网补查」Wikidata 别名与 OpenAlex 学术词，勾选即双向同步），并可设「排除关键词」过滤同名噪声论文。</td></tr>
          <tr><td><strong>5 套精选主题 + 可视化即时预览</strong></td><td>内置极简浅色 / 护眼暖纸 / 暖橘奶油 / 森系青绿 / 深空夜幕 5 套主题，深浅自适应高对比度徽章，设置页点击卡片即刻预览全局效果。</td></tr>
          <tr><td><strong>绿色存储 + 一键静默升级</strong></td><td>数据默认保存在 <code>&lt;安装目录&gt;\\user_data\\paper_pulse.db</code>（不占 C 盘），支持热迁移目录与一键检测 GitHub 新版本无损覆盖升级。</td></tr>
        </tbody>
      </table>
    </section>

    <section id="sec2">
      <h2>二、安装与首次启动</h2>
      <ol>
        <li>双击安装包 <code>PaperPulse-Setup-{__version__}.exe</code>（无需安装 Python，免管理员权限）。</li>
        <li>若 Windows Defender 首次弹出「Windows 已保护你的电脑」，点击 <strong>「更多信息」→「仍要运行」</strong> 即可。</li>
        <li><strong>选择安装路径</strong>：默认优先选择非系统本地盘（如 <code>D:\\PaperPulse</code>），可点击「浏览」改至任意个人可写目录。</li>
        <li>按需勾选「创建桌面快捷方式」和「Windows 开机自动启动」，点击「立即安装」→「完成」即可启动。</li>
      </ol>
      <div class="callout warn">
        <strong>注意：</strong>请勿安装到需管理员权限的系统受保护目录（如 <code>C:\\Program Files</code>）。主界面支持四边四角 8 向自由调整大小，点击右上角 <code>—</code> 是最小化到托盘；彻底退出请<strong>右键托盘图标 →「退出 PaperPulse」</strong>（若窗口偏出屏幕可右键托盘选择「🔄 重置窗口大小与位置」）。
      </div>
    </section>

    <section id="sec3">
      <h2>三、主界面功能总览</h2>
      <figure class="narrow">
        <img src="{imgs['img1']}" alt="PaperPulse 主界面功能总览" />
        <figcaption>图 1：PaperPulse 桌面主界面（护眼暖纸主题 · 未读强调条 · 数据源多选 · 仅顶刊与按 IF 排序 · 深浅自适应徽章）</figcaption>
      </figure>
      <ul>
        <li><strong>顶部标题栏（按住拖动）</strong>：左侧显示小猫图标、名称与未读数徽章；右侧依次为 <strong>📌 贴壁 / 🪟 常规 / ⬆️ 置顶</strong>、<strong>⇄ 边缘自动隐藏</strong>、<strong>↻ 手动刷新</strong>（同步中变为 <code>⏳</code>）、<strong>⚙ 设置</strong> 与 <strong>— 隐藏到托盘</strong>。</li>
        <li><strong>研究方向标签栏</strong>：点击「全部 / ★ 收藏 / 自定义方向」切换视图；点击最右侧 <code>＋</code> 快速管理或新增订阅。</li>
        <li><strong>搜索与全网即搜栏</strong>：输入文字即时筛选本地缓存（覆盖中英文标题与摘要）；输入新关键词 / ISSN / RSS 按回车或点「全网搜」即时在线检索。</li>
        <li><strong>数据源多选与排序栏</strong>：第一行可<strong>同时勾选多个数据源</strong>（如 <code>OpenAlex + PubMed</code>）按并集过滤，全网搜亦会联动所选源；第二行提供 <strong>「仅未读」</strong>、<strong>「仅顶刊」</strong>（JCR Q1 / 新锐 1 区）、<strong>「最新发表 / 按影响因子 / 最高引用」</strong> 排序与一键 <strong>「✓ 全部已读」</strong>。</li>
        <li><strong>文献卡片</strong>：未读卡片左侧带有 3px 主题强调条；展示来源、日期、引用数、自适应 <code>IF / JCR / 新锐分区</code>、中文译名（上）与英文原标题（下）、期刊名及快捷按钮（<code>★ 收藏 / Bib / PDF / ↗ 原文</code>）。</li>
      </ul>
    </section>

    <section id="sec4">
      <h2>四、订阅研究方向、检索式与排除关键词</h2>
      <p>点击主界面右上角 <code>⚙</code> 或方向栏 <code>＋</code> 进入 <strong>「📚 方向订阅」</strong>：</p>
      <figure>
        <img src="{imgs['img3']}" alt="设置页 - 方向订阅" />
        <figcaption>图 2：方向订阅管理 —— 自动可编辑英文检索式、英文候选词与联网补查、排除关键词、五源组合与 ISSN/RSS</figcaption>
      </figure>
      <ul>
        <li><strong>关键词组合语法</strong>：<strong>空格 = AND</strong>（同时包含），<strong>顿号「、」或逗号「,」= OR</strong>（并列方向自动合并去重）。</li>
        <li><strong>中文自动译为英文检索式</strong>：输入中文后下方自动生成可编辑的英文检索式，点 <strong>「🔄 重译」</strong> 可清缓存重译。</li>
        <li><strong>英文候选词与「🌐 联网补查」</strong>：下方流式标签自动推荐干净的学术同义词与细分术语，点击勾选（<code>✓</code>）即双向同步至英文检索式；点 <strong>「🌐 联网补查」</strong> 可并发拉取 Wikidata 官方英文别名与 OpenAlex 学术关键词（自动去噪与单复数去重）。</li>
        <li><strong>排除关键词</strong>：支持中英文、逗号/顿号分隔（如 <code>encryption, handshake, parallel</code>），精准屏蔽同名异义的无关领域噪声论文。</li>
        <li><strong>单源抓取数微调</strong>：使用 <code>[ − ]</code> / <code>[ ＋ ]</code> 步进按钮（支持长按连续增减、直接输入数字或滚轮调节，范围 3–40 篇/源）。</li>
      </ul>
      <div class="callout">
        <strong>后台同步提示：</strong>新增或修改方向并点击「保存并应用」后，程序会在后台清理该方向旧未收藏缓存并重新抓取（约 5–15 秒，期间显示 <code>⏳ 正在后台检索...</code>），完成后自动呈现。
      </div>
    </section>

    <section id="sec5">
      <h2>五、追踪指定顶刊（离线 ISSN 库与多选预设）</h2>
      <h3>方式 1：点击「🔍 查期刊ISSN」离线检索（支持期刊简写）</h3>
      <figure>
        <img src="{imgs['img4']}" alt="离线 2.3 万刊 ISSN 搜索" />
        <figcaption>图 3：离线 2.3 万刊库支持全称、常用简写（TMI / MedIA / JBO / Nat Biomed Eng 等）与 ISSN 秒搜</figcaption>
      </figure>
      <h3>方式 2：点击「⭐ 顶刊预设」多选一键导入</h3>
      <figure>
        <img src="{imgs['img5']}" alt="常用顶刊多选预设" />
        <figcaption>图 4：多选一键勾选 Nature / IEEE 官方直连 RSS 以及 Optica / SPIE / Elsevier 的 Crossref ISSN 追更</figcaption>
      </figure>
      <div class="callout">
        <strong>进阶用法 — 只看「某本杂志」上「某个方向」的最新论文：</strong><br/>
        ① 在「检索关键词」填写方向（如 <code>虚拟染色</code>）；② 在「追更期刊 ISSN」填入目标期刊 ISSN（如 <code>0278-0062</code> 代表 <em>IEEE TMI</em>）；③ 数据源<strong>仅勾选 <code>Crossref（支持期刊 ISSN）</code></strong>。若将关键词留空，则追踪该期刊全部最新目录。
      </div>
    </section>

    <section id="sec6">
      <h2>六、顶部「全网搜」快捷指令</h2>
      <p>无需打开设置，在主界面顶部搜索框直接输入以下格式并按 <strong>回车 / 点击「全网搜」</strong>，满意后可点击结果横幅右侧 <strong>「＋ 订阅此方向」</strong> 一键加入长期追踪：</p>
      <table>
        <thead><tr><th style="width: 38%">输入内容示例</th><th>自动识别行为</th></tr></thead>
        <tbody>
          <tr><td><code>磁粒子成像、虚拟染色</code> 或 <code>foundation model</code></td><td>按中英文全网即时检索（与当前多选数据源联动），横幅同步展示英文译词</td></tr>
          <tr><td><code>0278-0062</code>（直接贴入 8 位 ISSN）</td><td>立即通过 Crossref 拉取该期刊最新发表文章目录</td></tr>
          <tr><td><code>https://www.nature.com/nature.rss</code></td><td>立即解析并预览该 RSS / Atom 源最新文章（兼容 WoS 检索式 RSS）</td></tr>
        </tbody>
      </table>
    </section>

    <section id="sec7">
      <h2>七、文献详情、默认中文摘要与 AI 速读</h2>
      <figure class="narrow">
        <img src="{imgs['img2']}" alt="文献详情与默认中文摘要及 AI 速读面板" />
        <figcaption>图 5：侧边悬浮详情面板 —— 中文摘要置顶（打开自动免 Key 翻译缓存），AI 结构化速读位于下方</figcaption>
      </figure>
      <ul>
        <li><strong>默认自动显示中文摘要</strong>：打开任意英文文献，上方摘要区会自动后台免费译为中文并缓存到本地（连点多篇自动排队不漏翻），点右上角 <strong>「查看英文」/「🌐 查看中文」</strong> 可随时对照原文，点 <strong>「预览 BibTeX」</strong> 可查看引用代码。</li>
        <li><strong>Zotero 一键联动</strong>：快捷栏支持直达原文、PDF、复制标准 BibTeX 直接导入 Zotero / EndNote / JabRef，以及星标收藏与已读管理。</li>
        <li><strong>AI 深度速读</strong>：在下方点击 <strong>「生成速读」</strong> 自动提炼中文标题、一句话总结、核心创新点与适用场景并永久缓存本地。</li>
      </ul>
      <figure>
        <img src="{imgs['img7']}" alt="设置页 - AI 摘要配置" />
        <figcaption>图 6：AI 摘要配置 —— 内置 DeepSeek / OpenAI / 硅基流动 / 阿里云百炼 / 本地 Ollama 预设与连通测试</figcaption>
      </figure>
    </section>

    <section id="sec8">
      <h2>八、5 套精选主题、桌面模式与缓存目录管理</h2>
      <figure>
        <img src="{imgs['img8']}" alt="PaperPulse 5 套精选主题实景对比" />
        <figcaption>图 7：5 套精选主题实景对比（极简浅色 / 护眼暖纸 / 暖橘奶油 / 森系青绿 / 深空夜幕）</figcaption>
      </figure>
      <figure>
        <img src="{imgs['img6']}" alt="设置页 - 5 套可视化主题卡片与缓存目录" />
        <figcaption>图 8：桌面与刷新设置 —— 5 张可视化主题预览卡片（点击实时预览）、透明度滑块、双语开关与缓存目录热迁移</figcaption>
      </figure>
      <ul>
        <li><strong>可视化主题卡片实时预览</strong>：点击任意主题卡片或拖动 40%–100% 透明度滑块，设置窗、主界面与详情页会即时联动预览；点「保存并应用」正式生效，点「取消」无损还原。</li>
        <li><strong>缓存目录管理（不占 C 盘）</strong>：默认存放在 <code>&lt;安装目录&gt;\\user_data</code>；点击 <strong>「📂 打开目录」</strong> 快速定位备份 <code>paper_pulse.db</code>，点击 <strong>「📁 修改目录」</strong> 可在线安全热迁移至其他磁盘。</li>
        <li><strong>维护工具</strong>：支持一键「📤 导出收藏为 .bib (Zotero)」及「🗑️ 清空未收藏文献缓存」（收藏与订阅永久保留）。</li>
      </ul>
    </section>

    <section id="sec9">
      <h2>九、帮助中心、一键在线升级与作者信息</h2>
      <figure>
        <img src="{imgs['img9']}" alt="设置页 - 帮助与关于" />
        <figcaption>图 9：设置 → 帮助与关于 —— 离线图文说明书、一键检查与覆盖升级、问题反馈与作者致谢</figcaption>
      </figure>
      <ul>
        <li><strong>📖 打开使用说明书（图文版）</strong>：一键在浏览器打开随软件内置的离线图文说明书，支持无网阅读与打印导出 PDF。</li>
        <li><strong>⬆️ 检查更新</strong>：自动检测 GitHub Releases 新版本（支持代理失败自动直连兜底与断点续传），一键下载并静默覆盖升级，原有订阅、收藏与本地缓存 100% 保留。</li>
        <li><strong>作者信息</strong>：王宇州、<a href="{AUTHOR_URL}" target="_blank" rel="noopener">杨世鑫</a> · 开源仓库：<a href="{REPO_URL}" target="_blank" rel="noopener">YangShiXin123/PaperPulse</a>（MIT License）。</li>
      </ul>
    </section>

    <section id="sec10">
      <h2>十、常见问题（FAQ）</h2>
      <div class="faq-item">
        <strong>Q1：刚新增完方向点进去发现是空的？</strong>
        新增方向后会在后台并发抓取并翻译标题（约 5–15 秒），页面会显示 <code>⏳ 正在后台检索...</code>，稍等片刻即自动刷新呈现。
      </div>
      <div class="faq-item">
        <strong>Q2：抓取结果里混入了同缩写但不同领域的文献（如 MPI 混入并行计算）？</strong>
        在「⚙ 设置 → 方向订阅 → 排除关键词」中填写干扰词（如 <code>parallel, message passing, cluster</code>），保存后会自动清理旧未收藏缓存并重新精准抓取。
      </div>
      <div class="faq-item">
        <strong>Q3：点开文献时中文摘要需要等一两秒吗？</strong>
        首次打开英文文献会自动在后台免费翻译（约 1–2 秒）并永久缓存到本地数据库，之后再次查阅同一篇文献会秒开直接显示中文。
      </div>
      <div class="faq-item">
        <strong>Q4：同步完之后最上面还是旧论文，没看到刚发的新文章？</strong>
        请检查主界面排序下拉框是否切到了「最高引用」或「按影响因子」，切回 <strong>「最新发表」</strong> 即可按发表日期倒序浏览。
      </div>
      <div class="faq-item">
        <strong>Q5：换电脑迁移数据或卸载重装会丢收藏吗？</strong>
        在「⚙ 设置 → 桌面与刷新 → 缓存目录」点击「📂 打开目录」复制 <code>paper_pulse.db</code> 到新电脑的 <code>user_data\\</code> 即可完整恢复；卸载向导也会专门询问是否删除 <code>user_data</code>，选择「否」即可保留全部个人数据。
      </div>
    </section>
  </main>
</div>
</body>
</html>
"""
    out_html = DOCS_DIR / "PaperPulse使用说明书.html"
    out_html.write_text(html, encoding="utf-8")
    print(f"Generated {out_html} ({out_html.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
