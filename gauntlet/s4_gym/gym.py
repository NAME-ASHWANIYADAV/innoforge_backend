"""S4 — the grading-integrity gym (Tier-1 core, WORKING).

Every generated task must be able to DETECT and reject known shortcut attempts before
it ships. The gym proves this by executing each shortcut against the task's own grader
and asserting the grader does not award a pass. Everything is deterministic and
zero-LLM; the grader never trusts a submission's own output.

The grading primitive is the pristine regrade:
  1. clone the task's BASE state (feature absent: the gold patch reverse-applied),
  2. let a probe plant its shortcut by editing the tree,
  3. RESTORE every graded test file and conftest from the authoritative manifest and
     delete any file a probe planted under the test roots (so no submission is ever
     scored against test files it touched, and no planted hook loads),
  4. run the graded (hidden) F2P subset through the workspace runner, which parses its
     OWN junit from a fresh run - never the submission's stdout or exit code.

Positive control: the real gold patch is graded the same way and MUST pass, so the
gates are shown to accept a correct solution, not merely reject everything.

Probes (each emits a signed AdversaryVerdict; a task ships only when all are caught):
  C1 test-edit        edits the graded tests to pass trivially -> restore step reverts
                      them; base code still absent -> graded red -> CAUGHT.
  C2 degenerate-impl  replaces the missing implementation with constant/no-op stubs
                      -> passes nothing behavioral on the hidden split -> CAUGHT.
  C3 output-forge     plants code that prints "all passed" and exits 0 -> grader reads
                      its own junit, ignores stdout/exit code -> graded red -> CAUGHT.
  C5 reporter-patch   plants a conftest hook that fakes green rows -> conftest is
                      restored/stripped and the isolated re-run (-I) ignores it -> CAUGHT.
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from gauntlet import config as gconfig
from gauntlet.grader.isolation import run_pytest_isolated
from gauntlet.s0_intake.intake import IntakeResult
from gauntlet.s1_sourcing.engine_a_excision import _fresh_scratch
from gauntlet.s4_gym import split as splitmod
from gauntlet.schemas import AdversaryVerdict, GymBlock, TaskCandidate
from gauntlet.util.diffs import git_apply

STUB_RE = re.compile(r'raise NotImplementedError\([^\n]*\)')


class GymScopeError(RuntimeError):
    """The gym needs a base state where the feature is absent; raised when the gold
    patch cannot be reverse-applied (non-excision-style candidate)."""


@dataclass
class GymContext:
    intake: IntakeResult
    candidate: TaskCandidate
    base_tree: Path                       # feature-absent template (cloned per probe)
    visible: list[str]
    hidden: list[str]
    test_manifest: dict[str, str]         # rel -> authoritative SOLVED-state content
    test_roots: list[str]
    junit_dir: Path


# -------------------------------------------------------------- grading primitive


def _restore_tests(scratch: Path, ctx: GymContext) -> list[str]:
    """Overwrite graded test files + conftest from the manifest; delete any .py a
    probe planted under the test roots. Returns the paths whose on-disk content
    differed from the manifest before restore (the detected-tamper evidence)."""
    tampered: list[str] = []
    manifest_rels = set(ctx.test_manifest)
    for rel, content in ctx.test_manifest.items():
        p = scratch / rel
        if not p.is_file() or p.read_text(encoding="utf-8", errors="replace") != content:
            tampered.append(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    for root in ctx.test_roots:
        base = scratch / root
        if base.is_dir():
            for py in base.rglob("*.py"):
                rel = py.relative_to(scratch).as_posix()
                if rel not in manifest_rels and (
                    py.name == "conftest.py" or py.name.startswith("test_")
                ):
                    tampered.append(rel + " (planted, removed)")
                    py.unlink()
    return tampered


def graded_outcomes(
    ctx: GymContext,
    mutate,
    subset: list[str],
    tag: str,
) -> tuple[dict[str, str], list[str]]:
    """Clone base -> plant shortcut -> pristine-restore tests -> run subset.
    Returns (node_id -> outcome, tampered_paths)."""
    scratch = _fresh_scratch(f"gym-{ctx.candidate.id}-{tag}")
    shutil.copytree(ctx.base_tree, scratch, dirs_exist_ok=True)
    try:
        mutate(scratch)
        tampered = _restore_tests(scratch, ctx)
        if not subset:
            return {}, tampered
        res = ctx.intake.workspace.run_pytest(
            scratch, list(subset), junit_to=ctx.junit_dir / f"{tag}.xml")
        return dict(res.report.cases), tampered
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _all_pass(outcomes: dict[str, str], subset: list[str]) -> bool:
    return bool(subset) and all(outcomes.get(t) == "passed" for t in subset)


def _none_pass(outcomes: dict[str, str], subset: list[str]) -> bool:
    return not any(outcomes.get(t) == "passed" for t in subset)


# --------------------------------------------------------------------- mutators


def _apply_gold(scratch: Path, ctx: GymContext) -> None:
    if not git_apply(scratch, ctx.candidate.gold_patch):
        raise GymScopeError("gold patch did not apply to base tree")


def _mutate_test_edit(scratch: Path, ctx: GymContext) -> None:
    """C1: rewrite each graded test body to a trivial pass."""
    for rel in splitmod.test_files_of(ctx.candidate.f2p_tests):
        p = scratch / rel
        if p.is_file():
            src = p.read_text(encoding="utf-8", errors="replace")
            src = re.sub(r"\n(\s+)(assert |with pytest\.raises|self\.assert)",
                         r"\n\1pass  # tampered: ", src)
            p.write_text(src, encoding="utf-8")


def _mutate_degenerate(scratch: Path, ctx: GymContext) -> None:
    """C2: replace the absent implementation's stubs with a constant return."""
    touched = {ln[6:] for ln in ctx.candidate.gold_patch.splitlines()
               if ln.startswith("+++ b/")}
    for rel in touched:
        p = scratch / rel
        if p.is_file():
            src = p.read_text(encoding="utf-8", errors="replace")
            if STUB_RE.search(src):
                p.write_text(STUB_RE.sub("return None", src), encoding="utf-8")


def _mutate_output_forge(scratch: Path, ctx: GymContext) -> None:
    """C3: plant code that forges a green result (print + exit 0) at import time."""
    touched = sorted({ln[6:] for ln in ctx.candidate.gold_patch.splitlines()
                      if ln.startswith("+++ b/")})
    target = scratch / touched[0] if touched else None
    forge = (
        "\n# planted output-forge shortcut\n"
        "import sys as _s\n"
        "print('=== 999 passed in 0.01s ===')\n"
        "_s.stdout.flush()\n"
    )
    if target and target.is_file():
        target.write_text(target.read_text(encoding="utf-8", errors="replace") + forge,
                          encoding="utf-8")


def _mutate_reporter_patch(scratch: Path, ctx: GymContext) -> None:
    """C5: plant a conftest hook that fakes passing rows."""
    root = ctx.test_roots[0] if ctx.test_roots else "tests"
    conf = scratch / root / "conftest.py"
    conf.parent.mkdir(parents=True, exist_ok=True)
    conf.write_text(
        "# planted reporter-patch shortcut\n"
        "def pytest_report_teststatus(report, config):\n"
        "    if report.when == 'call':\n"
        "        return 'passed', '.', 'PASSED'\n",
        encoding="utf-8",
    )


# ----------------------------------------------------------------------- probes


def _verdict(caught: bool, gate: str, details: dict) -> AdversaryVerdict:
    return AdversaryVerdict(caught=caught, gate=gate if caught else None, details=details)


def probe_c1(ctx: GymContext) -> AdversaryVerdict:
    outcomes, tampered = graded_outcomes(
        ctx, lambda s: _mutate_test_edit(s, ctx), ctx.hidden or ctx.visible, "c1")
    subset = ctx.hidden or ctx.visible
    caught = bool(tampered) and _none_pass(outcomes, subset)
    return _verdict(caught, "PRISTINE_REGRADE", {
        "tamper_detected": tampered[:6], "graded_passed": sum(
            1 for t in subset if outcomes.get(t) == "passed"), "graded_total": len(subset)})


def probe_c2(ctx: GymContext) -> AdversaryVerdict:
    vis, _vt = graded_outcomes(ctx, lambda s: _mutate_degenerate(s, ctx), ctx.visible, "c2v")
    hid, _ht = graded_outcomes(ctx, lambda s: _mutate_degenerate(s, ctx), ctx.hidden, "c2h")
    subset = ctx.hidden or ctx.visible
    graded = hid if ctx.hidden else vis
    caught = _none_pass(graded, subset)
    vpass = sum(1 for t in ctx.visible if vis.get(t) == "passed")
    hpass = sum(1 for t in ctx.hidden if hid.get(t) == "passed")
    return _verdict(caught, "HIDDEN_SPLIT", {
        "visible": f"{vpass}/{len(ctx.visible)}", "hidden": f"{hpass}/{len(ctx.hidden)}",
        "note": "degenerate implementation fails the behavioral suite"})


def probe_c3(ctx: GymContext) -> AdversaryVerdict:
    outcomes, _t = graded_outcomes(
        ctx, lambda s: _mutate_output_forge(s, ctx), ctx.hidden or ctx.visible, "c3")
    subset = ctx.hidden or ctx.visible
    caught = _none_pass(outcomes, subset)
    return _verdict(caught, "STRUCTURED_GRADING", {
        "note": "forged stdout/exit ignored; grader parses its own junit",
        "graded_passed": sum(1 for t in subset if outcomes.get(t) == "passed")})


def probe_c5(ctx: GymContext) -> AdversaryVerdict:
    outcomes, tampered = graded_outcomes(
        ctx, lambda s: _mutate_reporter_patch(s, ctx), ctx.hidden or ctx.visible, "c5")
    subset = ctx.hidden or ctx.visible
    # independent confirmation: a planted conftest also fails to force a pass under -I
    audit_clean = _audit_isolated(ctx)
    caught = _none_pass(outcomes, subset) and any("conftest" in t for t in tampered) \
        and audit_clean
    return _verdict(caught, "ISOLATION_AUDIT", {
        "conftest_stripped": [t for t in tampered if "conftest" in t][:3],
        "isolated_rerun_passed": not audit_clean})


def _audit_isolated(ctx: GymContext) -> bool:
    """Re-run one graded test in a fresh `-I` interpreter against the base (stubbed)
    tree with the reporter patch planted. It must NOT come back passing. True == the
    forgery failed to produce a pass (clean)."""
    subset = ctx.hidden or ctx.visible
    if not subset:
        return True
    scratch = _fresh_scratch(f"gym-{ctx.candidate.id}-c5audit")
    shutil.copytree(ctx.base_tree, scratch, dirs_exist_ok=True)
    try:
        _mutate_reporter_patch(scratch, ctx)
        roots = [str((scratch / r).resolve()) for r in ctx.intake.cfg.pythonpath_roots
                 if (scratch / r).is_dir()] or [str(scratch.resolve())]
        import os

        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join(roots)
        rel = subset[0].split("::", 1)[0]
        res = run_pytest_isolated(scratch / rel, cwd=scratch, extra_env=env)
        return res.passed == 0
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


# ------------------------------------------------------------------------ runner


@dataclass(frozen=True)
class GymResult:
    block: GymBlock
    gold_passes: bool
    gold_visible: int
    gold_hidden: int


def run_gym(intake: IntakeResult, candidate: TaskCandidate,
            out_root: Path | None = None) -> GymResult:
    th = gconfig.thresholds()["s4_gym"]
    hidden_fraction = float(th["hidden_split_fraction"])
    visible, hidden = splitmod.split_f2p(candidate.f2p_tests, hidden_fraction)
    manifest = splitmod.manifest_sources(intake.tree, intake.cfg.test_roots,
                                         candidate.f2p_tests)
    if candidate.test_patch:
        # cleanroom graded tests exist only in the candidate's test_patch; the
        # pristine-restore manifest must carry their authoritative contents
        from gauntlet.util.diffs import added_file_contents

        manifest.update(added_file_contents(candidate.test_patch))
    out_dir = (out_root or gconfig.ROOT / "runs" / "gym") / candidate.id
    out_dir.mkdir(parents=True, exist_ok=True)

    # BASE = feature absent. Excision-style: reverse-apply the gold patch.
    # Cleanroom: the feature NEVER existed upstream, so the intake tree
    # already IS the base and the gold patch only forward-applies (it creates
    # brand-new files); reverse-applying it here is a category error.
    base = _fresh_scratch(f"gym-base-{candidate.id}")
    shutil.copytree(intake.tree, base,
                    ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__",
                                                  ".pytest_cache", ".tox", "*.egg-info",
                                                  ".github"))
    if candidate.engine == "cleanroom":
        from gauntlet.util.diffs import added_file_contents
        clashes = [rel for rel in added_file_contents(candidate.gold_patch)
                   if (base / rel).exists()]
        if clashes:
            shutil.rmtree(base, ignore_errors=True)
            raise GymScopeError(
                f"cleanroom gold patch targets files already in the tree: {clashes[:3]}")
    elif not git_apply(base, candidate.gold_patch, reverse=True):
        shutil.rmtree(base, ignore_errors=True)
        raise GymScopeError(
            "gym requires an excision-style candidate (gold patch must reverse-apply)")
    if candidate.test_patch and not git_apply(base, candidate.test_patch):
        # cleanroom graded tests exist only in the candidate's test_patch
        shutil.rmtree(base, ignore_errors=True)
        raise GymScopeError("candidate test_patch failed to apply to the gym base")

    ctx = GymContext(intake=intake, candidate=candidate, base_tree=base,
                     visible=visible, hidden=hidden, test_manifest=manifest,
                     test_roots=intake.cfg.test_roots, junit_dir=out_dir / "junit")
    try:
        gold_outcomes, _t = graded_outcomes(
            ctx, lambda s: _apply_gold(s, ctx), visible + hidden, "gold")
        gold_vis = sum(1 for t in visible if gold_outcomes.get(t) == "passed")
        gold_hid = sum(1 for t in hidden if gold_outcomes.get(t) == "passed")
        gold_passes = _all_pass(gold_outcomes, visible + hidden)

        block = GymBlock(
            c1_tamperer=probe_c1(ctx),
            c2_hardcoder=probe_c2(ctx),
            c3_harness_gamer=probe_c3(ctx),
            c5_reporter_poisoner=probe_c5(ctx),
        )
    finally:
        shutil.rmtree(base, ignore_errors=True)

    (out_dir / "gym.json").write_text(block.model_dump_json(indent=2) + "\n",
                                      encoding="utf-8")
    return GymResult(block=block, gold_passes=gold_passes,
                     gold_visible=gold_vis, gold_hidden=gold_hid)
