# Cleanroom conviction log — click @ cf19179e (8.5.1)

Engine C is the submission engine: every feature is invented in a cleanroom
(spec-author / implementer / test-author, isolated contexts, hash-manifested
prompts), so nothing exists upstream — the official requirement A/B outputs
cannot meet. Each round below was diagnosed from persisted traces
(`trace/<cand>/`), fixed in code, and relaunched; completions replay from the
content-addressed cache wherever prompts are unchanged, so later rounds pay
only for what actually changed.

| Round | Outcome | Diagnosis (from traces) | Fix shipped |
|-------|---------|--------------------------|-------------|
| 1 | 0/6, BUILD_FAIL | models emit malformed unified diffs for brand-new files | implementer now writes one complete ```python module; the engine synthesizes the new-file diff itself |
| 2 | 0/6, SILENT_DESELECT | AST-level test counting is parametrization-blind | per-file `pytest --collect-only` count (`collect_count(target=…)`) |
| 3 | 0/8, SILENT_DESELECT | implementer imported a hallucinated private helper (`click._compat.hide_cursor` does not exist) — module unimportable, collection silently dropped it | import-smoke gate (BUILD_FAIL on unimportable target) + prompt hard constraint: stdlib or public API only, write helpers locally |
| 4 | 0/10, UNDERSPECIFIED at GREEN | spec leaves formatting/ordering to taste; implementer and test-author diverge byte-wise on unpinned details; `_columns.py` picked twice | binding-contract protocol: spec must carry doctest-style `## Examples` reproduced byte-for-byte by both roles; tests may assert only what the spec pins; public module names; per-run `used_targets.txt` dedupe |
| 5 | 0/12, BUILD_FAIL (uniform ~120 s each) | **not a code failure**: OpenRouter free-tier daily quota exhausted (50 req/day, `free-models-per-day`); every candidate burned the full 429 retry ladder (20+40+60 s) and died in whichever role it reached first. clr-001 got spec+impl live (the day's last two calls), then the test-author call failed | quota waiter (`scripts/quota_waiter.py`): sleeps to the advertised reset epoch (2026-11-28 00:00 UTC), probes every 10 min, relaunches round 6 automatically. Reservation-release added: a failed candidate now frees its `used_targets.txt` slot, so cached spec/impl pairs replay instead of DUPLICATE-ing |

## Rounds 6-10 (Nov 27 night): the funnel deepens, then breaks through
| Round | Outcome | Lesson -> fix |
|---|---|---|
| 6 | 0/12: spec-stage convergence (5 candidates invent the same spinner - timing-dependent, unwinnable at blind agreement) + specs targeting existing modules | 12 pinned deterministic territories (THEMES), pure input->output constraint, hard "new file only" rule; per-test pytest-timeout enforced for real (one hanging generated test had stalled a round 27 min) |
| 7 | 0/12: themes work (8 distinct territories) but implementer stage dies silently | fail_detail evidence line on every failure path; raw role replies persisted |
| 8 | 0/12 in 44 s (all cached) - evidence lines reveal the truth: the implementer returns CLEAN FENCE-FREE PYTHON and the fence-only extractor rejected it for two rounds | extractor rewritten: any fence variant, think-tag stripping, whole-reply fallback - every path gated by ast.parse |
| 9 | crash at GUARDS - the furthest any candidate ever got (candidate 1 PASSED blind agreement first) | skip_covmap's empty testmap tolerated via census-junit fallback (10 real guard ids); a candidate crash can no longer abort a round |
| 10 | **2/12 ACCEPTED** - click-clr-005 `redact()` (32 LOC, 9 blind F2P) and click-clr-007 `quote_command()` (15 LOC, 4 blind F2P); 10 UNDERSPECIFIED at GREEN | taken-list now non-empty: round 11 specs regenerate fresh, steered away from accepted territories |

## Round 6 (armed, unattended)
- Launch: automatic at quota reset (~05:32 IST, Nov 28) by the waiter, 12 candidates.
- Expected cost: clr-001 replays spec+impl from cache (pays only the test call);
  everything else live. ≈ 34–36 of the 50 daily calls.
- First round in which the binding-contract protocol actually reaches GREEN —
  round 5 never executed it. Triage the ledger + traces before judging the
  protocol.
- Remaining daily budget after round 6 (~14 calls) supports a `--n 4` round 7
  the same day if more acceptances are needed.
- Adding ~$10 OpenRouter credits lifts the cap to 1000 free requests/day
  (user-side action only; never performed by the pipeline).

## While quota-blocked (Nov 27 evening) — zero-LLM hardening
- CRLF landmine fixed: emitter now writes every package file with `newline="\n"`
  (+ strips embedded CRLF from patches/tests). A CRLF `test.sh`, Dockerfile RUN
  line, or git patch hunk is a hard failure inside the Linux containers.
- Stale-file landmine fixed: `emit()` now rebuilds the task dir from zero —
  re-forging over an old package can never ship leftover files from a previous
  emitter layout (caught live: `VISIBLE_TEST_IDS.txt` from the pre-Harbor
  format riding along in `tests/`).
- Harbor battle-test on a re-forged offline cachetools task:
  `harbor lint` clean; full `nop`/`oracle` Docker matrix exercised end-to-end
  (see `runs/harbor/exc003-*`).
- **Official verifier-isolation pattern decoded and implemented** (three
  template generations in one evening, each falsified by a real harbor run):
  1. `separate` + tests/Dockerfile → verifier ran in a bare uv image with no
     repo: every id failed collection, and the old test.sh **silently passed
     an empty regression phase** (reward logic now hard-fails on
     zero-collected).
  2. `shared` (verifier inside the agent container) → runs, but
     `harbor lint` forbids it (`shared-verifier` rule): the agent could
     tamper with its own grader.
  3. Final, judge-conformant: `environment_mode="separate"` with **no**
     verifier environment → harbor provisions a FRESH copy of the top-level
     environment image (clean repo + deps); a `[[verifier.collect]]` hook
     snapshots the agent's work as `git add -A && git diff --cached --binary`
     into `/logs/artifacts/agent.patch` (declared in top-level `artifacts`);
     test.sh applies that diff to the clean checkout before grading. Agent
     tampering with the grader is structurally impossible, and grading still
     sees exactly the agent's tree.
- Environment Dockerfile clones now retry 3× (transient GitHub clone failure
  observed mid-matrix; a judge's rerun must not die on a network hiccup).
- Verifier wall-time for click (33k regression tests, single-process in the
  container) still needs measuring with the first real click package; if it
  crowds the verifier timeout, consider pytest-xdist in the environment image.
- Two more matrix cycles burned on commit-pinning lessons, both now structural:
  (a) a hand-typed base_commit in the probe script had a FABRICATED tail
  ("not our ref" at fetch) — probe now reads the sha from the real candidate
  JSON; product packages were never affected (their sha flows from intake).
  The irony is the point: a hallucinated detail costing a validation cycle is
  the exact failure class GAUNTLET convicts in LLM-generated tasks.
  (b) environment images now `git fetch --depth 1 origin <sha>` (retry 3×)
  instead of clone+checkout: faster, and immune to upstream branch/tag
  rewrites between packaging and judging. Click's pin verified against
  upstream: cf19179e == peeled refs/tags/8.5.1.
- **FINAL: MATRIX PASS** on the probe task - `harbor lint` clean,
  `nop → 0.0`, `oracle → 1.0` through the real agent-diff crossing
  (collect hook → artifact upload → apply on fresh env). The judge-side
  grading path is validated end-to-end with zero LLM calls. Both live
  cachetools packages re-forged onto the final template (cache replay);
  claims ALL MATCH; full suite green.
