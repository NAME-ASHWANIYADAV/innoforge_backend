# INNOFORGE — Backend

> **We don't generate benchmarks. We convict them.**

Read-only JSON API serving the evidence produced by **GAUNTLET**, the
conviction pipeline behind INNOFORGE — a coding-task factory built for the
**Innodata AI Hackathon 2026 (Track 1: Coding Task Factory)** by Team
**GreenByte**.

Every number this API returns was produced by executing code — certificates,
run ledgers, mutation reports, calibration rollouts, official Harbor matrix
results — and shipped in this repository as an artifact snapshot. Nothing is
typed in; nothing is invented.

**Live demo:** this service powers the INNOFORGE console frontend
(see the `innoforge_frontend-` repository).

---

## What's inside

| Path | Contents |
|------|----------|
| `server.py` | Cloud entry point: stdlib HTTP server, CORS, read-only guards, keep-alive |
| `gauntlet/` | The pipeline source (schemas, gates, engines, console API) |
| `graderside/` | One **signed certificate** per task — the product itself |
| `tasks/` | Harbor 0.25 task packages (instruction, environment, solution, verifier tests) |
| `runs/` | Raw evidence: forge runs, mutation reports, calibration rollouts, ledgers, official `harbor` matrix artifacts |
| `claims.yaml` | The only quotable numbers — recomputed by `verify_claims.py` |
| `config/` | Thresholds, models, features — the live control surface |
| `docs/` | Architecture, final-five selection record, submission compliance map |

## The five submitted tasks

Invented features on **pallets/click @ 8.5.1** that never existed upstream —
authored in a cleanroom by three isolated LLM roles (spec / implementation /
tests, none seeing the others), then convicted by execution:

| Task | Feature | Blind F2P | Mutation kill | Official matrix |
|------|---------|----------:|--------------:|-----------------|
| click-clr-012 | `parse_duration("1h30m")` | 10 | 0.84 | lint 0 · nop 0.0 · oracle 1.0 |
| click-clr-018 | `parse_envvar_mapping()` | 10 | 0.80 | lint 0 · nop 0.0 · oracle 1.0 |
| click-clr-017 | `redact_mapping()` | 8 | 1.00 | lint 0 · nop 0.0 · oracle 1.0 |
| click-clr-005 | `redact()` | 9 | 0.78 | lint 0 · nop 0.0 · oracle 1.0 |
| click-clr-007 | `quote_command()` | 8 | 1.00 | lint 0 · nop 0.0 · oracle 1.0 |

## API

| Endpoint | Returns |
|----------|---------|
| `GET /api/ping` | health + timestamp |
| `GET /api/overview` | audited workspace stats, repo cards, recent activity |
| `GET /api/pipeline` | certified tasks, candidates, rejects with reason codes |
| `GET /api/task/<id>` | a full certificate with its gate checklist |
| `GET /api/task/<id>/evidence` | probes, mutant audit, determinism, rollouts |
| `GET /api/task/<id>/file?name=…` | instruction, task.toml, gold diff, Dockerfile |
| `GET /api/task/<id>/rollout?name=…` | a live model rollout transcript |
| `GET /api/claims` | every headline claim beside its independent recomputation, with a per-claim verdict (`match` / `mismatch` / `unaudited` / `unclaimed`) |
| `GET /api/ledger` | every candidate ever tried, taxonomy-coded |
| `GET /api/config` | live thresholds / models / feature flags |

All responses carry CORS headers. Mutating endpoints are disabled
(`403 read-only deployment`) — runs are launched from the local console only.

## Run locally

```
pip install -r requirements.txt
python server.py          # http://127.0.0.1:8787
```

## Deployment notes (Render)

* **Build:** `pip install -r requirements.txt`
* **Start:** `python server.py` (binds `0.0.0.0:$PORT`)
* A keep-alive thread requests `$RENDER_EXTERNAL_URL/api/ping` every 120 s so
  the free-tier instance never idles out while the demo is live.

## Provenance

Part of the GAUNTLET project: 33,459 upstream tests profiled across 3 shuffled
census runs, 101 candidates convicted or discarded across 12 mining rounds,
7 tasks fully certificated, 5 submitted (max pairwise similarity 0.125 vs the
0.30 ceiling), $0.00 actual LLM spend. Audit trail: `claims.yaml`
(`python verify_claims.py` → ALL CLAIMS MATCH) and
`runs/cleanroom/click-cf19179e8e/NOTES.md` — the honest round-by-round
engineering log.
