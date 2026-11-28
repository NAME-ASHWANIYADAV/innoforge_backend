"""S3 deterministic linters — Tier-1, WORKING. Pure string/AST logic, no LLM.

Leakage linter: the spec must share ZERO normalized-token n-grams (default n=6) with
lines the gold patch ADDS, and must not quote magic constants from expected outputs.
SWE-bench+ measured 32.67% of "solves" coming from leaked solution text; our gate is
leakage == 0 by construction, with this linter as the enforcement.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)?")


def _tokens(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN.findall(text)]


def _ngrams(tokens: list[str], n: int) -> set[tuple[str, ...]]:
    if len(tokens) < n:
        return set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def added_lines(gold_patch: str) -> list[str]:
    """Lines the unified diff adds (strip the leading '+'; ignore +++ headers)."""
    out: list[str] = []
    for line in gold_patch.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            out.append(line[1:])
    return out


@dataclass(frozen=True)
class LeakageReport:
    ngram_overlap: int
    offending: list[str]

    @property
    def ok(self) -> bool:
        return self.ngram_overlap == 0


def leakage(spec_text: str, gold_patch: str, n: int = 6) -> LeakageReport:
    """Count n-gram collisions between the spec and the gold patch's ADDED code.

    N-grams are taken over the concatenated token STREAM of all added lines (in diff
    order), not per line: code lines are routinely shorter than n identifier tokens,
    so per-line grams would never form and the linter would silently pass verbatim
    quotes (a planted-defect test caught exactly this during scaffolding).

    Interface signatures the spec legitimately declares should be stripped from
    spec_text upstream (S3 excludes the Interface section's declared signatures).
    """
    spec_grams = _ngrams(_tokens(spec_text), n)

    stream: list[str] = []
    line_of_token: list[int] = []
    lines = added_lines(gold_patch)
    for idx, line in enumerate(lines):
        for tok in _tokens(line):
            stream.append(tok)
            line_of_token.append(idx)

    count = 0
    offending_idx: set[int] = set()
    for i in range(max(0, len(stream) - n + 1)):
        gram = tuple(stream[i : i + n])
        if gram in spec_grams:
            count += 1
            offending_idx.add(line_of_token[i])
    hits = [lines[i].strip()[:120] for i in sorted(offending_idx)]
    return LeakageReport(ngram_overlap=count, offending=hits[:10])


def hidden_docstring_coverage(sources: dict[str, str], min_len: int = 15) -> tuple[str, list[str]]:
    """v1.2: every hidden test must carry a substantive What/How/Why docstring, so a
    reviewer can tell what behavior it grades without reverse-engineering asserts.
    Input: {filename: source}. Returns ("documented/total", [missing test names])."""
    import ast

    total = 0
    missing: list[str] = []
    for name, source in sorted(sources.items()):
        try:
            module = ast.parse(source)
        except SyntaxError:
            missing.append(f"{name}::<syntax error>")
            total += 1
            continue
        for node in ast.walk(module):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and \
                    node.name.startswith("test_"):
                total += 1
                doc = ast.get_docstring(node) or ""
                if len(doc.strip()) < min_len:
                    missing.append(f"{name}::{node.name}")
    return f"{total - len(missing)}/{total}", missing


def alignment(req_map: dict[str, list[str]], f2p_tests: list[str]) -> str:
    """'mapped/total' over F2P tests: every F2P (visible AND hidden) must map to exactly
    one numbered requirement. Returns the SpecBlock-style alignment string."""
    mapped = {t for tests in req_map.values() for t in tests}
    covered = sum(1 for t in f2p_tests if t in mapped)
    return f"{covered}/{len(f2p_tests)}"
