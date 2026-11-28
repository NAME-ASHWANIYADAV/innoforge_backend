"""Unified-diff utilities shared by the rollout runner and sourcing engines.

One parser, one partition rule, one applier — so the tamper defense (rollouts), the
code/test split (Engine B's gold vs verifier patches), and the cleanroom conviction
loop all agree on what counts as a test file.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

PROTECTED_SUFFIXES = ("conftest.py", ".gauntlet-pytest.ini")
_PROLOGUE = ("diff --git ", "index ", "new file", "deleted file",
             "similarity ", "old mode", "new mode", "rename ")


def split_sections(diff: str) -> list[tuple[str, str]]:
    """Split a unified diff into (target_path, section_text) chunks. Handles both
    'diff --git' prologues and bare ---/+++ pairs."""
    lines = diff.splitlines()
    starts: list[int] = []
    for i, line in enumerate(lines):
        if line.startswith("diff --git "):
            starts.append(i)
        elif line.startswith("--- "):
            prev = lines[i - 1] if i else ""
            if not prev.startswith(_PROLOGUE):  # a git prologue already opened this section
                starts.append(i)
    starts = sorted(set(starts))
    out: list[tuple[str, str]] = []
    for n, s in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(lines)
        chunk = lines[s:end]
        target = ""
        for line in chunk:
            if line.startswith("+++ "):
                target = line[4:].strip()
                target = target.removeprefix("b/")
                break
            if line.startswith("--- ") and "/dev/null" not in line and not target:
                cand = line[4:].strip()
                target = cand.removeprefix("a/")
        out.append((target, "\n".join(chunk)))
    return out


def is_test_path(path: str, test_roots: list[str]) -> bool:
    tnorm = path.replace("\\", "/")
    return (
        any(tnorm == root or tnorm.startswith(root.rstrip("/") + "/") for root in test_roots)
        or tnorm.endswith(PROTECTED_SUFFIXES)
        or "/tests/" in f"/{tnorm}"
    )


def partition(diff: str, test_roots: list[str]) -> tuple[str, str, list[str]]:
    """Split a full diff into (code_patch, test_patch, test_paths).
    code_patch is the solution; test_patch is verifier material."""
    code: list[str] = []
    tests: list[str] = []
    test_paths: list[str] = []
    for target, chunk in split_sections(diff):
        if is_test_path(target, test_roots):
            tests.append(chunk)
            test_paths.append(target or "<unknown>")
        else:
            code.append(chunk)
    code_patch = ("\n".join(code).strip() + "\n") if code else ""
    test_patch = ("\n".join(tests).strip() + "\n") if tests else ""
    return code_patch, test_patch, test_paths


def strip_test_hunks(diff: str, test_roots: list[str]) -> tuple[str, list[str]]:
    """Rollout tamper defense: drop test-touching sections, report what was dropped."""
    code_patch, _, test_paths = partition(diff, test_roots)
    return code_patch, test_paths


def git_apply(tree: Path, diff_text: str, reverse: bool = False) -> bool:
    if not diff_text.strip():
        return True
    patch = tree / ".gauntlet-apply.diff"
    patch.write_text(diff_text, encoding="utf-8")
    cmd = ["git", "apply", "--whitespace=nowarn"]
    if reverse:
        cmd.append("-R")
    cmd.append(patch.name)
    proc = subprocess.run(cmd, check=False, cwd=str(tree), capture_output=True,
                          encoding="utf-8", errors="replace", timeout=120)
    patch.unlink(missing_ok=True)
    return proc.returncode == 0


def added_file_contents(diff: str) -> dict[str, str]:
    """Full contents of files a unified diff CREATES (new-file sections whose
    hunks are pure additions). Used to materialize cleanroom-authored test
    files that exist only in a candidate's test_patch, never in the base tree."""
    out: dict[str, str] = {}
    for path, section in split_sections(diff):
        lines = section.splitlines()
        if not any(ln.startswith("--- /dev/null") for ln in lines):
            continue
        body: list[str] = []
        pure = True
        for ln in lines:
            if ln.startswith("+") and not ln.startswith("+++"):
                body.append(ln[1:])
            elif ln.startswith("-") and not ln.startswith("---"):
                pure = False
        if pure and body:
            out[path] = "\n".join(body) + "\n"
    return out
