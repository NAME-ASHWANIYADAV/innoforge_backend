# Submission compliance map — Team GreenByte, Track 1

Every requirement from the official Participant Guide
(`docs/official-participant-guide.txt`), traced to where this repository
satisfies it. Each ✅ is verifiable from artifacts, not asserted.

| # | Official requirement | Where satisfied | Proof artifact |
|---|----------------------|-----------------|----------------|
| 1 | Use a compulsory repository (click / zod / jsoncpp) | **pallets/click** | every `tasks/*/task.toml` `repo_url` |
| 2 | Self-chosen recent stable commit; release tag ideal; full 40-char hash in `task.toml` | click **8.5.1** tag, peeled commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (verified == `refs/tags/8.5.1^{}` upstream) | `base_commit` in each task.toml |
| 3 | Features must NOT exist upstream | Cleanroom engine **invents** every feature; new modules only; canary GUIDs; tree-collision auto-reject | gold patches are pure new-file diffs; engine DUPLICATE gate |
| 4 | Tasks start from an UNMODIFIED repository | Environment image = `git fetch --depth 1 <commit>` of upstream, nothing else; feature tests live verifier-side only | `tasks/*/environment/Dockerfile` |
| 5 | Five substantively different tasks | Max pairwise Jaccard **0.125** vs 0.30 ceiling, measured across all 9 accepts | `runs/portfolio/click-distinctness.json`, `docs/FINAL_FIVE.md` |
| 6 | Harbor 0.25.x task format | schema_version 1.4 packages emitted natively; `harbor lint` clean on all five | `tasks/*/task.toml`; lint logs in `runs/harbor/*/lint.log` |
| 7 | Validation matrix: nop → 0.0, oracle → 1.0 | Run with the official CLI in Docker for every task; results recorded in each certificate's HarborBlock | `runs/harbor/<task>/{nop,oracle}/.../result.json`; `graderside/<id>/certificate.json` |
| 8 | Reward: 0.0 on any regression failure, else fraction of feature tests | Implemented verbatim in each package's verifier; regression = exactly `pass_to_pass.json` via collection filter | `tasks/*/tests/test.sh`, `tests/regression_filter.py` |
| 9 | Mutation testing (strongly recommended) | Diff-scoped mutation chair, executable-mutant denominator, kill rates 0.78–1.00, survivors disclosed | `mutation` block in every certificate |
| 10 | Agent must not see grading tests | `/tests` is verifier-side; agent's work crosses into a FRESH verifier container as a collected git diff (harbor `shared-verifier` lint rule enforced) | task.toml `[verifier]` + `[[verifier.collect]]` |

Beyond the requirements (the differentiators):
- **Certificate-as-product**: signed, SHA-256-manifested evidence per task.
- **Blind cross-validation**: tests pass an implementation their author never saw.
- **Self-audit**: `verify_claims.py` recomputes every claimed number (ALL CLAIMS MATCH).
- **Offline replay**: `make regauntlet TASK=<id>` re-verifies with network off.
- **Published rejections**: the full conviction ledger ships (`runs/cleanroom/.../ledger.csv` + NOTES.md).

---

## Hack2skill form — prepared content

**Challenge:** Coding Task Factory (Track 1)

**Brief (≤1024 chars):**
> GAUNTLET is a task factory that doesn't trust its own output. Each coding task is INVENTED in a cleanroom by three isolated AI roles — spec author, implementer, test author — none seeing the others' work, so the feature cannot exist in any training corpus. A task ships only after execution convicts it: the reference passes tests written blind; a do-nothing agent scores exactly 0; mutants of the solution are killed; thirty shuffled runs agree; and the official Harbor 0.25 matrix returns nop=0.0/oracle=1.0 on our machine before judges ever run it. Every verdict lands in a signed certificate — the certificate IS the product. Five substantively distinct tasks on click@8.5.1 (max similarity 0.125 vs 0.30 ceiling), 43 blind fail-to-pass tests, mutation kill 0.78–1.00, $0.00 LLM spend, every claimed number recomputed from raw ledgers by a self-auditor, and the full rejection ledger published. We don't generate benchmarks — we convict them.

**Tech stack:** Python 3.12, pytest (+xdist, +timeout), Harbor 0.25, Docker,
OpenRouter free-tier LLMs (cached, offline-replayable), Claude Code, stdlib-only
web console, GitHub.

**Links:** GitHub repo URL (publish pending) · demo video URL (user-hosted) ·
deck PDF (≤5 MB, from `docs/GreenByte-deck-content.pdf` content).
