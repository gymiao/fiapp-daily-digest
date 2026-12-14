from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen
from urllib.error import HTTPError

try:
    import requests
except ImportError:
    requests = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

SHANGHAI_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")
BASE_URL = "https://fiapp.pro"
ZH_FEED_URL = f"{BASE_URL}/zh"
API_FEED_URL = f"{BASE_URL}/api/feed"

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Referer": ZH_FEED_URL,
}


@dataclass
class FeedItem:
    id: str
    title: str
    url: str
    published_at_utc: str
    published_at_local: str
    category: str
    body: str = ""
    source: str = ""
    tickers: List[str] = field(default_factory=list)
    raw_kind: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def get_yesterday_shanghai(reference_now: Optional[datetime] = None) -> date:
    now = reference_now.astimezone(SHANGHAI_TZ) if reference_now else datetime.now(SHANGHAI_TZ)
    return (now - timedelta(days=1)).date()


def parse_iso_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _extract_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        for key in ("text", "zh", "content", "summary", "title", "original", "value"):
            if key in value:
                extracted = _extract_text(value[key])
                if extracted:
                    return extracted
        return ""
    if isinstance(value, list):
        parts = [_extract_text(v) for v in value]
        return "\n".join(p for p in parts if p)
    return str(value).strip()


def _render_template_headline_and_body(
    raw: Dict[str, Any],
    facts: Dict[str, Any],
) -> Tuple[str, str]:
    """Render Chinese title & details for Fiapp template-based signal cards."""
    headline = raw.get("headline") if isinstance(raw.get("headline"), dict) else {}
    slots = headline.get("slots") if isinstance(headline.get("slots"), dict) else {}
    merged = {**facts, **slots}
    kind = str(raw.get("kind") or facts.get("kind") or "").lower()
    asset = str(merged.get("asset") or "").strip()

    if kind == "volume_surge":
        mult = merged.get("multiple")
        mult_str = f"{float(mult):.1f}" if mult is not None else "?"
        title = f"{asset} 成交量放大至平均水平的 {mult_str} 倍".strip()
        vol = merged.get("volume")
        base_vol = merged.get("baselineVolume")
        parts = []
        if vol is not None and base_vol is not None:
            parts.append(f"窗口成交量 {vol:,.0f}（基准均值 {base_vol:,.0f}）")
        if merged.get("assetClass"):
            parts.append(f"市场: {merged['assetClass']}")
        return title, " · ".join(parts)

    if kind == "short_move":
        direction = "上涨" if str(merged.get("direction") or "").lower() == "up" else "下跌"
        ret = merged.get("returnFraction")
        pct_str = f"{abs(float(ret)) * 100:.1f}%" if ret is not None else ""
        mins_str = "短时"
        ws = parse_iso_datetime(merged.get("windowStart"))
        we = parse_iso_datetime(merged.get("windowEnd"))
        if ws and we and we > ws:
            mins = int(round((we - ws).total_seconds() / 60))
            if mins > 0:
                mins_str = f"{mins} 分钟内"
        title = f"{asset} {mins_str}{direction} {pct_str}".strip()
        ref_p = merged.get("referenceUsd")
        cur_p = merged.get("priceUsd")
        body = f"价格从 ${ref_p} 变动至 ${cur_p}" if ref_p is not None and cur_p is not None else ""
        return title, body

    if kind == "year_extreme":
        direction = "新高" if str(merged.get("direction") or "").lower() == "high" else "新低"
        obs = merged.get("observedUsd")
        prior = merged.get("priorExtremeUsd")
        title = f"{asset} 创近一年{direction}".strip()
        parts = []
        if obs is not None:
            parts.append(f"最新价 ${obs}")
        if prior is not None:
            parts.append(f"此前极值 ${prior}")
        if merged.get("session"):
            parts.append(f"交易日 {merged['session']}")
        return title, " · ".join(parts)

    if kind.startswith("sec_"):
        form = kind.replace("sec_", "").upper()
        codes = merged.get("itemCodes") or []
        code_str = f"（条款 {', '.join(str(c) for c in codes)}）" if codes else ""
        title = f"{asset} 提交 SEC {form} 文件{code_str}".strip()
        parts = []
        if merged.get("filedDate"):
            parts.append(f"提交日期 {merged['filedDate']}")
        if merged.get("accession"):
            parts.append(f"编号 {merged['accession']}")
        return title, " · ".join(parts)

    if kind.startswith("earnings"):
        actual = merged.get("actual")
        expected = merged.get("expected")
        surprise = merged.get("surprise")
        if actual is not None and expected is not None:
            diff = f"（超预期 {float(surprise):+.2f}）" if surprise is not None else ""
            title = f"{asset} 财报发布：实际 {actual} vs 预期 {expected}{diff}".strip()
        else:
            title = f"{asset} 财报日历动态".strip()
        parts = []
        if merged.get("period"):
            parts.append(f"报告期 {merged['period']}")
        if merged.get("prior") is not None:
            parts.append(f"前值 {merged['prior']}")
        if merged.get("reportDate"):
            parts.append(f"发布日 {merged['reportDate']}")
        return title, " · ".join(parts)

    # Generic fallback for any future template card so nothing is dropped
    tpl_key = str(headline.get("templateKey") or kind or "signal")
    label = f"{asset} · {tpl_key}" if asset else tpl_key
    summary_parts = [
        f"{k}={v}"
        for k, v in merged.items()
        if k not in ("kind", "asset", "windowStart", "windowEnd", "lookbackStart")
        and isinstance(v, (str, int, float, bool))
    ]
    return label, "，".join(summary_parts[:5])


def _infer_category(raw: Dict[str, Any], facts: Dict[str, Any]) -> str:
    kind = str(raw.get("kind") or facts.get("kind") or "").lower()
    source_label = raw.get("sourceLabel") if isinstance(raw.get("sourceLabel"), dict) else {}
    source_slots = source_label.get("slots") if isinstance(source_label.get("slots"), dict) else {}
    news_format = str(facts.get("newsFormat") or source_slots.get("newsFormat") or "").lower()
    category = str(facts.get("category") or raw.get("category") or "").strip()

    mapping = {
        "flash": "快讯",
        "brief": "快讯",
        "quick": "快讯",
        "news": "新闻",
        "article": "新闻",
        "volume_surge": "行情异动",
        "short_move": "行情异动",
        "year_extreme": "行情异动",
        "market": "行情异动",
        "quote": "行情异动",
        "price_alert": "行情异动",
        "anomaly": "行情异动",
        "earnings": "财报日历",
        "earnings_release": "财报日历",
        "earnings_calendar": "财报日历",
        "sec": "美股 SEC 文件",
        "sec_8k": "美股 SEC 文件",
        "sec_13f": "美股 SEC 文件",
        "sec_filing": "美股 SEC 文件",
        "filing": "美股 SEC 文件",
    }

    for token in (news_format, kind, category.lower()):
        if token in mapping:
            return mapping[token]
        if "flash" in token or "快讯" in token:
            return "快讯"
        if "earning" in token or "财报" in token:
            return "财报日历"
        if token.startswith("sec") or "filing" in token:
            return "美股 SEC 文件"
        if any(k in token for k in ("price", "volume", "quote", "market", "move", "spike", "extreme", "行情")):
            return "行情异动"
        if "news" in token or "新闻" in token:
            return "新闻"

    if category:
        return category
    return "其他动态"


def _extract_tickers(raw: Dict[str, Any], facts: Dict[str, Any]) -> List[str]:
    tickers: List[str] = []
    seen = set()

    def add_symbol(sym: Any) -> None:
        if not sym:
            return
        if isinstance(sym, dict):
            for k in ("symbol", "ticker", "displaySymbol", "code", "name"):
                if sym.get(k):
                    add_symbol(sym[k])
                    return
            return
        text = str(sym).strip()
        if text and text not in seen:
            seen.add(text)
            tickers.append(text)

    for container in (raw, facts):
        for key in ("relatedInstruments", "instruments", "symbols", "tickers", "instrument"):
            val = container.get(key)
            if isinstance(val, list):
                for entry in val:
                    add_symbol(entry)
            elif val:
                add_symbol(val)
    return tickers


def normalize_api_item(raw: Dict[str, Any]) -> Optional[FeedItem]:
    if not isinstance(raw, dict):
        return None
    item_id = str(raw.get("id") or "").strip()
    if not item_id:
        return None

    facts = raw.get("facts") if isinstance(raw.get("facts"), dict) else {}
    card_time = raw.get("cardTime") if isinstance(raw.get("cardTime"), dict) else {}

    dt_utc = None
    for candidate in (
        card_time.get("at"),
        facts.get("publishedAt"),
        raw.get("timelineAt"),
        raw.get("publishedAt"),
        raw.get("createdAt"),
    ):
        dt_utc = parse_iso_datetime(candidate)
        if dt_utc is not None:
            break
    if dt_utc is None:
        return None

    headline_obj = raw.get("headline")
    is_template = isinstance(headline_obj, dict) and headline_obj.get("type") == "template"

    if is_template:
        title, tpl_body = _render_template_headline_and_body(raw, facts)
    else:
        title = (
            _extract_text(headline_obj)
            or _extract_text(facts.get("title"))
            or _extract_text(raw.get("title"))
        )
        tpl_body = ""

    body_candidates = [
        raw.get("summary"),
        raw.get("body"),
        raw.get("description"),
        facts.get("summary"),
        facts.get("snippet"),
        facts.get("body"),
        facts.get("description"),
        facts.get("content"),
        tpl_body,
    ]
    body = ""
    for cand in body_candidates:
        text = _extract_text(cand)
        if text and text != title:
            body = text
            break

    if not title and body:
        title = body.splitlines()[0][:120]
    if not title:
        return None

    source = _extract_text(facts.get("source")) or _extract_text(facts.get("publisher")) or _extract_text(raw.get("source"))
    category = _infer_category(raw, facts)
    tickers = _extract_tickers(raw, facts)
    dt_local = dt_utc.astimezone(SHANGHAI_TZ)

    return FeedItem(
        id=item_id,
        title=title,
        url=f"{BASE_URL}/zh/feed/{item_id}",
        published_at_utc=dt_utc.isoformat().replace("+00:00", "Z"),
        published_at_local=dt_local.strftime("%Y-%m-%d %H:%M:%S"),
        category=category,
        body=body,
        source=source,
        tickers=tickers,
        raw_kind=str(raw.get("kind") or facts.get("kind") or ""),
    )


def _http_get_json(
    url: str,
    params: Dict[str, Any],
    timeout: int = 25,
    max_retries: int = 3,
) -> Tuple[int, Dict[str, Any]]:
    """Perform a GET request returning (status_code, parsed_json) with retry."""
    last_err: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        try:
            if requests is not None:
                resp = requests.get(url, params=params, headers=DEFAULT_HEADERS, timeout=timeout)
                if resp.status_code == 409:
                    return 409, {}
                resp.raise_for_status()
                return resp.status_code, resp.json()

            full_url = f"{url}?{urlencode(params)}" if params else url
            req = Request(full_url, headers=DEFAULT_HEADERS, method="GET")
            try:
                with urlopen(req, timeout=timeout) as resp:
                    status = getattr(resp, "status", 200)
                    body = resp.read().decode("utf-8")
                    return status, json.loads(body)
            except HTTPError as err:
                if err.code == 409:
                    return 409, {}
                raise
        except Exception as exc:
            last_err = exc
            if attempt < max_retries:
                backoff = attempt * 1.5
                logger.warning("GET %s failed (attempt %d/%d: %s); retrying in %.1fs...", url, attempt, max_retries, exc, backoff)
                time.sleep(backoff)
    assert last_err is not None
    raise last_err


def _fetch_via_api(
    target_date: date,
    max_pages: int = 35,
    page_limit: int = 20,
    pause_seconds: float = 0.5,
) -> Tuple[List[FeedItem], int]:
    """Fetch feed items via the public /api/feed pagination endpoint."""
    collected: Dict[str, FeedItem] = {}
    cursor: Optional[str] = None
    consecutive_older_pages = 0
    retries_409 = 0
    total_seen = 0

    for page_idx in range(max_pages):
        params: Dict[str, Any] = {
            "entry": "recommended",
            "locale": "zh",
            "limit": page_limit,
        }
        if cursor:
            params["cursor"] = cursor

        status, payload = _http_get_json(API_FEED_URL, params=params, timeout=25)
        if status == 409 and retries_409 < 3:
            # Snapshot expired because headSeq moved; reset cursor and continue.
            retries_409 += 1
            logger.info("API returned 409 (snapshot advanced), refreshing cursor (retry %d)", retries_409)
            cursor = None
            time.sleep(pause_seconds)
            continue

        raw_items = payload.get("items") or []
        if not raw_items:
            break

        page_dates: List[date] = []
        for raw in raw_items:
            item = normalize_api_item(raw)
            if not item:
                continue
            total_seen += 1
            collected[item.id] = item
            item_date = parse_iso_datetime(item.published_at_utc).astimezone(SHANGHAI_TZ).date()
            page_dates.append(item_date)

        # Because "recommended" is ranked/banded (not strictly monotonic),
        # only stop after 4 consecutive pages whose items are all older than target_date.
        if page_dates and max(page_dates) < target_date:
            consecutive_older_pages += 1
            if consecutive_older_pages >= 4:
                logger.info(
                    "Reached %d consecutive pages older than %s at page %d; stopping.",
                    consecutive_older_pages,
                    target_date.isoformat(),
                    page_idx + 1,
                )
                break
        else:
            consecutive_older_pages = 0

        next_cursor = payload.get("nextCursor")
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
        time.sleep(pause_seconds)

    return list(collected.values()), total_seen


def _extract_dom_articles(page: Any) -> List[FeedItem]:
    """Extract currently mounted <article> cards from the virtualized feed DOM."""
    raw_cards = page.evaluate(
        """() => {
            const articles = Array.from(document.querySelectorAll('article'));
            return articles.map(article => {
                const timeEl = article.querySelector('time[datetime]');
                const linkEl = article.querySelector('h3 a[href*="/feed/"], a[href*="/feed/"]');
                const h3 = article.querySelector('h3');
                const header = article.querySelector('div');
                const tickerLinks = Array.from(article.querySelectorAll('a[href*="/stocks/"], a[href*="/crypto/"]'))
                    .map(a => (a.textContent || '').trim())
                    .filter(Boolean);
                const fullText = (article.innerText || '').trim();
                return {
                    datetime: timeEl ? timeEl.getAttribute('datetime') : null,
                    href: linkEl ? linkEl.getAttribute('href') : null,
                    title: h3 ? (h3.innerText || '').trim() : (linkEl ? (linkEl.innerText || '').trim() : ''),
                    headerText: header ? (header.innerText || '').trim() : '',
                    tickers: tickerLinks,
                    fullText,
                };
            });
        }"""
    )

    items: List[FeedItem] = []
    for card in raw_cards or []:
        dt_utc = parse_iso_datetime(card.get("datetime"))
        href = (card.get("href") or "").strip()
        title = (card.get("title") or "").strip()
        if not dt_utc or not href or not title:
            continue
        item_id = href.rstrip("/").split("/")[-1]
        header_text = card.get("headerText") or ""
        category = _infer_category({"category": header_text}, {})

        # Build concise body excluding title and noisy UI button labels
        noise = {"分享", "显示原文", "让 Tick 解读这条动态"}
        lines = [
            ln.strip()
            for ln in (card.get("fullText") or "").splitlines()
            if ln.strip() and ln.strip() != title and ln.strip() not in noise
        ]
        # Drop the first metadata line if it duplicates header_text
        if lines and header_text and lines[0] in header_text:
            lines = lines[1:]
        body = "\n".join(lines[:4])

        dt_local = dt_utc.astimezone(SHANGHAI_TZ)
        items.append(
            FeedItem(
                id=item_id,
                title=title,
                url=urljoin(BASE_URL, href),
                published_at_utc=dt_utc.isoformat().replace("+00:00", "Z"),
                published_at_local=dt_local.strftime("%Y-%m-%d %H:%M:%S"),
                category=category,
                body=body,
                tickers=list(dict.fromkeys(card.get("tickers") or [])),
                raw_kind="dom",
            )
        )
    return items


def _fetch_via_playwright(
    target_date: date,
    max_scrolls: int = 45,
) -> Tuple[List[FeedItem], int]:
    """Hybrid Playwright scraper: captures both /api/feed JSON and virtualized DOM cards."""
    from playwright.sync_api import sync_playwright

    collected: Dict[str, FeedItem] = {}

    def on_response(response: Any) -> None:
        if "/api/feed" not in response.url or "/updates" in response.url:
            return
        if response.status != 200:
            return
        try:
            data = response.json()
        except Exception:
            return
        for raw in data.get("items") or []:
            item = normalize_api_item(raw)
            if item:
                collected[item.id] = item

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
            viewport={"width": 1440, "height": 1000},
            user_agent=DEFAULT_HEADERS["User-Agent"],
        )
        page = context.new_page()
        page.on("response", on_response)

        logger.info("Opening %s via Playwright...", ZH_FEED_URL)
        page.goto(ZH_FEED_URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_selector("article time[datetime]", timeout=30000)
        page.wait_for_timeout(1500)

        stale_scrolls = 0
        older_scrolls = 0

        for step in range(max_scrolls):
            before_count = len(collected)
            dom_items = _extract_dom_articles(page)
            dom_dates: List[date] = []
            for item in dom_items:
                # Prefer API-enriched items over DOM-only items
                if item.id not in collected or collected[item.id].raw_kind == "dom":
                    collected[item.id] = item
                item_date = parse_iso_datetime(item.published_at_utc).astimezone(SHANGHAI_TZ).date()
                dom_dates.append(item_date)

            if dom_dates and max(dom_dates) < target_date:
                older_scrolls += 1
                if older_scrolls >= 4:
                    logger.info("DOM passed %s for %d scrolls; stopping.", target_date.isoformat(), older_scrolls)
                    break
            else:
                older_scrolls = 0

            page.mouse.wheel(0, 1800)
            page.wait_for_timeout(1200)

            if len(collected) == before_count:
                stale_scrolls += 1
                if stale_scrolls >= 6:
                    logger.info("No new items after %d scrolls; stopping.", stale_scrolls)
                    break
            else:
                stale_scrolls = 0

        browser.close()

    return list(collected.values()), len(collected)


def filter_and_sort_items(
    items: Iterable[FeedItem],
    target_date: date,
) -> Tuple[List[FeedItem], List[FeedItem]]:
    """Return (items matching target_date in Asia/Shanghai, all items sorted desc)."""
    dedup: Dict[str, FeedItem] = {}
    for item in items:
        dedup[item.id] = item

    all_sorted = sorted(dedup.values(), key=lambda x: x.published_at_utc, reverse=True)
    matched: List[FeedItem] = []
    for item in all_sorted:
        dt = parse_iso_datetime(item.published_at_utc)
        if dt and dt.astimezone(SHANGHAI_TZ).date() == target_date:
            matched.append(item)

    # Sort target day's items newest-first
    matched.sort(key=lambda x: x.published_at_utc, reverse=True)
    return matched, all_sorted


def scrape_fiapp_for_date(
    target_date: Optional[date] = None,
    prefer_playwright: bool = False,
) -> Dict[str, Any]:
    """Scrape fiapp.pro/zh items for target_date (default: yesterday Asia/Shanghai)."""
    target = target_date or get_yesterday_shanghai()
    method_used = "api"
    all_items: List[FeedItem] = []
    error_notes: List[str] = []

    if not prefer_playwright:
        try:
            all_items, seen = _fetch_via_api(target)
            logger.info("API fetch collected %d unique items (%d raw entries)", len(all_items), seen)
        except Exception as exc:
            logger.warning("Direct API fetch failed (%s); falling back to Playwright.", exc)
            error_notes.append(f"API fallback triggered: {exc}")

    matched, all_sorted = filter_and_sort_items(all_items, target)

    if prefer_playwright or not all_items:
        method_used = "playwright"
        pw_items, _ = _fetch_via_playwright(target)
        logger.info("Playwright fetch collected %d unique items", len(pw_items))
        matched, all_sorted = filter_and_sort_items(pw_items, target)

    return {
        "target_date": target.isoformat(),
        "timezone": "Asia/Shanghai",
        "fetched_at": datetime.now(SHANGHAI_TZ).isoformat(),
        "source_url": ZH_FEED_URL,
        "method": method_used,
        "total_scanned": len(all_sorted),
        "matched_count": len(matched),
        "items": [item.to_dict() for item in matched],
        "latest_fallback": [item.to_dict() for item in all_sorted[:15]] if not matched else [],
        "notes": error_notes,
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    result = scrape_fiapp_for_date()
    print(
        json.dumps(
            {
                "target_date": result["target_date"],
                "method": result["method"],
                "total_scanned": result["total_scanned"],
                "matched_count": result["matched_count"],
                "sample": result["items"][:3],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
