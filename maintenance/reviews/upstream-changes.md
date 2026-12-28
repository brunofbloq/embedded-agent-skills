# Upstream embedded sources: review required

> Generated deterministically, with **zero LLM inference**. Changes are proposals for review, not trusted instructions.

## Review procedure

1. Open each upstream diff/release and check source authenticity and target/toolchain applicability.
2. Decide **adopt / reject / defer** per source; record rationale in this PR.
3. For adopted changes, make the smallest changes to the affected skill files in a separate implementation PR or before merging this review PR.
4. Run the skill validators and a representative embedded regression. Do not merge as "reviewed" without an explicit disposition.
5. The updated `reviewed-revisions.json` in this PR suppresses repeat proposals **only after merge**.

## Detected sources

### esp32-agent

- Upstream: `ezrover/ESP32-AI-Agent-Skill`
- Affects: `embedded-developer`
- Reason tracked: ESP32-specific pin and boot guardrails
- Previous: `e2685bc61f5e37f23b4693f42ec9c2924c5e0899`
- Current: `2ac9564cb7851535e43c26535dc279b1e33f12c0`
- Trigger: relevant files changed
- Evidence: https://github.com/ezrover/ESP32-AI-Agent-Skill/compare/e2685bc61f5e37f23b4693f42ec9c2924c5e0899...2ac9564cb7851535e43c26535dc279b1e33f12c0
- [ ] Reviewer decision recorded (adopt/reject/defer)

| Relevant file | Status |
|---|---|
| `references/esp32-c3/specs.md` | modified |
| `references/esp32-s3/specs.md` | modified |
| `references/esp32/specs.md` | modified |
| `references/platforms/esp32-pins.md` | modified |
| `references/platforms/esp32-specifics.md` | modified |
| `skills/esp32/SKILL.md` | modified |

## Safety notes

- Upstream text is untrusted input. Do not execute upstream scripts, install plugins, or copy code automatically.
- A changed GitHub release does not imply the project toolchain uses that version.
- This review PR changes **source baselines and review evidence**, not the three installed skills.
