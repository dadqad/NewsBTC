#!/usr/bin/env python3
"""Serve a live BTC/ETH message dashboard with background collection."""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import urllib.error
from dataclasses import asdict
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from config_loader import load_simple_yaml
from sec_btc_eth_news_summarizer import collect, fetch_json


HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>BTC/ETH 实时消息行情面板</title>
  <style>
    :root {
      --bg: #f5f7fa;
      --panel: #fff;
      --line: #dbe2ea;
      --text: #182230;
      --muted: #667085;
      --blue: #2563eb;
      --green: #16803c;
      --red: #c0392b;
      --amber: #a15c07;
      --chip: #eef2f6;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: "Microsoft YaHei", "Segoe UI", Arial, sans-serif;
      font-size: 14px;
    }
    header {
      position: sticky;
      top: 0;
      z-index: 10;
      background: #fff;
      border-bottom: 1px solid var(--line);
      padding: 16px 24px 12px;
    }
    h1 { margin: 0 0 8px; font-size: 22px; letter-spacing: 0; }
    .subline { display: flex; flex-wrap: wrap; gap: 12px; color: var(--muted); align-items: center; }
    main { max-width: 1540px; margin: 0 auto; padding: 18px 24px 28px; }
    .cards { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; }
    .metric, .panel {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
    }
    .metric { min-height: 88px; padding: 13px 14px; }
    .metric-label { color: var(--muted); font-size: 12px; margin-bottom: 8px; }
    .metric-value { font-size: 25px; line-height: 1.1; font-weight: 760; }
    .metric-note { color: var(--muted); margin-top: 7px; font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .toolbar { display: grid; grid-template-columns: 1fr repeat(4, minmax(118px, 150px)); gap: 10px; margin-bottom: 16px; }
    input, select, button {
      height: 36px;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: #fff;
      color: var(--text);
      padding: 0 10px;
      font: inherit;
      min-width: 0;
    }
    button { cursor: pointer; font-weight: 650; }
    button.primary { background: var(--blue); border-color: var(--blue); color: #fff; }
    .layout { display: grid; grid-template-columns: minmax(340px, 0.85fr) minmax(0, 1.6fr); gap: 16px; align-items: start; }
    .panel { overflow: hidden; }
    .panel-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 14px 16px;
      border-bottom: 1px solid var(--line);
    }
    .panel-title { margin: 0; font-size: 15px; font-weight: 740; }
    .market-list, .status-list { padding: 12px; }
    .market-row { display: grid; grid-template-columns: 72px 1fr auto; gap: 12px; align-items: center; padding: 10px 4px; border-bottom: 1px solid #eef1f5; }
    .market-row:last-child { border-bottom: 0; }
    .coin { font-size: 18px; font-weight: 800; }
    .price { font-size: 20px; font-weight: 760; }
    .change { font-weight: 730; }
    .positive { color: var(--green); }
    .negative { color: var(--red); }
    .neutral { color: var(--amber); }
    .bar { height: 8px; background: #edf1f7; border-radius: 999px; overflow: hidden; margin-top: 6px; }
    .bar span { display: block; height: 100%; background: var(--blue); border-radius: 999px; }
    .status-row { display: grid; grid-template-columns: 128px 1fr; gap: 10px; padding: 7px 4px; color: var(--muted); border-bottom: 1px solid #eef1f5; }
    .status-row:last-child { border-bottom: 0; }
    .event { padding: 13px 16px; border-bottom: 1px solid #eef1f5; }
    .event:last-child { border-bottom: 0; }
    .event-top { display: flex; justify-content: space-between; gap: 12px; align-items: center; margin-bottom: 7px; }
    .event-title { margin: 0; font-size: 15px; line-height: 1.45; font-weight: 760; }
    .event-title a { color: var(--text); text-decoration: none; }
    .event-title a:hover { color: var(--blue); }
    .chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0; }
    .chip { display: inline-flex; align-items: center; height: 24px; padding: 0 8px; border-radius: 999px; background: var(--chip); color: #344054; font-size: 12px; white-space: nowrap; }
    .bias-positive { color: var(--green); background: #e9f7ee; }
    .bias-negative { color: var(--red); background: #fbebe9; }
    .bias-neutral { color: var(--amber); background: #fff4d6; }
    .summary { margin: 0; color: #344054; line-height: 1.6; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
    .small { color: var(--muted); font-size: 12px; }
    .empty { padding: 28px 16px; color: var(--muted); text-align: center; }
    @media (max-width: 1100px) {
      .cards { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .layout { grid-template-columns: 1fr; }
      .toolbar { grid-template-columns: 1fr 1fr; }
    }
    @media (max-width: 640px) {
      header, main { padding-left: 14px; padding-right: 14px; }
      .cards, .toolbar { grid-template-columns: 1fr; }
      .market-row { grid-template-columns: 56px 1fr; }
      .market-row .change { grid-column: 2; }
    }
  </style>
</head>
<body>
  <header>
    <h1>BTC/ETH 实时消息行情面板</h1>
    <div class="subline">
      <span id="dataStatus">连接中</span>
      <span>最近采集：<span id="lastFetch">-</span></span>
      <span>页面自动刷新：<span id="refreshHint">-</span></span>
    </div>
  </header>
  <main>
    <section class="cards">
      <div class="metric"><div class="metric-label">消息总数</div><div class="metric-value" id="totalCount">0</div><div class="metric-note">当前筛选结果</div></div>
      <div class="metric"><div class="metric-label">高优先级</div><div class="metric-value" id="highCount">0</div><div class="metric-note">priority_score ≥ 80</div></div>
      <div class="metric"><div class="metric-label">负面/风险</div><div class="metric-value negative" id="riskCount">0</div><div class="metric-note">directional_bias = negative</div></div>
      <div class="metric"><div class="metric-label">X/Twitter</div><div class="metric-value" id="xCount">0</div><div class="metric-note">特朗普 / 马斯克</div></div>
      <div class="metric"><div class="metric-label">最高优先级</div><div class="metric-value" id="topScore">0</div><div class="metric-note" id="topType">-</div></div>
    </section>
    <section class="toolbar">
      <input id="searchBox" type="search" placeholder="搜索标题、摘要、关键词">
      <select id="sourceFilter"></select>
      <select id="typeFilter"></select>
      <select id="biasFilter">
        <option value="">全部方向</option>
        <option value="negative">负面/风险</option>
        <option value="positive">正面</option>
        <option value="neutral_or_mixed">中性/混合</option>
      </select>
      <button class="primary" id="manualRefresh">立即刷新</button>
    </section>
    <section class="layout">
      <div>
        <div class="panel">
          <div class="panel-head"><h2 class="panel-title">BTC/ETH 行情</h2><span class="small" id="marketStatus">等待刷新</span></div>
          <div class="market-list" id="marketList"></div>
        </div>
        <div class="panel" style="margin-top:16px">
          <div class="panel-head"><h2 class="panel-title">采集状态</h2><span class="small" id="errorCount">0 errors</span></div>
          <div class="status-list" id="statusList"></div>
        </div>
      </div>
      <div class="panel">
        <div class="panel-head"><h2 class="panel-title">消息事件流</h2><span class="small" id="resultCount">0 条</span></div>
        <div id="eventList"></div>
      </div>
    </section>
  </main>
  <script>
    const config = { pollSeconds: Number("__POLL_SECONDS__") };
    const state = { items: [], filtered: [], meta: {}, market: null, filtersReady: false };
    const $ = (id) => document.getElementById(id);
    const fmt = (value, digits = 2) => Number(value).toLocaleString("en-US", { maximumFractionDigits: digits, minimumFractionDigits: digits });

    function normalizeItems(items) {
      return items.map((item) => ({
        ...item,
        priority_score: Number(item.priority_score || 0),
        title: item.title || "",
        summary: item.summary || "",
        source: item.source || "unknown",
        event_type: item.event_type || "other",
        directional_bias: item.directional_bias || "neutral_or_mixed",
        matched_terms: Array.isArray(item.matched_terms) ? item.matched_terms : [],
        assets: Array.isArray(item.assets) ? item.assets : []
      })).sort((a, b) => b.priority_score - a.priority_score);
    }

    async function fetchJson(url) {
      const response = await fetch(url, { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    }

    async function refreshAll() {
      await Promise.allSettled([loadNews(), loadMarket()]);
    }

    async function loadNews() {
      try {
        const payload = await fetchJson("/api/news");
        state.items = normalizeItems(payload.items || []);
        state.meta = payload.meta || {};
        $("dataStatus").textContent = state.meta.running ? "后台采集中" : "已连接";
        $("lastFetch").textContent = state.meta.last_fetch || "-";
        $("refreshHint").textContent = `${config.pollSeconds}s`;
        updateFilters();
        render();
      } catch (error) {
        $("dataStatus").textContent = `连接失败：${error.message}`;
      }
    }

    async function loadMarket() {
      $("marketStatus").textContent = "刷新中";
      try {
        state.market = await fetchJson("/api/market");
        renderMarket();
        $("marketStatus").textContent = `已更新 ${new Date().toLocaleTimeString()}`;
      } catch (error) {
        $("marketStatus").textContent = "行情接口不可用";
        $("marketList").innerHTML = `<div class="empty">行情刷新失败，消息流仍可用。</div>`;
      }
    }

    function updateFilters() {
      const current = {
        source: $("sourceFilter").value,
        type: $("typeFilter").value,
      };
      fillSelect("sourceFilter", "全部来源", [...new Set(state.items.map((x) => x.source))], current.source);
      fillSelect("typeFilter", "全部事件", [...new Set(state.items.map((x) => x.event_type))], current.type);
    }

    function fillSelect(id, firstLabel, values, selected) {
      const select = $(id);
      select.innerHTML = `<option value="">${firstLabel}</option>` +
        values.sort().map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`).join("");
      if ([...select.options].some((option) => option.value === selected)) select.value = selected;
    }

    function render() {
      const q = $("searchBox").value.trim().toLowerCase();
      const source = $("sourceFilter").value;
      const type = $("typeFilter").value;
      const bias = $("biasFilter").value;
      state.filtered = state.items.filter((item) => {
        const haystack = [item.title, item.summary, item.source, item.event_type, item.directional_bias, ...item.matched_terms].join(" ").toLowerCase();
        return (!q || haystack.includes(q)) && (!source || item.source === source) && (!type || item.event_type === type) && (!bias || item.directional_bias === bias);
      });
      renderMetrics();
      renderStatus();
      renderEvents();
    }

    function renderMetrics() {
      const items = state.filtered;
      const top = items[0];
      $("totalCount").textContent = items.length;
      $("highCount").textContent = items.filter((x) => x.priority_score >= 80).length;
      $("riskCount").textContent = items.filter((x) => x.directional_bias === "negative").length;
      $("xCount").textContent = items.filter((x) => x.source_category === "social_x").length;
      $("topScore").textContent = top ? top.priority_score : 0;
      $("topType").textContent = top ? top.event_type : "-";
      $("resultCount").textContent = `${items.length} 条`;
    }

    function renderStatus() {
      const sourceCounts = state.meta.source_counts || {};
      const errors = state.meta.errors || [];
      $("errorCount").textContent = `${errors.length} errors`;
      const rows = [
        ["SEC", sourceCounts.sec || 0],
        ["金十 xnews", sourceCounts.jin10 || 0],
        ["X/Twitter", sourceCounts.x || 0],
        ["轮询间隔", `${state.meta.refresh_seconds || "-"}s`],
        ["最近错误", errors.slice(-1)[0] || "无"]
      ];
      $("statusList").innerHTML = rows.map(([k, v]) => `<div class="status-row"><strong>${escapeHtml(k)}</strong><span>${escapeHtml(v)}</span></div>`).join("");
    }

    function renderEvents() {
      const host = $("eventList");
      if (!state.filtered.length) {
        host.innerHTML = `<div class="empty">没有符合筛选条件的消息</div>`;
        return;
      }
      host.innerHTML = state.filtered.map((item) => {
        const biasClass = item.directional_bias === "negative" ? "bias-negative" : item.directional_bias === "positive" ? "bias-positive" : "bias-neutral";
        const terms = item.matched_terms.slice(0, 6).map((term) => `<span class="chip">${escapeHtml(term)}</span>`).join("");
        return `
          <article class="event">
            <div class="event-top">
              <span class="small">${escapeHtml(item.source)} · ${escapeHtml(item.published_date || item.fetched_at || "")}</span>
              <strong>${item.priority_score}</strong>
            </div>
            <h3 class="event-title"><a href="${escapeAttr(item.url)}" target="_blank" rel="noreferrer">${escapeHtml(item.title)}</a></h3>
            <div class="chips">
              <span class="chip">${escapeHtml(item.event_type)}</span>
              <span class="chip ${biasClass}">${escapeHtml(item.directional_bias)}</span>
              <span class="chip">${escapeHtml(item.assets.join("/"))}</span>
              ${terms}
            </div>
            <p class="summary">${escapeHtml(item.summary)}</p>
          </article>`;
      }).join("");
    }

    function renderMarket() {
      const data = state.market || {};
      const rows = [["BTC", data.bitcoin?.usd, data.bitcoin?.usd_24h_change], ["ETH", data.ethereum?.usd, data.ethereum?.usd_24h_change]];
      $("marketList").innerHTML = rows.map(([coin, price, change]) => {
        const cls = Number(change) >= 0 ? "positive" : "negative";
        const width = Math.min(Math.abs(Number(change || 0)) * 8, 100);
        return `<div class="market-row"><div class="coin">${coin}</div><div><div class="price">$${price ? fmt(price) : "-"}</div><div class="bar"><span style="width:${width}%"></span></div></div><div class="change ${cls}">${change ? `${fmt(change)}%` : "-"}</div></div>`;
      }).join("");
    }

    function escapeHtml(value) {
      return String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
    }
    function escapeAttr(value) { return escapeHtml(value || "#"); }

    ["searchBox", "sourceFilter", "typeFilter", "biasFilter"].forEach((id) => $(id).addEventListener("input", render));
    $("manualRefresh").addEventListener("click", refreshAll);
    refreshAll();
    setInterval(refreshAll, config.pollSeconds * 1000);
  </script>
</body>
</html>
"""


class NewsStore:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.items: dict[str, dict[str, Any]] = {}
        self.lock = threading.Lock()
        self.last_fetch = ""
        self.running = False
        self.errors: list[str] = []
        self.source_counts = {"sec": 0, "jin10": 0, "x": 0}
        self._has_snapshot = False

    def load_snapshot(self, path: Path) -> None:
        if not path.exists():
            return
        loaded = 0
        with path.open("r", encoding="utf-8") as file:
            for line in file:
                line = line.strip()
                if not line:
                    continue
                item = json.loads(line)
                key = item.get("id") or f"{item.get('source')}|{item.get('url')}"
                self.items[key] = item
                loaded += 1
        if loaded:
            self._has_snapshot = True
            self.last_fetch = f"loaded {loaded} snapshot items"

    def collect_once(self) -> None:
        with self.lock:
            if self.running:
                return
            self.running = True
        try:
            collected = collect(
                self.args.user_agent,
                self.args.limit_per_source,
                self.args.sleep_seconds,
                include_sec=not self.args.no_sec,
                include_jin10=not self.args.no_jin10,
                include_x=not self.args.no_x,
                x_bearer_token=self.args.x_bearer_token or None,
            )
            with self.lock:
                for item in collected:
                    row = asdict(item)
                    self.items[row["id"]] = row
                self.last_fetch = datetime.now(timezone.utc).isoformat()
                self.errors = self.errors[-20:]
                self.source_counts = {
                    "sec": sum(1 for item in self.items.values() if item.get("source", "").startswith("sec_")),
                    "jin10": sum(1 for item in self.items.values() if item.get("source") == "jin10_xnews"),
                    "x": sum(1 for item in self.items.values() if item.get("source_category") == "social_x"),
                }
        except Exception as exc:  # noqa: BLE001 - server should keep running.
            with self.lock:
                self.errors.append(f"{datetime.now(timezone.utc).isoformat()} {exc}")
        finally:
            with self.lock:
                self.running = False

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            items = sorted(self.items.values(), key=lambda item: item.get("priority_score", 0), reverse=True)
            return {
                "items": items[: self.args.max_items],
                "meta": {
                    "last_fetch": self.last_fetch,
                    "running": self.running,
                    "errors": self.errors[-5:],
                    "source_counts": self.source_counts,
                    "refresh_seconds": self.args.refresh_seconds,
                },
            }


def _first_existing_path(candidates: list[str]) -> str:
    for candidate in candidates:
        if Path(candidate).exists():
            return candidate
    return candidates[0] if candidates else "data/message_news/latest.jsonl"


def _apply_config(args: argparse.Namespace) -> argparse.Namespace:
    config = load_simple_yaml(args.config) if args.config else {}
    sources = config.get("sources", {}) if isinstance(config.get("sources", {}), dict) else {}
    x_config = config.get("x", {}) if isinstance(config.get("x", {}), dict) else {}

    if not getattr(args, "host", None):
        args.host = config.get("host", "127.0.0.1")
    if not getattr(args, "port", None):
        args.port = int(config.get("port", 8765))
    if args.refresh_seconds is None:
        args.refresh_seconds = int(config.get("refresh_seconds", 60))
    if args.poll_seconds is None:
        args.poll_seconds = int(config.get("poll_seconds", 30))
    if args.limit_per_source is None:
        args.limit_per_source = int(config.get("limit_per_source", 25))
    if args.max_items is None:
        args.max_items = int(config.get("max_items", 300))
    if args.sleep_seconds is None:
        args.sleep_seconds = float(config.get("sleep_seconds", 0.2))
    if not args.user_agent:
        args.user_agent = str(config.get("user_agent", "FactorQuantification research contact@example.com"))

    if not args.snapshot:
        candidates = config.get("snapshot_candidates", [])
        if not isinstance(candidates, list) or not candidates:
            candidates = [
                "data/message_news/latest.jsonl",
                "data/jin10_news/latest.jsonl",
                "data/jin10_news_test/latest.jsonl",
                "data/sec_news_test/latest.jsonl",
            ]
        args.snapshot = _first_existing_path([str(item) for item in candidates])

    if not args.no_sec:
        args.no_sec = not bool(sources.get("sec", True))
    if not args.no_jin10:
        args.no_jin10 = not bool(sources.get("jin10", True))
    if not args.no_x:
        args.no_x = not bool(sources.get("x", False))

    if not args.x_bearer_token:
        args.x_bearer_token = str(x_config.get("bearer_token", ""))

    return args


def background_loop(store: NewsStore) -> None:
    store.collect_once()
    while True:
        time.sleep(store.args.refresh_seconds)
        store.collect_once()


def make_handler(store: NewsStore, poll_seconds: int, user_agent: str) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - stdlib hook.
            if self.path in {"/", "/index.html"}:
                body = HTML.replace("__POLL_SECONDS__", str(poll_seconds)).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/api/news":
                self.write_json(store.snapshot())
                return
            if self.path == "/api/market":
                self.write_json(fetch_market(user_agent))
                return
            self.send_error(404)

        def log_message(self, format: str, *args: Any) -> None:
            print(f"{self.address_string()} - {format % args}", file=sys.stderr)

        def write_json(self, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def fetch_market(user_agent: str) -> dict[str, Any]:
    endpoints = [
        "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum&vs_currencies=usd&include_24hr_change=true",
        "https://api.binance.com/api/v3/ticker/24hr?symbols=%5B%22BTCUSDT%22,%22ETHUSDT%22%5D",
    ]
    errors: list[str] = []
    for url in endpoints:
        try:
            if "coingecko" in url:
                return fetch_json(url, user_agent)
            else:
                raw = fetch_json(url, user_agent)
                if isinstance(raw, list):
                    result: dict[str, dict[str, float]] = {}
                    for entry in raw:
                        symbol = entry.get("symbol", "")
                        coin = "bitcoin" if symbol == "BTCUSDT" else "ethereum"
                        result[coin] = {
                            "usd": float(entry.get("lastPrice", 0)),
                            "usd_24h_change": float(entry.get("priceChangePercent", 0)),
                        }
                    return result
                return raw
        except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError, ValueError) as exc:
            errors.append(f"{url.split('/')[2]}: {exc}")
            continue
    return {"error": "; ".join(errors)}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a live local BTC/ETH message dashboard.")
    parser.add_argument("--config", default="config.yaml", help="YAML config path.")
    parser.add_argument("--host", default="")
    parser.add_argument("--port", type=int)
    parser.add_argument("--refresh-seconds", type=int)
    parser.add_argument("--poll-seconds", type=int)
    parser.add_argument("--limit-per-source", type=int)
    parser.add_argument("--max-items", type=int)
    parser.add_argument("--sleep-seconds", type=float)
    parser.add_argument("--snapshot", default="")
    parser.add_argument("--no-sec", action="store_true")
    parser.add_argument("--no-jin10", action="store_true")
    parser.add_argument("--no-x", action="store_true", help="Skip Trump and Elon Musk X/Twitter timelines.")
    parser.add_argument("--x-bearer-token", default="", help="X API bearer token. Defaults to X_BEARER_TOKEN env var.")
    parser.add_argument(
        "--user-agent",
        default="",
        help="Identify this research collector.",
    )
    return _apply_config(parser.parse_args())


def main() -> int:
    args = parse_args()
    store = NewsStore(args)

    snapshot_path = Path(args.snapshot)
    store.load_snapshot(snapshot_path)

    print(f"snapshot={snapshot_path} ({len(store.items)} items)")
    print(f"sources: sec={not args.no_sec} jin10={not args.no_jin10} x={not args.no_x}")
    print(f"refresh_seconds={args.refresh_seconds}  poll_seconds={args.poll_seconds}")
    print("")

    worker = threading.Thread(target=background_loop, args=(store,), daemon=True)
    worker.start()

    server = ThreadingHTTPServer((args.host, args.port), make_handler(store, args.poll_seconds, args.user_agent))
    print(f"dashboard=http://{args.host}:{args.port}")
    print("press Ctrl+C to stop")
    print("")
    print("note: first collection may take 10-30s; data appears after it completes")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopping")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
