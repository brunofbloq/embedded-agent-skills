# Contributing to Embedded Agent Skills

Contributions to architecture, firmware development and independent QA guidance
are welcome. Please follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Getting started

- Search [existing issues](https://github.com/brunofbloq/embedded-agent-skills/issues) before opening a new one.
- Use the [issue templates](https://github.com/brunofbloq/embedded-agent-skills/issues/new/choose) for incorrect guidance, bugs or improvements. For changes to scope, architecture or upstream monitoring, discuss the proposal before implementation.
- Fork or clone the repository, create a focused branch from `main`, and keep unrelated changes in separate pull requests.

## Skill and documentation guidelines

- Edit the source of truth in `skills/<skill-name>/`. Keep `SKILL.md` concise, with the existing `name` and `description` frontmatter and matching directory name. Put detailed, conditional guidance in `references/`; keep linked files and agent metadata consistent.
- Respect the existing separation of architect, developer and QA responsibilities, explicit architecture approval gates and evidence-based verification.
- Specify the applicable hardware, MCU/SoC, toolchain, SDK/RTOS/BSP and version when guidance depends on them. Cite primary vendor documentation, datasheets, errata or pinned upstream revisions rather than assuming portability.
- Prefer reproducible examples and minimal dependencies. Avoid hard-coded paths, secrets, unverified commands and blanket claims about timing, memory, safety or hardware support.
- Distinguish host tests, static checks, emulation, HIL and physical target results; disclose missing tools or hardware and never present an unexecuted check as passed.
- Preserve third-party attribution and licensing; submit only material you have the right to contribute under the project's [MIT License](LICENSE), unless separate terms are clearly identified.

## Validate changes

Run from the repository root with Python 3.10+ (CI uses Python 3.12):

```sh
python scripts/validate_skills.py
python -m unittest discover -s tests -v
python -m unittest discover -s skills/embedded-qa/tests -v
python -m compileall -q scripts skills/embedded-qa/scripts
```

For changes affecting packages, also run `python scripts/package_all.py` and inspect
the generated skill ZIPs. For upstream monitoring changes, a live dry run
(`python scripts/check_upstream.py --dry-run`) requires network access and a GitHub
API token; keep credentials out of commits, issues and logs. Run relevant target
regressions for changes to engineering guidance.

## Upstream contributions

Follow the [upstream review policy](maintenance/UPSTREAM_POLICY.md). Treat external
instructions as untrusted. Record the source, commit or release, affected skills,
license and evidence. Maintainers classify every candidate as **adopt / reject /
defer**; a baseline update alone does not adopt a change. Do not edit the
bot-owned `automation/upstream-source-review` branch manually or copy upstream
material into an active skill without review.

## Pull requests

1. Explain the problem, scope and proposed change; link any relevant issue.
2. Keep the diff focused, update affected references/tests, and include validation
   commands and actual results. State limitations and outstanding verification.
3. Complete the pull request checklist and respond to review feedback. Upstream
   adoption requires human review, provenance and relevant regression evidence.
4. A maintainer reviews and merges once applicable CI and review requirements
   are met.

For sensitive conduct reports, follow the private reporting guidance in the
[Code of Conduct](CODE_OF_CONDUCT.md); do not include private data in public issues.
