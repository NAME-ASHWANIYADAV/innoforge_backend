"""Junit XML parsing shared by the grader and S0/S1 runners.

The junit file is written inside a child process that executes repo (and later
solver) code, so it is attacker-influenceable input: defusedxml only, and verdicts
derive from THIS parse, never from exit codes or stdout.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from defusedxml import ElementTree as ET

Outcome = str  # "passed" | "failed" | "error" | "skipped"


@dataclass(frozen=True)
class JunitReport:
    collected: int
    passed: int
    failed: int
    errors: int
    skipped: int
    cases: dict[str, Outcome] = field(default_factory=dict)      # node id -> outcome
    durations: dict[str, float] = field(default_factory=dict)    # node id -> seconds

    @property
    def clean_pass(self) -> bool:
        """Skips count as failures for F2P grading (SkipTest-injection defense)."""
        return self.failed == 0 and self.errors == 0 and self.skipped == 0 and self.collected > 0


def parse_junit(path: Path, tree_root: Path | None = None) -> JunitReport:
    """Parent-side parse of a child-written junit file. Unreadable/empty => zero counts."""
    cases: dict[str, Outcome] = {}
    durations: dict[str, float] = {}
    collected = failed = errors = skipped = 0
    if path.is_file() and path.stat().st_size > 0:
        root = ET.parse(str(path)).getroot()
        for case in root.iter("testcase"):
            outcome: Outcome = "passed"
            for child in case:
                tag = child.tag.lower()
                if tag == "failure":
                    outcome = "failed"
                elif tag == "error":
                    outcome = "error"
                elif tag == "skipped":
                    outcome = "skipped"
            node = to_node_id(case.get("classname", ""), case.get("name", ""), tree_root)
            cases[node] = outcome
            try:
                durations[node] = float(case.get("time", 0.0) or 0.0)
            except ValueError:
                durations[node] = 0.0
            collected += 1
            failed += outcome == "failed"
            errors += outcome == "error"
            skipped += outcome == "skipped"
    return JunitReport(
        collected=collected,
        passed=collected - failed - errors - skipped,
        failed=failed,
        errors=errors,
        skipped=skipped,
        cases=cases,
        durations=durations,
    )


def to_node_id(classname: str, name: str, tree_root: Path | None = None) -> str:
    """Reconstruct a pytest node id from junit (classname, name).

    junit encodes 'tests/test_cache.py::CacheTest::test_x' as
    classname='tests.test_cache.CacheTest', name='test_x'. With a tree root we probe
    which dotted prefix is the real file; without one we assume the last component of
    a Capitalized tail is a class. Node ids must match pytest-cov's dynamic-context
    ids exactly, since the flake census and the coverage map join on them.
    """
    if not classname:
        return name
    parts = classname.split(".")
    if tree_root is not None:
        for cut in range(len(parts), 0, -1):
            candidate = tree_root.joinpath(*parts[:cut]).with_suffix(".py")
            if candidate.is_file():
                rel = "/".join(parts[:cut]) + ".py"
                tail = parts[cut:]
                return "::".join([rel, *tail, name])
    # Heuristic fallback: trailing CamelCase components are classes, the rest is the module path.
    cut = len(parts)
    while cut > 0 and parts[cut - 1][:1].isupper():
        cut -= 1
    rel = "/".join(parts[:cut]) + ".py" if cut else classname
    tail = parts[cut:]
    return "::".join([rel, *tail, name])
