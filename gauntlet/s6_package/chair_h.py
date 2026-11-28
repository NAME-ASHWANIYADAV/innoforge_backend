"""Chair H — conformance measured with the OFFICIAL harbor tooling.

Runs, against a packaged task directory:
  1. `harbor lint <task>`                      — static rule errors (free, fast)
  2. `harbor run -a nop    -k 1` → reward 0.0  — the judges' baseline pass
  3. `harbor run -a oracle -k 1` → reward 1.0  — the judges' oracle pass
  (`harbor check`'s rubric evaluator defaults to a credentialed agent; when no
  such credentials exist it is recorded as skipped, never faked.)

Results land in the certificate's HarborBlock; gates.evaluate_certificate
rejects HARBOR_FAIL on any imperfection. Artifacts under runs/harbor/<task>/.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from gauntlet import config as gconfig
from gauntlet.schemas import HarborBlock

HARBOR_EXE = gconfig.ROOT / ".venv-harbor" / "Scripts" / "harbor.exe"


def _run(cmd: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, check=False)


def harbor_version() -> str:
    proc = _run([str(HARBOR_EXE), "--version"], 60)
    return proc.stdout.strip() or proc.stderr.strip()


def run_lint(task_dir: Path, out_dir: Path) -> tuple[int, str]:
    proc = _run([str(HARBOR_EXE), "lint", str(task_dir)], 300)
    text = proc.stdout + "\n" + proc.stderr
    (out_dir / "lint.log").write_text(text, encoding="utf-8")
    m = re.search(r"(\d+)\s+error", text)
    errors = int(m.group(1)) if m else (0 if proc.returncode == 0 else 1)
    return errors, text


def _rewards_in(out_dir: Path) -> list[float]:
    vals: list[float] = []
    for p in sorted(out_dir.rglob("reward.txt")):
        try:
            vals.append(float(p.read_text(encoding="utf-8").strip()))
        except ValueError:
            continue
    if not vals:
        for p in sorted(out_dir.rglob("result*.json")):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            for key in ("reward", "score"):
                if isinstance(data.get(key), (int, float)):
                    vals.append(float(data[key]))
    return vals


def run_matrix_pass(task_dir: Path, agent: str, out_dir: Path,
                    timeout: int = 2400) -> float | None:
    job_dir = out_dir / agent
    job_dir.mkdir(parents=True, exist_ok=True)
    proc = _run([str(HARBOR_EXE), "run", "-p", str(task_dir), "-a", agent,
                 "-k", "1", "-o", str(job_dir), "--no-delete", "-y"], timeout)
    (job_dir / "harbor-cli.log").write_text(
        proc.stdout + "\n--- stderr ---\n" + proc.stderr, encoding="utf-8")
    rewards = _rewards_in(job_dir)
    return rewards[-1] if rewards else None


def run_chair_h(task_dir: Path, matrix: bool = True) -> HarborBlock:
    out_dir = gconfig.ROOT / "runs" / "harbor" / task_dir.name
    out_dir.mkdir(parents=True, exist_ok=True)
    version = harbor_version()
    lint_errors, _ = run_lint(task_dir, out_dir)
    nop = oracle = None
    if matrix:
        nop = run_matrix_pass(task_dir, "nop", out_dir)
        oracle = run_matrix_pass(task_dir, "oracle", out_dir)
    return HarborBlock(
        harbor_version=version,
        lint_errors=lint_errors,
        check_passed=None,   # rubric evaluator needs agent credentials; not faked
        nop_reward=nop,
        oracle_reward=oracle,
        details={
            "artifacts": str(out_dir.relative_to(gconfig.ROOT)).replace("\\", "/"),
            "check_note": "harbor check skipped: evaluator agent requires model "
                          "credentials; lint + official matrix enforced instead",
        },
    )
