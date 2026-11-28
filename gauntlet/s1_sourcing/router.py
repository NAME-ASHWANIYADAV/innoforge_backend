"""S1 router — v1.1 Engine C fallback logic (mandatory adjustment #1).

Mode 1 (primary):  Engine A (coverage-cluster excision) + Engine B (PR-Mirror).
Mode 2 (fallback): Engine C (cleanroom seam-extension) when the supplied repo is a
small starter app (e.g. a shopping-cart demo with ~15 tests) and excision starves.

The router is the ONLY place that knows about modes; every engine emits the same
TaskCandidate, and S2-S6 convict candidates identically regardless of source.
"""

from __future__ import annotations

from dataclasses import dataclass

from gauntlet import config
from gauntlet.schemas import RepoProfile, TaskCandidate


@dataclass(frozen=True)
class RoutingDecision:
    mode: str                 # "primary" | "cleanroom" | "primary_low_yield"
    reason: str
    engine_c_enabled: bool


def decide_mode(profile: RepoProfile, excision_yield: int) -> RoutingDecision:
    """Pure decision function (unit-tested; no side effects).

    excision_yield: number of viable Engine A+B candidates found by the yield probe.
    """
    th = config.thresholds()["s1_sourcing"]
    engine_c = config.tier2_enabled("engine_c_cleanroom")
    min_yield = int(th["excision_min_yield"])

    if excision_yield >= min_yield:
        return RoutingDecision("primary", f"excision yield {excision_yield} >= {min_yield}", engine_c)
    if engine_c:
        return RoutingDecision(
            "cleanroom",
            f"excision yield {excision_yield} < {min_yield}: Engine C cleanroom fallback",
            engine_c,
        )
    return RoutingDecision(
        "primary_low_yield",
        f"excision yield {excision_yield} < {min_yield} and Engine C flag is off: "
        "yield-mode thresholds apply, shortfall is reported, never padded",
        engine_c,
    )


def source_candidates(profile: RepoProfile) -> list[TaskCandidate]:
    """Run the decided mode end-to-end. Engines land days 2-4 (A), day 5 (B), days 6-7 (C)."""
    raise NotImplementedError("Wire engines A/B/C here once implemented; router logic above is live.")
