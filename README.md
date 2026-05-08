# BTC/ETH Message Data Summarizer

This workspace contains a small, dependency-free program for collecting and
summarizing high-priority message data that can affect BTC and ETH.

## Scope

Supported channels:

- SEC Press Releases
- SEC Speeches and Statements
- SEC Litigation Releases
- Jin10 xnews macro headlines: https://xnews.jin10.com/

The script filters SEC pages for BTC/ETH and general crypto regulatory
relevance. It filters Jin10 xnews for major macro/geopolitical messages:

- Big-event/headline tags: 大事, 头条
- Trump and US policy: 特朗普, 关税, 制裁
- Hormuz and Middle East risk: 霍尔木兹海峡, 美伊, 伊朗, 中东
- Oil and risk appetite: 原油, 油价, 停火, 战争, 避险
- US macro data: 美联储, 非农, 通胀

## Output Fields

Each record contains:

- `id`: stable item id
- `fetched_at`: UTC collection time
- `source`: SEC source name
- `source_category`: press release, speech/statement, litigation, or macro news
- `published_date`: date detected from the SEC page
- `title`: SEC item title
- `url`: SEC item URL
- `assets`: `BTC`, `ETH`, or both
- `event_type`: rule-based event label
- `directional_bias`: `positive`, `negative`, or `neutral_or_mixed`
- `priority_score`: 0-100 signal priority
- `summary`: compact event summary
- `matched_terms`: keywords used for classification

## Run

Run all supported sources:

```powershell
python .\sec_btc_eth_news_summarizer.py --output-dir .\data\message_news --limit-per-source 25
```

Run only Jin10 xnews:

```powershell
python .\sec_btc_eth_news_summarizer.py --no-sec --output-dir .\data\jin10_news --limit-per-source 50
```

Replace the default user agent with your project/contact string when deploying.

The script writes timestamped files and rolling latest files:

- `data/message_news/btc_eth_message_news_<timestamp>.jsonl`
- `data/message_news/btc_eth_message_news_<timestamp>.csv`
- `data/message_news/latest.jsonl`
- `data/message_news/latest.csv`

## Dashboard

Build a local dashboard from the latest JSONL files:

```powershell
python .\build_news_dashboard.py --output .\dashboard.html
```

Build from a specific file:

```powershell
python .\build_news_dashboard.py --input .\data\jin10_news\latest.jsonl --output .\dashboard.html
```

The dashboard embeds the message snapshot into the HTML file. It also tries to
refresh BTC/ETH spot prices from CoinGecko in the browser; if that API is not
reachable, the message dashboard still works.

## Live Dashboard

Run a local web service that refreshes data in the background and lets the page
poll fresh JSON without rebuilding HTML:

```powershell
Copy-Item .\config.yaml.example .\config.yaml
python .\realtime_dashboard_server.py
```

Open:

```text
http://127.0.0.1:8765
```

The live service reads `config.yaml` by default. Example:

```yaml
host: 127.0.0.1
port: 8765
refresh_seconds: 60
poll_seconds: 30
sources:
  sec: true
  jin10: true
  x: true
x:
  bearer_token: "YOUR_X_API_BEARER_TOKEN"
```

The live service supports:

- SEC official news
- Jin10 xnews macro headlines
- Trump X/Twitter timeline: `@realDonaldTrump`
- Elon Musk X/Twitter timeline: `@elonmusk`
- BTC/ETH spot price proxy from CoinGecko

X/Twitter requires an official X API bearer token. You can put it in
`config.yaml`:

```yaml
x:
  bearer_token: "YOUR_X_API_BEARER_TOKEN"
```

If the token is empty, the service skips the X sources and continues with SEC
and Jin10.

## Suggested Event Labels

Current labels include:

- `etf_approval`
- `etf_delay`
- `regulation_guidance`
- `enforcement`
- `lawsuit`
- `staking_regulation`
- `exchange_risk`
- `stablecoin_risk`
- `headline_breaking`
- `trump_policy`
- `hormuz_risk`
- `macro_geopolitical`
- `influential_account_tweet`
- `other_crypto_regulatory`

## Next Extensions

Good next steps:

- Add EDGAR ETF filing monitoring for BTC/ETH spot ETF issuers.
- Add Reuters/Bloomberg or verified X accounts as early-warning channels.
- Replace the rule summary with an LLM summary while keeping the same JSONL schema.
- Add a scheduler that runs every 15-60 minutes and appends only unseen items.
