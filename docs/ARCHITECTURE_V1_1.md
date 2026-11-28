# GAUNTLET v1.1 — Engineering Addendum (locked 2026-11-23)

Four mandatory adjustments over the dossier's v1.0 champion spec, locking the design
for a **12-day build on a single local WSL2/Docker machine with a tight pre-finalist
API budget**. The dossier (`../INNODATA_TRACK1_CHAMPIONSHIP_DOSSIER.md`) remains the
strategy reference; where they differ, v1.1 wins.

## 1 · Engine C — Small/Starter-Repo Fallback (S1)

Excision (A) and PR-Mirror (B) assume a mature OSS repo with rich tests/history. If
Innodata supplies a small starter app (e.g., a shopping-cart demo with ~15 tests),
A/B starve. `gauntlet/s1_sourcing/` therefore sits behind one `TaskCandidate`
interface with a router (`router.py`, decision logic live and unit-tested):

- **Mode 1 (primary):** Engine A + Engine B.
- **Mode 2 (fallback, `excision_yield < thresholds.s1_sourcing.excision_min_yield`,
  flag `tier2.engine_c_cleanroom`):** Engine C cleanroom seam-extension — isolated
  Spec-Author (repo interfaces/AST only), blind Implementer (spec + repo), blind
  Test-Author (spec + public interface) — all three contexts hash-manifested via the
  S3 `prompt_manifest` machinery, then fed into the **exact same S2–S6 conviction
  pipeline**. Honesty note shipped in Limitations: barriers decorrelate workflows,
  not pretraining knowledge; the gates stay the authority.

## 2 · Right-sized compute & API budget (zero runtime bloat)

| Component | v1.0 | v1.1 (locked) |
|---|---|---|
| `s2_chairs/flake_power.py` | 300 cold containers/task | **N=30** randomized-order + randomized-`PYTHONHASHSEED` subprocess runs in ONE warm `--network=none` container; **N=100** for the Hero Demo Task; rule-of-three bound (3/N) printed: bulk ≤0.10, hero ≤0.03 |
| `s4_gym/equiv_fuzz.py` | 10k inputs/mutant | **300** differential inputs/mutant (`--fuzz-budget` override); survivors excluded from the denominator and counted |
| `s5_calibration/banding.py` | k=8 everywhere | Config-driven (`config/calibration.yaml`): bulk n=3 @ temp 0.7 + 1 @ temp 0; showcase n=8. Model ids ONLY from `config/models.yaml` (2-minute swap when the India dashboard drops official target models). Budget guard in `models.yaml`. |
| `grader/isolation.py` | — | **Kept Tier-1**: parent-orchestrator fresh-subprocess boundary (`python -I -m pytest`, parent parses junit via defusedxml, exit codes never trusted) + C5 reporter-poisoner. High-signal, cheap. |

## 3 · Tier-1 / Tier-2 build separation

- **Tier-1 (days 1–5, walking skeleton — no flags):** S0 intake → S1 Engine A +
  collected-count invariant → S2 Chair O/S → S3 behavior-sourced spec + leakage
  linter → S4 gym (C1, C2 + hidden split, C3, C5) + diff-scoped mutation → S6
  `emit_format.py` + `certificate.json` + `ledger.csv` + `verify_claims.py` +
  `make regauntlet` + CI planted-defect self-test.
- **Tier-2 (days 6–9, flags in `config/features.yaml`, dormant-if-unfinished is
  disclosed, never hidden):** Engine C, Chair W (from-spec witness), Chair R
  (refactor witness), `regurgitation` probe, S5 calibration + Wilson banding,
  `scope_parity`, C4 Opus probe, C2b spec-miner, staged slicing, compositional
  excision, JS/TS interfaces.
- **Trust mechanism:** SHA-256 content manifests + `make regauntlet` offline replay.
  No ed25519 key management; the `signature` field stays optional in the schema.

## 4 · What is already real (scaffold state, verified by `make selftest`)

- **39 passing tests**, ruff-clean. Working now: gate evaluator (`gates.py`), leakage
  + alignment linters (stream-level n-grams — a planted-defect test caught and fixed
  a per-line weakness during scaffolding), collected-count invariant, router, flake
  decision math, Wilson/effective-n/band-overlap math, fuzz-budget config, Harbor
  emitter + manifest build/verify/tamper-detection, isolated pytest runner with
  junit parsing + executed-count cross-check (skips = failures), ledger, claims audit.
- **Fixture `demo-000`** (clearly labeled hypothetical): `make demo`,
  `make regauntlet TASK=demo-000` (6/6 manifest intact, gates pass), and
  `make verify` (8/8 claims MATCH) all run green from a fresh checkout.
- Planted-defect coverage: leaky spec, silent deselection, weak asserts (no-op ≠ 0,
  stub-bot pass), low kill, advisory denominator, gym miss, hardcoder over cap,
  flaky run, under-powered N, unmapped hidden killer, verbatim regurgitation, high
  path recall, broken METR ordering, manifest tamper, forged-count harness check.

## 5 · v1.2 fold-in — task-foundry review practices (locked 2026-11-26)

Six review disciplines that production task foundries apply by hand, folded into the
certificate schema and gate evaluator so GAUNTLET applies them by execution. All are
implemented from public analogues (OpenAI's SWE-bench Verified defect taxonomy and
retirement post-mortem; METR's task QA standard; published benchmark practice such as
FeatureBench's per-instance P2P files and SWE-bench Pro's full-suite regression runs).

1. **False-signal taxonomy** (`RolloutVerdict`, gate `FALSE_SIGNAL`): every calibration
   rollout is classified true/false pass/fail or infra_failure; an unresolved false
   pass/fail is a TASK defect, and infra failures never count toward pass@k.
2. **Solvability witnesses as first-class gates** (`WitnessBlock`): Chair W
   (independent from-spec implementation must pass → else `OVERFIT_TESTS`) and Chair R
   (semantics-preserving refactors of gold must pass → else `OVERSPECIFIED`) — the
   defect class behind 35.5% of flawed Verified tasks, promoted from red-team
   mitigation to headline gate.
3. **Regression-suite floor** (`oracle.p2p_count`, gate `THIN_P2P`): minimum 15 P2P
   tests, target 100; thin regression suites are unsellable regardless of F2P quality.
4. **Collision-proof hidden-test filenames** (`emit_format.hidden_test_filename`):
   deterministic task-derived token so agent-created files can never shadow grader files.
5. **Timeout fairness** (`TimingBlock`, gate `SLOW_HARNESS`): a solver out of time
   because it cannot find the problem is difficulty; time burned on builds or a slow
   suite is an unfair harness. Build/suite/p95 timings ship on the certificate.
6. **What/How/Why docstrings on every hidden test** (`linters.hidden_docstring_coverage`,
   gated via `spec.hidden_docstrings`): reviewers can audit what each hidden test
   grades without reverse-engineering asserts; coverage is measured, never claimed.

Status: schema + gates + linters + fixture live; 9 new planted-defect tests cover all
six (48 total, green). Witness and rollout-review *execution* land with their Tier-2
stages; the gates reject on their evidence whenever the blocks are present.

## 6 · Dry-run results — first real tasks + hermetic Docker backend (2026-11-26)

Measured on cachetools @ `c5de5137` (476 tests, 0 flakes quarantined, 158 functions
indexed incl. `__init__.py` classes):

- **Yield:** 62 coverage clusters → 8 viable candidates attempted → **6 verified**
  (normal thresholds: 2; yield-mode: 6; router flips to `mode=primary` at ≥5).
  Headliners: `cachetools-exc-001` "implement the func-module memoizing decorator
  family" (48 LOC, 38 F2P / 438 P2P) and `cachetools-exc-005` "implement TLRUCache's
  mapping protocol" (43 LOC, 37 F2P / 439 P2P); provenance dated 2026-11-18.
- **Hermetic parity:** the full mine re-run through the Docker backend (fresh
  `--network=none` container per pytest run, deps baked into `gauntlet-cachetools:deps`,
  image digest recorded in RepoProfile) reproduced the local result exactly — 6/6,
  identical candidates. Local runner = iteration speed; Docker runner = grading truth.
- **Bugs the dry run caught and fixed (regression-tested in tests/test_runners.py):**
  (1) pytest's per-file `--collect-only -q` summary format; (2) blanket `__init__.py`
  blocklisting hid single-file-package implementations (cachetools keeps its cache
  classes there); (3) single-linkage chaining through ubiquitous mixin/base functions
  — fixed by IDF-style `rarity_filter` (ubiquity_fraction 0.20), which took cachetools
  from one 154-test supercluster to per-class clusters; (4) pytest rootdir escaping
  the tree (node ids went non-relative) — pinned via a generated `.gauntlet-pytest.ini`;
  (5) F2P labels now DERIVED FROM EXECUTION (cluster tests that still pass on the
  excised tree are reassigned to the regression side), the SWE-bench discipline;
  (6) OneDrive rmtree locks — scratch trees moved to local temp with force-delete.

## 7 · Build progress — what is executable (2026-11-26)

All three sourcing engines and the S4 gym are now working, not stubs. Each stage is
verified by execution, and the dry-run bugs are regression-pinned.

- **S0 intake / runners:** local-venv and hermetic Docker backends behind one
  interface; measured on cachetools (476 tests, image digest recorded).
- **S1 Engine A (excision):** 6 verified tasks from cachetools, identical local and
  in `--network=none` containers.
- **S1 Engine B (PR-mirror):** mines feature commits from first-parent history, splits
  the commit into gold/test patches (SWE-bench anatomy), convicts at a worktree of the
  parent commit. Live: 300 commits → 4 feature commits → 1 verified cross-module task.
- **S1 Engine C (cleanroom, Tier-2):** three isolated hash-manifested LLM roles through
  the cached transport, blind cross-validation conviction (COUNT/GREEN/GUARDS/RED).
  Key-ready; fully exercised by fake-transport tests with real pytest grading.
- **S5 rollout runner (Tier-2):** OpenRouter transport + content-addressed cache +
  strict replay, budget guard, pristine grading, Wilson banding. Key-ready.
- **S4 grading-integrity gym:** pristine-regrade grader + four executable shortcut
  probes + gold positive control. Live on cachetools-exc-001 (gold 23+15, all caught);
  discrimination-tested (reports a miss when a task's tests pass without the feature).

- **Chair M (diff-scoped mutation):** AST mutants of the gold-implemented functions
  only, executable denominator, survivors audited. Live: exc-001 12/16 = 75%,
  exc-003 3/5 = 60%; survivors are honest near-equivalents (unpinned defaults).
- **S3 spec synthesis:** behavior-sourced LLM spec through the cached transport
  (gold body never in any prompt, hash-manifested context, leakage + dual-alignment
  linters, one feedback retry) plus a deterministic machine-templated fallback for
  offline runs — linted identically and labeled.
- **forge (v0.2.0, the end-to-end path):** spec → gym → floor → mutation →
  determinism (N shuffled seeds) → optional calibration → `evaluate_certificate`
  gates → Harbor package + grader-side hidden split + SHA-256 manifest +
  certificate + ledger row, in ONE invocation. First real forged task:
  cachetools-exc-001 (all numbers from that run; replayable offline).

## 8 · Live-LLM loop (2026-11-26, v0.3.0)

The key landed and the loop closed the same night. `config/models.yaml` now carries a
free-tier model pair (NVIDIA Nemotron 3 Ultra 550B frontier rung + Nemotron 3.5
Lightning cheap rung; the paid NYC-proxy pair is commented one block above — a
2-minute swap once credits exist). Transport hardening from the first live round:
429 backoff honors `Retry-After` (free-tier quotas are per-minute), in-body errors at
HTTP 200 (OpenRouter reports upstream failures that way) retry then raise, completion
budget 16384 tokens with `reasoning: effort=low` so reasoning models spend tokens on
the diff, not the chain of thought.

First fully-live forge, `cachetools-exc-003`: LLM-authored spec (leakage 0, alignment
7/7 visible + 5/5 hidden, zero retries) and a live 2-model calibration — 8 graded
rollouts, 0 infra failures, 0 passes → band 0–32%, $0.00. The first round recorded
Google's free pool rate-limited upstream: all 4 of that model's rollouts were
classified `infra_failure` by the false-signal taxonomy and **excluded from pass@k**
instead of polluting it — the v1.2 gate discipline catching a real event on its first
live contact. The content-addressed completion cache replayed spec + frontier rollouts
across rounds, and `gauntlet calibrate --replay` reproduces the identical calibration
offline under a bogus key: Demo Day works without Wi-Fi.

Still stubbed (Tier-2): S5 probes (path_recall, regurgitation), Chair W/R witness
execution, Engine C live roles (key-ready; exercised by fake-transport tests).

## 9 · Console (2026-11-27, v0.4.0)

`gauntlet console` is the product face: a stdlib-served operational workspace on
127.0.0.1 (zero new dependencies, no CDN assets, offline-proof). Read side
(`gauntlet/console/api.py`): pure readers over claims/ledger/certificates/mine
artifacts, with per-gate value-vs-threshold tables recomputed through
`gates.evaluate_certificate`. Write side (`gauntlet/console/jobs.py`): a
whitelisted JobManager that launches the SAME CLI entry points (argv arrays, never
a shell), streams logs, cancels process trees, and enforces a single mutating job
at a time. Frontend: vanilla-JS SPA (hash router, serif certificate register,
verdict-semantic palette, a stamped CERTIFIED/REJECTED mark as the one bold
element). Verified live: launched `regauntlet` from the task page and watched
`REPLAY OK manifest: 7/7 intact` stream into the log pane. Tests: 11 console
tests cover readers, path-traversal refusal, job lifecycle, writer lock, cancel,
and a server smoke boot. Design spec and plan: `docs/superpowers/`.

## Day map (12 days, Nov 23 → Dec 5; Dec 6 buffer)

D1–2 S0 intake on 3 public repos · D2–4 Engine A + skeleton task (**day-4 kill rule**)
· D3–5 chairs + gym C1/C2/C3/C5 + mutation · D5 S3 LLM spec + Engine B ·
**D5 go/no-go: one certified task end-to-end** · D6–7 Engine C + Chair W/R + probes ·
D7–8 S5 calibration + regurgitation · D8 supplied-repo run + `emit_format` re-target
drill · D9 bulk overnight run + quotas · D10 demo video day + claims wiring ·
D11 clean-machine freeze, Wi-Fi-off rehearsal · D12 (Dec 6) buffer, submission only.

## 10 · The official drop - pallets/click + real Harbor 0.25.x (2026-11-27)

The participant guide landed (docs/official-participant-guide.txt, from the
dashboard). It confirms the architecture wholesale - nop==0.0 / oracle==1.0
validation matrix, F2P/P2P files, "mutation testing strongly recommended",
five substantively-different tasks - and pins three hard requirements:

1. **Compulsory repositories**: click / zod / jsoncpp at a self-chosen stable
   commit. We pinned pallets/click at tag 8.5.1
   (cf19179e8e2fd54c601378cec9e0d21bb12b6fb1, 2026-11-16).
2. **Real Harbor 0.25.x packages**: emit_format.py now emits schema 1.4 -
   environment/Dockerfile cloning the UNMODIFIED repo at base_commit,
   solution/solve.sh applying patch.diff, tests/{Dockerfile,test.sh,
   fail_to_pass.json,pass_to_pass.json,feature tests}, with test.sh computing
   the official reward (0.0 on any regression failure, fractional otherwise).
   scripts/harbor_validate.py (Chair H) runs the judges' two passes verbatim
   via the installed harbor CLI (.venv-harbor).
3. **"Features must not exist upstream" + "cannot start from a modified
   repository"**: this disqualifies excision (A) and PR-mirror (B) OUTPUT as
   submissions - their features exist upstream, and excision bakes a modified
   base. Engine C (cleanroom) is therefore the submission engine: novel
   features at the pristine commit, three isolated LLM roles, blind
   cross-validation, then the same gauntlet. A and B remain the validation
   machinery and the cachetools evidence base. Cleanroom gained per-candidate
   sample indexes and a taken-features exclusion list so the five tasks differ
   in behaviour, not wording.

click operational notes: suite collects 33,459 parametrized tests; intake
gained skip_covmap (the per-test coverage map feeds only Engine A clustering)
and install_editable (click's tests import dist metadata). The census guard
now refuses an intake whose collection collapses.
