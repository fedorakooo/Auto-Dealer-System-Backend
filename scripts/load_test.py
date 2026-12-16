"""Dependency-free asynchronous HTTP load probe with a JSON report."""

import argparse
import asyncio
import json
import math
import time
from collections import Counter
from pathlib import Path

import httpx


def percentile(values: list[float], value: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, math.ceil(value * len(ordered)) - 1)]


async def run(base_url: str, path: str, requests: int, concurrency: int) -> dict[str, object]:
    latencies: list[float] = []
    statuses: Counter[int | str] = Counter()
    semaphore = asyncio.Semaphore(concurrency)
    started = time.perf_counter()

    async with httpx.AsyncClient(base_url=base_url, timeout=10.0) as client:

        async def one() -> None:
            async with semaphore:
                request_started = time.perf_counter()
                try:
                    response = await client.get(path)
                    statuses[response.status_code] += 1
                except httpx.HTTPError:
                    statuses["transport_error"] += 1
                finally:
                    latencies.append((time.perf_counter() - request_started) * 1000)

        await asyncio.gather(*(one() for _ in range(requests)))

    duration = time.perf_counter() - started
    failures = sum(count for status, count in statuses.items() if status != 200)
    return {
        "target": f"{base_url.rstrip('/')}/{path.lstrip('/')}",
        "requests": requests,
        "concurrency": concurrency,
        "duration_seconds": round(duration, 3),
        "requests_per_second": round(requests / duration, 2),
        "p50_ms": round(percentile(latencies, 0.50), 2),
        "p95_ms": round(percentile(latencies, 0.95), 2),
        "p99_ms": round(percentile(latencies, 0.99), 2),
        "failure_percent": round(failures / requests * 100, 2),
        "statuses": dict(statuses),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--path", default="/api/v1/health/database")
    parser.add_argument("--requests", type=int, default=1000)
    parser.add_argument("--concurrency", type=int, default=25)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.requests < 1 or args.concurrency < 1:
        parser.error("requests and concurrency must be positive")

    report = asyncio.run(run(args.base_url, args.path, args.requests, args.concurrency))
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    if report["failure_percent"] >= 1 or report["p95_ms"] > 300:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
