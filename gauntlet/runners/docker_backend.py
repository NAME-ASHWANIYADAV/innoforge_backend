"""Hermetic Docker runner — the industry-grade grading mode (Tier-1 gap closure).

Same surface as the local RepoWorkspace, different substrate: deps are baked into a
per-repo image at build time; every pytest run executes inside a fresh container with
--network=none, the tree mounted at /work, and the determinism env pinned. Node ids
stay tree-relative because the same .gauntlet-pytest.ini pins rootdir to /work.

Docker 28.x verified on this host. Base image is a tag (not digest-pinned) during the
dry-run phase; packaging pins the digest recorded in RepoProfile.image_digest.
"""

from __future__ import annotations

from pathlib import Path

from gauntlet.runners.junit import parse_junit
from gauntlet.runners.workspace import (
    RepoConfig,
    RepoWorkspace,
    RunResult,
    _run,
    parse_collect_output,
)

BASE_IMAGE = "python:3.12-slim"


class DockerRepoWorkspace(RepoWorkspace):
    """Hermetic sibling of RepoWorkspace: ensure_venv builds the image; run_pytest
    and collect_count execute in throwaway --network=none containers."""

    def __init__(self, cfg: RepoConfig, tree: Path, venv_dir: Path):
        super().__init__(cfg, tree, venv_dir)
        self.image_tag = f"gauntlet-{cfg.name}:deps"
        self.image_digest: str | None = None

    # ------------------------------------------------------------------ image

    def ensure_venv(self) -> None:  # name kept so S0/S1 code is runner-agnostic
        dockerfile_dir = self.venv_dir.parent.parent / "docker" / self.cfg.name
        dockerfile_dir.mkdir(parents=True, exist_ok=True)
        deps = " ".join(f'"{d}"' for d in self.cfg.test_deps)
        (dockerfile_dir / "Dockerfile").write_text(
            f"FROM {BASE_IMAGE}\n"
            "ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1\n"
            f"RUN pip install --no-cache-dir {deps}\n",
            encoding="utf-8",
        )
        _run(
            ["docker", "build", "-t", self.image_tag, str(dockerfile_dir)],
            timeout=600,
        )
        proc = _run(
            ["docker", "image", "inspect", "--format", "{{.Id}}", self.image_tag],
            timeout=60,
        )
        self.image_digest = (proc.stdout or "").strip() or None

    # ------------------------------------------------------------------- runs

    def _docker_cmd(self, tree: Path, out_dir: Path) -> list[str]:
        roots = [f"/work/{r}" for r in self.cfg.pythonpath_roots if (tree / r).is_dir()]
        pythonpath = ":".join(roots) if roots else "/work"
        return [
            "docker", "run", "--rm",
            "--network=none",
            "-v", f"{tree.resolve()}:/work",
            "-v", f"{out_dir.resolve()}:/out",
            "-w", "/work",
            "-e", f"PYTHONPATH={pythonpath}",
            "-e", "PYTHONHASHSEED=0",
            "-e", "TZ=UTC",
            "-e", "PYTHONDONTWRITEBYTECODE=1",
            "-e", "COVERAGE_CORE=ctrace",
            self.image_tag,
        ]

    def run_pytest(
        self,
        tree: Path,
        args: list[str],
        junit_to: Path,
        timeout_s: int | None = None,
    ) -> RunResult:
        junit_to.parent.mkdir(parents=True, exist_ok=True)
        self.ensure_ini(tree)
        cmd = self._docker_cmd(tree, junit_to.parent) + [
            "python", "-m", "pytest", *args,
            "-c", "/work/" + self.GAUNTLET_INI, "--rootdir=/work",
            "-p", "no:cacheprovider", "-q", f"--junit-xml=/out/{junit_to.name}",
        ]
        proc = _run(
            cmd, timeout=timeout_s or self.cfg.suite_timeout_s, check=False,
        )
        report = parse_junit(junit_to, tree_root=tree)
        tail = "\n".join((proc.stdout or "").splitlines()[-8:])
        return RunResult(exit_code=proc.returncode, report=report, stdout_tail=tail)

    def collect_count(self, tree: Path) -> int:
        self.ensure_ini(tree)
        scratch_out = tree  # not used for collect; mount still required by _docker_cmd
        cmd = self._docker_cmd(tree, scratch_out) + [
            "python", "-m", "pytest", "--collect-only", "-q",
            "-c", "/work/" + self.GAUNTLET_INI, "--rootdir=/work",
            "-p", "no:cacheprovider", "-p", "no:randomly",
        ]
        proc = _run(cmd, timeout=self.cfg.suite_timeout_s, check=False)
        return parse_collect_output(proc.stdout or "")


def make_workspace(
    cfg: RepoConfig, tree: Path, venv_dir: Path, runner: str | None = None
) -> RepoWorkspace:
    """Factory: 'local' (fast iteration) or 'docker' (hermetic grading)."""
    chosen = (runner or getattr(cfg, "runner", None) or "local").lower()
    if chosen == "docker":
        return DockerRepoWorkspace(cfg, tree, venv_dir)
    return RepoWorkspace(cfg, tree, venv_dir)
