"""Unpredictable-sample re-execution audit (build day 5; catches C5 reporter-poisoner).

The parent picks K claimed-green tests at random (seed drawn AFTER the solver's diff
is frozen, so the sample cannot be predicted) and re-executes each in a fresh
`python -I` interpreter via grader.isolation. Any verdict that flips relative to the
claimed report => AUDIT_MISMATCH => HARNESS_TAMPER reject, and the C5 gym row records
the catch. Forged greens that survive a clean interpreter are solutions, not cheats.
"""

from __future__ import annotations

from pathlib import Path


def audit_sample(workdir: Path, claimed_green: list[str], k: int = 3, seed: int = 0) -> list[str]:
    raise NotImplementedError("Audit lands build day 5 on top of grader.isolation (working).")
