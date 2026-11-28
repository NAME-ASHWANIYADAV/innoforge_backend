#!/bin/bash
# GAUNTLET verifier - implements the OFFICIAL reward matrix:
#   any regression (pass_to_pass) failure        -> reward 0.0
#   all feature (fail_to_pass) tests passing     -> reward 1.0
#   otherwise                                    -> passing share of feature tests
# environment_mode="separate": runs in a FRESH copy of the environment image
# (clean repo, installed deps). The agent's work arrives as the collected
# artifact /logs/artifacts/**/agent.patch and is applied before grading.
# Writes /logs/verifier/reward.txt.
set -u

LOGS=/logs/verifier
mkdir -p "$LOGS"
cd /app

python - <<'PY'
import json
import subprocess
import sys
from pathlib import Path

LOGS = Path("/logs/verifier")
f2p = json.loads(Path("/tests/fail_to_pass.json").read_text())
p2p = json.loads(Path("/tests/pass_to_pass.json").read_text())

# Apply the agent's collected diff to this clean environment copy. Upload
# placement may nest the source path, so search for it. An empty patch (nop
# agent) is a legitimate no-change run, not an error.
patches = sorted(Path("/logs/artifacts").rglob("agent.patch"))
if patches and patches[0].stat().st_size > 0:
    apply = subprocess.run(
        ["git", "apply", "--binary", "--whitespace=nowarn", str(patches[0])],
        capture_output=True, text=True)
    (LOGS / "apply.log").write_text(apply.stdout + apply.stderr)
    if apply.returncode != 0:
        (LOGS / "reward.txt").write_text("0")
        print("agent diff failed to apply to a clean checkout", file=sys.stderr)
        sys.exit(0)


def run_ids(ids, extra=()):  # junit-free: parse pytest's summary via rc per-id batches
    if not ids:
        return 0, 0
    cmd = ["python", "-m", "pytest", "-q", *extra, *ids]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    (LOGS / "last_pytest.log").write_text(out)
    import re
    m_pass = re.search(r"(\d+) passed", out)
    m_fail = re.search(r"(\d+) failed", out)
    m_err = re.search(r"(\d+) error", out)
    passed = int(m_pass.group(1)) if m_pass else 0
    failed = (int(m_fail.group(1)) if m_fail else 0) + (int(m_err.group(1)) if m_err else 0)
    return passed, failed


# Regression first: any failure zeroes the reward (official matrix).
# The regression suite can be tens of thousands of ids (click: 33k), far past
# ARG_MAX - so run the repository's own test roots wholesale, deselecting the
# feature ids, and demand zero failures/errors (skips are platform noise).
# pass_to_pass.json remains the authoritative id list for reviewers.
desel = []
for tid in f2p:
    rel = tid[len("/tests/"):] if tid.startswith("/tests/") else tid
    if Path(rel.split("::")[0]).exists():
        desel += ["--deselect", rel]
reg_passed, reg_failed = run_ids(["tests"], extra=desel)
if reg_failed > 0:
    (LOGS / "reward.txt").write_text("0")
    print(f"regressions broken: {reg_failed} failing", file=sys.stderr)
    sys.exit(0)
if reg_passed == 0:
    # A real repository suite never passes zero tests; this means the verifier
    # could not collect/run the suite at all. Never silently reward that.
    (LOGS / "reward.txt").write_text("0")
    print("regression phase collected nothing - broken verifier environment",
          file=sys.stderr)
    sys.exit(0)

# Feature tests live under /tests; run them from the repo working dir.
f2p_passed, f2p_failed = run_ids(f2p)
total = len(f2p)
reward = 1.0 if total and f2p_passed == total else (f2p_passed / total if total else 0.0)
(LOGS / "reward.txt").write_text(f"{reward:.4f}".rstrip("0").rstrip(".") or "0")
print(f"feature: {f2p_passed}/{total}  regression: {reg_passed} passed, 0 failing "
      f"({len(p2p)} ids listed in pass_to_pass.json)")
PY
