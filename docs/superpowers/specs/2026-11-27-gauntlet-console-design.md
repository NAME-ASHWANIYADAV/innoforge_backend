# GAUNTLET Console — design spec (approved 2026-11-27)

The product face of the factory: `gauntlet console` serves a local operational
workspace that reads the repo's real artifacts and launches real runs. One command,
fully offline, zero new dependencies. "We don't trust generated tasks; we convict
them" — the console is where the conviction evidence becomes visible.

## Goals

- A professional workspace UI over the existing pipeline: stats, queues, task
  detail with stage/gate evidence, live run launching with streamed logs, claims
  audit — all driven by the same CLI entry points (no second code path).
- Demo-Day-proof: binds 127.0.0.1, no CDN assets, works with Wi-Fi off.
- Every number shown is read from artifacts (`claims.yaml`, certificates, ledger,
  run JSONs) — nothing hand-typed into the UI.

## Non-goals

- No auth/multi-user (localhost, single operator).
- No editing of tasks/certificates from the UI (artifacts stay execution-produced).
- No websockets/build chain/framework — stdlib server + vanilla JS SPA.

## Architecture

```
gauntlet/console/
  __init__.py
  server.py      # ThreadingHTTPServer on 127.0.0.1, static + /api/* JSON routing
  api.py         # read-side: artifact readers -> JSON (overview/pipeline/task/claims)
  jobs.py        # write-side: JobManager — whitelisted subprocess jobs, logs, cancel
  static/
    index.html   # SPA shell
    app.css      # dark industrial theme, CSS custom props, system font stack
    app.js       # hash router + views + polling (no dependencies)
```

CLI: `gauntlet console [--port 8787] [--open/--no-open]` (also `make console`).

## API

Read (api.py, pure functions over the repo root):
- `GET /api/overview` — claims summary, repo cards (config/repos/*), funnel
  (ledger taxonomy counts), certified-task count, recent ledger rows.
- `GET /api/pipeline` — lifecycle queues: candidates (runs/mine summaries +
  ledger status), certified (graderside/*/certificate.json present), rejected
  (ledger rows with reason codes), active jobs.
- `GET /api/task/<id>` — certificate, gate re-evaluation detail (each gate: value,
  threshold, pass/fail — recomputed via `gates.evaluate_certificate` + thresholds),
  calibration (per-model, band, rollout review table), mutation, determinism,
  timing, provenance, file inventory.
- `GET /api/task/<id>/file?name=<rel>` — whitelisted viewer: instruction.md,
  solution/patch.diff, task.toml, visible tests, gym/mutation/calibration JSONs.
  Task ids validated `^[a-z0-9-]+$`; paths resolved under tasks/<id> or
  graderside/<id> only (no traversal).
- `GET /api/claims` — claims.yaml rows + artifact-staleness hint.

Write (jobs.py):
- `POST /api/jobs` `{kind, params}` → `{id}`. Whitelisted kinds → argv arrays
  (never shell=True): `mine`, `forge`, `calibrate`, `verify`, `regauntlet`,
  `gym`, `intake`. Params constrained (repo from config/repos listing, task id
  regex, spec_mode enum, flags booleans).
- `GET /api/jobs` — registry; `GET /api/jobs/<id>?offset=N` — status +
  incremental log bytes (UI polls 1s while running).
- `POST /api/jobs/<id>/cancel` — terminate process tree (Windows:
  CREATE_NEW_PROCESS_GROUP + taskkill /T).
- Single-writer rule: at most one mutating job (mine/forge/calibrate/gym/intake)
  at a time (lock); read-only jobs (verify/regauntlet) run freely. UI disables
  launch controls while a writer runs — honest foundry semantics.
- Logs: `runs/console/jobs/<id>.log`, UTF-8 errors=replace; registry in memory
  (jobs die with the server; the artifacts they wrote persist).

## Frontend (SPA views)

1. `#/home` — workspace header, audited stat tiles (from claims only), repo
   cards, funnel strip, recent activity.
2. `#/pipeline` — queues by lifecycle state with search + taxonomy chips.
3. `#/task/<id>` — stage stepper (S0–S6), gate checklist (chip per gate with
   value vs threshold), calibration/mutation/determinism/timing panels, file
   viewers (rendered instruction.md, diff with +/- coloring), provenance, and
   action bar: Verify manifest / Replay calibration (launch jobs) + copyable CLI
   equivalent for every action.
4. `#/runs` — launch forms (dropdowns constrained by config), live log pane,
   job history.
5. `#/claims` — claims table with MATCH status + re-verify action.

Theme: dark, conviction-courtroom industrial; verdict colors (green pass, red
fail, amber pending/blocked); original design language and copy.

## Error handling

- API returns `{error}` JSON + status; UI renders inline error states.
- Missing artifacts (no runs yet) → empty-state panels with the CLI command to
  produce them.
- Job subprocess failures → status `failed`, log retained, UI badge.

## Testing

- `tests/test_console_api.py` — readers over the committed fixture + real
  artifacts: overview shape, pipeline queues, task detail gates, path-traversal
  refused, unknown task 404.
- `tests/test_console_jobs.py` — JobManager with a stub argv (`python -c`):
  lifecycle, log capture, cancel, writer-lock exclusion, whitelist enforcement.
- Server smoke: boot on port 0, GET /api/overview == 200, static index served.
