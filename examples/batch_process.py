"""Batch-process a directory of documents through the pipeline.

Usage::

    python examples/batch_process.py ./corpus
    python examples/batch_process.py --concurrency 4 --ext .txt .md ./corpus

Concurrency is implemented with a thread pool — FastAPI + httpx is
happy with many concurrent sync clients, and this keeps the example
dependency-free beyond ``httpx``.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

DEFAULT_URL = "http://localhost:8001/process"


@dataclass(slots=True)
class RunResult:
    """Per-file outcome of a batch run."""

    filename: str
    ok: bool
    classification: str
    confidence: float
    processing_time_ms: int
    cache: str
    error: str = ""


def process_one(client: httpx.Client, url: str, path: Path) -> RunResult:
    """Send one file and return a structured RunResult."""
    try:
        payload = {
            "filename": path.name,
            "content": path.read_text(encoding="utf-8"),
        }
        response = client.post(url, json=payload)
        response.raise_for_status()
        body = response.json()
        return RunResult(
            filename=path.name,
            ok=True,
            classification=body["classification"]["label"],
            confidence=float(body["classification"]["confidence"]),
            processing_time_ms=int(body["processing_time_ms"]),
            cache=response.headers.get("X-Cache", "?"),
        )
    except httpx.HTTPError as exc:
        return RunResult(path.name, False, "-", 0.0, 0, "-", error=str(exc))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory of documents")
    parser.add_argument("--url", default=DEFAULT_URL, help="Agent endpoint")
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument(
        "--ext",
        nargs="+",
        default=[".txt", ".md"],
        help="File extensions to include",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("batch_results.csv"),
        help="CSV file to write",
    )
    parser.add_argument("--timeout", type=float, default=60.0)
    args = parser.parse_args()

    if not args.directory.is_dir():
        print(f"Not a directory: {args.directory}", file=sys.stderr)
        return 2

    files = sorted(
        p for p in args.directory.rglob("*") if p.is_file() and p.suffix in args.ext
    )
    if not files:
        print(f"No matching files under {args.directory}", file=sys.stderr)
        return 2

    print(f"Processing {len(files)} file(s) with concurrency={args.concurrency}")
    start = time.perf_counter()

    results: list[RunResult] = []
    with httpx.Client(timeout=args.timeout) as client:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            futures = [pool.submit(process_one, client, args.url, f) for f in files]
            for fut in concurrent.futures.as_completed(futures):
                res = fut.result()
                status = "OK " if res.ok else "ERR"
                print(
                    f"{status} {res.filename:<40} {res.classification:<10} "
                    f"conf={res.confidence:.2f} {res.processing_time_ms}ms "
                    f"cache={res.cache}"
                    + (f" :: {res.error}" if res.error else "")
                )
                results.append(res)

    elapsed = time.perf_counter() - start
    ok_count = sum(1 for r in results if r.ok)
    print(
        f"\nDone: {ok_count}/{len(results)} ok in {elapsed:.1f}s "
        f"→ {ok_count / elapsed:.2f} docs/s"
    )

    with args.output.open("w", newline="", encoding="utf-8") as fp:
        writer = csv.writer(fp)
        writer.writerow(
            [
                "filename",
                "ok",
                "classification",
                "confidence",
                "processing_time_ms",
                "cache",
                "error",
            ]
        )
        for r in results:
            writer.writerow(
                [
                    r.filename,
                    int(r.ok),
                    r.classification,
                    f"{r.confidence:.4f}",
                    r.processing_time_ms,
                    r.cache,
                    r.error,
                ]
            )
    print(f"Wrote {args.output}")
    return 0 if ok_count == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
