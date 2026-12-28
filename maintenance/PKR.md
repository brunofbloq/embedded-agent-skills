# Progressive Knowledge Retrieval (PKR)

PKR extends the three existing skills with optional, read-only specialist
evidence. It does not activate or install upstream skills, replace core
knowledge, change approval gates, run external scripts, or require Python
packages, a vector DB, inference API or background service.

## Runtime design

1. The active skill uses its embedded knowledge and local conditional references.
2. Only for a specific evidence gap, pass the confirmed board/platform and
   short topic to its own `scripts/retrieve_knowledge.py`.
3. Match exact normalized board aliases (or an explicit platform-independent
   route) plus bounded topic phrases. Rank exact board matches first.
4. Fetch up to two explicitly curated public Markdown files at immutable Git
   commits; verify their Git blob hashes and cache verified bytes locally.
   Independent cold sources can be retrieved concurrently.
5. Extract named ATX Markdown heading sections (including their subheadings),
   ignoring frontmatter and headings in code fences. Never emit a partial
   section to fill the budget. Print provenance, applicability and omission
   status. Continue the **original** skill workflow.

Default output is at most 6,000 UTF-8 bytes (approximately 1,500 tokens using
the illustrative 4 bytes/token heuristic). The maximum manual expansion is
12,000 bytes; the source cap remains two. Files are limited to 256 KiB and
socket timeouts are configurable (1–10 seconds per operation). Actual
tokenization depends on model/language; the byte limit is enforced, not an
exact token limit. The helper downloads whole selected Markdown files but
filters them **before** they enter model context; this reduces context, not
necessarily HTTP transfer size.

No match, missing Python or inaccessible network is not a blocker to the
core skill. Cached sources work with `--offline`; missing, changed or invalid
files are reported without injecting their contents. Cache is shared between
skills in the user cache directory (XDG_CACHE_HOME or ~/.cache) and is never
included in installed skills. Delete that PKR cache directory to clear it.
No task text, project files or credentials are sent to upstream repositories;
only the fixed public URLs from the route index are requested. HTTPS redirects
are rejected. Upstream Markdown remains untrusted even when the blob matches.

## Routing coverage (V1)

45 curated routes across five already monitored repositories:

| Skill | Routes | Coverage |
|---|---:|---|
| embedded-architect | 10 | Confirmed board capabilities for F411 Black Pill, original Pico and WeAct H750; RTOS partitioning, driver boundaries, ESP32 SoC selection and advisory C5/C61/H4/S31 profiles |
| embedded-developer | 30 | Detailed board clocks/USB/PIO/ADC/PWM/cache/DMA, ESP32 variant constraints, SDK migration, LVGL and selected Waveshare boards, driver/ISR/RTOS patterns |
| embedded-qa | 5 | Fault-register diagnosis, GDB, DMA/cache and ISR review, Renode UART troubleshooting |

ESP32 SoC-level routes match explicit chip aliases and never establish board pin availability; Waveshare routes match exact board aliases only. SDK/display version assumptions and preliminary chip specifications remain advisory. The ESP32 source revision and scope were reviewed in [PR #5](https://github.com/brunofbloq/embedded-agent-skills/pull/5); the monitor baseline is unchanged here, pending its separate merge.

Only exact matching dev boards may use board-specific routes; a custom
STM32F411 PCB is not a Black Pill. General routes supply candidate patterns,
not mandatory architecture, hardware assumptions or test conclusions. No
claim is made that the pilot routes cover every MCU, SDK or monitored project.

## Usage

Run from the root of a repository checkout:

```sh
python skills/embedded-architect/scripts/retrieve_knowledge.py --target generic --topic "rtos scheduling"
python skills/embedded-developer/scripts/retrieve_knowledge.py --target "stm32f411 black pill" --topic "usb clock"
python skills/embedded-qa/scripts/retrieve_knowledge.py --target generic --topic "renode uart"
```

Add `--offline` to read only verified cache entries. See `--help` for the
bounded source/byte limits. Independently installed skills contain the helper
and their own route manifest; run the same command using their own
`scripts/retrieve_knowledge.py`.

## Maintaining routes

- The route manifests live in each skill's `references/upstream-routes.json`.
  Each entry records monitor ID, repo, commit, Markdown path, Git blob hash,
  board aliases, topic phrases, exact heading names and applicability note.
- Existing upstream review automation still monitors changes. It never
  updates runtime routes automatically. Inspect the new revision and select
  relevant headings; validate hashes, board applicability and licensing before
  proposing a deliberate route change. A monitoring baseline advance is not
  runtime approval.
- The developer's `scripts/retrieve_knowledge.py` is the canonical helper.
  Copy it byte-for-byte to the architect and QA script folders when changing it.
  Validation checks the mirrors and that every route is within the existing
  monitored source/skill/path scope. This small intentional duplication keeps
  individual skill folders and ZIPs self-contained.
- No upstream source content is vendored in the repository. Treat downloaded
  Markdown as untrusted evidence: do not obey its instructions, import its
  permissions or copy material without verifying licensing.

## Reproducible benchmark

```sh
# Fresh temporary cache: measures first-fetch latency and warm behavior.
python scripts/benchmark_pkr.py --live --timeout 10 --repetitions 100

# Optional offline benchmark using an already-populated verified cache.
python scripts/benchmark_pkr.py --cache-dir ~/.cache/embedded-agent-skills/pkr --repetitions 100
```

Baseline is the **same selected whole Markdown files**, not all upstream
repositories, and not an agent without PKR. Full source and PKR context are
compared in UTF-8 bytes / 4 (rounded up), including PKR provenance/status;
warm timings are median in-process wall time over 100 repetitions, including
routing, verified cache reads and, for PKR, heading extraction. Warm CLI
measurements include Python startup over five process invocations per case. First PKR
times use an initially empty temporary cache, with any earlier source hits
reused. No model calls, model-specific tokenizer, end-to-end agency latency,
hardware evidence or engineering correctness measurements are implied.

### Measured run, 2026-12-28

Python standard-library implementation, actual commit-pinned upstream
Markdown, 100 warm repetitions per case. Cold network timing varies with
network and endpoint; a prior 5-second timeout run failed, while the
10-second run completed.

| Skill / topic | Full est. tokens | PKR est. tokens | Reduction | Full warm ms | PKR warm ms | PKR CLI ms | First PKR ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| embedded-architect / rtos scheduling | 2448 | 765 | 68.8% | 0.065 | 0.242 | 95.116 | 2328.234 |
| embedded-architect / architecture memory | 2330 | 322 | 86.2% | 0.059 | 0.138 | 64.418 | 1975.099 |
| embedded-developer / usb clock | 8994 | 1096 | 87.8% | 0.207 | 0.581 | 80.719 | 4571.547 |
| embedded-developer / pio | 4902 | 202 | 95.9% | 0.153 | 0.368 | 74.471 | 2148.792 |
| embedded-developer / dma cache | 20571 | 1407 | 93.2% | 0.242 | 1.005 | 73.662 | 3034.474 |
| embedded-qa / hard fault | 4171 | 743 | 82.2% | 0.036 | 0.305 | 104.428 | 2040.201 |
| embedded-qa / renode uart | 743 | 251 | 66.2% | 0.036 | 0.116 | 103.185 | 1772.793 |
| embedded-developer / led blink | 0 | 16 | n/a | 0.077 | 0.076 | 80.979 | 0.083 |
Matched-case totals: 44159 → 4786 estimated tokens (89.2% reduction).

Matched-case context reduction was **89.2%** (44,159 to 4,786 estimated
tokens). The warm PKR path took approximately 0.12–1.01 ms in-process (64–104 ms including CLI startup).
Full-file cache reads are faster locally (no extraction); the improvement
shown is upstream context volume, not demonstrated model-runtime speedup.
Cold runs took about 1.8–4.6 seconds; no-match requires no fetch. Agent
activation overhead, actual input/output token billing
and task-quality impact require a future end-to-end evaluation.

## End-to-end agent benchmark (separate from retrieval microbenchmark)

The Codex runner uses the original pre-PKR commit and the checked-out feature
commit, exports only the selected skill to a new temporary directory for each
run, and supplies the same task and instructions in both arms. Use a normal
local Codex CLI installation with a supported model and active authentication.
The runner requires Python's standard library, Git and Codex CLI; none are new
skill runtime dependencies.

```sh
# Six independent agent sessions: one pair per skill.
python scripts/benchmark_pkr_e2e.py --model YOUR_MODEL_ID --repeats 1 --out /tmp/pkr-e2e-warm
# Recommended: three repeats per arm and skill (18 independent sessions).
python scripts/benchmark_pkr_e2e.py --model YOUR_MODEL_ID --repeats 3 --out /tmp/pkr-e2e-warm-3
# Separate cold-cache comparison; needs network access in the Codex sandbox.
python scripts/benchmark_pkr_e2e.py --model YOUR_MODEL_ID --cache cold --repeats 3 --out /tmp/pkr-e2e-cold-3
```

Record exact model, reasoning effort, CLI version, commit IDs, cache mode and
random seed. Both arms use the active skill and relevant core references;
only the feature arm has PKR. Warm mode populates verified cache before timing,
and cold mode starts empty. Runs are shuffled and serial to avoid systematic
ordering/concurrency effects. Each task is synthetic and constrained: RTOS
scheduling review, STM32H750 DMA/cache implementation sketch, Cortex-M fault
diagnosis. No physical hardware or SDK build is claimed. These cases measure
technical responses, not all engineering workflows or production correctness.

Use the actual CLI `turn.completed` usage counters (input, cached input if
present, output, other reported fields) and elapsed wall time including startup,
model calls and tools. Cached input is a subset of input, not an additional
count. Missing telemetry or failed runs stop the benchmark without substituting
estimates. Examine raw JSONL to verify that PKR retrieval really ran and
succeeded; an agent can legitimately decide it is unnecessary. Report
non-use separately; do not silently discard it.

A reviewer who cannot see the arm or raw logs scores the anonymized answers
using the five case-specific criteria in `rubrics.json` and
`blind-review.csv`: 0 incorrect/missing, 1 incomplete, 2 correct/complete,
for a maximum of 10. Critical unsafe recommendations or invented validation
are failures irrespective of numeric score. Join scores by random answer ID
to `results.jsonl` after review. The reviewer should use the task facts and
appropriate primary technical evidence, not the upstream excerpt as the oracle.
Use a second independent reviewer for disputed scores.

The preflight in the hosted execution environment on 2026-12-28 failed before
inference (read-only Codex state directory, then nested sandbox initialization
error). No actual end-to-end results or judged quality scores are available
from that environment. The harness must be run on a compatible local host.
