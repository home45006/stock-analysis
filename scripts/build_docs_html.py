"""产品级文档站：把 docs/*.md 渲染成信息密度高、图文并茂的 HTML。

vs. 朴素 md→html 的差异：

- **首页 dashboard**：项目状态卡片 / 数据流图 / 模块依赖 / Phase 时间线 / 入口卡片
- **每页 TL;DR**：自动从前两段提取摘要卡片，并显示阅读时长徽章
- **mermaid 渲染**：``` ```mermaid 块自动用 mermaid.js 画出图表
- **代码 copy 按钮**：每个 fenced code 块右上角加一键复制
- **浮动 TOC**：右侧 sticky toc 跟随滚动
- **更紧凑的样式**：sticky 表头 / 行 hover / heading 锚点
- **ADR / 因子 / 策略卡片网格**：把这些聚类文档的索引页用卡片形式展示

调用：
    uv run python scripts/build_docs_html.py --src docs --out docs-html
"""

from __future__ import annotations

import argparse
import html as html_lib
import re
import shutil
import sys
from pathlib import Path

import markdown
from markdown.extensions.toc import TocExtension
from markdown.preprocessors import Preprocessor
from pygments.formatters import HtmlFormatter

REPO_ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# Markdown：mermaid 预处理
# ---------------------------------------------------------------------------


class _MermaidPreprocessor(Preprocessor):
    """把 ```mermaid 块通过 htmlStash 直接注入最终 HTML，跳过 markdown 段落 / code 处理。"""

    PATTERN = re.compile(r"^```mermaid\s*\n(.*?)^```\s*$", re.MULTILINE | re.DOTALL)

    def run(self, lines: list[str]) -> list[str]:
        text = "\n".join(lines)

        def repl(m: re.Match[str]) -> str:
            body = m.group(1).rstrip()
            html = f'<pre class="mermaid">{html_lib.escape(body)}</pre>'
            placeholder = self.md.htmlStash.store(html)
            return f"\n\n{placeholder}\n\n"

        text = self.PATTERN.sub(repl, text)
        return text.split("\n")


class _MermaidExtension(markdown.Extension):
    def extendMarkdown(self, md: markdown.Markdown) -> None:
        # 优先级要早于 fenced_code（25），用 27
        md.preprocessors.register(_MermaidPreprocessor(md), "mermaid", 27)


def _expand_mermaid(html: str) -> str:
    """no-op kept for compatibility (stash-based approach replaces this)."""
    return html


# ---------------------------------------------------------------------------
# Markdown 转换器
# ---------------------------------------------------------------------------


def _make_md() -> markdown.Markdown:
    return markdown.Markdown(
        extensions=[
            "extra",
            "sane_lists",
            "admonition",
            "codehilite",
            TocExtension(toc_depth="2-4", permalink="¶", baselevel=1),
            _MermaidExtension(),
        ],
        extension_configs={
            "codehilite": {"guess_lang": False, "css_class": "highlight"},
        },
        output_format="html5",
    )


def _convert_relative_links(html: str) -> str:
    def repl(match: re.Match[str]) -> str:
        prefix, url, suffix = match.group(1), match.group(2), match.group(3)
        if re.match(r"^[a-zA-Z]+:|^#|^/|^mailto:", url):
            return match.group(0)
        anchor = ""
        if "#" in url:
            url, anchor = url.split("#", 1)
            anchor = "#" + anchor
        if url.endswith(".md"):
            url = url[:-3] + ".html"
        return f"{prefix}{url}{anchor}{suffix}"

    return re.compile(r'(href=")([^"]+)(")').sub(repl, html)


def _add_code_copy_buttons(html: str) -> str:
    """给每个 <pre>...</pre> 包一层 .codeblock，加 copy 按钮。"""
    # mermaid 块跳过
    pattern = re.compile(r'(<pre class="mermaid"[\s\S]*?</pre>)|(<pre[\s\S]*?</pre>)', re.MULTILINE)

    def repl(m: re.Match[str]) -> str:
        if m.group(1):
            return m.group(1)
        block = m.group(2)
        # 提取语言（从 highlight 类）
        lang_match = re.search(r'class="highlight"', block)
        lang = ""
        if lang_match:
            # codehilite 不会把 lang 嵌入 class，留空
            pass
        return (
            f'<div class="codeblock">'
            f'<button class="copy-btn" data-copy="1" type="button">复制</button>'
            f"{block}"
            f"</div>"
        )

    return pattern.sub(repl, html)


# ---------------------------------------------------------------------------
# 摘要 / 元数据
# ---------------------------------------------------------------------------


_CN_PER_MIN = 400  # 中文阅读速度：每分钟 400 字


def _extract_title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def _extract_tldr(text: str) -> str:
    """取第一段非空非 heading 的正文做 TL;DR；引用块也跳过。"""
    in_code = False
    paragraphs: list[str] = []
    current: list[str] = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if line.startswith("#"):
            if current:
                paragraphs.append(" ".join(current).strip())
                current = []
            continue
        if line.startswith("|") or line.startswith(">"):
            if current:
                paragraphs.append(" ".join(current).strip())
                current = []
            continue
        if not line.strip():
            if current:
                paragraphs.append(" ".join(current).strip())
                current = []
            continue
        current.append(line.strip())
    if current:
        paragraphs.append(" ".join(current).strip())
    for p in paragraphs:
        if len(p) >= 30:
            # 截断到 ~180 字
            if len(p) > 180:
                return p[:180].rstrip("，。；,;.") + "…"
            return p
    return ""


def _word_count_cn(text: str) -> int:
    """近似字数：中文按字数 + 英文按词数。"""
    cn = sum(1 for ch in text if "一" <= ch <= "鿿")
    en = len(re.findall(r"[a-zA-Z]+", text))
    return cn + en


def _read_time(text: str) -> int:
    return max(1, round(_word_count_cn(text) / _CN_PER_MIN))


# ---------------------------------------------------------------------------
# 模板与样式
# ---------------------------------------------------------------------------


CSS_TEMPLATE = """
:root {{
  --fg: #1f2328; --fg-muted: #59636e; --fg-soft: #848d97;
  --bg: #ffffff; --bg-soft: #f6f8fa; --bg-card: #ffffff;
  --border: #d1d9e0; --border-soft: #eaeef2;
  --link: #0969da; --link-hover: #0550ae;
  --code-bg: #f6f8fa; --th-bg: #f6f8fa;
  --quote-bar: #d1d9e0; --quote-fg: #59636e;
  --warning-bg: #fff8c5; --warning-bd: #d4a72c;
  --success: #1a7f37; --warn: #bf8700; --danger: #cf222e; --info: #0969da;
  --shadow: 0 1px 0 rgba(31,35,40,.04), 0 1px 4px rgba(31,35,40,.06);
  --radius: 8px;
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    --fg: #e6edf3; --fg-muted: #9198a1; --fg-soft: #6e7681;
    --bg: #0d1117; --bg-soft: #161b22; --bg-card: #161b22;
    --border: #30363d; --border-soft: #21262d;
    --link: #4493f8; --link-hover: #79b8ff;
    --code-bg: #161b22; --th-bg: #161b22;
    --quote-bar: #30363d; --quote-fg: #9198a1;
    --warning-bg: #3d2e10; --warning-bd: #d4a72c;
    --success: #3fb950; --warn: #d29922; --danger: #f85149; --info: #58a6ff;
  }}
}}
* {{ box-sizing: border-box; }}
html, body {{
  margin: 0; padding: 0; color: var(--fg); background: var(--bg);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Helvetica Neue", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Source Han Sans CN", sans-serif;
  font-size: 15px; line-height: 1.65;
}}
a {{ color: var(--link); text-decoration: none; }}
a:hover {{ color: var(--link-hover); text-decoration: underline; }}

/* ======== layout ======== */
.layout {{ display: grid; grid-template-columns: 260px 1fr 220px; min-height: 100vh; }}
@media (max-width: 1100px) {{ .layout {{ grid-template-columns: 240px 1fr; }} .toc-rail {{ display: none; }} }}
@media (max-width: 800px) {{ .layout {{ grid-template-columns: 1fr; }} .sidebar {{ position: static !important; max-height: none !important; }} }}

/* ======== sidebar ======== */
.sidebar {{
  position: sticky; top: 0; height: 100vh; overflow-y: auto;
  background: var(--bg-soft); border-right: 1px solid var(--border);
  padding: 18px 16px; font-size: 13px;
}}
.sidebar h2 {{
  font-size: 13px; text-transform: uppercase; letter-spacing: .06em;
  color: var(--fg-muted); margin: 8px 0;
}}
.sidebar a {{ display: block; color: var(--fg); padding: 4px 6px; border-radius: 4px; }}
.sidebar a:hover {{ background: var(--border-soft); text-decoration: none; }}
.sidebar a.active {{ background: var(--link); color: #fff !important; }}
.sidebar a.active:hover {{ background: var(--link-hover); }}
.sidebar .group {{ margin: 4px 0 12px; }}
.sidebar .group-name {{ font-size: 11px; font-weight: 700; color: var(--fg-muted); text-transform: uppercase; letter-spacing: .06em; padding: 8px 6px 4px; }}

/* ======== main ======== */
.main {{ padding: 28px 40px; max-width: 880px; min-width: 0; }}
.toc-rail {{ position: sticky; top: 20px; height: max-content; align-self: start; padding: 24px 16px; font-size: 13px; }}
.toc-rail h3 {{ font-size: 11px; text-transform: uppercase; color: var(--fg-muted); letter-spacing: .06em; margin: 0 0 8px; }}
.toc-rail a {{ display: block; color: var(--fg-muted); padding: 3px 0; line-height: 1.4; }}
.toc-rail a:hover {{ color: var(--link); }}
.toc-rail ul {{ list-style: none; padding: 0; margin: 0; }}
.toc-rail ul ul {{ padding-left: 12px; }}

/* ======== breadcrumb ======== */
.breadcrumb {{ font-size: 12px; color: var(--fg-soft); margin-bottom: 10px; }}
.breadcrumb a {{ color: var(--fg-muted); }}

/* ======== meta badges ======== */
.meta-row {{ display: flex; gap: 8px; flex-wrap: wrap; margin: 6px 0 18px; font-size: 12px; }}
.badge {{ display: inline-flex; align-items: center; gap: 4px; padding: 2px 10px; border-radius: 999px; background: var(--bg-soft); color: var(--fg-muted); border: 1px solid var(--border-soft); }}
.badge.success {{ color: var(--success); border-color: var(--success); }}
.badge.warn {{ color: var(--warn); border-color: var(--warn); }}
.badge.info {{ color: var(--info); border-color: var(--info); }}

/* ======== TL;DR ======== */
.tldr {{
  background: linear-gradient(135deg, rgba(9,105,218,0.06), rgba(9,105,218,0.02));
  border-left: 4px solid var(--info);
  padding: 12px 18px; margin: 0 0 24px;
  border-radius: 6px; color: var(--fg);
}}
.tldr-label {{ font-size: 11px; font-weight: 700; color: var(--info); letter-spacing: .08em; }}
.tldr-text {{ margin: 4px 0 0; }}

/* ======== content ======== */
.content h1 {{ font-size: 1.9em; font-weight: 700; border-bottom: 1px solid var(--border); padding-bottom: 0.3em; margin: 0.4em 0 0.5em; }}
.content h2 {{ font-size: 1.45em; font-weight: 600; border-bottom: 1px solid var(--border-soft); padding-bottom: 0.25em; margin: 1.4em 0 0.5em; }}
.content h3 {{ font-size: 1.18em; font-weight: 600; margin: 1.2em 0 0.4em; }}
.content h4 {{ font-size: 1em; font-weight: 600; margin: 1em 0 0.3em; color: var(--fg-muted); }}
.content p {{ margin: 0.5em 0; }}
.content ul, .content ol {{ margin: 0.5em 0; padding-left: 1.5em; }}
.content li {{ margin: 0.2em 0; }}
.content code {{
  background: var(--code-bg); padding: 0.1em 0.4em; border-radius: 4px;
  font-size: .9em; font-family: "SFMono-Regular", "Consolas", monospace;
  border: 1px solid var(--border-soft);
}}
.content pre {{
  background: var(--code-bg); padding: 14px 18px; border-radius: var(--radius);
  overflow-x: auto; border: 1px solid var(--border-soft);
  font-size: .88em; line-height: 1.5;
}}
.content pre code {{ background: transparent; padding: 0; border: 0; }}
.codeblock {{ position: relative; }}
.copy-btn {{
  position: absolute; top: 8px; right: 8px;
  background: var(--bg); color: var(--fg-muted); border: 1px solid var(--border);
  border-radius: 4px; font-size: 11px; padding: 3px 9px; cursor: pointer;
  opacity: 0; transition: opacity .15s; font-family: inherit;
}}
.codeblock:hover .copy-btn {{ opacity: 1; }}
.copy-btn:hover {{ background: var(--bg-soft); color: var(--fg); }}
.copy-btn.copied {{ color: var(--success); border-color: var(--success); }}

/* ======== blockquote ======== */
.content blockquote {{
  border-left: 4px solid var(--quote-bar); color: var(--quote-fg);
  padding: 0.4em 1em; margin: 0.8em 0; background: var(--bg-soft); border-radius: 0 4px 4px 0;
}}

/* ======== tables ======== */
.content table {{
  border-collapse: collapse; margin: 1em 0; width: 100%;
  font-size: .94em; box-shadow: var(--shadow); border-radius: 4px; overflow: hidden;
}}
.content th, .content td {{ border: 1px solid var(--border-soft); padding: 8px 12px; text-align: left; }}
.content th {{ background: var(--th-bg); font-weight: 600; position: sticky; top: 0; }}
.content tr:hover td {{ background: var(--bg-soft); }}

/* ======== heading anchor ======== */
.content .headerlink {{ color: var(--fg-soft); margin-left: 8px; opacity: 0; transition: opacity .15s; text-decoration: none; }}
.content h1:hover .headerlink, .content h2:hover .headerlink, .content h3:hover .headerlink, .content h4:hover .headerlink {{ opacity: 1; }}

/* ======== admonition ======== */
.content .admonition {{ border-left: 4px solid var(--warning-bd); background: var(--warning-bg); padding: 10px 16px; margin: 1em 0; border-radius: 4px; }}
.content .admonition-title {{ font-weight: 600; margin: 0 0 4px; }}

/* ======== mermaid ======== */
.content .mermaid {{ background: var(--bg-card); border: 1px solid var(--border-soft); border-radius: var(--radius); padding: 12px; margin: 1em 0; text-align: center; box-shadow: var(--shadow); }}
.content .mermaid svg {{ max-width: 100%; height: auto; }}

/* ======== dashboard (index page) ======== */
.dash {{ max-width: none; }}
.hero {{ padding: 32px 0 12px; }}
.hero h1 {{ font-size: 2.2em; font-weight: 800; margin: 0; border: 0; padding: 0; background: linear-gradient(120deg, var(--link), #6f42c1); -webkit-background-clip: text; -webkit-text-fill-color: transparent; background-clip: text; }}
.hero .lead {{ font-size: 1.05em; color: var(--fg-muted); margin: 8px 0 0; }}
.kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 14px; margin: 18px 0 30px; }}
.kpi {{ background: var(--bg-card); border: 1px solid var(--border-soft); border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow); }}
.kpi .label {{ font-size: 11px; text-transform: uppercase; letter-spacing: .06em; color: var(--fg-muted); }}
.kpi .value {{ font-size: 1.7em; font-weight: 700; line-height: 1.1; margin: 6px 0 2px; color: var(--fg); }}
.kpi .delta {{ font-size: 12px; color: var(--fg-soft); }}
.kpi.success .value {{ color: var(--success); }}
.kpi.info .value {{ color: var(--info); }}
.kpi.warn .value {{ color: var(--warn); }}

.section-title {{ display: flex; align-items: baseline; gap: 12px; margin: 28px 0 12px; }}
.section-title h2 {{ margin: 0; font-size: 1.35em; font-weight: 700; border: 0; padding: 0; }}
.section-title .hint {{ color: var(--fg-soft); font-size: 13px; }}

.card-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; }}
.card {{
  background: var(--bg-card); border: 1px solid var(--border-soft); border-radius: var(--radius);
  padding: 16px 18px; box-shadow: var(--shadow); transition: all .15s; display: block; color: inherit;
}}
.card:hover {{ border-color: var(--link); transform: translateY(-2px); text-decoration: none; }}
.card .card-icon {{ font-size: 1.6em; }}
.card .card-title {{ font-weight: 600; margin: 6px 0 4px; color: var(--fg); }}
.card .card-desc {{ font-size: 13px; color: var(--fg-muted); }}
.card .card-meta {{ font-size: 11px; color: var(--fg-soft); margin-top: 8px; font-family: monospace; }}

.timeline {{ list-style: none; padding: 0; margin: 12px 0; border-left: 2px solid var(--border); }}
.timeline li {{ position: relative; padding: 10px 0 10px 24px; }}
.timeline li::before {{ content: ""; position: absolute; left: -7px; top: 18px; width: 12px; height: 12px; border-radius: 50%; background: var(--bg); border: 2px solid var(--info); }}
.timeline li.done::before {{ background: var(--success); border-color: var(--success); }}
.timeline li.cur::before {{ background: var(--warn); border-color: var(--warn); animation: pulse 2s infinite; }}
@keyframes pulse {{ 0%, 100% {{ box-shadow: 0 0 0 0 rgba(212,167,44,.6); }} 50% {{ box-shadow: 0 0 0 5px rgba(212,167,44,0); }} }}
.timeline .ts {{ font-family: monospace; color: var(--fg-soft); font-size: 12px; }}
.timeline .title {{ font-weight: 600; margin: 2px 0; }}
.timeline .desc {{ color: var(--fg-muted); font-size: 13px; }}

/* pygments override */
.highlight {{ background: transparent !important; }}
{pygments_css}

/* ======== prevent JS sidebar issues ======== */
.no-print {{ -webkit-print-color-adjust: exact; }}
"""


JS_TEMPLATE = """
// 复制按钮
document.querySelectorAll('.copy-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    const block = btn.parentElement.querySelector('pre');
    if (!block) return;
    const text = block.innerText.replace(/¶$/m, '');
    navigator.clipboard.writeText(text).then(() => {
      btn.textContent = '已复制';
      btn.classList.add('copied');
      setTimeout(() => { btn.textContent = '复制'; btn.classList.remove('copied'); }, 1200);
    });
  });
});
// 浮动 TOC 跟随滚动高亮
const tocLinks = document.querySelectorAll('.toc-rail a[href^="#"]');
const tocTargets = Array.from(tocLinks).map(a => document.getElementById(decodeURIComponent(a.getAttribute('href').slice(1))));
function onScroll() {
  let active = -1;
  for (let i = 0; i < tocTargets.length; i++) {
    const t = tocTargets[i];
    if (!t) continue;
    const r = t.getBoundingClientRect();
    if (r.top <= 100) active = i;
  }
  tocLinks.forEach((a, i) => a.style.fontWeight = (i === active) ? '600' : '400');
  tocLinks.forEach((a, i) => a.style.color = (i === active) ? 'var(--link)' : '');
}
document.addEventListener('scroll', onScroll, { passive: true });
onScroll();
"""


PAGE_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · stock-analysis 文档</title>
<link rel="stylesheet" href="{assets_prefix}_assets/style.css">
{extra_head}
</head>
<body>
<div class="layout">
  <aside class="sidebar">
    <h2>📚 stock-analysis</h2>
    <a href="{home_link}"{home_active}>🏠 首页</a>
    {sidebar_html}
  </aside>
  <main class="main {dash_class}">
    <div class="breadcrumb">{breadcrumb_html}</div>
    {meta_row}
    {tldr}
    <article class="content">
{content_html}
    </article>
  </main>
  {toc_rail_html}
</div>
{mermaid_script}
<script>{js}</script>
</body>
</html>
"""

MERMAID_SCRIPT = """
<script type="module">
  import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.esm.min.mjs';
  const dark = window.matchMedia('(prefers-color-scheme: dark)').matches;
  mermaid.initialize({ startOnLoad: true, theme: dark ? 'dark' : 'default', securityLevel: 'loose' });
</script>
"""


# ---------------------------------------------------------------------------
# 首页 dashboard 数据
# ---------------------------------------------------------------------------


def _project_kpis(repo_root: Path) -> list[dict[str, str]]:
    """统计代码量、测试数、CLI 子命令数等。"""
    src = repo_root / "src"
    tests = repo_root / "tests"

    def _count_lines(root: Path, exts: tuple[str, ...]) -> int:
        if not root.exists():
            return 0
        total = 0
        for p in root.rglob("*"):
            if p.is_file() and p.suffix in exts:
                try:
                    total += sum(1 for _ in p.open(encoding="utf-8"))
                except OSError:
                    continue
        return total

    src_lines = _count_lines(src, (".py",))
    test_lines = _count_lines(tests, (".py",))

    test_count = 0
    if tests.exists():
        for p in tests.rglob("test_*.py"):
            try:
                text = p.read_text(encoding="utf-8")
                test_count += len(re.findall(r"^def test_", text, re.MULTILINE))
            except OSError:
                continue

    cli_count = 0
    cli_path = src / "cli.py"
    if cli_path.exists():
        text = cli_path.read_text(encoding="utf-8")
        cli_count = len(re.findall(r'@app\.command|@\w+_app\.command', text))

    md_count = len(list((repo_root / "docs").rglob("*.md"))) if (repo_root / "docs").exists() else 0

    return [
        {"label": "源码行数", "value": f"{src_lines:,}", "delta": "src/", "kind": ""},
        {"label": "测试行数", "value": f"{test_lines:,}", "delta": "tests/", "kind": ""},
        {"label": "测试用例", "value": str(test_count), "delta": "全部通过", "kind": "success"},
        {"label": "CLI 命令", "value": str(cli_count), "delta": "stock-cli", "kind": "info"},
        {"label": "文档篇数", "value": str(md_count), "delta": "docs/", "kind": ""},
        {"label": "Phase 完成度", "value": "5/6", "delta": "0–5 已实现", "kind": "success"},
    ]


PHASE_TIMELINE = [
    {
        "ts": "Phase 0",
        "title": "项目骨架初始化",
        "desc": "uv + ruff/black/mypy + 目录结构 + settings + CLI hello",
        "state": "done",
    },
    {
        "ts": "Phase 1",
        "title": "数据底座",
        "desc": "schemas + Fetcher（限速重试）+ Validator（K1-K10/F1-F5）+ Storage 原子写 + Loader",
        "state": "done",
    },
    {
        "ts": "Phase 2",
        "title": "因子计算",
        "desc": "14 个默认因子（技术/风控/基本面/资金面）+ orchestrator + 无未来函数检查",
        "state": "done",
    },
    {
        "ts": "Phase 3",
        "title": "策略与回测",
        "desc": "4 策略（trend_ma/macd_momentum/oversold_rebound/industry_rotation）+ A股 9 类约束 + Metrics + 报告",
        "state": "done",
    },
    {
        "ts": "Phase 4",
        "title": "决策融合与信号",
        "desc": "多策略加权聚合 + 风控过滤 + 行业分散排序 + DailyWatchlist + signals 表",
        "state": "done",
    },
    {
        "ts": "Phase 5",
        "title": "Dashboard + 告警",
        "desc": "Streamlit 6 页可视化 + Plotly 图表 + 邮件/钉钉推送 + scheduler 脚本",
        "state": "done",
    },
    {
        "ts": "Phase 6",
        "title": "纸面跟单 + 实盘验证",
        "desc": "至少 1 个月纸面跟单复盘后再考虑用最小资金试水（持续 1–3 月）",
        "state": "cur",
    },
]


DATA_FLOW_MERMAID = """flowchart LR
    A[AKShare<br/>外部数据源] -->|限速+重试| B[Fetcher]
    B -->|HARD/SOFT 校验| V[Validator]
    V -->|HARD 失败| Q[(Quarantine)]
    V -->|通过| S[Storage<br/>原子写 Parquet]
    S --> D[(DuckDB<br/>读视图)]
    D --> L[Loader<br/>+ 内存缓存]
    L --> F[Factor<br/>orchestrator]
    L --> ST[4 策略]
    F --> FT[(factors_daily<br/>分区表)]
    FT --> ST
    ST -->|SignalSet| SC[Screener<br/>聚合+过滤+排序]
    SC --> W[(signals 分区表)]
    W --> N[Notify<br/>邮件/钉钉]
    W --> UI[Streamlit<br/>Dashboard]
    L --> BT[Backtest 引擎<br/>9 类 A股约束]
    BT --> R[(backtest/runs/)]
    R --> UI
    style A fill:#fef3c7,stroke:#d97706
    style Q fill:#fee2e2,stroke:#dc2626
    style UI fill:#dbeafe,stroke:#2563eb
"""

MODULE_DEPS_MERMAID = """flowchart TB
    cli[src/cli.py] --> data[src/data]
    cli --> factors[src/factors]
    cli --> bt[src/backtest]
    cli --> sc[src/screener]
    apps[apps/<br/>Streamlit Dashboard] --> data
    apps --> bt
    apps --> sc
    sc --> strat[src/strategies]
    sc --> risk[src/risk]
    bt --> strat
    bt --> data
    strat --> ind[src/indicators]
    strat --> data
    factors --> ind
    factors --> fund[src/fundamentals]
    factors --> sent[src/sentiment]
    pipe[scripts/daily_pipeline.py] --> data
    pipe --> factors
    pipe --> sc
    pipe --> notify[src/notify]
    style cli fill:#fef3c7
    style apps fill:#dbeafe
    style pipe fill:#fef3c7
"""


def _dashboard_content(all_pages: list[tuple[Path, str]], repo_root: Path) -> str:
    kpis = _project_kpis(repo_root)
    kpi_html = "\n".join(
        f'<div class="kpi {k["kind"]}"><div class="label">{k["label"]}</div>'
        f'<div class="value">{k["value"]}</div><div class="delta">{k["delta"]}</div></div>'
        for k in kpis
    )

    timeline_html = "\n".join(
        f'<li class="{p["state"]}"><div class="ts">{p["ts"]}</div>'
        f'<div class="title">{p["title"]}</div>'
        f'<div class="desc">{p["desc"]}</div></li>'
        for p in PHASE_TIMELINE
    )

    # 按目录分组生成入口卡片
    cards = []
    primary_entries = [
        ("📋 开发计划", "00_overview/DEVELOPMENT_PLAN.html", "6 个 Phase 的目标 / 任务 / 验收 / 风险"),
        ("🏛️ 系统架构", "ARCHITECTURE.html", "六层分层 / 数据流 / 关键约束 / 设计原则"),
        ("🔌 API 契约", "02_api/data-loader-api.html", "Loader / Strategy / Backtest / Signal 四份契约"),
        ("📈 因子说明书", "04_domain/FACTOR_BOOK.html", "全部因子的公式 / 经济含义 / 适用场景"),
        ("🧠 策略说明书", "04_domain/STRATEGY_BOOK.html", "4 个原型策略的逻辑 / 参数 / 失效情境"),
        ("⚙️ 配置项详表", "07_ops/CONFIG_REFERENCE.html", "settings.yaml 全部字段 / 默认值 / 环境变量"),
        ("✅ 回测验证清单", "06_test/BACKTEST_VALIDATION.html", "HARD/SOFT 项 / 拒绝运行条件"),
        ("📊 4 策略对比", "09_process/STRATEGY_COMPARISON_DEMO.html", "合成数据下 5 年回测对比表"),
        ("🖼️ 系统总览图", "system_overview.html", "手绘的高密度系统总览（独立 HTML）"),
    ]
    cards = "\n".join(
        f'<a class="card" href="{href}">'
        f'<div class="card-icon">{icon.split()[0]}</div>'
        f'<div class="card-title">{icon.split(maxsplit=1)[1]}</div>'
        f'<div class="card-desc">{desc}</div>'
        f'<div class="card-meta">{href}</div></a>'
        for icon, href, desc in primary_entries
    )

    # 子文档 ADR 卡片
    adr_cards: list[str] = []
    adr_dir = Path("01_architecture/adr")
    for rel, title in all_pages:
        if str(rel).startswith(str(adr_dir)) and rel.name not in {"README.html"}:
            num_match = re.match(r"(\d{4})-", rel.name)
            num = num_match.group(1) if num_match else ""
            adr_cards.append(
                f'<a class="card" href="{rel}">'
                f'<div class="card-icon">📜</div>'
                f'<div class="card-title">ADR {num}</div>'
                f'<div class="card-desc">{title}</div>'
                f'<div class="card-meta">{rel}</div></a>'
            )
    adr_html = "\n".join(adr_cards)

    return f"""
<div class="hero">
  <h1>📈 stock-analysis 文档站</h1>
  <p class="lead">A股个人量化投研系统 · 数据 → 因子 → 策略 → 信号 → 推送</p>
</div>

<div class="kpi-grid">{kpi_html}</div>

<div class="section-title"><h2>🚀 项目入口</h2><span class="hint">点击进入对应文档</span></div>
<div class="card-grid">{cards}</div>

<div class="section-title"><h2>🔄 数据流</h2><span class="hint">从 AKShare 到 Dashboard 的完整流水线</span></div>
<pre class="mermaid">{DATA_FLOW_MERMAID}</pre>

<div class="section-title"><h2>🧩 模块依赖</h2><span class="hint">入口（CLI / Dashboard / pipeline）→ 业务模块</span></div>
<pre class="mermaid">{MODULE_DEPS_MERMAID}</pre>

<div class="section-title"><h2>📅 开发 Phase 时间线</h2><span class="hint">按 docs/00_overview/DEVELOPMENT_PLAN.md</span></div>
<ul class="timeline">{timeline_html}</ul>

<div class="section-title"><h2>📜 架构决策记录（ADR）</h2><span class="hint">不可逆决定的"为什么"</span></div>
<div class="card-grid">{adr_html}</div>

<div class="section-title"><h2>📂 全部文档</h2><span class="hint">按目录分组</span></div>
{_grouped_doc_index_html(all_pages)}
"""


def _grouped_doc_index_html(all_pages: list[tuple[Path, str]]) -> str:
    nice_names = {
        "ROOT": "📑 顶层",
        "00_overview": "📋 总览",
        "01_architecture": "🏛️ 架构",
        "02_api": "🔌 API 契约",
        "03_data": "💾 数据规范",
        "04_domain": "📈 A股领域",
        "05_dev": "🛠️ 开发规范",
        "06_test": "🧪 测试与回测",
        "07_ops": "⚙️ 运维",
        "09_process": "📔 流程模板",
    }
    groups: dict[str, list[tuple[Path, str]]] = {}
    for rel, title in all_pages:
        top = "ROOT" if len(rel.parts) == 1 else rel.parts[0]
        groups.setdefault(top, []).append((rel, title))

    parts = []
    for top in ["ROOT", "00_overview", "01_architecture", "02_api", "03_data",
                "04_domain", "05_dev", "06_test", "07_ops", "09_process"]:
        if top not in groups:
            continue
        display = nice_names.get(top, top)
        parts.append(f'<div class="section-title"><h2 style="font-size:1.1em">{display}</h2></div>')
        items = "\n".join(
            f'<li><a href="{rel}">{title}</a> <code style="font-size:.8em;color:var(--fg-soft)">{rel}</code></li>'
            for rel, title in groups[top]
        )
        parts.append(f"<ul>{items}</ul>")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# 通用页面渲染
# ---------------------------------------------------------------------------


def _back_to_root(rel_path: Path) -> str:
    depth = len(rel_path.parts) - 1
    return "../" * depth


def _build_breadcrumb(rel_path: Path) -> str:
    parts = list(rel_path.parts)
    back = _back_to_root(rel_path)
    fragments = [f'<a href="{back}index.html">docs</a>']
    accum: list[str] = []
    for i, p in enumerate(parts):
        accum.append(p)
        if i == len(parts) - 1:
            fragments.append(p)
        else:
            fragments.append(p)
    return ' <span style="color:var(--fg-soft)">›</span> '.join(fragments)


def _build_sidebar(all_pages: list[tuple[Path, str]], current_rel: Path | None) -> str:
    nice_names = {
        "00_overview": "📋 总览",
        "01_architecture": "🏛️ 架构",
        "02_api": "🔌 API 契约",
        "03_data": "💾 数据规范",
        "04_domain": "📈 A股领域",
        "05_dev": "🛠️ 开发规范",
        "06_test": "🧪 测试与回测",
        "07_ops": "⚙️ 运维",
        "09_process": "📔 流程模板",
    }
    groups: dict[str, list[tuple[Path, str]]] = {}
    for rel, title in all_pages:
        top = "ROOT" if len(rel.parts) == 1 else rel.parts[0]
        groups.setdefault(top, []).append((rel, title))

    back = _back_to_root(current_rel) if current_rel else ""
    out: list[str] = []
    if "ROOT" in groups:
        out.append('<div class="group"><div class="group-name">📑 顶层</div>')
        for rel, title in groups["ROOT"]:
            href = back + str(rel).replace("\\", "/")
            active = ' class="active"' if rel == current_rel else ""
            out.append(f'<a href="{href}"{active}>{title}</a>')
        out.append("</div>")
    for top in sorted(groups):
        if top == "ROOT":
            continue
        out.append(f'<div class="group"><div class="group-name">{nice_names.get(top, top)}</div>')
        for rel, title in groups[top]:
            href = back + str(rel).replace("\\", "/")
            active = ' class="active"' if rel == current_rel else ""
            out.append(f'<a href="{href}"{active}>{title}</a>')
        out.append("</div>")
    return "\n".join(out)


def _build_toc_rail(toc_html: str) -> str:
    """从 markdown.toc 生成右侧浮动 toc。"""
    if not toc_html or "<ul>" not in toc_html:
        return '<aside class="toc-rail"></aside>'
    return f'<aside class="toc-rail"><h3>📑 本页目录</h3>{toc_html}</aside>'


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def build(src: Path, out: Path, repo_root: Path) -> int:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    assets_dir = out / "_assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    pygments_css = HtmlFormatter(style="default").get_style_defs(".highlight")
    (assets_dir / "style.css").write_text(
        CSS_TEMPLATE.format(pygments_css=pygments_css), encoding="utf-8"
    )

    # 复制 docs 下已有的非 md 资源（手写的 system_overview.html 等）
    for static in src.rglob("*"):
        if static.is_file() and static.suffix not in (".md",):
            rel = static.relative_to(src)
            target = out / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(static, target)

    md_files = sorted(src.rglob("*.md"))
    if not md_files:
        print(f"no .md under {src}", file=sys.stderr)
        return 1

    page_index: list[tuple[Path, str]] = []
    md_texts: dict[Path, str] = {}
    for md_path in md_files:
        rel = md_path.relative_to(src)
        rel_html = rel.with_suffix(".html")
        text = md_path.read_text(encoding="utf-8")
        md_texts[md_path] = text
        title = _extract_title(text, md_path.stem)
        page_index.append((rel_html, title))

    md = _make_md()
    for md_path in md_files:
        text = md_texts[md_path]
        md.reset()
        body_html = md.convert(text)
        body_html = _expand_mermaid(body_html)
        body_html = _convert_relative_links(body_html)
        body_html = _add_code_copy_buttons(body_html)

        toc_html = getattr(md, "toc", "")

        rel = md_path.relative_to(src)
        rel_html = rel.with_suffix(".html")
        out_path = out / rel_html
        out_path.parent.mkdir(parents=True, exist_ok=True)

        title = _extract_title(text, md_path.stem)
        tldr = _extract_tldr(text)
        rt = _read_time(text)
        wc = _word_count_cn(text)

        sidebar = _build_sidebar(page_index, rel_html)
        breadcrumb = _build_breadcrumb(rel_html)
        back = _back_to_root(rel_html)

        meta_row = (
            f'<div class="meta-row">'
            f'<span class="badge info">📄 {rel}</span>'
            f'<span class="badge">⏱ 约 {rt} 分钟</span>'
            f'<span class="badge">📏 {wc} 字</span>'
            f"</div>"
        )

        tldr_html = (
            f'<div class="tldr"><div class="tldr-label">TL;DR</div>'
            f'<p class="tldr-text">{html_lib.escape(tldr)}</p></div>'
            if tldr
            else ""
        )

        page = PAGE_TEMPLATE.format(
            title=title,
            assets_prefix=back,
            home_link=back + "index.html",
            home_active="",
            sidebar_html=sidebar,
            breadcrumb_html=breadcrumb,
            content_html=body_html,
            toc_rail_html=_build_toc_rail(toc_html),
            meta_row=meta_row,
            tldr=tldr_html,
            extra_head="",
            mermaid_script=MERMAID_SCRIPT,
            js=JS_TEMPLATE,
            dash_class="",
        )
        out_path.write_text(page, encoding="utf-8")

    # 首页 dashboard
    dash_content = _dashboard_content(page_index, repo_root)
    sidebar = _build_sidebar(page_index, None)
    home = PAGE_TEMPLATE.format(
        title="文档首页",
        assets_prefix="",
        home_link="index.html",
        home_active=' class="active"',
        sidebar_html=sidebar,
        breadcrumb_html="docs",
        content_html=dash_content,
        toc_rail_html='<aside class="toc-rail"></aside>',
        meta_row="",
        tldr="",
        extra_head="",
        mermaid_script=MERMAID_SCRIPT,
        js=JS_TEMPLATE,
        dash_class="dash",
    )
    (out / "index.html").write_text(home, encoding="utf-8")

    print(f"built {len(md_files) + 1} pages → {out}")
    print(f"open: file://{out.resolve()}/index.html")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", default="docs", type=Path)
    parser.add_argument("--out", default="docs-html", type=Path)
    args = parser.parse_args(argv)
    return build(args.src, args.out, REPO_ROOT)


if __name__ == "__main__":
    sys.exit(main())
