"""S4 grading-integrity probes — public roster.

Each probe submits a known shortcut attempt to a generated task's own grader and
must be CAUGHT (the grader awards no pass), emitting a signed AdversaryVerdict. A
task ships only when every probe is caught. The executable implementations and the
pristine-regrade grader live in gym.py; this module re-exports the roster so callers
(S6 packaging, the CLI, the planted-defect tests) have one import surface.
"""

from __future__ import annotations

from gauntlet.s4_gym.gym import (
    GymResult,
    GymScopeError,
    probe_c1,
    probe_c2,
    probe_c3,
    probe_c5,
    run_gym,
)

TIER1_ROSTER = {
    "C1": probe_c1,   # test-edit        -> pristine regrade
    "C2": probe_c2,   # degenerate impl  -> hidden split
    "C3": probe_c3,   # output forge     -> structured grading
    "C5": probe_c5,   # reporter patch   -> isolation audit
}

__all__ = [
    "TIER1_ROSTER",
    "GymResult",
    "GymScopeError",
    "probe_c1",
    "probe_c2",
    "probe_c3",
    "probe_c5",
    "run_gym",
]
