# INNOFORGE / GAUNTLET — slide-by-slide deck content
Official Innodata IDEA SUBMISSION template (11 slides). Every number below is
measured in the repo (claims.yaml audited, "ALL CLAIMS MATCH") — nothing
aspirational. Replace bracketed items before export.

---

## Slide 1 — Title
- **Team Name:** GreenByte
- **Team Leader Name:** [Ashwani Yadav — confirm spelling]
- **Problem Statement:** Coding Task Factory — an engine that mass-produces
  verified, repository-based coding tasks for benchmarking AI coding agents.

---

## Slide 2 — Brief about the Idea
**INNOFORGE — a task factory that doesn't trust its own output.**

Everyone can make an LLM generate coding tasks. The hard problem is proving a
generated task is *real*: solvable, failable, leak-free, and graded exactly as
the judge grades. INNOFORGE's GAUNTLET pipeline treats every generated task as
a *suspect* and convicts it with executed evidence: the reference solution must
pass, a do-nothing agent must score 0, the new tests must fail before the fix
and pass after, mutants of the solution must be killed, and three shuffled
runs must agree. A task only ships with a machine-signed **certificate**
recording every verdict — the certificate *is* the product.

One-liner for the slide footer:
> "We don't generate benchmarks. We convict them."

---

## Slide 3 — Opportunity (differentiation / how it solves / USP)
- **Everyone else ships generations; we ship convictions.** Each task carries a
  replayable certificate: oracle pass, nop-agent 0.0, fail-to-pass flip,
  mutation kill, 3-seed determinism, difficulty band — all produced by
  execution, never by LLM self-review.
- **Training-data leakage is structurally impossible, not just unlikely.** Our
  cleanroom engine *invents* features that never existed upstream (three
  isolated LLM roles: spec author, implementer, test author — none sees the
  others), so no model can have memorized the answer. Canary GUIDs mark every
  file.
- **Judge-conformant by construction.** Packages are real Harbor 0.25 tasks
  (schema 1.4) and we run the judges' own matrix before shipping:
  `harbor lint` clean, nop → 0.0, oracle → 1.0, measured in Docker.
- **Self-auditing honesty.** Every metric we claim is recomputed from run
  ledgers by an auditor script; the demo replays byte-identically with the
  network off. A hallucinated number cannot survive our own pipeline.

---

## Slide 4 — List of features
1. **Three sourcing engines** — excision (remove a real feature), PR-mirror
   (replay a real PR), and **cleanroom invention** (novel features; the
   leak-proof engine the final dataset uses).
2. **Conviction gauntlet** — oracle runs, nop floor, fail-to-pass checks,
   diff-scoped mutation testing, 3-seed determinism, flaky-test quarantine
   (1,103 tests auto-quarantined on click).
3. **Certificate-as-product** — signed JSON evidence per task + SHA-256
   manifest of every grader file.
4. **Official Harbor packaging** — schema-1.4 task.toml, environment image
   pinned by commit SHA, isolated verifier, official reward algorithm.
5. **Chair H: judges'-matrix self-validation** — harbor lint + nop/oracle
   rewards recorded into the certificate; any imperfection blocks shipping.
6. **Distinctness matrix** — pairwise similarity across the portfolio enforces
   "5 substantively different tasks" (Jaccard ≤ 0.30).
7. **Difficulty calibration** — live multi-model rollouts band each task
   (e.g. 0–32% solve rate).
8. **INNOFORGE console** — 9-page zero-dependency web console: pipeline runs,
   gate verdicts, certificates, cost ledger.
9. **Budget guard + cost ledger** — hard $10/run and 60-call ceilings; mean
   cost per accepted task: **$0.23** (list-priced; actual spend on free tier: $0).
10. **Deterministic replay** — every LLM completion content-cached; the whole
    demo re-runs offline, byte-identical.

(Visual suggestion: screenshot of a real certificate JSON + the console's
gates page.)

---

## Slide 5 — Process flow
Draw as a left-to-right pipeline with gates between stages:

**S0 Intake** (pin commit → 3× shuffled test census → quarantine flaky) →
**S1 Sourcing** (3 engines; cleanroom = 3 isolated LLM roles) →
**S2 Floor** (nop/stub-bot must score 0) →
**S3 Spec** (instruction authored from tests, never copied code) →
**S4 Gym** (fail-to-pass flip + planted-defect integrity probes + mutation) →
**S5 Calibration** (multi-model difficulty band) →
**S6 Package** (Harbor 1.4 emit → **Chair H: harbor lint + nop/oracle matrix**
→ signed certificate).

Any red gate ⇒ task rejected into the ledger with a reason code (our click run
ledger shows rounds of honest rejections — that's the system working).

Numbers to overlay: click 8.5.1 intake = **33,459 tests profiled, 0 failures,
3 seeds**; cachetools pilot = 476 tests → 6 verified tasks.

---

## Slide 6 — Wireframes / mock diagrams
Use real screenshots (not mocks — it exists and runs):
- INNOFORGE console: Pipeline page (stage graph with live gate states),
  Task detail (certificate + gate table + file manifest), Ledger page
  (cost + reason codes).
- One frame of the 5-minute product film (poster frame works).
Caption: "Zero-dependency console served by the pipeline itself —
every number on screen is read from signed run artifacts."

---

## Slide 7 — Architecture diagram
Boxes/arrows to draw:
- **Repo config** (pinned commit SHA) → **Workspace runner** (uv venv / Docker,
  PYTHONPATH-symmetric trees, deterministic env).
- **Engine A/B/C** → emit one unified **TaskCandidate** schema.
- **Conviction chairs** around S4/S6: Mutation, Determinism, **Chair H
  (official harbor nop/oracle in Docker)**, Distinctness.
- **Transport layer**: OpenRouter free models, content-addressed completion
  cache (offline replay), multi-key failover, budget guard.
- **Outputs**: Harbor 0.25 task package (environment/ solution/ tests/) +
  **certificate.json** + claims auditor (`verify_claims.py` → ALL MATCH).
- Verifier isolation callout: agent's diff crosses into a **fresh** verifier
  container via collected artifact — the agent can never touch its grader.

---

## Slide 8 — Technologies
- **Python 3.12**, pytest 8 + coverage + xdist (33k-test suites in ~11 min)
- **Harbor 0.25** (official packaging + lint + run matrix), **Docker** images
  pinned by commit SHA
- **OpenRouter** free-tier LLMs (NVIDIA Nemotron family) with cached,
  replayable transport; multi-key failover; zero paid calls
- **Claude Code** as the build copilot for the factory itself
- Stdlib-only web console (ThreadingHTTPServer — no frontend dependencies)
- Git + GitHub; signed JSON certificates (SHA-256 manifests)

---

## Slide 9 — Estimated implementation cost
- LLM spend to produce the current verified portfolio: **$0.00 actual**
  (free-tier models; every call ledgered; list-price equivalent $0.23 per
  accepted task).
- Hard ceilings enforced in code: **$10/run, 60 calls/run** — runaway cost is
  structurally impossible.
- Runs on one laptop + Docker; no cloud infrastructure required.
- Scale-out economics: at commercial token prices the factory produces a
  convicted, certificate-backed task for **under $1** — versus hours of expert
  human authoring per benchmark task.

---

## Slide 10 — Hackathon deliverables (free slide)
- **5 convicted click (pallets/click @ 8.5.1) tasks** — cleanroom-invented
  features, each with: Harbor 0.25 package, gold patch, hidden+visible tests,
  signed certificate, harbor-matrix proof (nop 0.0 / oracle 1.0).
- **Full source** of the GAUNTLET pipeline + INNOFORGE console (runnable:
  one command re-verifies everything offline via cached replay).
- **Validation logs**: run ledgers, 3-seed census reports, mutation reports,
  claims audit (ALL CLAIMS MATCH), harbor run artifacts.
- **5-minute product film** + live console demo.
- **Honest engineering log**: the round-by-round conviction NOTES — every
  rejection class we found and the fix that killed it.

---

## Slide 11 — Thank you (template closing slide, no edits)

---

### Speaker-note ammunition (any slide)
- "Our pipeline rejected far more tasks than it accepted — the ledger of
  rejections is the proof the gates are real."
- "We found and fixed a hallucinated commit SHA in our own tooling because a
  validation gate caught it — the exact failure class this factory exists to
  catch in LLM output."
- "The verifier design isn't ours by taste — it's the one harbor's own linter
  enforces; we validated nop=0.0/oracle=1.0 with the judges' real tooling
  before writing a single slide."
