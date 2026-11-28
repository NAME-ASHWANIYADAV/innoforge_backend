"""The SILENT_DESELECT invariant (fused from SCALPEL v2) — Tier-1, WORKING.

On auto-parameterized suites (sktime-style ``test_all_estimators[Name-*]``), excising a
feature can make its tests silently DISAPPEAR FROM COLLECTION instead of failing —
the base run then looks green-and-red exactly as expected while feature tests were
never executed. No public rival gates this. The invariant:

    collected(excised tree) == collected(reference tree) - |F2P manifest|

Any violation discards the candidate with ReasonCode.SILENT_DESELECT.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CollectedCountCheck:
    ok: bool
    expected_excised: int
    actual_excised: int
    delta: int

    @property
    def reason(self) -> str | None:
        return None if self.ok else "SILENT_DESELECT"


def check(reference_collected: int, excised_collected: int, f2p_count: int) -> CollectedCountCheck:
    """Pure invariant check used by S1 acceptance and by the CI planted-defect self-test."""
    if reference_collected < 0 or excised_collected < 0 or f2p_count < 0:
        raise ValueError("counts must be non-negative")
    expected = reference_collected - f2p_count
    return CollectedCountCheck(
        ok=(excised_collected == expected),
        expected_excised=expected,
        actual_excised=excised_collected,
        delta=excised_collected - expected,
    )
