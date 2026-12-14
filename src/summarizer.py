from __future__ import annotations

import html
import json
import logging
import os
import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    import markdown as md_lib
except ImportError:
    md_lib = None  # type: ignore[assignment]

try:
    import requests
except ImportError:
    requests = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

CATEGORY_ORDER = [
    "快讯",
    "新闻",
    "财报日历",
    "美股 SEC 文件",
    "行情异动",
    "其他动态",
]


def _sort_categories(categories: List[str]) -> List[str]:
    def key_fn(cat: str) -> tuple:
        if cat in CATEGORY_ORDER:
            return (0, CATEGORY_ORDER.index(cat), cat)
        return (1, 999, cat)

    return sorted(categories, key=key_fn)


def _generate_gemini_summary(
    target_date: str,
    items: List[Dict[str, Any]],
) -> Optional[str]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or not items:
        return None

    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    )

    # Cap context size so requests stay fast and reliable
    lines = []
    for idx, item in enumerate(items[:120], start=1):
        hhmm = (item.get("published_at_local") or "")[11:16]
        cat = item.get("category") or "动态"
        title = item.get("title") or ""
        tickers = ", ".join(item.get("tickers") or [])
        body = (item.get("body") or "").replace("\n", " ").strip()
        if len(body) > 180:
            body = body[:180] + "…"
        extra = f" | 标的: {tickers}" if tickers else ""
        snippet = f" — {body}" if body else ""
        lines.append(f"{idx}. [{hhmm}][{cat}] {title}{extra}{snippet}")

    prompt = (
        f"以下是金融行情与资讯平台 Fiapp (fiapp.pro/zh) 在 {target_date}（北京时间）发布的全部可见动态列表。\n"
        "请用简洁、客观、信息密度高的中文撰写一份《核心摘要》，包含：\n"
        "1. **当日焦点（3-5 条）**：提炼最重要或影响最大的宏观、美股、加密市场事件。\n"
        "2. **按主题速览**：按「美股与财报」「加密货币与链上」「行情异动与资金流」等实际出现的主题分组概括（没有内容的主题不写）。\n"
        "要求：严格基于所给信息，不编造数据；使用 Markdown 列表输出，总字数控制在 500 字以内。\n\n"
        + "\n".join(lines)
    )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2},
    }

    try:
        if requests is not None:
            resp = requests.post(
                endpoint,
                params={"key": api_key},
                json=payload,
                timeout=45,
            )
            resp.raise_for_status()
            data = resp.json()
        else:
            req = Request(
                f"{endpoint}?{urlencode({'key': api_key})}",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))

        candidates = data.get("candidates") or []
        if not candidates:
            return None
        parts = candidates[0].get("content", {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts).strip()
        return text or None
    except Exception as exc:
        logger.warning("Gemini summary skipped due to error: %s", exc)
        return None


def extract_top_highlights(items: List[Dict[str, Any]], limit: int = 3) -> List[str]:
    """Pick up to `limit` diverse headlines (preferring 快讯/新闻 and deduplicating same-ticker repeats)."""
    priority = [i for i in items if i.get("category") in ("快讯", "新闻", "财报日历", "美股 SEC 文件")]
    pool = priority if len(priority) >= limit else items
    highlights: List[str] = []
    seen_titles = set()
    seen_primary_tickers = set()

    for item in pool:
        title = (item.get("title") or "").strip().replace("|", "｜").replace("\n", " ")
        tickers = item.get("tickers") or []
        primary_ticker = tickers[0] if tickers else ""
        if not title or title in seen_titles:
            continue
        if primary_ticker and primary_ticker in seen_primary_tickers:
            continue
        seen_titles.add(title)
        if primary_ticker:
            seen_primary_tickers.add(primary_ticker)
        highlights.append(title[:60] + ("…" if len(title) > 60 else ""))
        if len(highlights) >= limit:
            break
    return highlights


def build_digest_markdown(scrape_result: Dict[str, Any]) -> Dict[str, Any]:
    target_date = scrape_result["target_date"]
    fetched_at = scrape_result["fetched_at"]
    items: List[Dict[str, Any]] = scrape_result.get("items") or []
    fallback_items: List[Dict[str, Any]] = scrape_result.get("latest_fallback") or []
    method = scrape_result.get("method", "api")

    ai_summary = _generate_gemini_summary(target_date, items) if items else None

    cat_counts = Counter(item.get("category") or "其他动态" for item in items)
    ticker_counts = Counter(
        t for item in items for t in (item.get("tickers") or []) if t
    )

    md_lines: List[str] = [
        f"# Fiapp 每日摘要（{target_date}）",
        "",
        f"> 数据来源：[fiapp.pro/zh](https://fiapp.pro/zh) · 时区：`Asia/Shanghai` · 抓取时间：`{fetched_at[:19].replace('T', ' ')}` · 抓取方式：`{method}`",
        "",
    ]

    if not items:
        md_lines.extend(
            [
                "## 当日概览",
                "",
                f"- 在 `https://fiapp.pro/zh` 上未检测到发布于 **{target_date}**（Asia/Shanghai）的可见动态（本次共扫描 {scrape_result.get('total_scanned', 0)} 条动态）。",
                "",
            ]
        )
        if fallback_items:
            md_lines.extend(["## 最近可见动态参考", ""])
            for item in fallback_items[:10]:
                ts = item.get("published_at_local", "")
                cat = item.get("category", "动态")
                title = item.get("title", "")
                url = item.get("url", "https://fiapp.pro/zh")
                md_lines.append(f"- `{ts}` **[{cat}]** [{title}]({url})")
            md_lines.append("")
    else:
        # Overview stats
        breakdown = " · ".join(
            f"{cat} {cat_counts[cat]} 条" for cat in _sort_categories(list(cat_counts.keys()))
        )
        md_lines.extend(
            [
                "## 当日概览",
                "",
                f"- **共抓取**：**{len(items)}** 条动态（{breakdown}）",
            ]
        )
        if ticker_counts:
            top_tickers = "、".join(
                f"`{sym}`({cnt})" for sym, cnt in ticker_counts.most_common(10)
            )
            md_lines.append(f"- **高频提及标的**：{top_tickers}")
        md_lines.append("")

        if ai_summary:
            md_lines.extend(
                [
                    "## AI 核心要点",
                    "",
                    ai_summary,
                    "",
                ]
            )

        # Group by category, sorted chronologically (newest first) within each category
        grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for item in items:
            grouped[item.get("category") or "其他动态"].append(item)

        md_lines.extend(["## 分类明细（按时间倒序）", ""])
        for cat in _sort_categories(list(grouped.keys())):
            cat_items = grouped[cat]
            md_lines.append(f"### {cat}（{len(cat_items)}）")
            md_lines.append("")
            for item in cat_items:
                hhmm = (item.get("published_at_local") or "")[11:16]
                title = (item.get("title") or "").strip()
                url = item.get("url") or "https://fiapp.pro/zh"
                tickers = item.get("tickers") or []
                body = (item.get("body") or "").strip()

                ticker_badge = ""
                if tickers:
                    ticker_badge = " " + " ".join(f"`{t}`" for t in tickers[:5])

                md_lines.append(f"- **`{hhmm}`** [{title}]({url}){ticker_badge}")
                if body:
                    clean_body = " ".join(ln.strip() for ln in body.splitlines() if ln.strip())
                    if len(clean_body) > 260:
                        clean_body = clean_body[:260] + "…"
                    md_lines.append(f"  - {clean_body}")
            md_lines.append("")

    markdown_text = "\n".join(md_lines).strip() + "\n"
    html_text = render_email_html(target_date, markdown_text)

    return {
        "subject": f"Fiapp 每日摘要（{target_date}）· 共 {len(items)} 条",
        "markdown": markdown_text,
        "html": html_text,
        "highlights": extract_top_highlights(items),
        "ai_summary_used": bool(ai_summary),
    }


def _fallback_markdown_to_html(markdown_text: str) -> str:
    """Minimal stdlib Markdown-to-HTML renderer when python-markdown is unavailable."""
    out: List[str] = []
    in_list = False

    def inline(text: str) -> str:
        escaped = html.escape(text)
        escaped = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<a href="\2">\1</a>', escaped)
        escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
        escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
        return escaped

    for raw_line in markdown_text.splitlines():
        line = raw_line.rstrip()
        stripped = line.lstrip()
        if not stripped:
            if in_list:
                out.append("</ul>")
                in_list = False
            continue
        if stripped.startswith("### "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h3>{inline(stripped[4:])}</h3>")
        elif stripped.startswith("## "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h2>{inline(stripped[3:])}</h2>")
        elif stripped.startswith("# "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h1>{inline(stripped[2:])}</h1>")
        elif stripped.startswith("> "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<blockquote>{inline(stripped[2:])}</blockquote>")
        elif stripped.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{inline(stripped[2:])}</li>")
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<p>{inline(stripped)}</p>")

    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def render_email_html(target_date: str, markdown_text: str) -> str:
    if md_lib is not None:
        body_html = md_lib.markdown(
            markdown_text,
            extensions=["extra", "sane_lists", "nl2br"],
        )
    else:
        body_html = _fallback_markdown_to_html(markdown_text)
    safe_title = html.escape(f"Fiapp 每日摘要（{target_date}）")
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<title>{safe_title}</title>
<style>
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    line-height: 1.65;
    color: #1f2328;
    background-color: #f6f8fa;
    margin: 0;
    padding: 20px;
  }}
  .container {{
    max-width: 760px;
    margin: 0 auto;
    background: #ffffff;
    border: 1px solid #d0d7de;
    border-radius: 10px;
    padding: 24px 28px;
  }}
  h1 {{
    font-size: 22px;
    margin-top: 0;
    border-bottom: 1px solid #eaeef2;
    padding-bottom: 10px;
  }}
  h2 {{
    font-size: 17px;
    margin-top: 22px;
    color: #0969da;
  }}
  h3 {{
    font-size: 15px;
    margin-top: 16px;
    color: #24292f;
  }}
  blockquote {{
    margin: 12px 0;
    padding: 8px 14px;
    color: #57606a;
    background: #f6f8fa;
    border-left: 4px solid #0969da;
    font-size: 13px;
  }}
  ul {{
    padding-left: 20px;
  }}
  li {{
    margin-bottom: 6px;
  }}
  code {{
    background: #eff1f3;
    padding: 1px 5px;
    border-radius: 4px;
    font-size: 12px;
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  }}
  a {{
    color: #0969da;
    text-decoration: none;
  }}
  a:hover {{
    text-decoration: underline;
  }}
</style>
</head>
<body>
  <div class="container">
    {body_html}
  </div>
</body>
</html>
"""
