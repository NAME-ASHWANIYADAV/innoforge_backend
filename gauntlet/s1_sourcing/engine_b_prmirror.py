"""Engine B — PR-Mirror (Tier-1 secondary source, WORKING).

Mine the repo's own git history for FEATURE commits (SWE-smith's PR-Mirror idea,
33.8% published yield): a commit that adds real source code AND meaningful test
changes, with a feature-shaped message. The commit's code half becomes the gold
patch, its test half becomes the verifier (test_patch) — exactly the SWE-bench
gold-patch / test-patch anatomy — and the base state is the parent commit.

Conviction (same discipline as Engine A, execution decides everything):
  WORKTREE  git worktree at the parent commit (local temp; OneDrive-free)
  TESTS+    apply ONLY the commit's test_patch -> the "base + verifier" state
  RED       run the touched test files; the tests that FAIL are F2P
            (execution-derived; already-passing ones are regression guards)
  GREEN     previously-passing tests in those files must STAY green after the
            code patch is applied, and every F2P must flip green (REAPPLY)
Failure at any step lands in the ledger with a taxonomy code; yield is reported,
never padded. Historical trees may not build under today's deps — those die as
BUILD_FAIL, which is honest attrition, not error.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from gauntlet import config as gconfig
from gauntlet.s0_intake.intake import IntakeResult
from gauntlet.s1_sourcing.engine_a_excision import _fresh_scratch
from gauntlet.s6_package import ledger as ledgermod
from gauntlet.schemas import LedgerRow, ReasonCode, TaskCandidate
from gauntlet.util.diffs import git_apply, is_test_path, partition


def _git(tree: Path, *args: str, timeout: int = 120) -> str:
    proc = subprocess.run(["git", "-C", str(tree), *args], check=True,
                          capture_output=True, encoding="utf-8", errors="replace",
                          timeout=timeout)
    return proc.stdout


@dataclass(frozen=True)
class FeatureCommit:
    sha: str
    date: str
    subject: str
    added_src_loc: int
    added_test_loc: int


def scan_feature_commits(intake: IntakeResult) -> list[FeatureCommit]:
    """Newest-first scan of first-parent history for feature-shaped commits."""
    th = gconfig.thresholds()["s1_sourcing"]["pr_mirror"]
    feature_re = re.compile(th["message_feature"], re.IGNORECASE)
    exclude_re = re.compile(th["message_exclude"], re.IGNORECASE)
    tree, roots = intake.tree, intake.cfg.test_roots

    raw = _git(tree, "log", "--first-parent", f"-n{int(th['max_commits'])}",
               "--format=%H%x1f%cs%x1f%s")
    out: list[FeatureCommit] = []
    for line in raw.splitlines():
        parts = line.split("\x1f")
        if len(parts) != 3:
            continue
        sha, date, subject = parts
        if not feature_re.search(subject) or exclude_re.search(subject):
            continue
        try:
            numstat = _git(tree, "show", "--numstat", "--format=", sha)
        except subprocess.CalledProcessError:
            continue
        src_add = test_add = 0
        for row in numstat.splitlines():
            cols = row.split("\t")
            if len(cols) != 3 or cols[0] == "-":
                continue
            adds, path = int(cols[0]), cols[2]
            if not path.endswith(".py"):
                continue
            if is_test_path(path, roots):
                test_add += adds
            else:
                src_add += adds
        if src_add >= int(th["min_added_src_loc"]) and test_add >= int(th["min_added_test_loc"]):
            out.append(FeatureCommit(sha, date, subject, src_add, test_add))
    return out


def _worktree(intake: IntakeResult, sha: str, name: str) -> Path:
    dest = _fresh_scratch(name)
    _git(intake.tree, "worktree", "add", "--detach", str(dest), sha)
    return dest


def _drop_worktree(intake: IntakeResult, dest: Path) -> None:
    try:
        _git(intake.tree, "worktree", "remove", "--force", str(dest))
    except subprocess.CalledProcessError:
        pass
    try:
        _git(intake.tree, "worktree", "prune")
    except subprocess.CalledProcessError:
        pass


def mine(intake: IntakeResult, yield_mode: bool = False) -> tuple[list[TaskCandidate], Path]:
    th_s1 = gconfig.thresholds()["s1_sourcing"]
    th = th_s1["pr_mirror"]
    min_f2p = th_s1["yield_mode"]["min_f2p_tests"] if yield_mode else th_s1["min_f2p_tests"]

    out_dir = gconfig.ROOT / "runs" / "mine" / f"{intake.cfg.name}-{intake.profile.commit_sha[:10]}"
    (out_dir / "candidates").mkdir(parents=True, exist_ok=True)
    ledger_path = out_dir / "ledger.csv"

    commits = scan_feature_commits(intake)
    accepted: list[TaskCandidate] = []
    attempts = 0
    skips = {"no_test_or_code_half": 0}

    for fc in commits:
        if attempts >= int(th["max_candidates"]):
            break
        full_diff = _git(intake.tree, "diff", f"{fc.sha}^", fc.sha, "--", ".")
        code_patch, test_patch, _test_paths = partition(full_diff, intake.cfg.test_roots)
        if not code_patch or not test_patch:
            skips["no_test_or_code_half"] += 1
            continue
        attempts += 1
        cand_id = f"{intake.cfg.name}-prm-{attempts:03d}"
        reason = _verify(intake, fc, cand_id, code_patch, test_patch, min_f2p,
                         accepted, out_dir)
        ledgermod.append(ledger_path, LedgerRow(
            candidate_id=cand_id,
            repo=intake.cfg.name,
            engine="pr_mirror",
            stage_died=None if reason is None else "S1-verify",
            reason_code=reason if reason else ReasonCode.ACCEPTED,
            accepted=reason is None,
        ))

    summary = {
        "engine": "pr_mirror",
        "history_scanned": int(th["max_commits"]),
        "feature_commits_found": len(commits),
        "attempted": attempts,
        "skipped": skips,
        "verified": len(accepted),
        "yield_mode": yield_mode,
    }
    import json

    (out_dir / "summary_prmirror.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")
    return accepted, out_dir


def _verify(
    intake: IntakeResult,
    fc: FeatureCommit,
    cand_id: str,
    code_patch: str,
    test_patch: str,
    min_f2p: int,
    accepted: list[TaskCandidate],
    out_dir: Path,
) -> ReasonCode | None:
    ws = intake.workspace
    junit_dir = out_dir / "junit" / cand_id
    base_sha = f"{fc.sha}^"
    worktree = None
    try:
        worktree = _worktree(intake, base_sha, f"prm-{cand_id}")
    except subprocess.CalledProcessError:
        return ReasonCode.BUILD_FAIL
    try:
        # TESTS+ : base tree + the commit's verifier half
        if not git_apply(worktree, test_patch):
            return ReasonCode.BUILD_FAIL
        test_files = sorted({t for t, _chunk in _touched_test_files(test_patch)})
        if not test_files:
            return ReasonCode.BUILD_FAIL

        red = ws.run_pytest(worktree, test_files, junit_to=junit_dir / "red.xml")
        if red.report.collected == 0:
            return ReasonCode.BUILD_FAIL
        outcomes = red.report.cases
        f2p = sorted(t for t, o in outcomes.items() if o in ("failed", "error"))
        baseline_green = sorted(t for t, o in outcomes.items() if o == "passed")
        if len(f2p) < min_f2p:
            return ReasonCode.SEAM_OVERFLOW

        # GREEN/REAPPLY : code half applied -> F2P flip green, guards stay green
        if not git_apply(worktree, code_patch):
            return ReasonCode.BUILD_FAIL
        green = ws.run_pytest(worktree, test_files, junit_to=junit_dir / "green.xml")
        g = green.report.cases
        if not all(g.get(t) == "passed" for t in f2p):
            return ReasonCode.FLAKY  # commit's own tests don't pass with its own code
        if not all(g.get(t) == "passed" for t in baseline_green):
            return ReasonCode.SEAM_OVERFLOW

        loc = sum(1 for ln in code_patch.splitlines()
                  if ln.startswith("+") and not ln.startswith("+++"))
        files = len({t for t, _c in _code_files(code_patch)})
        candidate = TaskCandidate(
            id=cand_id,
            repo_url=intake.profile.repo_url,
            base_commit=_git(intake.tree, "rev-parse", base_sha).strip(),
            engine="pr_mirror",
            archetype="cross_module" if files > 1 else "local",
            gold_patch=code_patch,
            test_patch=test_patch,
            f2p_tests=f2p,
            p2p_count=len(baseline_green),
            entry_interfaces=_added_defs(code_patch)[:5],
            loc_changed=loc,
            files_touched=files,
            feature_last_commit_date=fc.date,
            provenance_note=(f"PR-Mirror of {fc.sha[:10]} '{fc.subject[:120]}' | "
                             f"{len(baseline_green)} commit tests already green at base "
                             f"(regression guards)"),
        )
        (out_dir / "candidates" / f"{cand_id}.json").write_text(
            candidate.model_dump_json(indent=2) + "\n", encoding="utf-8")
        accepted.append(candidate)
        return None
    finally:
        if worktree is not None:
            _drop_worktree(intake, worktree)


def _touched_test_files(test_patch: str):
    from gauntlet.util.diffs import split_sections
    for target, chunk in split_sections(test_patch):
        if target and target != "/dev/null":
            yield target, chunk


def _code_files(code_patch: str):
    from gauntlet.util.diffs import split_sections
    for target, chunk in split_sections(code_patch):
        if target and target != "/dev/null":
            yield target, chunk


def _added_defs(code_patch: str) -> list[str]:
    out: list[str] = []
    for ln in code_patch.splitlines():
        if ln.startswith("+") and not ln.startswith("+++"):
            stripped = ln[1:].strip()
            if stripped.startswith(("def ", "async def ", "class ")):
                out.append(stripped.rstrip(":"))
    return out
