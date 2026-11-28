"""Determinism power gate — v1.1 right-sized for one local WSL2/Docker machine
(mandatory adjustment #2). Decision logic is Tier-1 and WORKING; the container
runner lands with S2.

Design (NOT 300 cold containers): start ONE warm, network-less container per task,
then execute the reward-bearing F2P+P2P subset N times as isolated subprocesses
(`python -I -m pytest`), randomizing test ORDER and PYTHONHASHSEED per run.
  * bulk profile:  N = thresholds.determinism.bulk_runs  (default 30)
  * hero profile:  N = thresholds.determinism.hero_runs  (default 100, Hero Demo Task)

Statistics (honest, red-team Q4): zero failures in N runs licenses, by the rule of
three, a 95% upper bound of 3/N on the per-run flake probability. We PRINT that bound
(bulk <= 0.10 disclosed, hero <= 0.03) instead of the word "deterministic".
"""

from __future__ import annotations

from dataclasses import dataclass

from gauntlet import config


def flake_bound_95(runs: int, failures: int) -> float:
    """95% upper bound on per-run flake probability. Rule of three at zero failures;
    a conservative (failures+3)/runs otherwise (any failure also hard-rejects)."""
    if runs <= 0:
        raise ValueError("runs must be positive")
    return (failures + 3) / runs


@dataclass(frozen=True)
class FlakeDecision:
    profile: str
    runs: int
    failures: int
    bound: float
    ok: bool
    reason: str | None


def decide(outcomes: list[bool], profile: str = "bulk") -> FlakeDecision:
    """outcomes: one boolean per isolated run (True = byte-identical expected result).
    Any failure => FLAKY. Zero failures => accept iff the rule-of-three bound is within
    the configured ceiling for this profile."""
    th = config.thresholds()["determinism"]
    runs = len(outcomes)
    failures = sum(1 for ok in outcomes if not ok)
    bound = flake_bound_95(runs, failures)
    ceiling = th["max_flake_bound_bulk"] if profile == "bulk" else th["max_flake_bound_hero"]
    if failures > 0:
        return FlakeDecision(profile, runs, failures, bound, False, "FLAKY")
    if bound > ceiling:
        return FlakeDecision(
            profile, runs, failures, bound, False,
            f"FLAKY (bound {bound:.3f} > ceiling {ceiling:.3f}; raise N)",
        )
    return FlakeDecision(profile, runs, failures, bound, True, None)


def planned_runs(profile: str = "bulk") -> int:
    th = config.thresholds()["determinism"]
    return int(th["bulk_runs"] if profile == "bulk" else th["hero_runs"])
