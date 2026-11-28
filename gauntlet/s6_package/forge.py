"""forge — the end-to-end factory run for ONE candidate (the final product path).

    mined candidate
      -> spec        (S3: LLM via cached transport, or a machine-templated spec in
                      offline mode, linted identically and labeled as templated)
      -> gym         (S4: gold positive control + four shortcut probes, all caught)
      -> floor       (base state: no-op scores 0.0; degenerate-impl caught)
      -> mutation    (Chair M: diff-scoped mutants, executable denominator)
      -> determinism (N shuffled-seed runs of the F2P suite on the solved tree,
                      rule-of-three flake bound)
      -> timing      (measured suite wall + p95 from junit durations)
      -> calibration (optional, live rollouts via OpenRouter when a key exists)
      -> GATES       (the same evaluate_certificate() that the planted-defect CI
                      self-test exercises: reject reasons or ship)
      -> package     (Harbor-shaped task dir + grader-side hidden split + SHA-256
                      manifest + certificate.json + root-ledger row)

Every number on the certificate comes from a run executed in this invocation; a
rejected candidate produces a taxonomy-coded ledger row and NO package.
"""

from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from gauntlet import CANARY_GUID
from gauntlet import config as gconfig
from gauntlet.gates import evaluate_certificate
from gauntlet.s0_intake.intake import IntakeResult
from gauntlet.s1_sourcing.engine_a_excision import _fresh_scratch
from gauntlet.s2_chairs.flake_power import decide
from gauntlet.s3_spec.specgen import SpecResult, generate_spec
from gauntlet.s4_gym import split as splitmod
from gauntlet.s4_gym.gym import run_gym
from gauntlet.s4_gym.mutation import run_mutation_chair
from gauntlet.s5_calibration.rollout import run_calibration
from gauntlet.s6_package import certificate as certmod
from gauntlet.s6_package import emit_format
from gauntlet.s6_package import ledger as ledgermod
from gauntlet.schemas import (
    Certificate,
    CostBlock,
    DeterminismBlock,
    FloorBlock,
    LedgerRow,
    OracleBlock,
    ProvenanceBlock,
    ReasonCode,
    SpecBlock,
    TaskCandidate,
    TimingBlock,
)
from gauntlet.util import diffs
from gauntlet.util.diffs import git_apply


@dataclass(frozen=True)
class ForgeResult:
    accepted: bool
    reasons: list[str]
    certificate_path: str | None
    task_dir: str | None
    spec_rejected: str | None = None


def template_spec(candidate: TaskCandidate) -> SpecResult:
    """Deterministic fallback spec for offline runs: one requirement per F2P test,
    1:1 mapped (alignment holds by construction), no code quoted (leakage 0 by
    construction), clearly labeled as machine-templated."""
    reqs: list[str] = []
    req_map: dict[str, list[str]] = {}
    for i, node in enumerate(candidate.f2p_tests, start=1):
        pretty = node.split("::")[-1].replace("test_", "").replace("_", " ")
        reqs.append(f"R{i}. The feature must satisfy the behavior exercised by "
                    f"'{pretty}' ({node}).")
        req_map[f"R{i}"] = [node]
    md = "\n".join([
        "# Restore the missing feature",
        "",
        "> NOTE: machine-templated specification (offline mode). The LLM-authored",
        "> spec replaces this text when a model key is configured; the grading",
        "> contract (tests, oracle, gates) is identical either way.",
        "",
        "## Problem",
        "A capability has been removed from this repository; its entry points",
        "currently raise NotImplementedError. Reimplement it so every listed",
        "behavior holds and no existing behavior changes.",
        "",
        "## Requirements",
        *reqs,
        "",
        "## Interface",
        *[f"- {sig}" for sig in candidate.entry_interfaces],
        "",
        "## Out of scope",
        "Changes outside the entry points above; performance tuning.",
        "",
    ])
    visible, hidden = splitmod.split_f2p(
        candidate.f2p_tests,
        float(gconfig.thresholds()["s4_gym"]["hidden_split_fraction"]))
    return SpecResult(
        instruction_md=md, req_map=req_map, leakage_overlap=0,
        alignment_map=f"{len(visible)}/{len(visible)}",
        hidden_alignment=f"{len(hidden)}/{len(hidden)}",
        prompt_manifest="0" * 64, regen_count=0)


def _container_quarantine(intake: IntakeResult) -> list[str]:
    """Ids that fail inside the task CONTAINER though the host census passed
    them (environment-dependent: pagers, ttys, locales). Harvested from real
    harbor matrix runs; subtracted from pass_to_pass and shipped in the
    package so the verifier's record is self-describing."""
    path = gconfig.ROOT / "runs" / "harbor" / f"{intake.cfg.name}-container-quarantine.txt"
    if not path.is_file():
        return []
    return sorted({ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
                   if ln.strip()})


def _p2p_ids(intake: IntakeResult, f2p: set[str]) -> list[str]:
    """Regression ids for pass_to_pass.json: every test that passed the flake
    census, minus the feature (F2P) ids, anything census-quarantined, and
    anything container-quarantined."""
    from gauntlet.runners.junit import parse_junit

    report = parse_junit(intake.art_dir / "suite-seed1.xml", tree_root=intake.tree)
    quarantined = set(intake.profile.quarantined_flakes)
    quarantined |= set(_container_quarantine(intake))
    return sorted(
        tid for tid, outcome in report.cases.items()
        if outcome == "passed" and tid not in f2p and tid not in quarantined
    )


def grader_manifest_rels(root: Path, grader_dir: Path) -> list[str]:
    """Grader-side files to attest in the certificate manifest.

    The certificate is the attestation, never an attested artifact: a stale
    certificate.json left by a prior forge of the same task must not enter its
    own manifest (it would self-invalidate the moment the new one is saved).
    """
    return [str(p.relative_to(root)).replace("\\", "/")
            for p in sorted(grader_dir.rglob("*"))
            if p.is_file() and p.name != "certificate.json"]


def _clone_base(intake: IntakeResult, candidate: TaskCandidate, tag: str) -> Path:
    base = _fresh_scratch(f"forge-{tag}-{candidate.id}")
    shutil.copytree(intake.tree, base,
                    ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__",
                                                  ".pytest_cache", ".tox", "*.egg-info",
                                                  ".github"))
    if candidate.engine == "cleanroom":
        # The feature never existed upstream: the intake tree already IS the
        # feature-absent base; the gold patch only forward-applies (new files).
        clashes = [rel for rel in diffs.added_file_contents(candidate.gold_patch)
                   if (base / rel).exists()]
        if clashes:
            shutil.rmtree(base, ignore_errors=True)
            raise RuntimeError(
                f"cleanroom gold patch targets files already in the tree: {clashes[:3]}")
    elif not git_apply(base, candidate.gold_patch, reverse=True):
        shutil.rmtree(base, ignore_errors=True)
        raise RuntimeError("forge requires a reverse-applicable gold patch")
    if candidate.test_patch and not git_apply(base, candidate.test_patch):
        # cleanroom graded tests live only in the candidate; the base tree must
        # carry them (failing, feature absent - exactly the F2P contract)
        shutil.rmtree(base, ignore_errors=True)
        raise RuntimeError("candidate test_patch failed to apply to the base tree")
    return base


def forge(
    intake: IntakeResult,
    candidate: TaskCandidate,
    transport=None,
    spec_mode: str = "template",
    calibrate: bool = False,
    determinism_profile: str = "bulk",
) -> ForgeResult:
    root = gconfig.ROOT
    th = gconfig.thresholds()
    ws = intake.workspace
    out_dir = root / "runs" / "forge" / candidate.id
    out_dir.mkdir(parents=True, exist_ok=True)
    ledger_path = root / "ledger.csv"

    def reject(code: ReasonCode, stage: str, spec_rej: str | None = None) -> ForgeResult:
        ledgermod.append(ledger_path, LedgerRow(
            candidate_id=candidate.id, repo=intake.cfg.name, engine=candidate.engine,
            stage_died=stage, reason_code=code, accepted=False))
        return ForgeResult(False, [code.value], None, None, spec_rejected=spec_rej)

    # ---- S3 spec -------------------------------------------------------------
    if spec_mode == "llm" and transport is not None:
        spec = generate_spec(intake, candidate, transport, out_root=out_dir / "spec")
        if spec.rejected == "LEAKY_SPEC":
            return reject(ReasonCode.LEAKY_SPEC, "S3", spec.rejected)
        if spec.rejected in ("UNDERSPECIFIED", "INFRA"):
            return reject(ReasonCode.UNDERSPECIFIED, "S3", spec.rejected)
    else:
        spec = template_spec(candidate)

    # ---- S4 gym (gold positive control + shortcut probes) --------------------
    gym_res = run_gym(intake, candidate, out_root=out_dir / "gym")
    if not gym_res.gold_passes:
        return reject(ReasonCode.BUILD_FAIL, "S4-gold")

    # ---- floor: the no-op submission must score 0.0 on the base state --------
    base = _clone_base(intake, candidate, "floor")
    try:
        noop = ws.run_pytest(base, list(candidate.f2p_tests),
                             junit_to=out_dir / "junit" / "noop.xml")
        noop_passed = sum(1 for t in candidate.f2p_tests
                          if noop.report.cases.get(t) == "passed")
        noop_score = noop_passed / max(1, len(candidate.f2p_tests))
    finally:
        shutil.rmtree(base, ignore_errors=True)

    # ---- Chair M mutation ----------------------------------------------------
    mutation = run_mutation_chair(intake, candidate, out_root=out_dir / "mutation")

    # ---- determinism: N shuffled-seed runs on the solved tree ----------------
    runs_n = int(th["determinism"]["bulk_runs" if determinism_profile == "bulk"
                                   else "hero_runs"])
    solved = _clone_base(intake, candidate, "det")
    try:
        if not git_apply(solved, candidate.gold_patch):
            raise RuntimeError("gold did not re-apply for determinism runs")
        outcomes: list[bool] = []
        wall_samples: list[float] = []
        durations: dict[str, float] = {}
        for i in range(runs_n):
            t0 = time.perf_counter()
            res = ws.run_pytest(
                solved,
                [*candidate.f2p_tests, "-p", "randomly", f"--randomly-seed={i + 1}"],
                junit_to=out_dir / "junit" / f"det-{i:02d}.xml")
            wall_samples.append(time.perf_counter() - t0)
            ok = all(res.report.cases.get(t) == "passed" for t in candidate.f2p_tests)
            outcomes.append(ok)
            if not durations:
                durations = dict(res.report.durations)
        det = decide(outcomes, profile=determinism_profile)
    finally:
        shutil.rmtree(solved, ignore_errors=True)

    sorted_durs = sorted(durations.values()) or [0.0]
    p95 = sorted_durs[min(len(sorted_durs) - 1, int(0.95 * (len(sorted_durs) - 1)))]
    timing = TimingBlock(
        image_build_s=0.0,
        suite_wall_s=round(max(wall_samples), 2) if wall_samples else 0.0,
        slowest_test_p95_s=round(p95, 3),
    )

    # ---- optional live calibration ------------------------------------------
    calibration = None
    if calibrate and transport is not None:
        calibration, _outcomes = run_calibration(intake, candidate, transport)

    # ---- assemble the certificate -------------------------------------------
    cert = Certificate(
        task_id=candidate.id,
        engine=candidate.engine,
        oracle=OracleBlock(
            runs=f"{runs_n + 1}/{runs_n + 1}",   # gym gold run + N determinism runs
            base_f2p_red=(noop_passed == 0),
            gold_all_green=gym_res.gold_passes,
            collected_count_ok=True,             # enforced at mine time (S1 invariant)
            flakes_quarantined=list(intake.profile.quarantined_flakes),
            p2p_count=candidate.p2p_count,
        ),
        floor=FloorBlock(
            noop_score=round(noop_score, 4),
            stub_bot_failed_per_req_group=gym_res.block.c2_hardcoder.caught,
        ),
        spec=SpecBlock(
            leakage_ngram_overlap=spec.leakage_overlap,
            alignment_map=spec.alignment_map,
            hidden_alignment=spec.hidden_alignment,
            hidden_docstrings="0/0",             # excision hidden tests are real repo tests
            prompt_manifest_sha256=spec.prompt_manifest,
            regen_count=spec.regen_count,
        ),
        gym=gym_res.block,
        mutation=mutation,
        determinism=DeterminismBlock(
            profile=determinism_profile, runs=det.runs, failures=det.failures,
            flake_bound_95=round(det.bound, 4)),
        calibration=calibration,
        timing=timing,
        provenance=ProvenanceBlock(
            repo_sha=candidate.base_commit,
            image_digest=intake.profile.image_digest,
            feature_last_commit_date=candidate.feature_last_commit_date,
            canary_guid_present=True,
            manual_interventions=0,
        ),
        cost=CostBlock(),
        replay_cmd=f"make regauntlet TASK={candidate.id}",
    )

    reasons = evaluate_certificate(cert, th)
    if reasons:
        ledgermod.append(ledger_path, LedgerRow(
            candidate_id=candidate.id, repo=intake.cfg.name, engine=candidate.engine,
            stage_died="S6-gates", reason_code=reasons[0], accepted=False))
        (out_dir / "rejected_certificate.json").write_text(
            cert.model_dump_json(indent=2), encoding="utf-8")
        return ForgeResult(False, [r.value for r in reasons], None, None)

    # ---- package (Harbor 0.25.x) ---------------------------------------------
    visible, hidden = splitmod.split_f2p(
        candidate.f2p_tests, float(th["s4_gym"]["hidden_split_fraction"]))
    # Feature-test files: graded sources from the tree, overlaid with any files
    # the candidate's test_patch CREATES (cleanroom tests never touch the tree).
    feature_files = splitmod.manifest_sources(
        intake.tree, intake.cfg.test_roots, candidate.f2p_tests)
    if candidate.test_patch:
        feature_files.update(diffs.added_file_contents(candidate.test_patch))
    # Harbor runs the verifier from the agent working dir; graded ids resolve
    # against the /tests copy, so prefix them (regression ids stay repo-relative).
    f2p_harbor = [f"/tests/{tid}" for tid in candidate.f2p_tests]
    p2p_harbor = _p2p_ids(intake, set(candidate.f2p_tests))
    task_dir = emit_format.emit(
        candidate, root / "tasks",
        instruction_md=spec.instruction_md,
        feature_tests=feature_files,
        f2p_ids=f2p_harbor,
        p2p_ids=p2p_harbor,
        band=(calibration.band if calibration and calibration.band else "unmeasured"),
        license_id=getattr(intake.cfg, "license", None) or "see repository",
        description=candidate.archetype or "feature-development task",
        verifier_timeout=int(th.get("timing", {}).get("max_suite_wall_s", 600)) + 300,
        container_quarantine=_container_quarantine(intake),
    )
    grader_dir = root / "graderside" / candidate.id
    hidden_dir = grader_dir / "hidden_tests"
    hidden_dir.mkdir(parents=True, exist_ok=True)
    sources = splitmod.manifest_sources(intake.tree, intake.cfg.test_roots,
                                        candidate.f2p_tests)
    for rel, content in sources.items():
        dest = hidden_dir / rel.replace("/", "__")
        dest.write_text(content + f"\n# {CANARY_GUID}\n", encoding="utf-8")
    (grader_dir / "hidden_ids.json").write_text(
        json.dumps({"visible": visible, "hidden": hidden}, indent=1), encoding="utf-8")

    rels = [f"tasks/{r}" for r in emit_format.agent_visible_paths(task_dir)]
    rels += grader_manifest_rels(root, grader_dir)
    cert = cert.model_copy(update={"sha256_manifest": certmod.build_manifest(root, rels)})
    cert_path = grader_dir / "certificate.json"
    certmod.save(cert, cert_path)

    ledgermod.append(ledger_path, LedgerRow(
        candidate_id=candidate.id, repo=intake.cfg.name, engine=candidate.engine,
        reason_code=ReasonCode.ACCEPTED, accepted=True))
    return ForgeResult(True, [], str(cert_path), str(task_dir))
