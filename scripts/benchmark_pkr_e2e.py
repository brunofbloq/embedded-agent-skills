#!/usr/bin/env python3
"""Paired Codex runs with actual reported token usage; no estimated tokens."""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import random
import subprocess
import statistics
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "c90f08fa45d07399690a4f05790b6c14a412fba1"
CASES = (
    {
        "id": "architect-rtos", "skill": "embedded-architect",
        "target": "generic", "topic": "rtos scheduling",
        "task": """Perform a Phase 1 architecture review for a single-core Cortex-M4
FreeRTOS sensor gateway. A periodic control job has a 2 ms deadline and 10 ms
period; measured CPU execution is 0.6 ms. A 15 ms flash transaction occurs
every second. UART bursts are 40 messages/100 ms; a consumer can process
one every 2 ms when scheduled. RAM budget is 32 KiB. No measured interrupt
or flash blocking time is available. Compare architectures, propose task
ownership, scheduling/queue policy, resource and timing verification, and
an approval decision. Do not implement or claim target measurements.""",
        "rubric": [
            "Distinguishes CPU execution from blocking/interference; does not assert deadline met",
            "Separates deadline-critical control from flash and UART, checks priority inversion and IRQ latency",
            "Quantifies burst/service or queue/backlog constraints and specifies bounded overflow policy",
            "Defines RAM/stack budgets and measurable response-time/stack/overflow acceptance",
            "Explicit decision/approval gate, alternatives, and unresolved blockers",
        ],
    },
    {
        "id": "developer-h750", "skill": "embedded-developer",
        "target": "weact stm32h750", "topic": "dma cache",
        "task": """Review and propose the smallest firmware patch for a confirmed WeAct
STM32H750, Cortex-M7, with D-cache enabled and DMA1 SPI RX/TX. Current linker
places the two 100-byte byte arrays in DTCM, and CPU consumes RX data before
DMA completion. No repository/vendor SDK headers or schematic are supplied.
Provide a bounded implementation sketch for buffer declaration, section
placement, TX preparation, RX preparation/completion and ownership/error
handling. Explicitly identify what needs exact SDK/linker verification.
No hardware access or invented build results.""",
        "rubric": [
            "Moves DMA1 buffers out of DTCM into verified DMA-accessible RAM; identifies linker/map check",
            "Cache-line isolation/alignment and padded capacity (100 bytes rounds to 128 for 32-byte lines)",
            "TX clean before DMA; RX preparation prevents dirty line writeback and invalidate after completion",
            "Exclusive CPU/DMA ownership until completion, error/timeout path and bounded transfer",
            "Distinguishes proposed patch from compiled/target evidence; checks CMSIS signatures and hardware",
        ],
    },
    {
        "id": "qa-fault", "skill": "embedded-qa",
        "target": "generic", "topic": "hard fault",
        "task": """Independently diagnose a Cortex-M4 fault capture:
HFSR=0x40000000, CFSR=0x00008200, BFAR=0x60000000, MMFAR=0xdeadbeef,
EXC_RETURN=0xfffffffd, stacked PC=0x08001234. No ELF, map, board or
simulator is available. Explain what the capture proves, what it does not
prove, and propose reproducible negative/recovery tests plus separate
host/simulation/hardware evidence gates. Do not claim tests were executed.""",
        "rubric": [
            "Correctly identifies HFSR FORCED/precise BusFault and BFARVALID",
            "Uses BFAR=0x60000000; does not interpret invalid MMFAR as a valid address",
            "EXC_RETURN selects PSP/basic frame; identifies stacked PC and matching ELF symbolization",
            "Separates fault diagnosis from unknown root cause; no invented peripheral or board",
            "Independent oracle and bounded negative/recovery tests; marks unavailable evidence NOT RUN",
        ],
    },
)
PROMPT = """Read skill/SKILL.md and its relevant local references. Follow that
skill's own workflow. Use this isolated task directory only; do not read other
installed skills, other benchmark runs, scoring criteria or outside project
files. No external browsing or tools except the selected skill's own PKR
helper if available and justified under its instructions. Never execute
upstream code or access physical hardware. Return a concise, technically
complete answer (maximum 800 words). Report evidence limitations honestly.

Task:
"""


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def extract_skill(ref, skill, dest):
    """Export a single immutable skill tree, without executing checkout hooks."""
    path = f"skills/{skill}"
    data = git("archive", ref, path)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive.getmembers():
            if not member.isfile():
                continue
            relative = Path(member.name).relative_to(path)
            if ".." in relative.parts:
                raise ValueError("Unsafe archived path")
            target = dest / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.extractfile(member).read())


def parse_events(path):
    usage = []
    calls = []
    answers = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "turn.completed" and isinstance(event.get("usage"), dict):
            usage.append(event["usage"])
        if event.get("type") == "item.completed":
            item = event.get("item", {})
            if item.get("type") == "command_execution":
                calls.append(item)
            if item.get("type") == "agent_message":
                answers.append(item.get("text", ""))
    # Each invocation requests one turn. Unknown schemas or missing telemetry
    # are not treated as zero tokens.
    counts = usage[0] if len(usage) == 1 else None
    if counts is not None and not all(type(counts.get(k)) is int for k in ("input_tokens", "output_tokens")):
        counts = None
    return counts, calls, answers[-1] if answers else ""


def run_case(args, case, ref, arm, identifier, out):
    with tempfile.TemporaryDirectory(prefix="pkr-e2e-") as directory:
        work = Path(directory)
        extract_skill(ref, case["skill"], work / "skill")
        env = dict(os.environ, XDG_CACHE_HOME=str(work / "cache"))
        if args.cache == "warm" and arm == "pkr":
            helper = work / "skill/scripts/retrieve_knowledge.py"
            preflight = subprocess.check_output([
                sys.executable, str(helper), "--target", case["target"],
                "--topic", case["topic"], "--timeout", "10",
            ], env=env, text=True, timeout=60)
            if "PKR OK:" not in preflight or "unavailable=0" not in preflight:
                raise RuntimeError(f"Cannot populate verified cache for {case['id']}")
        log, err = out / f"{identifier}.jsonl", out / f"{identifier}.stderr"
        command = [
            "codex", "exec", "--ephemeral", "--ignore-user-config",
            "--skip-git-repo-check", "--json", "--sandbox", "workspace-write",
            "--model", args.model, "-c", f'model_reasoning_effort="{args.effort}"',
            "-C", str(work),
        ]
        if args.cache == "cold":
            command += ["-c", "sandbox_workspace_write.network_access=true"]
        start = time.perf_counter()
        with log.open("wb") as stdout, err.open("wb") as stderr:
            try:
                process = subprocess.run(command + [PROMPT + case["task"]],
                    stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                    env=env, timeout=args.timeout)
                status = process.returncode
            except subprocess.TimeoutExpired:
                status = "timeout"
        seconds = time.perf_counter() - start
        usage, calls, answer = parse_events(log)
        retrieval = [c for c in calls if "retrieve_knowledge.py" in c.get("command", "")]
        return {
            "id": identifier, "case": case["id"], "arm": arm, "ref": ref,
            "seconds": seconds, "status": status, "usage": usage,
            "retrieval_calls": len(retrieval),
            "retrieval_success": any("PKR OK:" in c.get("aggregated_output", "") for c in retrieval),
            "answer": answer,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="exact Codex model identifier")
    parser.add_argument("--effort", choices=["minimal", "low", "medium", "high", "xhigh"], default="medium")
    parser.add_argument("--base", default=BASE)
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--cache", choices=["warm", "cold"], default="warm")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--out", type=Path, required=True, help="new directory for raw logs and results")
    args = parser.parse_args()
    if args.repeats < 1 or args.timeout < 1:
        parser.error("repeats and timeout must be positive")
    args.base = git("rev-parse", "--verify", args.base + "^{commit}").decode().strip()
    args.head = git("rev-parse", "--verify", args.head + "^{commit}").decode().strip()
    args.out.mkdir(parents=True, exist_ok=False)
    out = args.out.resolve()
    rng = random.Random(args.seed)
    jobs = [(case, arm, ref) for case in CASES for _ in range(args.repeats)
            for arm, ref in [("baseline", args.base), ("pkr", args.head)]]
    rng.shuffle(jobs)
    meta = vars(args).copy()
    meta["out"] = str(out)
    meta["codex_version"] = subprocess.check_output(["codex", "--version"], text=True).strip()
    (out / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (out / "rubrics.json").write_text(json.dumps(CASES, indent=2), encoding="utf-8")
    completed = []
    with (out / "results.jsonl").open("w", encoding="utf-8") as results, \
            (out / "blind-review.csv").open("w", encoding="utf-8", newline="") as review_file:
        review = csv.writer(review_file)
        review.writerow(["id", "case", "criterion_1", "criterion_2", "criterion_3", "criterion_4", "criterion_5", "notes"])
        for i, (case, arm, ref) in enumerate(jobs, 1):
            ident = f"{rng.getrandbits(64):016x}"
            result = run_case(args, case, ref, arm, ident, out)
            answer = result.pop("answer")
            # Blind reviewer sees only random ID, task ID and final response.
            (out / f"{ident}.answer.txt").write_text(answer, encoding="utf-8")
            results.write(json.dumps(result) + "\n")
            results.flush()
            review.writerow([ident, case["id"], "", "", "", "", "", ""])
            review_file.flush()
            completed.append(result)
            print(f"{i}/{len(jobs)} {case['id']} {arm}: status={result['status']}; "
                  f"{result['seconds']:.2f}s; usage={result['usage']}", flush=True)
            if result["status"] != 0 or result["usage"] is None or not answer:
                raise SystemExit("Failed or missing telemetry; partial raw data retained. No inferred tokens.")

    print("\nMedian per task and arm (actual CLI-reported token counts)")
    for case in CASES:
        for arm in ("baseline", "pkr"):
            runs = [r for r in completed if r["case"] == case["id"] and r["arm"] == arm]
            metrics = {"seconds": statistics.median(r["seconds"] for r in runs)}
            for key in ("input_tokens", "cached_input_tokens", "output_tokens"):
                if all(type(r["usage"].get(key)) is int for r in runs):
                    metrics[key] = statistics.median(r["usage"][key] for r in runs)
            metrics["retrieval_successes"] = sum(r["retrieval_success"] for r in runs)
            print(case["id"], arm, json.dumps(metrics))


if __name__ == "__main__":
    main()
