"""Build a single-file, offline-ready, print-friendly HTML illustrated manual for PaperPulse."""

from __future__ import annotations

import base64
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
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
            ],
            start=1,
        )
    }

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>PaperPulse 使用说明书（图文版）</title>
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
    box-shadow: 0 12px 32px rgba(15, 23, 42, 0.16);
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
    <div class="toc-title">目录导航</div>
    <a href="#sec1">一、核心功能与流程</a>
    <a href="#sec2">二、安装与首次启动</a>
    <a href="#sec3">三、主界面功能总览</a>
    <a href="#sec4">四、方向订阅与检索式</a>
    <a href="#sec5">五、指定顶刊追更</a>
    <a href="#sec6">六、顶部全网即搜</a>
    <a href="#sec7">七、详情、AI 速读与 Zotero</a>
    <a href="#sec8">八、桌面模式与缓存目录</a>
    <a href="#sec9">九、常见问题 FAQ</a>
    <button class="print-btn" onclick="window.print()">🖨️ 打印 / 另存为 PDF</button>
  </aside>

  <main class="main">
    <header class="hero">
      <img src="{icon_uri}" alt="PaperPulse Icon" />
      <div>
        <h1>PaperPulse 使用说明书</h1>
        <p>轻量化 Windows 桌面最新文献追踪小组件 · 中英双语 · 离线 2.3 万刊 IF/JCR/新锐分区 · AI 速读 · Zotero 导出</p>
        <div class="badges">
          <span class="badge">arXiv · OpenAlex · PubMed · Crossref · RSS</span>
          <span class="badge">绿色便携（不占 C 盘）</span>
          <span class="badge">免 Python 开箱即用</span>
        </div>
      </div>
    </header>

    <section id="sec1">
      <h2>一、核心功能与检索流程</h2>
      <div class="flow-wrap">
        <div class="flow-node"><strong>1. 方向配置</strong><span>中文词 / 英文式 / ISSN / RSS</span></div>
        <div class="flow-arrow">→</div>
        <div class="flow-node"><strong>2. 五源并发抓取</strong><span>arXiv · OpenAlex · PubMed<br/>Crossref · RSS</span></div>
        <div class="flow-arrow">→</div>
        <div class="flow-node"><strong>3. 去重与增强</strong><span>2.3万刊 IF·JCR·新锐分区<br/>免 Key 中文标题</span></div>
        <div class="flow-arrow">→</div>
        <div class="flow-node"><strong>4. 本地存储</strong><span>安装目录/user_data<br/>SQLite 离线缓存</span></div>
        <div class="flow-arrow">→</div>
        <div class="flow-node"><strong>5. 桌面高效研读</strong><span>AI 速读 · 收藏 · Zotero .bib</span></div>
      </div>
      <table>
        <thead><tr><th style="width: 28%">核心特性</th><th>功能说明</th></tr></thead>
        <tbody>
          <tr><td><strong>五大数据源并发聚合</strong></td><td>同时覆盖预印本（arXiv）、综合学术库（OpenAlex）、生物医学（PubMed）、官方期刊目录（Crossref）与 Nature/IEEE/WoS 通用 RSS。</td></tr>
          <tr><td><strong>中英双语标题（免 Key）</strong></td><td>自动将英文标题译为中文并缓存到本地；卡片采用 <strong>中文在上、英文在下</strong> 排版，并支持直接用中文筛选本地文献。</td></tr>
          <tr><td><strong>离线 2.3 万刊指标库</strong></td><td>内置 JCR 2025 IF 与 Q1–Q4 分区、2026 新锐分区与预警提示，仅对正式期刊标注（预印本不误标），支持按期刊简写查 ISSN。</td></tr>
          <tr><td><strong>中文关键词自动译英且可改</strong></td><td>输入中文关键词自动生成英文检索式，并可在设置页手动微调或补充缩写（如 <code>TLS</code>、<code>mIHC</code>）。</td></tr>
          <tr><td><strong>Windows 桌面深度融合</strong></td><td>支持贴壁底层 / 常规悬浮 / 始终置顶、深浅毛玻璃主题、不透明度调节、边缘吸附自动隐藏、系统托盘常驻与开机自启。</td></tr>
          <tr><td><strong>绿色存储（不占 C 盘）</strong></td><td>安装时自由选择安装路径，所有数据与缓存默认存于 <code>&lt;安装路径&gt;\\user_data\\paper_pulse.db</code>，支持一键打开或热迁移目录。</td></tr>
        </tbody>
      </table>
    </section>

    <section id="sec2">
      <h2>二、安装与首次启动</h2>
      <ol>
        <li>双击安装包 <code>PaperPulse-Setup-1.0.0.exe</code>（无需安装 Python，免管理员权限）。</li>
        <li>若 Windows Defender 首次弹出「Windows 已保护你的电脑」，点击 <strong>「更多信息」→「仍要运行」</strong> 即可。</li>
        <li><strong>选择安装路径</strong>：默认优先选择非系统本地盘（如 <code>D:\\PaperPulse</code>），可点击「浏览」改至任意个人可写文件夹。</li>
        <li>按需勾选「创建桌面快捷方式」和「Windows 开机自动启动」，点击「立即安装」→「完成」即可启动。</li>
      </ol>
      <div class="callout warn">
        <strong>注意：</strong>安装路径请勿选择需要管理员权限的系统受保护目录（如 <code>C:\\Program Files</code>），以确保本地 <code>user_data</code> 缓存库正常读写。点击主界面右上角 <code>—</code> 是最小化到右下角托盘继续运行；彻底退出请<strong>右键托盘图标 →「退出 PaperPulse」</strong>。
      </div>
    </section>

    <section id="sec3">
      <h2>三、主界面功能总览</h2>
      <figure class="narrow">
        <img src="{imgs['img1']}" alt="PaperPulse 主界面功能总览" />
        <figcaption>图 1：PaperPulse 桌面主界面（GoldenKitten 图标、双语文献卡片、IF / JCR / 新锐分区徽章与快捷操作）</figcaption>
      </figure>
      <ul>
        <li><strong>顶部标题栏（按住拖动）</strong>：左侧显示图标、名称与未读数徽章；右侧依次为 <strong>📌 贴壁 / 🪟 常规 / ⬆️ 置顶</strong> 层级切换、<strong>⇄ 边缘自动隐藏</strong>、<strong>↻ 手动刷新</strong>（同步中变为 <code>⏳</code>）、<strong>⚙ 设置</strong> 与 <strong>— 隐藏到托盘</strong>。</li>
        <li><strong>研究方向标签栏</strong>：点击「全部 / ★ 收藏 / 自定义方向」切换视图；点击最右侧 <code>+</code> 快速新建方向。</li>
        <li><strong>搜索与全网即搜栏</strong>：输入文字即时筛选本地缓存；输入新关键词 / ISSN / RSS 链接按回车或点「全网搜」可在线检索。</li>
        <li><strong>数据源与排序栏</strong>：支持按来源过滤、勾选「仅未读」、切换「最新发表 / 最高引用」以及一键「✓ 全部已读」。</li>
        <li><strong>文献卡片</strong>：显示来源、日期、引用数、<code>IF / JCR / 新锐分区</code>、中文译名（上）与英文原标题（下）、期刊名，以及右上角 <code>★ 收藏 / Bib / PDF / ↗ 原文</code> 快捷按钮。</li>
        <li><strong>底部栏</strong>：展示同步时间与篇数统计，右侧提供一键「导出 .bib」及窗口缩放手柄。</li>
      </ul>
    </section>

    <section id="sec4">
      <h2>四、订阅研究方向与中英文检索式</h2>
      <p>点击主界面右上角 <code>⚙</code> 或方向栏 <code>+</code> 进入 <strong>「📚 方向订阅」</strong>：</p>
      <figure>
        <img src="{imgs['img3']}" alt="设置页 - 方向订阅" />
        <figcaption>图 2：方向订阅管理 —— 中文关键词自动生成可编辑的「英文检索式」，支持五源组合、ISSN 追更与 RSS</figcaption>
      </figure>
      <h3>1. 关键词组合语法</h3>
      <ul>
        <li><strong>空格 = 同时包含（AND）</strong>：例如 <code>deep learning pathology</code> 检索同时命中两个概念的论文。</li>
        <li><strong>顿号「、」或逗号「,」= 并列方向（OR）</strong>：例如 <code>三级淋巴结构、多重免疫组织化学</code> 会分别检索并自动合并去重。</li>
      </ul>
      <h3>2. 自动译为英文检索式（支持随时手动微调）</h3>
      <ul>
        <li>输入中文关键词时，下方 <strong>「英文检索式」</strong> 会自动翻译展示（内置医学影像/病理/AI 专业术语库，其余词条后台自动翻译）。</li>
        <li>可直接在「英文检索式」框中修改或补充专业缩写（例如补充 <code>TLS</code>、<code>mIHC</code>），抓取时将优先采用你的自定义英文式；点右侧 <strong>「🔄 重译」</strong> 可随时重新按中文自动翻译。</li>
      </ul>
      <div class="callout">
        <strong>后台同步提示：</strong>新增或修改方向并点击「保存并应用」后，软件会在后台自动清理该方向旧的未收藏缓存并重新检索（约 5–15 秒）。期间空白页面会显示 <code>⏳ 正在后台检索...</code>，完成后自动刷新展示。
      </div>
    </section>

    <section id="sec5">
      <h2>五、追踪指定顶刊（离线 ISSN 库与多选预设）</h2>
      <h3>方式 1：点击「🔍 查期刊ISSN」离线检索（支持期刊简写）</h3>
      <figure>
        <img src="{imgs['img4']}" alt="离线 2.3 万刊 ISSN 搜索" />
        <figcaption>图 3：离线 2.3 万刊库支持全称、简写（如 TMI / MedIA / JBO / Nat Biomed Eng）与 ISSN 秒搜</figcaption>
      </figure>
      <h3>方式 2：点击「⭐ 顶刊预设」多选一键添加</h3>
      <figure>
        <img src="{imgs['img5']}" alt="常用顶刊多选预设" />
        <figcaption>图 4：支持多选勾选 Nature / IEEE 官方直连 RSS 以及 Optica / SPIE / Elsevier 的 Crossref ISSN 追更</figcaption>
      </figure>
      <div class="callout">
        <strong>进阶用法 — 只看「某本杂志」上「某个方向」的最新论文：</strong><br/>
        ① 在「检索关键词」填写你的研究方向（如 <code>虚拟染色</code>）；② 在「追更期刊 ISSN」填入目标期刊 ISSN（如 <code>0278-0062</code> 代表 <em>IEEE TMI</em>）；③ 数据源<strong>仅勾选 <code>Crossref（支持期刊 ISSN）</code></strong>。若将关键词留空，则追踪该期刊的全部最新发表目录。
      </div>
    </section>

    <section id="sec6">
      <h2>六、顶部「全网搜」快捷指令</h2>
      <p>无需打开设置，在主界面顶部搜索框直接输入以下任意格式，按 <strong>回车</strong> 或点击 <strong>「全网搜」</strong> 即可即时拉取预览，并可点击横幅右侧 <strong>「＋ 订阅该方向」</strong> 一键加入长期追踪：</p>
      <table>
        <thead><tr><th style="width: 38%">输入内容示例</th><th>自动识别行为</th></tr></thead>
        <tbody>
          <tr><td><code>光声成像、虚拟染色</code> 或 <code>foundation model</code></td><td>立即按中英文检索全网最新文献，横幅同步显示自动翻译的英文检索词</td></tr>
          <tr><td><code>0278-0062</code>（直接贴入 8 位 ISSN）</td><td>立即通过 Crossref 拉取该期刊最新文章目录</td></tr>
          <tr><td><code>https://www.nature.com/nature.rss</code></td><td>立即解析并预览该 RSS / Atom 链接最新文章（兼容 WoS 检索式 RSS）</td></tr>
        </tbody>
      </table>
    </section>

    <section id="sec7">
      <h2>七、文献详情、AI 中文速读与 Zotero 联动</h2>
      <figure class="narrow">
        <img src="{imgs['img2']}" alt="文献详情与 AI 速读面板" />
        <figcaption>图 5：侧边悬浮详情面板 —— 展示中英双语标题、期刊分区、英文摘要、AI 结构化中文速读与 BibTeX</figcaption>
      </figure>
      <ul>
        <li>点击任意文献卡片弹出详情窗（按 <code>Esc</code> 或点 <code>✕</code> 关闭），可一键打开原文、PDF、复制标准 BibTeX 直接粘贴导入 <strong>Zotero / EndNote / JabRef</strong>。</li>
        <li>点击 <strong>「✨ 生成速读」</strong> 自动提炼中文标题、一句话总结、核心创新点与适用场景，并永久缓存到本地数据库，后续秒开不重复消耗额度。</li>
      </ul>
      <figure>
        <img src="{imgs['img7']}" alt="设置页 - AI 摘要配置" />
        <figcaption>图 6：AI 摘要配置 —— 内置 DeepSeek / OpenAI / 硅基流动 / 阿里云百炼 / 本地 Ollama 预设与连通测试</figcaption>
      </figure>
    </section>

    <section id="sec8">
      <h2>八、桌面外观、贴壁模式与缓存目录管理</h2>
      <figure>
        <img src="{imgs['img6']}" alt="设置页 - 桌面与刷新与缓存目录" />
        <figcaption>图 7：桌面层级、毛玻璃透明度、双语开关、EasyScholar Key 与「打开 / 修改缓存目录」热迁移</figcaption>
      </figure>
      <ul>
        <li><strong>贴壁底层模式</strong>：固定在桌面壁纸上层，不抢输入焦点、不遮挡日常窗口；配合 40%–100% 透明度与深浅双主题自然融入桌面。</li>
        <li><strong>缓存目录管理（不占 C 盘）</strong>：默认存放在 <code>&lt;安装目录&gt;\\user_data</code>；点击 <strong>「📂 打开目录」</strong> 直接定位数据库文件，点击 <strong>「📁 修改目录」</strong> 可无缝热迁移至任意新磁盘（若新目录已有旧缓存，支持选择「迁移并覆盖」或「直接加载已有缓存」）。</li>
        <li><strong>维护工具</strong>：支持一键「📤 导出收藏为 .bib」以及「🗑️ 清空未收藏文献缓存」（收藏论文与订阅配置永久保留）。</li>
      </ul>
    </section>

    <section id="sec9">
      <h2>九、常见问题（FAQ）</h2>
      <div class="faq-item">
        <strong>Q1：刚新增完方向点进去发现是空的？</strong>
        新增方向后会在后台并发抓取并翻译标题（约 5–15 秒），页面会显示 <code>⏳ 正在后台检索...</code>，稍等片刻即自动刷新。如长时间无结果，可检查「英文检索式」是否过长或过于生僻，精简后保存即可。
      </div>
      <div class="faq-item">
        <strong>Q2：同步完之后最上面还是旧论文，没看到刚发的新文章？</strong>
        检查筛选栏排序下拉框是否被切到了 <strong>「最高引用」</strong>（新发表论文引用数通常为 0），切回 <strong>「最新发表」</strong> 即可按发表日期倒序排列。
      </div>
      <div class="faq-item">
        <strong>Q3：换新电脑时怎么带走我的订阅、收藏和 AI 笔记？</strong>
        在「⚙ 设置 → 桌面与刷新 → 缓存目录」点击「📂 打开目录」，把 <code>paper_pulse.db</code> 复制到新电脑安装目录的 <code>user_data\\</code> 下即可完整恢复。
      </div>
      <div class="faq-item">
        <strong>Q4：卸载软件会误删我的收藏吗？</strong>
        卸载向导在移除程序后会弹窗询问是否同时删除 <code>user_data</code>，选择「否」即可保留全部收藏与订阅配置。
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
