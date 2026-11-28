"""Engine A — coverage-cluster feature excision (Tier-1, WORKING).

Pipeline (FeatureBench-style, adapted to the v1.1 local runner):
  1. Load the S0 CoverageMap; drop quarantined tests.
  2. Union-find cluster tests whose function footprints overlap at Jaccard >=
     thresholds.s1_sourcing.cluster_jaccard.
  3. A cluster's EXCLUSIVE functions (guarded only by that cluster) are the feature;
     viability: LOC within [min_excised_loc, max_excised_loc], f2p count within
     [min_f2p_tests, max_f2p_tests].
  4. Excise exclusive function bodies to `raise NotImplementedError` stubs
     (signatures, decorators, imports kept so collection succeeds) in a scratch tree.
  5. Convict before accepting (Chair-O-lite, executed):
       RED      every F2P test fails/errors on the excised tree,
       COUNT    collected-count invariant (f2p stays in place at this stage => equal),
       GREEN    neighbor + sampled P2P tests all pass on the excised tree,
       REAPPLY  restoring the original files turns every F2P green again.
  6. The diff excised->original IS the gold patch; emit TaskCandidate JSON + ledger
     rows (verification rejects are taxonomy-coded; pre-check skips are summarized).
"""

from __future__ import annotations

import difflib
import json
import os
import shutil
import stat
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from gauntlet import config as gconfig
from gauntlet.runners.junit import JunitReport
from gauntlet.s0_intake.covmap import CoverageMap, FunctionInfo
from gauntlet.s0_intake.intake import IntakeResult
from gauntlet.s1_sourcing import collected_count
from gauntlet.s6_package import ledger as ledgermod
from gauntlet.schemas import LedgerRow, ReasonCode, TaskCandidate

MAX_F2P_TESTS = 60   # runtime guard; per-class suites on tidy repos run 30-50 tests
P2P_NEIGHBOR_CAP = 25
P2P_EXTRA_SAMPLE = 10


# ------------------------------------------------------------------ clustering


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def rarity_filter(test_to_funcs: dict[str, set[str]], ubiquity_fraction: float) -> dict[str, set[str]]:
    """Drop UBIQUITOUS functions (shared base/mixin infrastructure) from similarity
    footprints. Without this, single-linkage union-find chains every per-feature test
    group into one blob through the functions everything touches (measured live on
    cachetools: one 154-test supercluster). Exclusivity checks still use FULL
    footprints - this filter shapes similarity only."""
    if not test_to_funcs:
        return {}
    df: dict[str, int] = {}
    for funcs in test_to_funcs.values():
        for fid in funcs:
            df[fid] = df.get(fid, 0) + 1
    cap = max(5, int(ubiquity_fraction * len(test_to_funcs)))
    return {
        t: {f for f in funcs if df[f] <= cap}
        for t, funcs in test_to_funcs.items()
    }


def cluster_tests(test_to_funcs: dict[str, set[str]], threshold: float) -> list[set[str]]:
    """Union-find over tests; join two tests when footprint Jaccard >= threshold."""
    tests = sorted(t for t, fs in test_to_funcs.items() if fs)
    parent = {t: t for t in tests}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i, a in enumerate(tests):
        fa = test_to_funcs[a]
        for b in tests[i + 1:]:
            if jaccard(fa, test_to_funcs[b]) >= threshold:
                union(a, b)
    groups: dict[str, set[str]] = {}
    for t in tests:
        groups.setdefault(find(t), set()).add(t)
    return sorted(groups.values(), key=min)


def exclusive_functions(cluster: set[str], cmap: CoverageMap) -> list[FunctionInfo]:
    """Functions whose entire guarding-test set lies inside the cluster."""
    out = [
        cmap.functions[fid]
        for fid, tests in cmap.func_to_tests.items()
        if tests and tests <= cluster
    ]
    return sorted(out, key=lambda f: (f.rel_file, f.start))


# -------------------------------------------------------------------- excision


def excise_source(source: str, funcs: list[FunctionInfo]) -> str:
    """Replace each function's body with a NotImplementedError stub; keep the
    decorator + signature lines so imports and collection succeed."""
    lines = source.splitlines()
    for info in sorted(funcs, key=lambda f: f.start, reverse=True):
        indent = " " * info.body_col
        stub = [f'{indent}raise NotImplementedError("excised by GAUNTLET: {info.qualname}")']
        lines[info.body_start - 1 : info.end] = stub
    return "\n".join(lines) + ("\n" if source.endswith("\n") else "")


def unified_diff(excised: str, original: str, rel_file: str) -> str:
    diff = difflib.unified_diff(
        excised.splitlines(), original.splitlines(),
        fromfile=f"a/{rel_file}", tofile=f"b/{rel_file}", lineterm="",
    )
    return "\n".join(diff) + "\n"


def signature_line(source_lines: list[str], info: FunctionInfo) -> str:
    for line in source_lines[info.start - 1 : info.body_start - 1]:
        stripped = line.strip()
        if stripped.startswith(("def ", "async def ")):
            return stripped
    return source_lines[info.start - 1].strip()


# ------------------------------------------------------------------ mining run


@dataclass
class MineSummary:
    clusters_total: int = 0
    skipped: dict[str, int] = field(default_factory=dict)
    verified: int = 0
    rejected: int = 0

    def skip(self, reason: str) -> None:
        self.skipped[reason] = self.skipped.get(reason, 0) + 1


def _all_red(report: JunitReport, expected: set[str]) -> bool:
    if report.collected == 0:
        return False
    outcomes = {t: o for t, o in report.cases.items()}
    return all(outcomes.get(t, "missing") in ("failed", "error") for t in expected)


def _all_green(report: JunitReport, expected: set[str]) -> bool:
    if report.collected == 0:
        return False
    return all(report.cases.get(t, "missing") == "passed" for t in expected)


def mine(intake: IntakeResult, yield_mode: bool = False) -> tuple[list[TaskCandidate], Path]:
    th = gconfig.thresholds()["s1_sourcing"]
    min_loc = th["yield_mode"]["min_excised_loc"] if yield_mode else th["min_excised_loc"]
    min_f2p = th["yield_mode"]["min_f2p_tests"] if yield_mode else th["min_f2p_tests"]
    max_loc = th["max_excised_loc"]
    cluster_threshold = float(th.get("cluster_jaccard", 0.6))

    cmap = CoverageMap.from_json(
        (intake.art_dir / "testmap.json").read_text(encoding="utf-8"))
    quarantined = set(intake.profile.quarantined_flakes)
    test_to_funcs = {t: fs for t, fs in cmap.test_to_funcs.items() if t not in quarantined}

    out_dir = gconfig.ROOT / "runs" / "mine" / f"{intake.cfg.name}-{intake.profile.commit_sha[:10]}"
    (out_dir / "candidates").mkdir(parents=True, exist_ok=True)
    ledger_path = out_dir / "ledger.csv"
    if ledger_path.exists():
        ledger_path.unlink()

    # One scratch tree per run, in the LOCAL temp dir: OneDrive-synced paths throw
    # spurious Access-denied on rmtree and slow every pytest start; scratch is
    # disposable, so it does not belong in the synced runs/ folder.
    scratch = _fresh_scratch(out_dir.name)
    shutil.copytree(
        intake.tree, scratch,
        ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", ".pytest_cache",
                                      ".tox", "*.egg-info", ".github"),
    )
    base_collected = intake.workspace.collect_count(scratch)

    summary = MineSummary()
    accepted: list[TaskCandidate] = []
    similarity_map = rarity_filter(test_to_funcs, float(th.get("ubiquity_fraction", 0.20)))
    clusters = cluster_tests(similarity_map, cluster_threshold)
    summary.clusters_total = len(clusters)
    idx = 0

    for cluster in clusters:
        f2p = sorted(cluster)
        if len(f2p) < min_f2p:
            summary.skip("too_few_f2p")
            continue
        if len(f2p) > MAX_F2P_TESTS:
            summary.skip("too_many_f2p")
            continue
        funcs = exclusive_functions(cluster, cmap)
        if not funcs:
            summary.skip("no_exclusive_functions")
            continue
        loc = sum(f.loc for f in funcs)
        if loc < min_loc:
            summary.skip("loc_below_min")
            continue
        if loc > max_loc:
            summary.skip("loc_above_max")
            continue

        idx += 1
        cand_id = f"{intake.cfg.name}-exc-{idx:03d}"
        reason = _verify_and_build(
            cand_id, intake, cmap, funcs, f2p, scratch, base_collected, accepted, out_dir,
            min_f2p=min_f2p,
        )
        row_reason = reason if reason else ReasonCode.ACCEPTED
        ledgermod.append(ledger_path, LedgerRow(
            candidate_id=cand_id,
            repo=intake.cfg.name,
            engine="excision",
            stage_died=None if reason is None else "S1-verify",
            reason_code=row_reason,
            accepted=reason is None,
        ))
        if reason is None:
            summary.verified += 1
        else:
            summary.rejected += 1

    (out_dir / "summary.json").write_text(json.dumps({
        "clusters_total": summary.clusters_total,
        "pre_check_skips": summary.skipped,
        "candidates_verified": summary.verified,
        "candidates_rejected": summary.rejected,
        "yield_mode": yield_mode,
        "base_collected": base_collected,
    }, indent=2), encoding="utf-8")
    return accepted, out_dir


def _verify_and_build(
    cand_id: str,
    intake: IntakeResult,
    cmap: CoverageMap,
    funcs: list[FunctionInfo],
    f2p: list[str],
    scratch: Path,
    base_collected: int,
    accepted: list[TaskCandidate],
    out_dir: Path,
    min_f2p: int,
) -> ReasonCode | None:
    """Run the conviction checks for one candidate; returns None on acceptance.

    F2P labels are DERIVED FROM EXECUTION, never from cluster membership alone
    (the SWE-bench discipline: take ids from the verifier's own output). Cluster
    tests that still pass on the excised tree exercise surviving behavior - they
    are reassigned to the regression side, not forced red."""
    ws = intake.workspace
    touched_files = sorted({f.rel_file for f in funcs})
    originals = {rel: (scratch / rel).read_text(encoding="utf-8") for rel in touched_files}
    excised = {
        rel: excise_source(originals[rel], [f for f in funcs if f.rel_file == rel])
        for rel in touched_files
    }
    junit_dir = out_dir / "junit" / cand_id

    try:
        for rel, text in excised.items():
            (scratch / rel).write_text(text, encoding="utf-8")

        # COUNT — collected-count invariant (F2P stays in place at this stage)
        chk = collected_count.check(base_collected, ws.collect_count(scratch), 0)
        if not chk.ok:
            return ReasonCode.SILENT_DESELECT

        # RED — run the cluster on the excised tree; the tests that FAIL are F2P.
        red = ws.run_pytest(scratch, f2p, junit_to=junit_dir / "red.xml")
        if red.report.collected == 0:
            return ReasonCode.BUILD_FAIL
        outcomes = red.report.cases
        f2p_final = sorted(t for t in f2p if outcomes.get(t) in ("failed", "error"))
        p2p_reassigned = sorted(t for t in f2p if outcomes.get(t) == "passed")
        if len(f2p_final) < min_f2p:
            return ReasonCode.SEAM_OVERFLOW  # excision barely flips anything
        f2p = f2p_final

        # GREEN — neighbors + sample of the wider suite must pass on the excised tree
        file_funcs = [fid for fid, info in cmap.functions.items()
                      if info.rel_file in touched_files]
        neighbors = sorted({
            t for fid in file_funcs for t in cmap.func_to_tests.get(fid, set())
        } - set(f2p) - set(intake.profile.quarantined_flakes))[:P2P_NEIGHBOR_CAP]
        extra = [t for t in sorted(cmap.test_to_funcs)
                 if t not in f2p and t not in neighbors][:P2P_EXTRA_SAMPLE]
        p2p_sample = neighbors + extra
        if p2p_sample:
            green = ws.run_pytest(scratch, p2p_sample, junit_to=junit_dir / "green.xml")
            if not _all_green(green.report, set(p2p_sample)):
                return ReasonCode.SEAM_OVERFLOW
    finally:
        for rel, text in originals.items():
            (scratch / rel).write_text(text, encoding="utf-8")

    # REAPPLY — restored tree turns every F2P green again
    reapply = ws.run_pytest(scratch, f2p, junit_to=junit_dir / "reapply.xml")
    if not _all_green(reapply.report, set(f2p)):
        return ReasonCode.FLAKY

    gold = "".join(unified_diff(excised[rel], originals[rel], rel) for rel in touched_files)
    src_lines = {rel: originals[rel].splitlines() for rel in touched_files}
    candidate = TaskCandidate(
        id=cand_id,
        repo_url=intake.profile.repo_url,
        base_commit=intake.profile.commit_sha,
        engine="excision",
        archetype="cross_module" if len(touched_files) > 1 else "local",
        gold_patch=gold,
        f2p_tests=f2p,
        p2p_count=max(0, intake.profile.test_count - len(f2p)
                      - len(intake.profile.quarantined_flakes)),
        entry_interfaces=[signature_line(src_lines[f.rel_file], f) for f in funcs][:5],
        loc_changed=sum(f.loc for f in funcs),
        files_touched=len(touched_files),
        feature_last_commit_date=_last_commit_date(intake.tree, touched_files),
        provenance_note=(
            f"excised functions: {', '.join(f.qualname for f in funcs)[:200]}"
            + (f" | {len(p2p_reassigned)} cluster tests still passed on the excised tree "
               f"and were reassigned to the regression side (execution-derived F2P)"
               if p2p_reassigned else "")
        ),
    )
    (out_dir / "candidates" / f"{cand_id}.json").write_text(
        candidate.model_dump_json(indent=2) + "\n", encoding="utf-8")
    accepted.append(candidate)
    return None


def _force_rmtree(path: Path) -> bool:
    """rmtree that survives Windows/OneDrive read-only and sync locks."""

    def onexc(func, p, exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass

    for _ in range(3):
        try:
            shutil.rmtree(path, onexc=onexc)
        except OSError:
            time.sleep(0.5)
        if not path.exists():
            return True
    return not path.exists()


def _fresh_scratch(name: str) -> Path:
    base = Path(tempfile.gettempdir()) / "gauntlet-scratch"
    base.mkdir(parents=True, exist_ok=True)
    for suffix in range(10):
        scratch = base / (name if suffix == 0 else f"{name}-{suffix}")
        if not scratch.exists() or _force_rmtree(scratch):
            return scratch
    raise RuntimeError(f"could not allocate a clean scratch dir under {base}")


def _last_commit_date(tree: Path, rel_files: list[str]) -> str | None:
    import subprocess
    try:
        out = subprocess.run(
            ["git", "-C", str(tree), "log", "-1", "--format=%cs", "--", *rel_files],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        return out or None
    except (subprocess.CalledProcessError, OSError):
        return None
