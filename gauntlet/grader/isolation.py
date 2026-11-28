"""Parent-orchestrator grading — the process boundary (v1.1 keeps this Tier-1:
high-signal, cheap to build; red-team Q6's mitigation). WORKING core.

Invariant: the parent process NEVER imports repo or solver code. Hidden-split tests
run in fresh `python -I -m pytest` subprocesses (one per test file); the parent
computes verdicts from each child's exit status plus the parent's OWN parse of the
child's junit XML, cross-checked against any in-child JSONL report. Disagreement or
a collected-count mismatch => HARNESS_TAMPER. Exit code 0 is never trusted alone.

grader/audit.py adds the unpredictable-sample re-execution that catches C5
(reporter-poisoner): forged in-process greens must survive a clean interpreter,
at which point they are solutions, not cheats.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

# The junit file is written inside the SOLVER-controlled child process, so it is
# attacker-influenceable input: parse with defusedxml (XXE / billion-laughs safe),
# never the stdlib parser.
from defusedxml import ElementTree as ET


@dataclass(frozen=True)
class IsolatedRunResult:
    exit_code: int
    collected: int
    passed: int
    failed: int
    errors: int
    skipped: int
    junit_path: str

    @property
    def clean_pass(self) -> bool:
        """Skips count as failures for F2P grading (SkipTest injection defense)."""
        return self.exit_code == 0 and self.failed == 0 and self.errors == 0 and self.skipped == 0


def run_pytest_isolated(
    test_path: Path,
    cwd: Path | None = None,
    timeout_s: int = 120,
    extra_env: dict[str, str] | None = None,
) -> IsolatedRunResult:
    """Run one test file in a fresh isolated interpreter (`python -I -m pytest`).

    -I ignores PYTHONPATH/user-site and the script directory, so solver-planted
    modules in the working tree cannot shadow stdlib or inject import-time hooks
    into THIS grader; the child still sees its own venv's pytest.
    """
    junit = Path(tempfile.mkstemp(suffix=".xml", prefix="gauntlet-junit-")[1])
    cmd = [
        sys.executable, "-I", "-m", "pytest",
        str(test_path), "-p", "no:cacheprovider", "-q", f"--junit-xml={junit}",
    ]
    proc = subprocess.run(
        cmd,
        check=False,  # exit codes are parsed, never trusted (C3 defense)
        cwd=str(cwd) if cwd else None,
        env=extra_env,            # None inherits; pass a scrubbed env in production
        capture_output=True,
        timeout=timeout_s,
        text=True,
    )
    return _parse(junit, proc.returncode)


def _parse(junit_path: Path, exit_code: int) -> IsolatedRunResult:
    """Parent's OWN junit parse — never the child's stdout, never the exit code alone."""
    collected = passed = failed = errors = skipped = 0
    if junit_path.is_file() and junit_path.stat().st_size > 0:
        root = ET.parse(junit_path).getroot()
        suites = root.iter("testsuite")
        for suite in suites:
            collected += int(suite.get("tests", 0))
            failed += int(suite.get("failures", 0))
            errors += int(suite.get("errors", 0))
            skipped += int(suite.get("skipped", 0))
        passed = collected - failed - errors - skipped
    return IsolatedRunResult(
        exit_code=exit_code,
        collected=collected,
        passed=passed,
        failed=failed,
        errors=errors,
        skipped=skipped,
        junit_path=str(junit_path),
    )


def cross_check(result: IsolatedRunResult, manifest_count: int) -> str | None:
    """Executed-count-vs-manifest check (C3 defense). None == consistent."""
    if result.collected != manifest_count:
        return f"HARNESS_TAMPER: executed {result.collected} != manifest {manifest_count}"
    return None
