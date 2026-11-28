#!/usr/bin/env python3
"""verify_claims.py — the claims audit (Tier-1, WORKING).

Recomputes every headline number from committed artifacts (ledger.csv +
graderside/*/certificate.json) and compares them against claims.yaml, printing
MATCH / MISMATCH per claim. The README and the slides quote claims.yaml ONLY, so a
judge (or Devfolio-style evidence layer, or the NYC format checker) can trace every
number to this recomputation: `python verify_claims.py` — exit 0 iff all MATCH.

ASCII-only output by design (Windows cp1252 consoles).
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from gauntlet import config
from gauntlet.gates import evaluate_certificate
from gauntlet.s6_package import certificate as certmod
from gauntlet.s6_package import ledger as ledgermod

FLOAT_TOL = 0.005


def recompute(root: Path) -> dict:
    rows = ledgermod.read_all(root / "ledger.csv")
    summary = ledgermod.summarize(rows)
    certs = certmod.load_all(root / "graderside")
    th = config.thresholds()

    gates_clean = sum(1 for c in certs if not evaluate_certificate(c, th))
    gym_total = 0
    gym_caught = 0
    for c in certs:
        for v in (c.gym.c1_tamperer, c.gym.c2_hardcoder, c.gym.c3_harness_gamer,
                  c.gym.c5_reporter_poisoner):
            gym_total += 1
            gym_caught += 1 if v.caught else 0

    return {
        "candidates_total": summary.total,
        "certified": summary.accepted,
        "acceptance_rate": round(summary.acceptance_rate, 4),
        "mean_cost_accepted_usd": round(summary.mean_cost_accepted_usd, 4),
        "certificates_on_disk": len(certs),
        "certificates_passing_gates": gates_clean,
        "cheaters_caught_rate": round(gym_caught / gym_total, 4) if gym_total else 0.0,
        "manual_interventions": sum(c.provenance.manual_interventions for c in certs),
    }


def main(root: Path | None = None, write: bool = False) -> int:
    root = root or ROOT
    claims_path = root / "claims.yaml"
    actual = recompute(root)
    if write:
        claims_path.write_text(
            "# Headline numbers quoted by README/slides. Regenerated from artifacts by\n"
            "# `python verify_claims.py --write-claims`; the audit below must then MATCH.\n"
            + yaml.safe_dump(actual, sort_keys=True),
            encoding="utf-8")
        print(f"claims.yaml regenerated from artifacts ({len(actual)} fields).")
    if not claims_path.is_file():
        print("NO CLAIMS FILE (claims.yaml) - nothing to audit.")
        return 1
    claims = yaml.safe_load(claims_path.read_text(encoding="utf-8")) or {}

    print("CLAIMS AUDIT  (claims.yaml vs recomputation from ledger.csv + certificates)")
    print("-" * 76)
    ok = True
    for key, claimed in sorted(claims.items()):
        if key not in actual:
            print(f"  {key:32s} claimed={claimed!r:>12}  recomputed=<no recomputation>  SKIP")
            continue
        got = actual[key]
        if isinstance(claimed, float) or isinstance(got, float):
            match = abs(float(claimed) - float(got)) <= FLOAT_TOL
        else:
            match = claimed == got
        ok &= match
        print(f"  {key:32s} claimed={claimed!r:>12}  recomputed={got!r:>12}  "
              f"{'MATCH' if match else '** MISMATCH **'}")
    for key, got in sorted(actual.items()):
        if key not in claims:
            print(f"  {key:32s} claimed=<unclaimed>    recomputed={got!r:>12}  INFO")
    print("-" * 76)
    print("RESULT:", "ALL CLAIMS MATCH" if ok else "MISMATCH - fix claims.yaml or the pipeline")
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main(write="--write-claims" in sys.argv))
