from __future__ import annotations

import argparse
import json
import logging
import os
import re
from datetime import date
from pathlib import Path
from typing import Any, Dict, List

from src.mailer import send_digest_email
from src.scraper import get_yesterday_shanghai, scrape_fiapp_for_date
from src.summarizer import build_digest_markdown, extract_top_highlights

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
ARCHIVE_DIR = ROOT_DIR / "archive"
README_PATH = ROOT_DIR / "README.md"

MARKER_START = "<!-- ARCHIVE_TABLE_START -->"
MARKER_END = "<!-- ARCHIVE_TABLE_END -->"


def save_archive(
    archive_dir: Path,
    scrape_result: Dict[str, Any],
    markdown_text: str,
) -> Dict[str, Path]:
    archive_dir.mkdir(parents=True, exist_ok=True)
    target_date = scrape_result["target_date"]

    md_path = archive_dir / f"{target_date}.md"
    json_path = archive_dir / f"{target_date}.json"

    md_path.write_text(markdown_text, encoding="utf-8")
    json_path.write_text(
        json.dumps(scrape_result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("Saved archive files: %s, %s", md_path, json_path)
    return {"markdown": md_path, "json": json_path}


def update_readme_index(readme_path: Path, archive_dir: Path) -> None:
    if not readme_path.exists():
        return

    rows: List[str] = [
        "| 日期 (Asia/Shanghai) | 条数 | 核心亮点 | 完整记录 |",
        "| :--- | :---: | :--- | :---: |",
    ]

    json_files = sorted(archive_dir.glob("????-??-??.json"), reverse=True)
    for jf in json_files[:90]:
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
        except Exception:
            continue
        dt = data.get("target_date") or jf.stem
        items = data.get("items") or []
        highlights = extract_top_highlights(items, limit=2)
        preview = "；".join(highlights) if highlights else "当日无新增动态"
        preview = preview.replace("|", "｜")
        rows.append(
            f"| `{dt}` | {len(items)} | {preview} | [查看日报](archive/{dt}.md) |"
        )

    if len(rows) == 2:
        rows.append("| _暂无记录_ | - | 运行一次工作流后将自动生成每日归档 | - |")

    table_block = f"{MARKER_START}\n" + "\n".join(rows) + f"\n{MARKER_END}"
    content = readme_path.read_text(encoding="utf-8")

    if MARKER_START in content and MARKER_END in content:
        pattern = re.compile(
            re.escape(MARKER_START) + r".*?" + re.escape(MARKER_END),
            re.DOTALL,
        )
        updated = pattern.sub(table_block, content, count=1)
    else:
        updated = content.rstrip() + "\n\n## 历史每日记录\n\n" + table_block + "\n"

    readme_path.write_text(updated, encoding="utf-8")
    logger.info("Updated README archive index (%d entries).", len(json_files))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scrape yesterday's fiapp.pro/zh feed, archive Markdown, and email digest."
    )
    parser.add_argument(
        "--date",
        dest="target_date",
        default=os.getenv("TARGET_DATE", "").strip(),
        help="Target date in YYYY-MM-DD (Asia/Shanghai). Defaults to yesterday.",
    )
    parser.add_argument(
        "--prefer-playwright",
        action="store_true",
        default=os.getenv("PREFER_PLAYWRIGHT", "").strip() in ("1", "true", "yes"),
        help="Use Playwright browser scraping directly instead of trying /api/feed first.",
    )
    parser.add_argument(
        "--skip-email",
        action="store_true",
        default=os.getenv("SKIP_EMAIL", "").strip() in ("1", "true", "yes"),
        help="Archive locally without sending email.",
    )
    parser.add_argument(
        "--require-email",
        action="store_true",
        help="Exit non-zero if email could not be sent.",
    )
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )
    args = parse_args()

    target: date = (
        date.fromisoformat(args.target_date)
        if args.target_date
        else get_yesterday_shanghai()
    )
    logger.info("Starting Fiapp daily digest for %s (Asia/Shanghai)...", target.isoformat())

    scrape_result = scrape_fiapp_for_date(
        target_date=target,
        prefer_playwright=args.prefer_playwright,
    )
    digest = build_digest_markdown(scrape_result)

    save_archive(ARCHIVE_DIR, scrape_result, digest["markdown"])
    update_readme_index(README_PATH, ARCHIVE_DIR)

    if args.skip_email:
        logger.info("--skip-email set; skipping email delivery.")
    else:
        sent = send_digest_email(
            subject=digest["subject"],
            markdown_body=digest["markdown"],
            html_body=digest["html"],
        )
        if args.require_email and not sent:
            logger.error("Email delivery was required but SMTP credentials are missing.")
            return 1

    logger.info(
        "Completed Fiapp digest for %s: %d items archived.",
        target.isoformat(),
        scrape_result["matched_count"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
