"""Executable equivalence via differential fuzzing — v1.1 right-sized (adjustment #2).

Cap: thresholds.s4_gym.fuzz_budget inputs per mutant (default 300, override with
--fuzz-budget), generated as ~30 seed inputs + type-aware mutation (EvalPlus recipe),
executed differentially: mutant output vs reference output. ANY divergence proves
non-equivalence AND promotes that input into the hidden test split for free.
Mutants with no distinguishing input within budget are excluded from the kill-rate
denominator and reported as probable-equivalents — visible bookkeeping, not hidden
generosity (the budget and exclusion count are printed on the certificate).
"""

from __future__ import annotations

from dataclasses import dataclass

from gauntlet import config


@dataclass(frozen=True)
class EquivVerdict:
    mutant_id: str
    distinguishing_input: str | None     # repr of the killer input, promoted to hidden tests
    inputs_tried: int
    equivalent_within_budget: bool


def fuzz_budget(override: int | None = None) -> int:
    if override is not None:
        if override <= 0:
            raise ValueError("--fuzz-budget must be positive")
        return override
    return int(config.thresholds()["s4_gym"]["fuzz_budget"])


def differential_check(mutant_id: str, budget: int | None = None) -> EquivVerdict:
    raise NotImplementedError("Differential executor lands build day 5 (needs container runner).")
