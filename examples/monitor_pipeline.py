"""Tail pipeline health and metrics in real time.

Usage::

    python examples/monitor_pipeline.py
    python examples/monitor_pipeline.py --interval 10 --iterations 30

Prints a compact one-line status every ``interval`` seconds. Exits
non-zero if a health check fails ``fail_streak`` times in a row.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import time

import httpx

HEALTH_URL = "http://localhost:8001/health"
METRICS_URL = "http://localhost:8001/metrics"
N8N_HEALTH_URL = "http://localhost:5678/healthz"


def fetch(client: httpx.Client, url: str) -> dict | None:
    """GET ``url`` and return JSON, or None on any failure."""
    try:
        response = client.get(url, timeout=3.0)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError:
        return None


def format_row(health: dict | None, metrics: dict | None, n8n_up: bool) -> str:
    """Render a single monitoring line."""
    now = dt.datetime.now().strftime("%H:%M:%S")
    if not health:
        return f"{now}  agent=DOWN"
    cache = metrics.get("cache", {}) if metrics else {}
    return (
        f"{now}  agent=UP "
        f"v={health.get('version', '?')}  "
        f"llm={'on' if health.get('llm_loaded') else 'off'}  "
        f"db={'on' if health.get('database_connected') else 'off'}  "
        f"n8n={'on' if n8n_up else 'off'}  "
        f"cache_hits={cache.get('hits', 0)} "
        f"miss={cache.get('misses', 0)} "
        f"hit_rate={cache.get('hit_rate', 0.0):.2f}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval", type=float, default=5.0, help="Seconds between checks")
    parser.add_argument(
        "--iterations",
        type=int,
        default=0,
        help="Number of iterations (0 = forever)",
    )
    parser.add_argument(
        "--fail-streak",
        type=int,
        default=3,
        help="Consecutive failures before exiting non-zero",
    )
    args = parser.parse_args()

    consecutive_failures = 0
    i = 0
    with httpx.Client() as client:
        while args.iterations == 0 or i < args.iterations:
            health = fetch(client, HEALTH_URL)
            metrics = fetch(client, METRICS_URL)
            n8n_up = fetch(client, N8N_HEALTH_URL) is not None
            print(format_row(health, metrics, n8n_up), flush=True)

            if health is None:
                consecutive_failures += 1
                if consecutive_failures >= args.fail_streak:
                    print(
                        f"agent failed {consecutive_failures} checks in a row; exiting",
                        file=sys.stderr,
                    )
                    return 1
            else:
                consecutive_failures = 0

            i += 1
            if args.iterations == 0 or i < args.iterations:
                time.sleep(args.interval)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
