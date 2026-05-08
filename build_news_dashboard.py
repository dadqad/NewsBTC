#!/usr/bin/env python3
"""Build a local HTML dashboard for BTC/ETH message and market data."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


HTML_TEMPLATE = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>BTC/ETH 消息面行情面板</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f6f7f9;
      --panel: #ffffff;
      --line: #dde2ea;
      --text: #17202a;
      --muted: #667085;
      --blue: #2563eb;
      --green: #17803d;
      --red: #c24135;
      --amber: #a16207;
      --chip: #eef2f7;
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
      border-bottom: 1px solid var(--line);
      background: #fff;
      padding: 18px 24px 14px;
      position: sticky;
      top: 0;
      z-index: 10;
    }
    h1 {
      margin: 0 0 10px;
      font-size: 22px;
      line-height: 1.25;
      letter-spacing: 0;
    }
    .subline {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
      color: var(--muted);
    }
    main {
      padding: 18px 24px 28px;
      max-width: 1500px;
      margin: 0 auto;
    }
    .grid {
      display: grid;
      grid-template-columns: 1.1fr 1.6fr;
      gap: 16px;
      align-items: start;
    }
    .panel {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      overflow: hidden;
    }
    .panel-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 14px 16px;
      border-bottom: 1px solid var(--line);
    }
    .panel-title {
      margin: 0;
      font-size: 15px;
      font-weight: 700;
    }
    .cards {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
      margin-bottom: 16px;
    }
    .metric {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 13px 14px;
      min-height: 88px;
    }
    .metric-label {
      color: var(--muted);
      font-size: 12px;
      margin-bottom: 8px;
    }
    .metric-value {
      font-size: 25px;
      font-weight: 750;
      line-height: 1.1;
    }
    .metric-note {
      color: var(--muted);
      margin-top: 7px;
      font-size: 12px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .toolbar {
      display: grid;
      grid-template-columns: 1fr repeat(4, minmax(120px, 150px));
      gap: 10px;
      margin-bottom: 16px;
    }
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
    button {
      cursor: pointer;
      font-weight: 650;
    }
    button.primary {
      background: var(--blue);
      border-color: var(--blue);
      color: #fff;
    }
    .market-list, .signal-list {
      padding: 12px;
    }
    .market-row {
      display: grid;
      grid-template-columns: 74px 1fr auto;
      gap: 12px;
      align-items: center;
      padding: 10px 4px;
      border-bottom: 1px solid #eef1f5;
    }
    .market-row:last-child { border-bottom: 0; }
    .coin {
      font-size: 18px;
      font-weight: 800;
    }
    .price {
      font-size: 19px;
      font-weight: 760;
    }
    .change { font-weight: 700; }
    .positive { color: var(--green); }
    .negative { color: var(--red); }
    .neutral { color: var(--amber); }
    .bar {
      height: 8px;
      background: #edf1f7;
      border-radius: 999px;
      overflow: hidden;
      margin-top: 6px;
    }
    .bar > span {
      display: block;
      height: 100%;
      background: var(--blue);
      border-radius: 999px;
    }
    .event {
      border-bottom: 1px solid #eef1f5;
      padding: 13px 16px;
    }
    .event:last-child { border-bottom: 0; }
    .event-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 7px;
    }
    .event-title {
      margin: 0;
      font-size: 15px;
      line-height: 1.45;
      font-weight: 760;
    }
    .event-title a {
      color: var(--text);
      text-decoration: none;
    }
    .event-title a:hover { color: var(--blue); }
    .chips {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin: 8px 0;
    }
    .chip {
      display: inline-flex;
      align-items: center;
      height: 24px;
      padding: 0 8px;
      border-radius: 999px;
      background: var(--chip);
      color: #344054;
      font-size: 12px;
      white-space: nowrap;
    }
    .chip.bias-positive { color: var(--green); background: #e9f7ee; }
    .chip.bias-negative { color: var(--red); background: #fbebe9; }
    .chip.bias-neutral { color: var(--amber); background: #fff4d6; }
    .summary {
      margin: 0;
      color: #344054;
      line-height: 1.6;
      display: -webkit-box;
      -webkit-line-clamp: 3;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }
    .small {
      color: var(--muted);
      font-size: 12px;
    }
    .empty {
      padding: 28px 16px;
      color: var(--muted);
      text-align: center;
    }
    @media (max-width: 1050px) {
      .grid { grid-template-columns: 1fr; }
      .cards { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .toolbar { grid-template-columns: 1fr 1fr; }
    }
    @media (max-width: 640px) {
      header, main { padding-left: 14px; padding-right: 14px; }
      .cards { grid-template-columns: 1fr; }
      .toolbar { grid-template-columns: 1fr; }
      .market-row { grid-template-columns: 56px 1fr; }
      .market-row .change { grid-column: 2; }
    }
  </style>
</head>
<body>
  <header>
    <h1>BTC/ETH 消息面行情面板</h1>
    <div class="subline">
      <span id="dataStatus">已加载本地快照</span>
      <span>数据时间：<span id="snapshotTime">-</span></span>
      <span>来源：SEC / 金十 xnews</span>
    </div>
  </header>

  <main>
    <section class="cards">
      <div class="metric">
        <div class="metric-label">消息总数</div>
        <div class="metric-value" id="totalCount">0</div>
        <div class="metric-note">当前筛选结果</div>
      </div>
      <div class="metric">
        <div class="metric-label">高优先级</div>
        <div class="metric-value" id="highCount">0</div>
        <div class="metric-note">priority_score ≥ 80</div>
      </div>
      <div class="metric">
        <div class="metric-label">负面/风险</div>
        <div class="metric-value negative" id="riskCount">0</div>
        <div class="metric-note">directional_bias = negative</div>
      </div>
      <div class="metric">
        <div class="metric-label">最高优先级</div>
        <div class="metric-value" id="topScore">0</div>
        <div class="metric-note" id="topType">-</div>
      </div>
    </section>

    <section class="toolbar" aria-label="筛选工具栏">
      <input id="searchBox" type="search" placeholder="搜索标题、摘要、关键词">
      <select id="sourceFilter"></select>
      <select id="typeFilter"></select>
      <select id="biasFilter">
        <option value="">全部方向</option>
        <option value="negative">负面/风险</option>
        <option value="positive">正面</option>
        <option value="neutral_or_mixed">中性/混合</option>
      </select>
      <button class="primary" id="refreshMarket">刷新行情</button>
    </section>

    <section class="grid">
      <div class="panel">
        <div class="panel-head">
          <h2 class="panel-title">BTC/ETH 行情</h2>
          <span class="small" id="marketStatus">等待刷新</span>
        </div>
        <div class="market-list" id="marketList"></div>
      </div>

      <div class="panel">
        <div class="panel-head">
          <h2 class="panel-title">消息事件流</h2>
          <span class="small" id="resultCount">0 条</span>
        </div>
        <div id="eventList"></div>
      </div>
    </section>
  </main>

  <script id="embeddedData" type="application/json">__DATA__</script>
  <script>
    const rawItems = JSON.parse(document.getElementById("embeddedData").textContent || "[]");
    const state = { items: normalizeItems(rawItems), filtered: [] };

    const $ = (id) => document.getElementById(id);
    const formatNumber = (value, digits = 2) =>
      Number(value).toLocaleString("en-US", { maximumFractionDigits: digits, minimumFractionDigits: digits });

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

    function initFilters() {
      fillSelect("sourceFilter", "全部来源", [...new Set(state.items.map((x) => x.source))]);
      fillSelect("typeFilter", "全部事件", [...new Set(state.items.map((x) => x.event_type))]);
      ["searchBox", "sourceFilter", "typeFilter", "biasFilter"].forEach((id) => {
        $(id).addEventListener("input", render);
      });
      $("refreshMarket").addEventListener("click", loadMarket);
    }

    function fillSelect(id, firstLabel, values) {
      const select = $(id);
      select.innerHTML = `<option value="">${firstLabel}</option>` +
        values.sort().map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`).join("");
    }

    function render() {
      const q = $("searchBox").value.trim().toLowerCase();
      const source = $("sourceFilter").value;
      const type = $("typeFilter").value;
      const bias = $("biasFilter").value;

      state.filtered = state.items.filter((item) => {
        const haystack = [item.title, item.summary, item.source, item.event_type, item.directional_bias, ...item.matched_terms].join(" ").toLowerCase();
        return (!q || haystack.includes(q)) &&
          (!source || item.source === source) &&
          (!type || item.event_type === type) &&
          (!bias || item.directional_bias === bias);
      });

      renderMetrics();
      renderEvents();
    }

    function renderMetrics() {
      const items = state.filtered;
      const top = items[0];
      $("totalCount").textContent = items.length;
      $("highCount").textContent = items.filter((x) => x.priority_score >= 80).length;
      $("riskCount").textContent = items.filter((x) => x.directional_bias === "negative").length;
      $("topScore").textContent = top ? top.priority_score : 0;
      $("topType").textContent = top ? top.event_type : "-";
      $("resultCount").textContent = `${items.length} 条`;
      const latest = state.items.map((x) => x.fetched_at).filter(Boolean).sort().pop();
      $("snapshotTime").textContent = latest || "-";
    }

    function renderEvents() {
      const host = $("eventList");
      if (!state.filtered.length) {
        host.innerHTML = `<div class="empty">没有符合筛选条件的消息</div>`;
        return;
      }
      host.innerHTML = state.filtered.map((item) => {
        const biasClass = item.directional_bias === "negative" ? "bias-negative" :
          item.directional_bias === "positive" ? "bias-positive" : "bias-neutral";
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

    async function loadMarket() {
      $("marketStatus").textContent = "刷新中";
      try {
        const url = "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum&vs_currencies=usd&include_24hr_change=true";
        const response = await fetch(url, { cache: "no-store" });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const data = await response.json();
        renderMarket(data);
        $("marketStatus").textContent = `已更新 ${new Date().toLocaleTimeString()}`;
      } catch (error) {
        $("marketStatus").textContent = "行情接口不可用";
        $("marketList").innerHTML = `
          <div class="empty">
            实时价格拉取失败。消息面板仍可使用；联网后点击刷新行情。
          </div>`;
      }
    }

    function renderMarket(data) {
      const rows = [
        ["BTC", data.bitcoin?.usd, data.bitcoin?.usd_24h_change],
        ["ETH", data.ethereum?.usd, data.ethereum?.usd_24h_change]
      ];
      $("marketList").innerHTML = rows.map(([coin, price, change]) => {
        const cls = Number(change) >= 0 ? "positive" : "negative";
        const width = Math.min(Math.abs(Number(change || 0)) * 8, 100);
        return `
          <div class="market-row">
            <div class="coin">${coin}</div>
            <div>
              <div class="price">$${price ? formatNumber(price, 2) : "-"}</div>
              <div class="bar"><span style="width:${width}%"></span></div>
            </div>
            <div class="change ${cls}">${change ? `${formatNumber(change, 2)}%` : "-"}</div>
          </div>`;
      }).join("");
    }

    function escapeHtml(value) {
      return String(value).replace(/[&<>"']/g, (char) => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
      }[char]));
    }

    function escapeAttr(value) {
      return escapeHtml(value || "#");
    }

    initFilters();
    render();
    loadMarket();
  </script>
</body>
</html>
"""


def read_jsonl(path: Path) -> list[dict]:
    items: list[dict] = []
    if not path.exists():
        return items
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            items.append(json.loads(line))
    return items


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build a local BTC/ETH news dashboard HTML file.")
    parser.add_argument(
        "--input",
        action="append",
        default=[],
        help="JSONL input file. Can be passed multiple times.",
    )
    parser.add_argument("--output", default="dashboard.html", help="Output HTML file.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    input_paths = [Path(value) for value in args.input] or [
        Path("data/message_news/latest.jsonl"),
        Path("data/jin10_news/latest.jsonl"),
        Path("data/jin10_news_test/latest.jsonl"),
        Path("data/sec_news_test/latest.jsonl"),
    ]
    items: list[dict] = []
    seen: set[str] = set()
    for path in input_paths:
        for item in read_jsonl(path):
            key = item.get("id") or f"{item.get('source')}|{item.get('url')}|{item.get('title')}"
            if key in seen:
                continue
            seen.add(key)
            items.append(item)

    data = json.dumps(items, ensure_ascii=False)
    output = Path(args.output)
    output.write_text(HTML_TEMPLATE.replace("__DATA__", data), encoding="utf-8")
    print(f"items={len(items)}")
    print(f"html={output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
