"""把 docs/ 下所有 .md 渲染为静态 HTML 站点，输出到 docs-html/。

特性：
- 镜像 docs/ 的目录结构，扩展名 .md → .html
- 自动转换 md 内的相对链接 (foo/bar.md → foo/bar.html)
- 代码块语法高亮（pygments）
- 自动生成 heading 锚点（toc 与永久链接）
- 顶部"面包屑 + 同目录文档列表"导航
- index.html 含全文档树
- 中文友好（UTF-8、CJK 字体栈）
- 单一 css 文件 docs-html/_assets/style.css

调用：

    uv run python scripts/build_docs_html.py
    uv run python scripts/build_docs_html.py --src docs --out docs-html
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

import markdown
from markdown.extensions.toc import TocExtension
from pygments.formatters import HtmlFormatter

REPO_ROOT = Path(__file__).resolve().parent.parent

EXTENSIONS: list[object] = [
    "extra",  # tables / fenced_code / footnotes / abbr / def_list 等
    "sane_lists",
    "admonition",
    "codehilite",
    TocExtension(toc_depth="2-4", permalink="#", baselevel=1),
]

EXTENSION_CONFIGS = {
    "codehilite": {"guess_lang": False, "css_class": "highlight"},
}


CSS_TEMPLATE = """
:root {{
  --fg: #1f2328;
  --fg-muted: #59636e;
  --bg: #ffffff;
  --bg-soft: #f6f8fa;
  --border: #d1d9e0;
  --link: #0969da;
  --link-hover: #0550ae;
  --code-bg: #f6f8fa;
  --th-bg: #f6f8fa;
  --quote-bar: #d1d9e0;
  --quote-fg: #59636e;
  --warning-bg: #fff8c5;
  --warning-bd: #d4a72c;
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    --fg: #e6edf3;
    --fg-muted: #9198a1;
    --bg: #0d1117;
    --bg-soft: #161b22;
    --border: #30363d;
    --link: #4493f8;
    --link-hover: #79b8ff;
    --code-bg: #161b22;
    --th-bg: #161b22;
    --quote-bar: #30363d;
    --quote-fg: #9198a1;
    --warning-bg: #3d2e10;
    --warning-bd: #d4a72c;
  }}
}}
* {{ box-sizing: border-box; }}
html, body {{
  margin: 0; padding: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Helvetica Neue", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Source Han Sans CN", sans-serif;
  color: var(--fg);
  background: var(--bg);
  font-size: 16px;
  line-height: 1.6;
}}
a {{ color: var(--link); text-decoration: none; }}
a:hover {{ color: var(--link-hover); text-decoration: underline; }}
.layout {{
  display: grid;
  grid-template-columns: 280px 1fr;
  min-height: 100vh;
}}
@media (max-width: 900px) {{
  .layout {{ grid-template-columns: 1fr; }}
  .sidebar {{ position: static !important; max-height: none !important; border-right: none; border-bottom: 1px solid var(--border); }}
}}
.sidebar {{
  position: sticky; top: 0;
  height: 100vh; overflow-y: auto;
  background: var(--bg-soft);
  border-right: 1px solid var(--border);
  padding: 20px;
  font-size: 14px;
}}
.sidebar h2 {{
  font-size: 14px; text-transform: uppercase;
  letter-spacing: 0.05em; color: var(--fg-muted);
  margin: 16px 0 8px;
}}
.sidebar a {{ color: var(--fg); display: block; padding: 4px 0; }}
.sidebar a.active {{ color: var(--link); font-weight: 600; }}
.sidebar .group {{ margin-bottom: 12px; }}
.sidebar .group-name {{ color: var(--fg-muted); font-weight: 600; margin-top: 12px; margin-bottom: 4px; font-size: 13px; }}
.main {{ padding: 32px 48px; max-width: 1000px; }}
.breadcrumb {{
  font-size: 13px; color: var(--fg-muted);
  margin-bottom: 16px;
}}
.breadcrumb a {{ color: var(--fg-muted); }}
.content h1, .content h2, .content h3, .content h4 {{
  margin-top: 1.6em; margin-bottom: 0.6em; font-weight: 600;
}}
.content h1 {{ font-size: 2em; border-bottom: 1px solid var(--border); padding-bottom: 0.3em; margin-top: 0.4em; }}
.content h2 {{ font-size: 1.5em; border-bottom: 1px solid var(--border); padding-bottom: 0.3em; }}
.content h3 {{ font-size: 1.25em; }}
.content h4 {{ font-size: 1em; }}
.content p {{ margin: 0.6em 0; }}
.content ul, .content ol {{ margin: 0.6em 0; padding-left: 1.6em; }}
.content code {{
  background: var(--code-bg);
  padding: 0.15em 0.4em;
  border-radius: 4px;
  font-size: 0.92em;
  font-family: "SFMono-Regular", "Consolas", "Liberation Mono", Menlo, monospace;
}}
.content pre {{
  background: var(--code-bg);
  padding: 14px 18px;
  border-radius: 6px;
  overflow-x: auto;
  border: 1px solid var(--border);
  font-size: 0.9em;
  line-height: 1.5;
}}
.content pre code {{ background: transparent; padding: 0; border-radius: 0; }}
.content blockquote {{
  border-left: 4px solid var(--quote-bar);
  color: var(--quote-fg);
  padding: 0.2em 1em;
  margin: 0.8em 0;
  background: var(--bg-soft);
}}
.content table {{
  border-collapse: collapse;
  margin: 0.8em 0;
  width: 100%;
  font-size: 0.95em;
}}
.content th, .content td {{
  border: 1px solid var(--border);
  padding: 6px 12px;
  text-align: left;
}}
.content th {{ background: var(--th-bg); font-weight: 600; }}
.content img {{ max-width: 100%; }}
.content hr {{ border: 0; border-top: 1px solid var(--border); margin: 2em 0; }}
.content .toc {{
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 12px 18px;
  margin: 1em 0;
  font-size: 0.95em;
}}
.content .toc ul {{ margin: 0; }}
.content .headerlink {{
  color: var(--fg-muted);
  margin-left: 6px;
  text-decoration: none;
  opacity: 0;
  transition: opacity 0.15s;
}}
.content h1:hover .headerlink, .content h2:hover .headerlink,
.content h3:hover .headerlink, .content h4:hover .headerlink {{ opacity: 1; }}
.content .admonition {{
  border-left: 4px solid var(--warning-bd);
  background: var(--warning-bg);
  padding: 8px 14px;
  margin: 1em 0;
  border-radius: 4px;
}}
.content .admonition-title {{ font-weight: 600; }}

/* pygments override (use --code-bg) */
.highlight {{ background: transparent !important; }}
{pygments_css}
"""

PAGE_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · stock-analysis docs</title>
<link rel="stylesheet" href="{assets_prefix}_assets/style.css">
</head>
<body>
<div class="layout">
  <aside class="sidebar">
    <h2>📚 stock-analysis</h2>
    <a href="{home_link}"{home_active}>🏠 首页</a>
    {sidebar_html}
  </aside>
  <main class="main">
    <div class="breadcrumb">{breadcrumb_html}</div>
    <article class="content">
{content_html}
    </article>
  </main>
</div>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------


def _discover_docs(src: Path) -> list[Path]:
    return sorted(src.rglob("*.md"))


def _make_md() -> markdown.Markdown:
    return markdown.Markdown(extensions=EXTENSIONS, extension_configs=EXTENSION_CONFIGS, output_format="html5")


def _convert_relative_links(html: str, src_md: Path, src_root: Path) -> str:
    """把 md 内 href="foo/bar.md" 类相对链接改成 .html。"""

    def repl(match: re.Match[str]) -> str:
        prefix, url, suffix = match.group(1), match.group(2), match.group(3)
        # 跳过绝对 URL / 锚点 / 邮件
        if re.match(r"^[a-zA-Z]+:|^#|^/|^mailto:", url):
            return match.group(0)
        # 拆分 #anchor
        anchor = ""
        if "#" in url:
            url, anchor = url.split("#", 1)
            anchor = "#" + anchor
        if url.endswith(".md"):
            url = url[:-3] + ".html"
        return f"{prefix}{url}{anchor}{suffix}"

    pattern = re.compile(r'(href=")([^"]+)(")')
    return pattern.sub(repl, html)


def _extract_title(md_path: Path, md_text: str) -> str:
    """提取第一个 # 一级标题作为页面标题；缺省用文件名。"""
    for line in md_text.splitlines():
        line = line.strip()
        if line.startswith("# "):
            return line[2:].strip()
    return md_path.stem


def _build_breadcrumb(rel_path: Path, src_root: Path) -> str:
    parts = list(rel_path.parts)
    fragments = ['<a href="{}">docs</a>'.format(_back_to_root(rel_path) + "index.html")]
    accum: list[str] = []
    for i, p in enumerate(parts):
        accum.append(p)
        if i < len(parts) - 1:
            href = _back_to_root(rel_path) + "/".join(accum) + "/index.html"
            fragments.append(f'<a href="{href}">{p}</a>')
        else:
            fragments.append(p)
    return " / ".join(fragments)


def _back_to_root(rel_path: Path) -> str:
    """生成 rel_path 到 docs-html/ 根目录的相对路径前缀（如 '../../'）。"""
    depth = len(rel_path.parts) - 1
    return "../" * depth


def _build_sidebar(all_pages: list[tuple[Path, str]], current_rel: Path) -> str:
    """all_pages: list of (rel_path_html, title)。current_rel 用于高亮当前项。"""
    # 按顶层目录分组
    groups: dict[str, list[tuple[Path, str]]] = {}
    for rel, title in all_pages:
        if len(rel.parts) == 1:
            top = "ROOT"
        else:
            top = rel.parts[0]
        groups.setdefault(top, []).append((rel, title))

    back = _back_to_root(current_rel)
    parts: list[str] = []
    # ROOT 顶层文档（如 ARCHITECTURE.md / DOCUMENTATION_PLAN.md）
    if "ROOT" in groups:
        parts.append('<div class="group">')
        parts.append('<div class="group-name">📑 顶层</div>')
        for rel, title in groups["ROOT"]:
            href = back + str(rel).replace("\\", "/")
            active = ' class="active"' if rel == current_rel else ""
            parts.append(f'<a href="{href}"{active}>{title}</a>')
        parts.append("</div>")

    nice_names = {
        "00_overview": "📋 总览",
        "01_architecture": "🏛️ 架构",
        "02_api": "🔌 API 契约",
        "03_data": "💾 数据规范",
        "04_domain": "📈 A股领域",
        "05_dev": "🛠️ 开发规范",
        "06_test": "🧪 测试与回测",
        "07_ops": "⚙️ 运维",
        "08_user": "👤 用户",
        "09_process": "📔 流程模板",
    }
    for top in sorted(groups.keys()):
        if top == "ROOT":
            continue
        display = nice_names.get(top, top)
        parts.append('<div class="group">')
        parts.append(f'<div class="group-name">{display}</div>')
        for rel, title in groups[top]:
            href = back + str(rel).replace("\\", "/")
            active = ' class="active"' if rel == current_rel else ""
            parts.append(f'<a href="{href}"{active}>{title}</a>')
        parts.append("</div>")
    return "\n".join(parts)


def _build_index_page(all_pages: list[tuple[Path, str]], src_root: Path) -> str:
    """生成首页内容 (markdown 风格 → 直接 HTML)。"""
    groups: dict[str, list[tuple[Path, str]]] = {}
    for rel, title in all_pages:
        if len(rel.parts) == 1:
            top = "ROOT"
        else:
            top = rel.parts[0]
        groups.setdefault(top, []).append((rel, title))

    nice_names = {
        "00_overview": "总览",
        "01_architecture": "架构",
        "02_api": "API 契约",
        "03_data": "数据规范",
        "04_domain": "A股领域",
        "05_dev": "开发规范",
        "06_test": "测试与回测",
        "07_ops": "运维",
        "08_user": "用户文档",
        "09_process": "流程模板",
    }

    parts = ["<h1>📚 stock-analysis 文档</h1>"]
    parts.append(
        "<p>本站由 <code>scripts/build_docs_html.py</code> 自动从 <code>docs/</code> 渲染。"
        "源文件：<code>docs/*.md</code>。</p>"
    )

    if "ROOT" in groups:
        parts.append("<h2>📑 顶层</h2><ul>")
        for rel, title in groups["ROOT"]:
            href = str(rel).replace("\\", "/")
            parts.append(f'<li><a href="{href}">{title}</a></li>')
        parts.append("</ul>")

    for top in sorted(groups.keys()):
        if top == "ROOT":
            continue
        display = nice_names.get(top, top)
        parts.append(f"<h2>{display}</h2><ul>")
        for rel, title in groups[top]:
            href = str(rel).replace("\\", "/")
            parts.append(f'<li><a href="{href}">{title}</a> <code>{str(rel)}</code></li>')
        parts.append("</ul>")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def build(src: Path, out: Path) -> int:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    # 1. 写 css
    assets_dir = out / "_assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    pygments_css = HtmlFormatter(style="default").get_style_defs(".highlight")
    (assets_dir / "style.css").write_text(
        CSS_TEMPLATE.format(pygments_css=pygments_css), encoding="utf-8"
    )

    # 2. 第一遍：发现所有页面，提取 title
    md_files = _discover_docs(src)
    if not md_files:
        print(f"no .md files under {src}", file=sys.stderr)
        return 1

    page_index: list[tuple[Path, str]] = []
    md_texts: dict[Path, str] = {}
    for md_path in md_files:
        rel = md_path.relative_to(src)
        rel_html = rel.with_suffix(".html")
        text = md_path.read_text(encoding="utf-8")
        md_texts[md_path] = text
        title = _extract_title(md_path, text)
        page_index.append((rel_html, title))

    # 加 index.html 首页
    page_index_with_index = [(Path("index.html"), "首页")] + page_index

    # 3. 第二遍：渲染每个页面
    md = _make_md()
    for md_path in md_files:
        text = md_texts[md_path]
        md.reset()
        body_html = md.convert(text)
        body_html = _convert_relative_links(body_html, md_path, src)

        rel = md_path.relative_to(src)
        rel_html = rel.with_suffix(".html")
        out_path = out / rel_html
        out_path.parent.mkdir(parents=True, exist_ok=True)

        title = _extract_title(md_path, text)
        sidebar = _build_sidebar(page_index, rel_html)
        breadcrumb = _build_breadcrumb(rel_html, src)
        back = _back_to_root(rel_html)

        page = PAGE_TEMPLATE.format(
            title=title,
            assets_prefix=back,
            home_link=back + "index.html",
            home_active="",
            sidebar_html=sidebar,
            breadcrumb_html=breadcrumb,
            content_html=body_html,
        )
        out_path.write_text(page, encoding="utf-8")
        print(f"  {rel_html}")

    # 4. 写 index.html
    index_content = _build_index_page(page_index, src)
    sidebar = _build_sidebar(page_index, Path("index.html"))
    index_html = PAGE_TEMPLATE.format(
        title="文档首页",
        assets_prefix="",
        home_link="index.html",
        home_active=' class="active"',
        sidebar_html=sidebar,
        breadcrumb_html="docs",
        content_html=index_content,
    )
    (out / "index.html").write_text(index_html, encoding="utf-8")
    print(f"  index.html")
    print(f"\nbuilt {len(md_files)} pages → {out}")
    print(f"open in browser: file://{out.resolve()}/index.html")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="render docs/*.md → docs-html/")
    parser.add_argument("--src", default="docs", type=Path)
    parser.add_argument("--out", default="docs-html", type=Path)
    args = parser.parse_args(argv)
    return build(args.src, args.out)


if __name__ == "__main__":
    sys.exit(main())
