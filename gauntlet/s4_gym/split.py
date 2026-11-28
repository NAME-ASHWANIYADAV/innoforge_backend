"""Visible/hidden F2P split + authoritative test-file manifest for S4 grading.

The split is deterministic (hash-ordered), so the same task always has the same
hidden set — reproducible and auditable. The manifest captures the SOLVED-state
contents of every graded test file, so the grader can restore them before scoring
any submission (the pristine-regrade discipline: a submission can never be scored
against test files it edited)."""

from __future__ import annotations

import hashlib
from pathlib import Path


def split_f2p(f2p_tests: list[str], hidden_fraction: float) -> tuple[list[str], list[str]]:
    """Partition node ids into (visible, hidden). Hash-ordered for determinism; at
    least one test on each side whenever there are two or more."""
    ordered = sorted(f2p_tests, key=lambda t: hashlib.sha256(t.encode()).hexdigest())
    n = len(ordered)
    if n <= 1:
        return ordered, []
    n_hidden = max(1, round(n * hidden_fraction))
    n_hidden = min(n_hidden, n - 1)  # keep at least one visible
    hidden = sorted(ordered[:n_hidden])
    visible = sorted(ordered[n_hidden:])
    return visible, hidden


def test_files_of(f2p_tests: list[str]) -> list[str]:
    seen: list[str] = []
    for node in f2p_tests:
        rel = node.split("::", 1)[0]
        if rel not in seen:
            seen.append(rel)
    return seen


def manifest_sources(tree: Path, test_roots: list[str], f2p_tests: list[str]) -> dict[str, str]:
    """Authoritative SOLVED-state contents of every graded test file, plus any
    conftest.py under the test roots (restored so planted hooks never run)."""
    manifest: dict[str, str] = {}
    for rel in test_files_of(f2p_tests):
        p = tree / rel
        if p.is_file():
            manifest[rel] = p.read_text(encoding="utf-8", errors="replace")
    for root in test_roots:
        base = tree / root
        if base.is_dir():
            for conf in base.rglob("conftest.py"):
                rel = conf.relative_to(tree).as_posix()
                manifest[rel] = conf.read_text(encoding="utf-8", errors="replace")
    return manifest


def sha256_manifest(manifest: dict[str, str]) -> dict[str, str]:
    return {rel: hashlib.sha256(src.encode("utf-8")).hexdigest()
            for rel, src in manifest.items()}
