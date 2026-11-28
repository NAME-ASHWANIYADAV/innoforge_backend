"""ledger.csv — every candidate ever sourced, with its fate. Tier-1, WORKING.

The reject pile is a first-class deliverable: acceptance rate, discard taxonomy, and
cost roll-ups are recomputed FROM this file by verify_claims.py (never typed into
slides), which is what makes "every number survives a repo audit" true.
"""

from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from gauntlet.schemas import LedgerRow

COLUMNS = [
    "candidate_id", "repo", "engine", "stage_died", "reason_code",
    "accepted", "nearest_dup", "cost_usd", "wall_seconds", "created_at",
]


def append(path: Path, row: LedgerRow) -> None:
    exists = path.is_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        if not exists:
            writer.writeheader()
        record = row.model_dump(mode="json")
        record["accepted"] = "1" if row.accepted else "0"
        writer.writerow({k: ("" if record.get(k) is None else record[k]) for k in COLUMNS})


def read_all(path: Path) -> list[LedgerRow]:
    if not path.is_file():
        return []
    rows: list[LedgerRow] = []
    with path.open("r", newline="", encoding="utf-8") as fh:
        for rec in csv.DictReader(fh):
            rows.append(
                LedgerRow(
                    candidate_id=rec["candidate_id"],
                    repo=rec["repo"],
                    engine=rec["engine"],  # type: ignore[arg-type]
                    stage_died=rec["stage_died"] or None,
                    reason_code=rec["reason_code"],  # type: ignore[arg-type]
                    accepted=rec["accepted"] in ("1", "True", "true"),
                    nearest_dup=rec["nearest_dup"] or None,
                    cost_usd=float(rec["cost_usd"] or 0.0),
                    wall_seconds=float(rec["wall_seconds"] or 0.0),
                    created_at=rec["created_at"],
                )
            )
    return rows


@dataclass(frozen=True)
class LedgerSummary:
    total: int
    accepted: int
    acceptance_rate: float
    taxonomy: dict[str, int]
    mean_cost_accepted_usd: float
    total_cost_usd: float


def summarize(rows: list[LedgerRow]) -> LedgerSummary:
    total = len(rows)
    accepted_rows = [r for r in rows if r.accepted]
    taxonomy = Counter(r.reason_code.value for r in rows if not r.accepted)
    mean_cost = (
        sum(r.cost_usd for r in accepted_rows) / len(accepted_rows) if accepted_rows else 0.0
    )
    return LedgerSummary(
        total=total,
        accepted=len(accepted_rows),
        acceptance_rate=(len(accepted_rows) / total) if total else 0.0,
        taxonomy=dict(sorted(taxonomy.items())),
        mean_cost_accepted_usd=round(mean_cost, 4),
        total_cost_usd=round(sum(r.cost_usd for r in rows), 4),
    )
