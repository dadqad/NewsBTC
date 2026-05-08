#!/usr/bin/env python3
"""
Collect and summarize high-priority news for BTC/ETH message-driven signals.

The script intentionally uses only Python's standard library so it can run in a
fresh research workspace. It fetches SEC newsroom pages and Jin10 xnews macro
headlines, keeps BTC/ETH-relevant or BTC/ETH-impacting items, classifies the
event type, estimates directional risk, and writes JSONL and CSV files for
downstream factor research.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable


SEC_BASE = "https://www.sec.gov"
JIN10_BASE = "https://xnews.jin10.com"

SOURCES = [
    {
        "name": "sec_press_releases",
        "url": "https://www.sec.gov/newsroom/press-releases",
        "category": "press_release",
    },
    {
        "name": "sec_speeches_statements",
        "url": "https://www.sec.gov/newsroom/speeches-statements",
        "category": "speech_statement",
    },
    {
        "name": "sec_litigation_releases",
        "url": "https://www.sec.gov/enforcement-litigation/litigation-releases",
        "category": "litigation",
    },
]

JIN10_SOURCE = {
    "name": "jin10_xnews",
    "url": "https://xnews.jin10.com/",
    "category": "macro_news",
}

X_ACCOUNTS = [
    {
        "name": "x_realDonaldTrump",
        "username": "realDonaldTrump",
        "user_id": "25073877",
        "category": "social_x",
    },
    {
        "name": "x_elonmusk",
        "username": "elonmusk",
        "user_id": "44196397",
        "category": "social_x",
    },
]

ASSET_KEYWORDS = {
    "BTC": [
        "bitcoin",
        "btc",
        "spot bitcoin etf",
        "bitcoin etf",
        "bitcoin exchange-traded",
    ],
    "ETH": [
        "ether",
        "ethereum",
        "eth",
        "spot ether etf",
        "ethereum etf",
        "staking",
        "proof-of-stake",
    ],
}

GENERAL_CRYPTO_KEYWORDS = [
    "crypto",
    "crypto asset",
    "digital asset",
    "virtual currency",
    "blockchain",
    "token",
    "stablecoin",
    "defi",
    "exchange-traded product",
    "exchange traded product",
    "etf",
]

EVENT_RULES = [
    ("etf_approval", ["approves", "approved", "approval", "effective", "listing", "exchange-traded product", "etf"]),
    ("etf_delay", ["delays", "delay", "extends", "extension", "postpones", "institution of proceedings"]),
    ("regulation_guidance", ["guidance", "clarifies", "statement", "staff", "framework", "rules", "rulemaking"]),
    ("enforcement", ["charges", "charged", "settles", "settlement", "fraud", "unregistered", "violations"]),
    ("lawsuit", ["litigation", "complaint", "court", "sues", "lawsuit", "injunction"]),
    ("staking_regulation", ["staking", "stake", "proof-of-stake", "validator", "staking-as-a-service"]),
    ("exchange_risk", ["exchange", "broker", "dealer", "clearing", "custody", "custodian"]),
    ("stablecoin_risk", ["stablecoin", "reserve", "issuer"]),
    ("headline_breaking", ["突发", "头条", "hot", "new", "大事"]),
    ("trump_policy", ["特朗普", "trump", "关税", "制裁", "白宫", "美国总统"]),
    ("hormuz_risk", ["霍尔木兹", "hormuz", "海峡", "护航", "伊朗", "中东", "美伊"]),
    ("macro_geopolitical", ["地缘", "战争", "停火", "袭击", "冲突", "油价", "原油", "避险"]),
    ("influential_account_tweet", ["twitter", "tweet", "x.com", "elon", "musk", "tesla", "spacex", "xai"]),
]

POSITIVE_TERMS = [
    "approves",
    "approved",
    "approval",
    "effective",
    "exemptive",
    "permits",
    "clarifies",
    "withdraws",
]

NEGATIVE_TERMS = [
    "charges",
    "charged",
    "fraud",
    "unregistered",
    "violations",
    "delay",
    "delays",
    "denies",
    "suspends",
    "complaint",
    "injunction",
    "战争",
    "袭击",
    "封锁",
    "制裁",
    "冲突",
    "威胁",
    "关税",
    "霍尔木兹",
    "油价飙升",
    "避险",
]

CHINESE_POSITIVE_TERMS = [
    "停火",
    "和谈",
    "协议",
    "缓和",
    "解除限制",
    "批准",
    "降息",
]

JIN10_FOCUS_KEYWORDS = [
    "大事",
    "头条",
    "特朗普",
    "霍尔木兹",
    "美伊",
    "伊朗",
    "中东",
    "原油",
    "油价",
    "关税",
    "制裁",
    "停火",
    "战争",
    "避险",
    "美联储",
    "非农",
    "通胀",
]

X_FOCUS_KEYWORDS = [
    "bitcoin",
    "btc",
    "ethereum",
    "eth",
    "crypto",
    "doge",
    "tesla",
    "spacex",
    "xai",
    "tariff",
    "sanction",
    "iran",
    "hormuz",
    "oil",
    "fed",
    "rate",
    "inflation",
    "dollar",
    "war",
    "ceasefire",
    "trump",
    "musk",
]


@dataclass
class NewsItem:
    id: str
    fetched_at: str
    source: str
    source_category: str
    published_date: str
    title: str
    url: str
    assets: list[str]
    event_type: str
    directional_bias: str
    priority_score: int
    summary: str
    matched_terms: list[str]


class SECListingParser(HTMLParser):
    """Extract candidate SEC listing rows from newsroom pages."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[dict[str, str]] = []
        self._in_a = False
        self._href = ""
        self._text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        attrs_dict = {key: value or "" for key, value in attrs}
        href = attrs_dict.get("href", "")
        if href.startswith("/news/") or href.startswith("/litigation/"):
            self._in_a = True
            self._href = href
            self._text_parts = []

    def handle_data(self, data: str) -> None:
        if self._in_a:
            self._text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() != "a" or not self._in_a:
            return
        title = normalize_text(" ".join(self._text_parts))
        if len(title) >= 12:
            self.links.append({"title": title, "url": absolute_url(self._href)})
        self._in_a = False
        self._href = ""
        self._text_parts = []


class Jin10ListingParser(HTMLParser):
    """Extract Jin10 xnews detail cards from the homepage."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[dict[str, str]] = []
        self._in_a = False
        self._href = ""
        self._text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        attrs_dict = {key: value or "" for key, value in attrs}
        href = attrs_dict.get("href", "")
        if "/details/" in href:
            self._in_a = True
            self._href = href
            self._text_parts = []

    def handle_data(self, data: str) -> None:
        if self._in_a:
            self._text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() != "a" or not self._in_a:
            return
        title = normalize_text(" ".join(self._text_parts))
        if len(title) >= 8:
            self.links.append({"title": title, "url": absolute_url(self._href, JIN10_BASE)})
        self._in_a = False
        self._href = ""
        self._text_parts = []


class TextExtractor(HTMLParser):
    """Convert a SEC article page into readable text."""

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style", "nav", "footer"}:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "nav", "footer"} and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            text = normalize_text(data)
            if text:
                self.parts.append(text)

    def text(self) -> str:
        return normalize_text(" ".join(self.parts))


def normalize_text(value: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", value)).strip()


def absolute_url(url: str, base: str = SEC_BASE) -> str:
    return urllib.parse.urljoin(base, url)


def fetch_url(url: str, user_agent: str, timeout: int = 30, charset_override: str | None = None) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": user_agent,
            "Accept-Encoding": "identity",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        charset = charset_override or response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def fetch_json(
    url: str,
    user_agent: str,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
) -> dict:
    request_headers = {
        "User-Agent": user_agent,
        "Accept": "application/json",
    }
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, headers=request_headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return json.loads(response.read().decode(charset, errors="replace"))


def parse_listing(html_text: str) -> list[dict[str, str]]:
    parser = SECListingParser()
    parser.feed(html_text)
    seen: set[str] = set()
    items: list[dict[str, str]] = []
    for item in parser.links:
        title_lower = item["title"].lower()
        if item["url"].lower().endswith(".rss") or "rss feed" in title_lower:
            continue
        key = item["url"]
        if key in seen:
            continue
        seen.add(key)
        items.append(item)
    return items


def parse_jin10_listing(html_text: str) -> list[dict[str, str]]:
    parser = Jin10ListingParser()
    parser.feed(html_text)
    seen: set[str] = set()
    items: list[dict[str, str]] = []
    for item in parser.links:
        key = item["url"]
        if key in seen:
            continue
        seen.add(key)
        items.append(item)
    return items


def extract_article_text(html_text: str) -> str:
    parser = TextExtractor()
    parser.feed(html_text)
    return parser.text()


def detect_assets(text: str) -> list[str]:
    lowered = text.lower()
    assets = [
        asset for asset, keywords in ASSET_KEYWORDS.items()
        if any(keyword in lowered for keyword in keywords)
    ]
    if assets:
        return assets
    if any(keyword in lowered for keyword in GENERAL_CRYPTO_KEYWORDS):
        return ["BTC", "ETH"]
    return []


def classify_event(text: str) -> tuple[str, list[str]]:
    lowered = text.lower()
    best_type = "other_crypto_regulatory"
    best_matches: list[str] = []
    for event_type, keywords in EVENT_RULES:
        matches = [term for term in keywords if term in lowered]
        if len(matches) > len(best_matches):
            best_type = event_type
            best_matches = matches
    return best_type, best_matches


def infer_directional_bias(text: str) -> str:
    lowered = text.lower()
    pos = sum(1 for term in POSITIVE_TERMS if term in lowered)
    pos += sum(1 for term in CHINESE_POSITIVE_TERMS if term in text)
    neg = sum(1 for term in NEGATIVE_TERMS if term in lowered)
    if pos > neg:
        return "positive"
    if neg > pos:
        return "negative"
    return "neutral_or_mixed"


def score_priority(source_category: str, event_type: str, assets: list[str], text: str) -> int:
    score = 30
    if source_category == "litigation":
        score += 20
    if source_category == "macro_news":
        score += 12
    if source_category == "social_x":
        score += 18
    if event_type in {"etf_approval", "etf_delay", "enforcement", "staking_regulation"}:
        score += 25
    if event_type in {"hormuz_risk", "trump_policy", "headline_breaking", "macro_geopolitical"}:
        score += 20
    if "BTC" in assets and "ETH" in assets:
        score += 10
    elif assets:
        score += 6
    lowered = text.lower()
    if any(term in lowered for term in ["spot bitcoin", "spot ether", "ethereum", "bitcoin", "staking"]):
        score += 10
    if any(term in text for term in ["头条", "大事", "特朗普", "霍尔木兹", "美伊", "伊朗"]):
        score += 15
    if any(term in lowered for term in X_FOCUS_KEYWORDS):
        score += 12
    return min(score, 100)


def summarize(title: str, body_text: str, event_type: str, bias: str, assets: list[str]) -> str:
    sentences = split_sentences(body_text)
    relevant = []
    keywords = set(GENERAL_CRYPTO_KEYWORDS)
    for words in ASSET_KEYWORDS.values():
        keywords.update(words)
    keywords.update(term for _, terms in EVENT_RULES for term in terms)
    keywords.update(JIN10_FOCUS_KEYWORDS)
    keywords.update(X_FOCUS_KEYWORDS)

    for sentence in sentences:
        lowered = sentence.lower()
        if any(keyword in lowered for keyword in keywords):
            relevant.append(sentence)
        if len(relevant) == 2:
            break

    asset_text = "/".join(assets) if assets else "BTC/ETH"
    base = f"{asset_text} related item classified as {event_type}; directional read is {bias}."
    if relevant:
        return normalize_text(base + " " + " ".join(relevant))
    return normalize_text(base + " " + title)


def split_sentences(text: str) -> list[str]:
    compact = normalize_text(text)
    parts = re.split(r"(?<=[.!?。！？])\s*", compact)
    return [part.strip() for part in parts if 20 <= len(part.strip()) <= 450]


def extract_date_from_text(text: str) -> str:
    patterns = [
        r"\b(?:Jan\.|Feb\.|March|April|May|June|July|Aug\.|Sept\.|Oct\.|Nov\.|Dec\.)\s+\d{1,2},\s+\d{4}\b",
        r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+\d{4}\b",
        r"\b\d{4}-\d{2}-\d{2}\b",
        r"\b\d{1,2}月\d{1,2}日\b",
        r"\b\d{1,2}:\d{2}\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(0)
    return ""


def stable_id(source: str, url: str, title: str) -> str:
    digest = hashlib.sha256(f"{source}|{url}|{title}".encode("utf-8")).hexdigest()
    return digest[:16]


def build_item(
    source: dict[str, str],
    link: dict[str, str],
    article_text: str,
    fetched_at: str,
) -> NewsItem | None:
    title = link["title"]
    combined = normalize_text(f"{title}. {article_text}")
    assets = detect_assets(combined)
    if not assets:
        return None

    event_type, matches = classify_event(combined)
    bias = infer_directional_bias(combined)
    score = score_priority(source["category"], event_type, assets, combined)
    return NewsItem(
        id=stable_id(source["name"], link["url"], title),
        fetched_at=fetched_at,
        source=source["name"],
        source_category=source["category"],
        published_date=extract_date_from_text(article_text),
        title=title,
        url=link["url"],
        assets=assets,
        event_type=event_type,
        directional_bias=bias,
        priority_score=score,
        summary=summarize(title, article_text, event_type, bias, assets),
        matched_terms=matches,
    )


def is_jin10_focus_item(text: str) -> bool:
    return any(keyword.lower() in text.lower() for keyword in JIN10_FOCUS_KEYWORDS)


def build_jin10_item(
    source: dict[str, str],
    link: dict[str, str],
    article_text: str,
    fetched_at: str,
) -> NewsItem | None:
    title = link["title"]
    combined = normalize_text(f"{title}. {article_text}")
    if not is_jin10_focus_item(combined):
        return None

    event_type, matches = classify_event(combined)
    bias = infer_directional_bias(combined)
    assets = ["BTC", "ETH"]
    score = score_priority(source["category"], event_type, assets, combined)
    return NewsItem(
        id=stable_id(source["name"], link["url"], title),
        fetched_at=fetched_at,
        source=source["name"],
        source_category=source["category"],
        published_date=extract_date_from_text(combined),
        title=title,
        url=link["url"],
        assets=assets,
        event_type=event_type,
        directional_bias=bias,
        priority_score=score,
        summary=summarize(title, combined, event_type, bias, assets),
        matched_terms=matches,
    )


def build_x_tweet_item(account: dict[str, str], tweet: dict, fetched_at: str) -> NewsItem:
    text = normalize_text(tweet.get("text", ""))
    tweet_id = str(tweet.get("id", ""))
    username = account["username"]
    title_text = text[:180] + ("..." if len(text) > 180 else "")
    title = f"@{username}: {title_text}"
    url = f"https://x.com/{username}/status/{tweet_id}" if tweet_id else f"https://x.com/{username}"
    event_type, matches = classify_event(f"{username} {text}")
    if username.lower() == "realdonaldtrump" and event_type == "other_crypto_regulatory":
        event_type = "trump_policy"
        matches = matches or ["trump"]
    elif username.lower() == "elonmusk" and event_type == "other_crypto_regulatory":
        event_type = "influential_account_tweet"
        matches = matches or ["musk"]

    bias = infer_directional_bias(text)
    assets = ["BTC", "ETH"]
    score = score_priority(account["category"], event_type, assets, text)
    created_at = tweet.get("created_at", "")
    return NewsItem(
        id=stable_id(account["name"], url, title),
        fetched_at=fetched_at,
        source=account["name"],
        source_category=account["category"],
        published_date=created_at,
        title=title,
        url=url,
        assets=assets,
        event_type=event_type,
        directional_bias=bias,
        priority_score=score,
        summary=summarize(title, text, event_type, bias, assets),
        matched_terms=matches,
    )


def collect_sec(user_agent: str, limit_per_source: int, sleep_seconds: float, fetched_at: str) -> list[NewsItem]:
    results: list[NewsItem] = []

    for source in SOURCES:
        try:
            listing = fetch_url(source["url"], user_agent)
        except urllib.error.URLError as exc:
            print(f"warning: failed to fetch {source['url']}: {exc}", file=sys.stderr)
            continue

        links = parse_listing(listing)[:limit_per_source]
        for link in links:
            try:
                article_html = fetch_url(link["url"], user_agent)
                article_text = extract_article_text(article_html)
            except urllib.error.URLError as exc:
                print(f"warning: failed to fetch {link['url']}: {exc}", file=sys.stderr)
                continue

            item = build_item(source, link, article_text, fetched_at)
            if item:
                results.append(item)
            time.sleep(sleep_seconds)

    return results


def collect_x(
    user_agent: str,
    limit_per_source: int,
    fetched_at: str,
    bearer_token: str | None = None,
) -> list[NewsItem]:
    token = bearer_token or os.environ.get("X_BEARER_TOKEN", "")
    if not token:
        print("warning: X_BEARER_TOKEN is not set; skipping X/Twitter sources", file=sys.stderr)
        return []

    results: list[NewsItem] = []
    max_results = min(max(limit_per_source, 5), 100)
    for account in X_ACCOUNTS:
        params = urllib.parse.urlencode(
            {
                "max_results": max_results,
                "tweet.fields": "created_at,lang,public_metrics",
                "exclude": "retweets,replies",
            }
        )
        url = f"https://api.x.com/2/users/{account['user_id']}/tweets?{params}"
        try:
            payload = fetch_json(
                url,
                user_agent,
                headers={"Authorization": f"Bearer {token}"},
            )
        except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError) as exc:
            print(f"warning: failed to fetch X timeline @{account['username']}: {exc}", file=sys.stderr)
            continue

        for tweet in payload.get("data", [])[:limit_per_source]:
            results.append(build_x_tweet_item(account, tweet, fetched_at))

    return results


def collect_jin10(user_agent: str, limit_per_source: int, sleep_seconds: float, fetched_at: str) -> list[NewsItem]:
    results: list[NewsItem] = []
    try:
        listing = fetch_url(JIN10_SOURCE["url"], user_agent, charset_override="utf-8")
    except urllib.error.URLError as exc:
        print(f"warning: failed to fetch {JIN10_SOURCE['url']}: {exc}", file=sys.stderr)
        return results

    links = parse_jin10_listing(listing)[:limit_per_source]
    for link in links:
        try:
            article_html = fetch_url(link["url"], user_agent, charset_override="utf-8")
            article_text = extract_article_text(article_html)
        except urllib.error.URLError as exc:
            print(f"warning: failed to fetch {link['url']}: {exc}", file=sys.stderr)
            article_text = link["title"]

        item = build_jin10_item(JIN10_SOURCE, link, article_text, fetched_at)
        if item:
            results.append(item)
        time.sleep(sleep_seconds)

    return results


def collect(
    user_agent: str,
    limit_per_source: int,
    sleep_seconds: float,
    include_sec: bool,
    include_jin10: bool,
    include_x: bool = False,
    x_bearer_token: str | None = None,
) -> list[NewsItem]:
    fetched_at = datetime.now(timezone.utc).isoformat()
    results: list[NewsItem] = []

    if include_sec:
        results.extend(collect_sec(user_agent, limit_per_source, sleep_seconds, fetched_at))
    if include_jin10:
        results.extend(collect_jin10(user_agent, limit_per_source, sleep_seconds, fetched_at))
    if include_x:
        results.extend(collect_x(user_agent, limit_per_source, fetched_at, x_bearer_token))

    return dedupe_items(results)


def dedupe_items(items: Iterable[NewsItem]) -> list[NewsItem]:
    seen: set[str] = set()
    deduped: list[NewsItem] = []
    for item in sorted(items, key=lambda x: x.priority_score, reverse=True):
        if item.id in seen:
            continue
        seen.add(item.id)
        deduped.append(item)
    return deduped


def write_jsonl(items: list[NewsItem], path: Path) -> None:
    with path.open("w", encoding="utf-8") as file:
        for item in items:
            file.write(json.dumps(asdict(item), ensure_ascii=False) + "\n")


def write_csv(items: list[NewsItem], path: Path) -> None:
    fieldnames = list(asdict(items[0]).keys()) if items else list(NewsItem.__dataclass_fields__.keys())
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for item in items:
            row = asdict(item)
            row["assets"] = "|".join(row["assets"])
            row["matched_terms"] = "|".join(row["matched_terms"])
            writer.writerow(row)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Summarize BTC/ETH-impacting news into structured event data.")
    parser.add_argument("--output-dir", default="data/message_news", help="Directory for JSONL and CSV outputs.")
    parser.add_argument("--limit-per-source", type=int, default=25, help="Maximum listing links to inspect per source.")
    parser.add_argument("--sleep-seconds", type=float, default=0.2, help="Delay between article requests.")
    parser.add_argument("--no-sec", action="store_true", help="Skip SEC official sources.")
    parser.add_argument("--no-jin10", action="store_true", help="Skip Jin10 xnews macro headline source.")
    parser.add_argument("--include-x", action="store_true", help="Include X/Twitter timelines for Trump and Elon Musk.")
    parser.add_argument("--x-bearer-token", default="", help="X API bearer token. Defaults to X_BEARER_TOKEN env var.")
    parser.add_argument(
        "--user-agent",
        default="FactorQuantification research contact@example.com",
        help="Identify this research collector. Replace with your project/contact.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    items = collect(
        args.user_agent,
        args.limit_per_source,
        args.sleep_seconds,
        include_sec=not args.no_sec,
        include_jin10=not args.no_jin10,
        include_x=args.include_x,
        x_bearer_token=args.x_bearer_token or None,
    )
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    jsonl_path = output_dir / f"btc_eth_message_news_{timestamp}.jsonl"
    csv_path = output_dir / f"btc_eth_message_news_{timestamp}.csv"
    latest_jsonl = output_dir / "latest.jsonl"
    latest_csv = output_dir / "latest.csv"

    write_jsonl(items, jsonl_path)
    write_csv(items, csv_path)
    write_jsonl(items, latest_jsonl)
    write_csv(items, latest_csv)

    print(f"items={len(items)}")
    print(f"jsonl={jsonl_path}")
    print(f"csv={csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
