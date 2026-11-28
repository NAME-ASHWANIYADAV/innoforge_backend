"""Repo workspace + local-venv runner backend (Tier-1, WORKING).

Design: S0/S1 talk to a RepoWorkspace, never to subprocess directly. Today's backend
is a local uv-managed venv (fast iteration on the Windows/WSL2 host); the hermetic
Docker backend (digest-pinned image, --network=none, tmpfs) implements the same
surface on build days 1-2. Keeping the package UNINSTALLED and importing the working
tree via PYTHONPATH makes base and excised trees perfectly symmetrical — no
editable-install aliasing between site-packages and the tree under test.

Determinism env on every run: PYTHONHASHSEED=0, TZ=UTC, PYTHONDONTWRITEBYTECODE=1,
COVERAGE_CORE=ctrace (the sysmon core verifiably cannot record dynamic contexts).
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from gauntlet.runners.junit import JunitReport, parse_junit


class RepoConfig(BaseModel):
    """Parsed config/repos/<name>.repo.yaml (unknown keys tolerated for forward compat)."""

    model_config = ConfigDict(extra="ignore")

    name: str
    url: str = ""
    commit: str = ""
    path: str = ""                                   # local tree override (dry runs)
    runner: str = "local"                            # "local" (fast) | "docker" (hermetic)
    pythonpath_roots: list[str] = Field(default_factory=lambda: ["src", "."])
    source_roots: list[str] = Field(default_factory=lambda: ["src"])
    test_roots: list[str] = Field(default_factory=lambda: ["tests"])
    cov_targets: list[str] = Field(default_factory=list)   # auto-detected when empty
    install_editable: bool = False   # suites needing dist metadata (e.g. click)
    skip_covmap: bool = False        # huge parametrized suites: skip Engine A map
    xdist_workers: int = 0           # parallel pytest (-n N); 0 = off
    test_deps: list[str] = Field(default_factory=lambda: [
        "pytest>=8.2", "pytest-cov>=5.0", "pytest-randomly>=3.15", "coverage>=7.6",
        "pytest-xdist>=3.6", "pytest-timeout>=2.3",
    ])
    # Note: __init__.py is NOT blocklisted by default - single-file packages
    # (cachetools-style) keep their whole implementation there, and body-stubbing
    # keeps modules importable; only test-harness wiring is excluded.
    excision_blocklist: list[str] = Field(default_factory=lambda: [
        "**/conftest.py",
    ])
    per_test_timeout_s: int = 30
    suite_timeout_s: int = 1800


def load_repo_config(path: Path) -> RepoConfig:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return RepoConfig.model_validate(data)


@dataclass(frozen=True)
class RunResult:
    exit_code: int
    report: JunitReport
    stdout_tail: str


class RepoWorkspace:
    """One venv per repo (deps only, package never installed), reused across trees."""

    def __init__(self, cfg: RepoConfig, tree: Path, venv_dir: Path):
        self.cfg = cfg
        self.tree = tree.resolve()
        self.venv_dir = venv_dir.resolve()

    # ------------------------------------------------------------------ venv

    @property
    def python(self) -> Path:
        exe = "python.exe" if os.name == "nt" else "python"
        sub = "Scripts" if os.name == "nt" else "bin"
        return self.venv_dir / sub / exe

    def ensure_venv(self) -> None:
        if not self.python.is_file():
            self.venv_dir.parent.mkdir(parents=True, exist_ok=True)
            _run(["uv", "venv", str(self.venv_dir), "--python", "3.12"])
        _run(["uv", "pip", "install", "--python", str(self.python), *self.cfg.test_deps])
        if self.cfg.install_editable and self.cfg.path:
            # Some suites need installed dist metadata (importlib.metadata), not
            # just an importable tree - e.g. click's version checks. PYTHONPATH
            # still decides which SOURCE wins for scratch trees; the editable
            # install only supplies package metadata and entry points.
            # Install ONCE per venv: cloud-synced folders (OneDrive) lock the
            # dist-info on reinstall attempts (os error 5), and the metadata
            # never changes for a pinned commit.
            marker = self.venv_dir / ".gauntlet-editable-installed"
            if not marker.exists():
                _run(["uv", "pip", "install", "--python", str(self.python),
                      "-e", self.cfg.path])
                marker.write_text(self.cfg.path, encoding="utf-8")

    # ------------------------------------------------------------------ env

    def env_for(self, tree: Path) -> dict[str, str]:
        env = dict(os.environ)
        roots = [str((tree / r).resolve()) for r in self.cfg.pythonpath_roots
                 if (tree / r).is_dir()] or [str(tree.resolve())]
        env["PYTHONPATH"] = os.pathsep.join(roots)
        env["PYTHONHASHSEED"] = "0"
        env["TZ"] = "UTC"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["COVERAGE_CORE"] = "ctrace"  # sysmon cannot record dynamic contexts
        return env

    # ------------------------------------------------------------------ runs

    GAUNTLET_INI = ".gauntlet-pytest.ini"

    def ensure_ini(self, tree: Path) -> Path:
        """Pin pytest's rootdir/config to THIS tree. Without it, pytest walks upward
        and can adopt an outer project's pyproject (measured live: node ids came back
        prefixed with the tree's path, so F2P ids failed to resolve in scratch trees).
        With -c <tree>/.gauntlet-pytest.ini, rootdir == tree and every node id is
        tree-relative in junit, coverage contexts, and positional args alike."""
        ini = tree / self.GAUNTLET_INI
        if not ini.is_file():
            testpaths = " ".join(self.cfg.test_roots)
            ini.write_text(f"[pytest]\ntestpaths = {testpaths}\n", encoding="utf-8")
        return ini

    def run_pytest(
        self,
        tree: Path,
        args: list[str],
        junit_to: Path,
        timeout_s: int | None = None,
    ) -> RunResult:
        junit_to.parent.mkdir(parents=True, exist_ok=True)
        ini = self.ensure_ini(tree)
        extra: list[str] = []
        if self.cfg.xdist_workers > 0 and not any(a.startswith("--cov") for a in args):
            # parallel workers for very large suites; never under coverage-context
            extra = ["-n", str(self.cfg.xdist_workers)]
        # Enforce the per-test ceiling for real: without pytest-timeout, a
        # generated test that blocks (an interactive prompt, a sleep loop)
        # hangs the whole run to the subprocess timeout - observed live, 27
        # minutes of silence on one candidate. Thread method: works on Windows
        # and under xdist.
        extra += ["--timeout", str(self.cfg.per_test_timeout_s),
                  "--timeout-method", "thread"]
        cmd = [
            str(self.python), "-m", "pytest", *args, *extra,
            "-c", str(ini), f"--rootdir={tree}",
            "-p", "no:cacheprovider", "-q", f"--junit-xml={junit_to}",
        ]
        proc = _run(
            cmd,
            cwd=tree,
            env=self.env_for(tree),
            timeout=timeout_s or self.cfg.suite_timeout_s,
            check=False,
        )
        report = parse_junit(junit_to, tree_root=tree)
        tail = "\n".join((proc.stdout or "").splitlines()[-8:])
        return RunResult(exit_code=proc.returncode, report=report, stdout_tail=tail)

    def collect_count(self, tree: Path, target: str | None = None) -> int:
        """Collected-test count for the tree, or for one file when `target`
        (tree-relative) is given - parametrization-aware, unlike AST counting."""
        ini = self.ensure_ini(tree)
        cmd = [str(self.python), "-m", "pytest", "--collect-only", "-q",
               "-c", str(ini), f"--rootdir={tree}",
               "-p", "no:cacheprovider", "-p", "no:randomly"]
        if target:
            cmd.insert(4, target)
        proc = _run(cmd, cwd=tree, env=self.env_for(tree),
                    timeout=self.cfg.suite_timeout_s, check=False)
        return parse_collect_output(proc.stdout or "")

    def detect_cov_targets(self) -> list[str]:
        if self.cfg.cov_targets:
            return self.cfg.cov_targets
        found: list[str] = []
        for root in self.cfg.pythonpath_roots:
            base = self.tree / root
            if not base.is_dir():
                continue
            for child in sorted(base.iterdir()):
                if child.is_dir() and (child / "__init__.py").is_file():
                    found.append(child.name)
        return found or ["."]


def parse_collect_output(stdout: str) -> int:
    """`pytest --collect-only -q` prints either one node id per line
    ('tests/test_x.py::TestY::test_z') or, on newer pytest, per-file summary lines
    ('tests/test_x.py: 68'). Handle both; prefer node-id lines when present."""
    node_ids = sum(1 for line in stdout.splitlines() if "::" in line)
    if node_ids:
        return node_ids
    total = 0
    for line in stdout.splitlines():
        m = re.match(r"^\S+\.py:\s+(\d+)\s*$", line.strip())
        if m:
            total += int(m.group(1))
    return total


def _run(
    cmd: list[str],
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: int = 600,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    if cmd and cmd[0] == "uv":
        # OneDrive/cloud-synced folders reject uv's hardlink installs
        # (os error 396); copy mode is correct everywhere, merely slower.
        env = {**(env or os.environ), "UV_LINK_MODE": "copy"}
    proc = subprocess.run(
        cmd,
        check=False,
        cwd=str(cwd) if cwd else None,
        env=env,
        capture_output=True,
        encoding="utf-8",      # never the Windows cp1252 console codec:
        errors="replace",      # docker/pytest output is UTF-8 and may hold any byte
        timeout=timeout,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"command failed ({proc.returncode}): {' '.join(cmd)}\n"
            f"stdout: {(proc.stdout or '')[-800:]}\nstderr: {(proc.stderr or '')[-800:]}"
        )
    return proc
