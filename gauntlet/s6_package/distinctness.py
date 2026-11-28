"""Portfolio distinctness - the measured receipt for the official rule that the
five submitted tasks be "distinct, substantively different ... in behaviour,
rules, or interactions; simple rewording or renaming does not constitute
variation" (participant guide).

Each candidate gets a behaviour signature: identifier tokens drawn from its
entry interfaces, target file path, gold-patch added lines, and F2P test ids.
Pairwise Jaccard similarity over those signatures must stay at or below
thresholds.portfolio.max_pairwise_jaccard. Wording changes barely move the
signature; different behaviour (different APIs, modules, test surfaces) does.
"""

from __future__ import annotations

import re
from typing import Any

from gauntlet.schemas import TaskCandidate

_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")
_STOP = {
    "def", "self", "return", "None", "True", "False", "import", "from", "pass",
    "raise", "class", "the", "and", "for", "not", "with", "assert", "test",
    "tests", "click", "src", "py", "if", "else", "elif", "in", "is", "str",
    "int", "bool", "float", "list", "dict", "tuple", "args", "kwargs", "value",
}


def signature(cand: TaskCandidate) -> set[str]:
    parts: list[str] = []
    parts += cand.entry_interfaces
    parts.append(cand.target_rel_path if hasattr(cand, "target_rel_path") else "")
    parts += cand.f2p_tests
    for line in cand.gold_patch.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            parts.append(line[1:])
    tokens = {
        t.lower() for chunk in parts for t in _IDENT.findall(chunk or "")
    }
    return {t for t in tokens if t not in _STOP}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def distinctness_report(cands: list[TaskCandidate],
                        max_pairwise: float) -> dict[str, Any]:
    sigs = {c.id: signature(c) for c in cands}
    ids = [c.id for c in cands]
    pairs = []
    worst = 0.0
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            sim = round(jaccard(sigs[a], sigs[b]), 4)
            worst = max(worst, sim)
            pairs.append({"a": a, "b": b, "jaccard": sim})
    return {
        "task_count": len(ids),
        "pairs": sorted(pairs, key=lambda p: -p["jaccard"]),
        "max_pairwise_jaccard": round(worst, 4),
        "threshold": max_pairwise,
        "distinct": worst <= max_pairwise and len(ids) >= 2,
        "signature_sizes": {k: len(v) for k, v in sigs.items()},
    }
