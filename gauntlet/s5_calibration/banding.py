"""S5 — difficulty banding (Tier-2 flag: s5_calibration; math is WORKING now so the
planted-defect tests can exercise it and nothing statistical is improvised later).

v1.1 right-sizing (adjustment #2): sample counts are CONFIG-DRIVEN from
config/calibration.yaml (bulk n=3 @ temp 0.7 + 1 @ temp 0; showcase n=8); model ids
come from config/models.yaml ONLY (2-minute swap when the India dashboard drops the
official target models). Byte-identical temp-0 replicates collapse to effective_n
(red-team Q5); banding ships iff the Wilson 95% interval intersects the buyer band.
"""

from __future__ import annotations

import hashlib
import math

from gauntlet import config
from gauntlet.schemas import PassAtK


def wilson_interval(passes: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """Wilson score 95% interval for a binomial proportion (exact-ish at tiny n)."""
    if n <= 0:
        raise ValueError("n must be positive")
    if not 0 <= passes <= n:
        raise ValueError("passes must be in [0, n]")
    phat = passes / n
    z2 = z * z
    denom = 1 + z2 / n
    centre = phat + z2 / (2 * n)
    margin = z * math.sqrt((phat * (1 - phat) + z2 / (4 * n)) / n)
    return (max(0.0, (centre - margin) / denom), min(1.0, (centre + margin) / denom))


def effective_n(completions: list[str]) -> int:
    """Distinct completions by SHA-256: byte-identical temp-0 replicates count once."""
    return len({hashlib.sha256(c.encode("utf-8")).hexdigest() for c in completions})


def pass_at_k(passes: int, completions: list[str]) -> PassAtK:
    return PassAtK(passes=passes, n=len(completions), effective_n=effective_n(completions))


def in_band(passes: int, n: int) -> tuple[bool, str]:
    """Ship iff the Wilson 95% interval intersects [band.low, band.high].
    Returns (ships, band_label)."""
    cal = config.calibration()
    low, high = float(cal["band"]["low"]), float(cal["band"]["high"])
    lo, hi = wilson_interval(passes, n)
    ships = (hi >= low) and (lo <= high)
    label = f"{round(lo * 100)}-{round(hi * 100)}%"
    return ships, label


def sampling_plan(profile: str = "bulk") -> dict:
    cal = config.calibration()
    plan = dict(cal["showcase" if profile == "showcase" else "bulk"])
    plan["models"] = [m["id"] for m in config.models()["target_models"]]
    return plan
