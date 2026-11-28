# GAUNTLET Console Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `gauntlet console` serves a local operational workspace (5-view SPA) that reads real pipeline artifacts and launches real runs with live logs.

**Architecture:** stdlib `ThreadingHTTPServer` on 127.0.0.1 routing `/api/*` JSON (read side: `api.py` pure readers over the repo root; write side: `jobs.py` whitelisted subprocess JobManager) and static SPA assets from `gauntlet/console/static/` (vanilla JS hash router, no CDN, no build step).

**Tech Stack:** Python 3.12 stdlib (http.server, subprocess, threading), existing gauntlet modules (schemas, gates, config), vanilla HTML/CSS/JS.

## Global Constraints

- Zero new dependencies; nothing fetched from the network at runtime (Demo Day offline).
- Bind 127.0.0.1 only; task ids must match `^[a-z0-9-]{1,80}$`; file viewer serves only whitelisted names under `tasks/<id>/` and `graderside/<id>/`.
- Subprocesses: argv arrays only (never `shell=True`), `encoding="utf-8", errors="replace"`, explicit `check` argument on every `subprocess.run`.
- Single-writer rule: at most one mutating job (intake/mine/forge/calibrate/gym) at a time; verify/regauntlet are read-only and unrestricted.
- Every UI number comes from artifacts; no literals typed into the frontend.
- This folder is not a git repo: replace commit steps with running the suite (`uv run pytest -q`) and `uv run ruff check .`.
- All copy/design original (GAUNTLET voice); no text or branding from any third-party tool.

---

### Task 1: JobManager (`jobs.py`)

**Files:**
- Create: `gauntlet/console/__init__.py` (empty docstring module)
- Create: `gauntlet/console/jobs.py`
- Test: `tests/test_console_jobs.py`

**Interfaces:**
- Produces: `JOB_KINDS: dict[str, JobKind]`; `JobManager(root: Path)` with
  `launch(kind: str, params: dict) -> str` (job id, raises `ValueError` on unknown kind/bad params/writer busy),
  `get(job_id) -> Job | None`, `list() -> list[Job]`, `log_chunk(job_id, offset: int) -> tuple[str, int]`,
  `cancel(job_id) -> bool`. `Job` dataclass: `id, kind, argv, status ('queued'|'running'|'succeeded'|'failed'|'cancelled'), returncode, started_at, ended_at, log_path, writer: bool`.
- Consumes: nothing from other tasks.

- [ ] **Step 1: failing tests** — lifecycle with a stub argv, log capture, whitelist, writer lock, cancel:

```python
# tests/test_console_jobs.py
import sys, time
from pathlib import Path
from gauntlet.console.jobs import JobManager

def _wait(m, jid, timeout=15):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = m.get(jid)
        if j.status in ("succeeded", "failed", "cancelled"):
            return j
        time.sleep(0.05)
    raise AssertionError("job never finished")

def test_stub_job_lifecycle_and_log(tmp_path: Path):
    m = JobManager(tmp_path)
    jid = m.launch("_stub", {"code": "print('hello console')"})
    j = _wait(m, jid)
    assert j.status == "succeeded" and j.returncode == 0
    text, end = m.log_chunk(jid, 0)
    assert "hello console" in text and end >= len("hello console")

def test_unknown_kind_and_bad_params_rejected(tmp_path: Path):
    m = JobManager(tmp_path)
    for kind, params in [("rm -rf", {}), ("forge", {"task": "../evil"}), ("forge", {"task": "x", "repo": "nope"})]:
        try:
            m.launch(kind, params)
            raise AssertionError("should have raised")
        except ValueError:
            pass

def test_writer_lock_excludes_second_writer(tmp_path: Path):
    m = JobManager(tmp_path)
    a = m.launch("_stub_writer", {"code": "import time; time.sleep(5)"})
    try:
        m.launch("_stub_writer", {"code": "print('no')"})
        raise AssertionError("second writer should be refused")
    except ValueError:
        pass
    assert m.cancel(a) is True
    j = _wait(m, a)
    assert j.status == "cancelled"
```

- [ ] **Step 2: run to fail** — `uv run pytest tests/test_console_jobs.py -q` → import error.
- [ ] **Step 3: implement** `gauntlet/console/jobs.py`:

```python
"""Write-side of the console: whitelisted subprocess jobs with live logs.

Every job maps to the SAME CLI entry points a terminal user runs (no second
code path). argv arrays only; one mutating job at a time (single-writer).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

TASK_ID_RE = re.compile(r"^[a-z0-9-]{1,80}$")
_SPEC_MODES = {"template", "llm"}

@dataclass
class JobKind:
    writer: bool
    build: "callable"          # (root: Path, params: dict) -> list[str]

def _repo_choices(root: Path) -> dict[str, str]:
    out = {}
    for p in sorted((root / "config" / "repos").glob("*.repo.yaml")):
        out[p.stem.replace(".repo", "")] = str(p.relative_to(root)).replace("\\", "/")
    return out

def _need_task(params):
    t = str(params.get("task", ""))
    if not TASK_ID_RE.match(t):
        raise ValueError("invalid task id")
    return t

def _need_repo(root, params):
    choices = _repo_choices(root)
    r = str(params.get("repo", ""))
    if r not in choices:
        raise ValueError(f"unknown repo (choices: {sorted(choices)})")
    return choices[r]

def _gauntlet(*args: str) -> list[str]:
    return [sys.executable, "-m", "gauntlet.cli", *args]

def _build_forge(root, p):
    argv = _gauntlet("forge", "--repo", _need_repo(root, p), "--task", _need_task(p))
    mode = str(p.get("spec_mode", "template"))
    if mode not in _SPEC_MODES:
        raise ValueError("invalid spec_mode")
    argv += ["--spec-mode", mode]
    if p.get("calibrate"):
        argv.append("--calibrate")
    if p.get("replay"):
        argv.append("--replay")
    return argv

JOB_KINDS: dict[str, JobKind] = {
    "intake":     JobKind(True,  lambda r, p: _gauntlet("intake", "--repo", _need_repo(r, p))),
    "mine":       JobKind(True,  lambda r, p: _gauntlet("mine", "--repo", _need_repo(r, p),
                                                        "--engines", "a,b", "--yield-mode")),
    "forge":      JobKind(True,  _build_forge),
    "calibrate":  JobKind(True,  lambda r, p: _gauntlet("calibrate", "--repo", _need_repo(r, p),
                                                        "--task", _need_task(p))
                                              + (["--replay"] if p.get("replay") else [])),
    "gym":        JobKind(True,  lambda r, p: _gauntlet("gym", "--repo", _need_repo(r, p),
                                                        "--task", _need_task(p))),
    "verify":     JobKind(False, lambda r, p: [sys.executable, "verify_claims.py"]),
    "regauntlet": JobKind(False, lambda r, p: _gauntlet("regauntlet", "--task", _need_task(p))),
    # test-only stubs (underscore kinds are hidden from the API listing)
    "_stub":        JobKind(False, lambda r, p: [sys.executable, "-c", str(p["code"])]),
    "_stub_writer": JobKind(True,  lambda r, p: [sys.executable, "-c", str(p["code"])]),
}

@dataclass
class Job:
    id: str
    kind: str
    argv: list[str]
    writer: bool
    status: str = "queued"
    returncode: int | None = None
    started_at: float = 0.0
    ended_at: float | None = None
    log_path: Path | None = None
    proc: subprocess.Popen | None = field(default=None, repr=False)

class JobManager:
    def __init__(self, root: Path):
        self.root = root
        self.log_dir = root / "runs" / "console" / "jobs"
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    # -- public ----------------------------------------------------------
    def launch(self, kind: str, params: dict) -> str:
        jk = JOB_KINDS.get(kind)
        if jk is None:
            raise ValueError(f"unknown job kind: {kind!r}")
        argv = jk.build(self.root, dict(params or {}))
        with self._lock:
            if jk.writer and any(j.writer and j.status in ("queued", "running")
                                 for j in self._jobs.values()):
                raise ValueError("a mutating job is already running (single-writer rule)")
            jid = uuid.uuid4().hex[:12]
            job = Job(id=jid, kind=kind, argv=argv, writer=jk.writer,
                      log_path=self.log_dir / f"{jid}.log")
            self._jobs[jid] = job
        threading.Thread(target=self._run, args=(job,), daemon=True).start()
        return jid

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def list(self) -> list[Job]:
        return sorted((j for j in self._jobs.values() if not j.kind.startswith("_")),
                      key=lambda j: j.started_at, reverse=True)

    def log_chunk(self, job_id: str, offset: int) -> tuple[str, int]:
        job = self._jobs[job_id]
        if not job.log_path or not job.log_path.exists():
            return "", 0
        data = job.log_path.read_bytes()
        return data[offset:].decode("utf-8", errors="replace"), len(data)

    def cancel(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if job is None or job.status not in ("queued", "running"):
            return False
        proc = job.proc
        if proc is not None and proc.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                               capture_output=True, check=False)
            else:
                proc.terminate()
        job.status = "cancelled"
        return True

    # -- internals ---------------------------------------------------------
    def _run(self, job: Job) -> None:
        job.status = "running"
        job.started_at = time.time()
        creation = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        with open(job.log_path, "ab") as log:
            log.write((" ".join(job.argv) + "\n\n").encode())
            log.flush()
            try:
                job.proc = subprocess.Popen(
                    job.argv, cwd=self.root, stdout=log, stderr=subprocess.STDOUT,
                    creationflags=creation, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
                job.returncode = job.proc.wait()
            except OSError as err:
                log.write(f"\n[console] spawn failed: {err}\n".encode())
                job.returncode = -1
        if job.status != "cancelled":
            job.status = "succeeded" if job.returncode == 0 else "failed"
        job.ended_at = time.time()
```

- [ ] **Step 4: run to pass** — `uv run pytest tests/test_console_jobs.py -q` → 3 passed.
- [ ] **Step 5: verify** — `uv run ruff check gauntlet/console tests/test_console_jobs.py`.

### Task 2: Read-side API (`api.py`)

**Files:**
- Create: `gauntlet/console/api.py`
- Test: `tests/test_console_api.py`

**Interfaces:**
- Consumes: nothing from Task 1.
- Produces: `overview(root) -> dict`, `pipeline(root) -> dict`, `task_detail(root, task_id) -> dict` (raises `KeyError` when unknown), `task_file(root, task_id, name) -> dict` (raises `KeyError`/`ValueError`), `claims(root) -> dict`. All return JSON-safe dicts. Shapes:
  - overview: `{version, tagline, stats: {...from claims...}, repos: [{name, path}], funnel: [{code, count}], certified: [{id, band, p2p, created_at}], recent: [ledger rows]}`
  - pipeline: `{queues: {candidates: [...], certified: [...], rejected: [...]}}`
  - task_detail: `{id, certificate, gates: [{name, value, threshold, passed}], files: [names], replay_cmd}`
  - task_file: `{name, kind: 'markdown'|'diff'|'json'|'toml'|'python', content}`
  - claims: `{rows: [{name, value}], generated_at}`

- [ ] **Step 1: failing tests** (fixture `demo-000` + live `cachetools-exc-003` artifacts):

```python
# tests/test_console_api.py
from pathlib import Path
import pytest
from gauntlet.console import api
from gauntlet.config import repo_root

ROOT = repo_root()

def test_overview_shape():
    ov = api.overview(ROOT)
    assert ov["version"] and isinstance(ov["stats"], dict)
    assert any(r["name"] == "cachetools" for r in ov["repos"])
    assert all({"code", "count"} <= set(f) for f in ov["funnel"])

def test_pipeline_queues_contain_fixture_and_real_task():
    q = api.pipeline(ROOT)["queues"]
    ids = [t["id"] for t in q["certified"]]
    assert "cachetools-exc-003" in ids and "demo-000" in ids

def test_task_detail_gates_and_files():
    d = api.task_detail(ROOT, "cachetools-exc-003")
    assert d["certificate"]["task_id"] == "cachetools-exc-003"
    names = {g["name"] for g in d["gates"]}
    assert {"oracle_runs", "noop_floor", "p2p_floor", "determinism"} <= names
    assert all(g["passed"] for g in d["gates"])
    assert "instruction.md" in d["files"]

def test_task_file_whitelist_blocks_traversal():
    with pytest.raises(ValueError):
        api.task_file(ROOT, "cachetools-exc-003", "../../.env")
    with pytest.raises(KeyError):
        api.task_detail(ROOT, "no-such-task")

def test_claims_rows_nonempty():
    rows = api.claims(ROOT)["rows"]
    assert any(r["name"] == "tasks_emitted" for r in rows)
```

- [ ] **Step 2: run to fail.**
- [ ] **Step 3: implement** `api.py` — readers composed from existing modules (`gauntlet.config` for root/thresholds, `Certificate.model_validate_json`, `gates.evaluate_certificate` for pass/fail plus a small per-gate value/threshold table assembled from the certificate blocks; ledger via `csv.DictReader`; claims via `yaml.safe_load`; file whitelist = fixed name set ∪ visible `tests/test_*.py`; resolve with `Path.resolve()` and `is_relative_to` the task dirs).
- [ ] **Step 4: run to pass; Step 5: ruff.**

### Task 3: HTTP server + CLI command

**Files:**
- Create: `gauntlet/console/server.py`
- Modify: `gauntlet/cli.py` (add `console` command)
- Modify: `Makefile` (target `console`)
- Test: append smoke test to `tests/test_console_api.py`

**Interfaces:**
- Consumes: Task 1 `JobManager`, Task 2 readers.
- Produces: `create_server(root, port=0) -> ThreadingHTTPServer` (returns bound server; `.server_address[1]` = port), `main(port, open_browser)` loop; routes: `GET /` + static files, `GET /api/overview|pipeline|claims`, `GET /api/task/<id>`, `GET /api/task/<id>/file?name=`, `GET /api/jobs`, `GET /api/jobs/<id>?offset=`, `POST /api/jobs`, `POST /api/jobs/<id>/cancel`.

- [ ] **Step 1: failing smoke test:**

```python
def test_server_smoke():
    import json, threading, urllib.request
    from gauntlet.console.server import create_server
    srv = create_server(ROOT, port=0)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/overview", timeout=10) as r:
            assert r.status == 200 and json.loads(r.read())["version"]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=10) as r:
            assert b"GAUNTLET" in r.read()
    finally:
        srv.shutdown()
```

- [ ] **Step 2–4:** implement `server.py` (BaseHTTPRequestHandler subclass; JSON helper; route table; static via `importlib.resources`/package `static/` dir with content-type map; 404/400 JSON errors; `log_message` silenced), CLI `console` command (`--port 8787`, `--open/--no-open` using `webbrowser.open`), Makefile target. Run suite to pass.

### Task 4: SPA shell, theme, router + Home & Claims views

**Files:**
- Create: `gauntlet/console/static/index.html`, `app.css`, `app.js`

**Interfaces:**
- Consumes: `/api/overview`, `/api/claims`.
- Produces: hash router `#/home #/pipeline #/task/<id> #/runs #/claims`; `el(tag, attrs, children)` DOM helper; `fetchJSON(path)`; design tokens (CSS custom props) used by Task 5/6 views; view registry `VIEWS = {home, pipeline, task, runs, claims}`.

- [ ] Build shell: sidebar brand "GAUNTLET · task foundry" + tagline "Every task convicted, never trusted", nav (Workspace, Pipeline, Runs, Claims), content root `<main id=view>`; dark theme tokens (`--bg #0b0e14`, `--panel #11151f`, `--line #1d2432`, `--text #e6e9f0`, `--muted #8a93a6`, `--accent #7aa2ff`, `--ok #3fcf8e`, `--fail #ff6b6b`, `--warn #f2b544`); system font stack; chips, cards, tables, stat tiles, empty-states with copyable CLI command (`.cmd` rows with copy button).
- [ ] Home view: stat tiles from `overview.stats` (tasks emitted, verified candidates, catch rate, mean cost), repo cards, funnel chips, certified list linking to `#/task/<id>`, recent activity table.
- [ ] Claims view: table of claims rows + "Re-verify" button → POST /api/jobs {kind: verify} and link to `#/runs`.
- [ ] Manual check: `uv run gauntlet console --no-open` on a port, inspect `/` renders Home with real numbers (automated smoke already covers 200 + marker).

### Task 5: Pipeline + Task detail views

**Files:**
- Modify: `gauntlet/console/static/app.js` (+ app.css additions)

**Interfaces:**
- Consumes: `/api/pipeline`, `/api/task/<id>`, `/api/task/<id>/file`, POST `/api/jobs` (regauntlet/calibrate replay).
- Produces: `#/pipeline` queues UI; `#/task/<id>` detail: stage stepper (S0 Intake → S1 Sourcing → S2 Floor → S3 Spec → S4 Gym+Mutation → S5 Calibration → S6 Package; state derived from certificate blocks present/passed), gate checklist chips (value vs threshold), calibration panel (per-model bars, band badge, rollout review table), mutation/determinism/timing tiles, file viewer tabs (markdown rendered minimally: headings/bold/code; diff colored by +/- prefix; JSON pretty), provenance card, action bar (Verify manifest → regauntlet job; Replay calibration → calibrate --replay job; copy CLI equivalents).

- [ ] Implement both views with loading/error/empty states; manual check on `cachetools-exc-003` and fixture `demo-000`.

### Task 6: Runs view + final verification & docs

**Files:**
- Modify: `gauntlet/console/static/app.js` (+ css), `README.md`, `docs/ARCHITECTURE_V1_1.md`

**Interfaces:**
- Consumes: `/api/jobs` endpoints; `JOB_KINDS` public names via `GET /api/jobs?kinds=1` (server includes `{kinds: {...}}` with param schema hints).
- Produces: `#/runs` — launch panel (kind picker; repo dropdown from overview.repos; task id input with datalist of known ids; spec-mode select; calibrate/replay toggles), writer-busy banner, live log pane (1s polling with offset), job history list with status chips + cancel.

- [ ] Implement runs view; disable writer launches while a writer job is active (from `/api/jobs` payload flag `writer_busy`).
- [ ] Full verification: `uv run pytest -q` (all green), `uv run ruff check .`, boot console, exercise: launch verify job from UI, watch live log, confirm succeeded; launch regauntlet on exc-003 from task page.
- [ ] Docs: README gets a "The Console" product section (screenshot-ready description + `make console`); ARCHITECTURE §9 "Console" short block. Version stays 0.3.x (bump to 0.4.0 — console is a milestone: update `pyproject.toml` + `gauntlet/__init__.py`).

## Self-review

- Spec coverage: overview/pipeline/task/claims/jobs endpoints → Tasks 2–3; five views → Tasks 4–6; single-writer, whitelist, traversal guard → Tasks 1–2; offline/no-CDN → Global + Task 4; empty states → Tasks 4–5; cancel → Task 1/6. ✓
- No placeholders; interfaces named with exact signatures. ✓
- Type consistency: `JobManager.launch/get/list/log_chunk/cancel` used identically in Tasks 3 and 6; `api.*` shapes consumed by Tasks 4–5 match Task 2 docs. ✓
