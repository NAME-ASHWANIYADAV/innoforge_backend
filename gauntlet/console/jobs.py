"""Write-side of the console: whitelisted subprocess jobs with live logs.

Every job maps to the SAME CLI entry points a terminal user runs (no second
code path). argv arrays only; one mutating job at a time (single-writer).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

TASK_ID_RE = re.compile(r"^[a-z0-9-]{1,80}$")
_SPEC_MODES = {"template", "llm"}


@dataclass
class JobKind:
    writer: bool
    build: Callable[[Path, dict], list[str]]


def repo_choices(root: Path) -> dict[str, str]:
    """Repo short-name -> relative config path, from config/repos/*.repo.yaml."""
    out: dict[str, str] = {}
    for p in sorted((root / "config" / "repos").glob("*.repo.yaml")):
        out[p.stem.replace(".repo", "")] = str(p.relative_to(root)).replace("\\", "/")
    return out


def _need_task(params: dict) -> str:
    t = str(params.get("task", ""))
    if not TASK_ID_RE.match(t):
        raise ValueError("invalid task id")
    return t


def _need_repo(root: Path, params: dict) -> str:
    choices = repo_choices(root)
    r = str(params.get("repo", ""))
    if r not in choices:
        raise ValueError(f"unknown repo (choices: {sorted(choices)})")
    return choices[r]


def _gauntlet(*args: str) -> list[str]:
    return [sys.executable, "-m", "gauntlet.cli", *args]


def _build_forge(root: Path, p: dict) -> list[str]:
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
    "intake": JobKind(True, lambda r, p: _gauntlet("intake", "--repo", _need_repo(r, p))),
    "mine": JobKind(True, lambda r, p: _gauntlet("mine", "--repo", _need_repo(r, p),
                                                 "--engines", "a,b", "--yield-mode")),
    "forge": JobKind(True, _build_forge),
    "calibrate": JobKind(True, lambda r, p: _gauntlet("calibrate", "--repo", _need_repo(r, p),
                                                      "--task", _need_task(p))
                         + (["--replay"] if p.get("replay") else [])),
    "gym": JobKind(True, lambda r, p: _gauntlet("gym", "--repo", _need_repo(r, p),
                                                "--task", _need_task(p))),
    "verify": JobKind(False, lambda r, p: [sys.executable, "verify_claims.py"]),
    "regauntlet": JobKind(False, lambda r, p: _gauntlet("regauntlet", "--task", _need_task(p))),
    # test-only stubs (underscore kinds are hidden from the API listing)
    "_stub": JobKind(False, lambda r, p: [sys.executable, "-c", str(p["code"])]),
    "_stub_writer": JobKind(True, lambda r, p: [sys.executable, "-c", str(p["code"])]),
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
        self._load_index()

    # -- persistence --------------------------------------------------------
    @property
    def _index_path(self) -> Path:
        return self.log_dir / "index.json"

    def _save_index(self) -> None:
        rows = [{
            "id": j.id, "kind": j.kind, "argv": j.argv, "writer": j.writer,
            "status": j.status, "returncode": j.returncode,
            "started_at": j.started_at, "ended_at": j.ended_at,
            "log": j.log_path.name if j.log_path else None,
        } for j in self._jobs.values()]
        try:
            self._index_path.write_text(json.dumps(rows, indent=1), encoding="utf-8")
        except OSError:
            pass  # history is best-effort; the run itself is what matters

    def _load_index(self) -> None:
        try:
            rows = json.loads(self._index_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        for r in rows if isinstance(rows, list) else []:
            status = r.get("status", "")
            if status in ("queued", "running"):
                # the server died under this job; its artifacts may be partial
                status = "interrupted"
            job = Job(id=str(r.get("id")), kind=str(r.get("kind")),
                      argv=list(r.get("argv") or []), writer=bool(r.get("writer")),
                      status=status, returncode=r.get("returncode"),
                      started_at=float(r.get("started_at") or 0.0),
                      ended_at=r.get("ended_at"),
                      log_path=self.log_dir / r["log"] if r.get("log") else None)
            self._jobs[job.id] = job

    # -- public -----------------------------------------------------------
    def launch(self, kind: str, params: dict | None) -> str:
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
                      started_at=time.time(), log_path=self.log_dir / f"{jid}.log")
            self._jobs[jid] = job
            self._save_index()
        threading.Thread(target=self._run, args=(job,), daemon=True).start()
        return jid

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def list(self) -> list[Job]:
        return sorted((j for j in self._jobs.values() if not j.kind.startswith("_")),
                      key=lambda j: j.started_at, reverse=True)

    def writer_busy(self) -> bool:
        return any(j.writer and j.status in ("queued", "running")
                   for j in self._jobs.values())

    def log_chunk(self, job_id: str, offset: int) -> tuple[str, int]:
        job = self._jobs[job_id]
        if not job.log_path or not job.log_path.exists():
            return "", 0
        data = job.log_path.read_bytes()
        offset = max(0, min(offset, len(data)))
        return data[offset:].decode("utf-8", errors="replace"), len(data)

    def cancel(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if job is None or job.status not in ("queued", "running"):
            return False
        job.status = "cancelled"
        self._save_index()
        proc = job.proc
        if proc is not None and proc.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                               capture_output=True, check=False)
            else:
                proc.terminate()
        return True

    # -- internals ----------------------------------------------------------
    def _run(self, job: Job) -> None:
        if job.status == "cancelled":  # cancelled before spawn
            job.ended_at = time.time()
            return
        job.status = "running"
        creation = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        assert job.log_path is not None
        with open(job.log_path, "ab") as log:
            log.write(("$ " + " ".join(job.argv) + "\n\n").encode())
            log.flush()
            try:
                job.proc = subprocess.Popen(
                    job.argv, cwd=self.root, stdout=log, stderr=subprocess.STDOUT,
                    creationflags=creation,
                    env={**os.environ, "PYTHONIOENCODING": "utf-8"})
                job.returncode = job.proc.wait()
            except OSError as err:
                log.write(f"\n[console] spawn failed: {err}\n".encode())
                job.returncode = -1
        if job.status != "cancelled":
            job.status = "succeeded" if job.returncode == 0 else "failed"
        job.ended_at = time.time()
        with self._lock:
            self._save_index()
