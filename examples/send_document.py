"""Send a single document through the n8n webhook and print the response.

Usage::

    python examples/send_document.py path/to/document.txt
    python examples/send_document.py --url http://localhost:5678/webhook/document path/to/doc.txt

The script works with either the n8n webhook (default) or the agent's
direct ``/process`` endpoint — pass ``--direct`` to hit the agent.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import httpx

DEFAULT_WEBHOOK = "http://localhost:5678/webhook/document"
DIRECT_AGENT = "http://localhost:8001/process"


def build_payload(path: Path) -> dict:
    """Read ``path`` and wrap it in the pipeline request body."""
    text = path.read_text(encoding="utf-8")
    return {
        "filename": path.name,
        "content": text,
        "metadata": {"source": "examples/send_document.py"},
    }


def send(url: str, payload: dict, timeout: float) -> dict:
    """POST ``payload`` as JSON to ``url`` and return the decoded response."""
    with httpx.Client(timeout=timeout) as client:
        response = client.post(url, json=payload)
        response.raise_for_status()
        return response.json()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Document file to send")
    parser.add_argument("--url", default=DEFAULT_WEBHOOK, help="Target URL")
    parser.add_argument(
        "--direct",
        action="store_true",
        help="Bypass n8n and call the agent directly",
    )
    parser.add_argument("--timeout", type=float, default=60.0)
    args = parser.parse_args()

    if not args.path.is_file():
        print(f"File not found: {args.path}", file=sys.stderr)
        return 2

    url = DIRECT_AGENT if args.direct else args.url
    payload = build_payload(args.path)
    try:
        result = send(url, payload, args.timeout)
    except httpx.HTTPError as exc:
        print(f"Request failed: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
