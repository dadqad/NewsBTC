#!/usr/bin/env python3
"""One-click startup: collect news data and start the live dashboard server.

Usage:
    python start.py              # collect Jin10 news + start server
    python start.py --sec        # also try SEC sources (usually returns few items)
    python start.py --no-collect # skip initial collection, just start server
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path


def main() -> int:
    include_sec = "--sec" in sys.argv
    skip_collect = "--no-collect" in sys.argv

    base = Path(__file__).resolve().parent
    data_dirs = [
        base / "data" / "message_news",
        base / "data" / "jin10_news",
    ]
    for d in data_dirs:
        d.mkdir(parents=True, exist_ok=True)

    if not skip_collect:
        print("=" * 50)
        print(" Step 1: collecting Jin10 macro news ...")
        print("=" * 50)
        cmd = [
            sys.executable,
            str(base / "sec_btc_eth_news_summarizer.py"),
            "--output-dir", str(base / "data" / "jin10_news"),
            "--limit-per-source", "25",
        ]
        if not include_sec:
            cmd.append("--no-sec")
        result = subprocess.run(cmd, capture_output=True, text=True)
        print(result.stdout.strip())
        if result.stderr:
            for line in result.stderr.strip().split("\n"):
                if line.startswith("warning"):
                    print(f"  {line}")

        print("")
        print("=" * 50)
        print(" Step 2: building static dashboard ...")
        print("=" * 50)
        subprocess.run(
            [
                sys.executable,
                str(base / "build_news_dashboard.py"),
                "--input", str(base / "data" / "jin10_news" / "latest.jsonl"),
                "--output", str(base / "dashboard.html"),
            ],
        )

    print("")
    print("=" * 50)
    print(" Step 3: starting live dashboard server ...")
    print("=" * 50)
    static_path = base / "dashboard.html"
    print(f" Static dashboard: file:///{static_path.as_posix()}")
    print(f" Live dashboard:   http://127.0.0.1:8765")
    print("=" * 50)
    print("")

    server = subprocess.Popen(
        [
            sys.executable,
            str(base / "realtime_dashboard_server.py"),
            "--config", str(base / "config.yaml"),
            "--snapshot", str(base / "data" / "jin10_news" / "latest.jsonl"),
        ],
    )
    try:
        server.wait()
    except KeyboardInterrupt:
        print("\nshutting down ...")
        server.terminate()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
