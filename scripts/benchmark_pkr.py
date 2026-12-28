#!/usr/bin/env python3
"""Measure PKR context bytes and timing against whole selected Markdown files."""
from __future__ import annotations

import argparse
import importlib.util
import math
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
spec = importlib.util.spec_from_file_location(
    "pkr", SKILLS / "embedded-developer/scripts/retrieve_knowledge.py")
pkr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pkr)

CASES = (
    ("embedded-architect", "generic", "rtos scheduling"),
    ("embedded-architect", "stm32f411 black pill", "architecture memory"),
    ("embedded-developer", "stm32f411 black pill", "usb clock"),
    ("embedded-developer", "raspberry pi pico", "pio"),
    ("embedded-developer", "weact stm32h750", "dma cache"),
    ("embedded-qa", "generic", "hard fault"),
    ("embedded-qa", "generic", "renode uart"),
    ("embedded-developer", "custom stm32c0 board", "led blink"),  # no route
)


def measure(fn, repetitions):
    samples = []
    result = None
    for _ in range(repetitions):
        start = time.perf_counter_ns()
        result = fn()
        samples.append((time.perf_counter_ns() - start) / 1e6)
    return result, statistics.median(samples)


def approx_tokens(text):
    return math.ceil(len(text.encode("utf-8")) / 4)


def run(cache: Path, live: bool, repetitions: int, timeout: float, cli_repetitions: int):
    print("Estimated tokens = ceil(UTF-8 bytes / 4); not tokenizer counts.")
    print("Warm times: median milliseconds, same route set and verified files. CLI includes Python process startup.")
    print("| Skill / topic | Full est. tokens | PKR est. tokens | Reduction | Full warm ms | PKR warm ms | PKR CLI ms | First PKR ms |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    full_total = pkr_total = 0
    for skill, target, topic in CASES:
        routes = pkr.load_routes(SKILLS / skill / "references/upstream-routes.json")
        selected = pkr.select_routes(routes, target, topic, pkr.MAX_SOURCES)

        def bounded(offline=True):
            return pkr.retrieve(routes, target=target, topic=topic, cache=cache, offline=offline, timeout=timeout)

        def full():
            matched = pkr.select_routes(routes, target, topic, pkr.MAX_SOURCES)
            return "\n".join(pkr.get_markdown(r, cache, True, 5)[0] for r in matched)

        first, first_ms = measure(lambda: bounded(not live), 1)
        if selected and ("PKR OK:" not in first or "unavailable=0" not in first):
            raise RuntimeError(f"Missing/unusable source for {skill}/{topic}; populate verified cache or use --live")
        full_text, full_ms = measure(full, repetitions)
        pkr_text, pkr_ms = measure(bounded, repetitions)
        def cli():
            return subprocess.check_output([
                sys.executable, str(SKILLS / skill / "scripts/retrieve_knowledge.py"),
                "--target", target, "--topic", topic, "--offline", "--cache-dir", str(cache),
            ]).decode("utf-8")

        cli_text, cli_ms = measure(cli, cli_repetitions)
        if cli_text != pkr_text:
            raise RuntimeError(f"CLI output differs from in-process output: {skill}/{topic}")
        ft, pt = approx_tokens(full_text), approx_tokens(pkr_text)
        if selected:
            full_total += ft
            pkr_total += pt
        loss = f"{100 * (1 - pt / ft):.1f}%" if ft else "n/a"
        print(f"| {skill} / {topic} | {ft} | {pt} | {loss} | {full_ms:.3f} | {pkr_ms:.3f} | {cli_ms:.3f} | {first_ms:.3f} |")
    print(f"Matched-case totals: {full_total} → {pkr_total} estimated tokens "
          f"({100 * (1 - pkr_total / full_total):.1f}% reduction).")
    print("First PKR includes network on cache misses." if live else "First PKR uses pre-populated cache; no network measured.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="empty temporary cache; fetch pinned upstream Markdown")
    mode.add_argument("--cache-dir", type=Path, help="already populated verified cache (offline)")
    parser.add_argument("--repetitions", type=int, default=100)
    parser.add_argument("--timeout", type=float, default=5, help="socket timeout per source (1–10 seconds)")
    parser.add_argument("--cli-repetitions", type=int, default=5)
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 10000:
        parser.error("repetitions must be 1–10000")
    if not 1 <= args.cli_repetitions <= 100:
        parser.error("CLI repetitions must be 1–100")
    if not 1 <= args.timeout <= 10:
        parser.error("timeout must be 1–10 seconds")
    if args.live:
        with tempfile.TemporaryDirectory() as cache:
            run(Path(cache), True, args.repetitions, args.timeout, args.cli_repetitions)
    else:
        run(args.cache_dir, False, args.repetitions, args.timeout, args.cli_repetitions)


if __name__ == "__main__":
    main()
