"""S2 — free deterministic chairs (Tier-1, build days 2-3). Zero LLM spend.

Chair O (oracle): 18 suite-level smoke runs (3 shuffle seeds x 3 reps x {base, gold})
inside the pinned container: at base every F2P red and every P2P green; after gold,
all green; any flip => one auto-quarantine retry, then FLAKY reject.

Chair S (floor): a no-op diff must score EXACTLY 0.0; a stub-bot that parses entry
signatures and emits type-default implementations (None/0/""/[]) must fail at least
one F2P per requirement group, else WEAK_ASSERTS.
"""

from __future__ import annotations

from gauntlet.schemas import FloorBlock, OracleBlock, TaskCandidate


def chair_o(candidate: TaskCandidate) -> OracleBlock:
    raise NotImplementedError("Chair O lands build days 2-3 (Docker runner on WSL2).")


def chair_s(candidate: TaskCandidate) -> FloorBlock:
    raise NotImplementedError("Chair S lands build day 3 (stub-bot + scoring harness).")
