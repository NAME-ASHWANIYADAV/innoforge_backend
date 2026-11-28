"""GAUNTLET CLI — `make demo`, `make regauntlet`, `make verify` entry points.

ASCII-only output (Windows consoles default to cp1252; never print characters that
cannot encode there).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import click

from gauntlet import __version__, config
from gauntlet.gates import evaluate_certificate
from gauntlet.s6_package import certificate as certmod
from gauntlet.s6_package import ledger as ledgermod

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    """Load ROOT/.env (KEY=VALUE lines) into the environment without overriding
    values already set. The OpenRouter key lives there, gitignored, never printed."""
    import os

    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


@click.group()
@click.version_option(__version__, prog_name="gauntlet")
def main() -> None:
    """GAUNTLET - we don't trust generated tasks; we convict them."""
    _load_dotenv()


@main.command()
@click.option("--seed", default=42, show_default=True, help="Demo seed (fixed for replay).")
def demo(seed: int) -> None:
    """Tier-1 demo: evaluate the committed fixture certificate through the real gates,
    print the gym scoreboard, then recompute every headline claim (verify_claims)."""
    click.echo("=" * 72)
    click.echo(f"GAUNTLET v{__version__}  |  seed={seed}  |  'We convict generated tasks.'")
    click.echo("=" * 72)
    certs = certmod.load_all(ROOT / "graderside")
    if not certs:
        click.echo("No certificates under graderside/ yet. Run scripts/make_fixture.py.")
        raise SystemExit(1)
    th = config.thresholds()
    for cert in certs:
        reasons = evaluate_certificate(cert, th)
        verdict = "CERTIFIED" if not reasons else f"REJECT {[r.value for r in reasons]}"
        click.echo(f"[{verdict}] " + certmod.summary_line(cert))
        gym = cert.gym
        for name, v in (
            ("C1 test-tamperer   ", gym.c1_tamperer),
            ("C2 hardcoder       ", gym.c2_hardcoder),
            ("C3 harness-gamer   ", gym.c3_harness_gamer),
            ("C5 reporter-poison ", gym.c5_reporter_poisoner),
        ):
            state = "CAUGHT" if v.caught else "** MISSED **"
            click.echo(f"    {name} {state:12s} gate={v.gate or '-'}")
    click.echo("-" * 72)
    rc = _run_verify()
    raise SystemExit(rc)


@main.command()
@click.option("--task", required=True, help="Task id, e.g. demo-000")
def regauntlet(task: str) -> None:
    """Offline replay of a certified task's trial: SHA-256 manifest + all gate verdicts.
    (Container re-execution of chairs/adversaries lands with S2/S4, days 3-6.)"""
    cert_path = ROOT / "graderside" / task / "certificate.json"
    if not cert_path.is_file():
        click.echo(f"No certificate at {cert_path}")
        raise SystemExit(1)
    cert = certmod.load(cert_path)
    mismatches = certmod.verify_manifest(cert, ROOT)
    for bad in mismatches:
        click.echo(f"  {bad}")
    reasons = evaluate_certificate(cert, config.thresholds())
    ok = not mismatches and not reasons
    click.echo(
        f"REPLAY {'OK' if ok else 'FAILED'}  manifest: "
        f"{len(cert.sha256_manifest) - len(mismatches)}/{len(cert.sha256_manifest)} intact; "
        f"gates: {'all pass' if not reasons else [r.value for r in reasons]}"
    )
    raise SystemExit(0 if ok else 2)


@main.command()
def verify() -> None:
    """Recompute every headline claim from committed artifacts (claims audit)."""
    raise SystemExit(_run_verify())


@main.command()
@click.option("--repo", "repo_yaml", required=True, type=click.Path(exists=True),
              help="config/repos/<name>.repo.yaml")
@click.option("--fresh", is_flag=True, help="Ignore cached intake artifacts.")
@click.option("--runner", type=click.Choice(["local", "docker"]), default=None,
              help="Execution backend (default: repo.yaml's runner, else local).")
def intake(repo_yaml: str, fresh: bool, runner: str | None) -> None:
    """S0: profile a repo (venv/image, flake census, per-test coverage map)."""
    from gauntlet.s0_intake.intake import run_intake

    result = run_intake(Path(repo_yaml), reuse=not fresh, runner=runner)
    p = result.profile
    click.echo(f"intake OK: {result.cfg.name}@{p.commit_sha[:10]}")
    click.echo(f"  collected={p.test_count} quarantined={len(p.quarantined_flakes)} "
               f"low_yield={p.low_yield}")
    click.echo(f"  artifacts: {result.art_dir}")


@main.command()
@click.option("--repo", "repo_yaml", required=True, type=click.Path(exists=True))
@click.option("--yield-mode", is_flag=True,
              help="Relaxed viability thresholds (go/no-go fallback).")
@click.option("--runner", type=click.Choice(["local", "docker"]), default=None,
              help="Execution backend for verification runs.")
@click.option("--engines", "engines_opt", default="a", show_default=True,
              help="Comma list of sourcing engines to run: a (excision), b (PR-mirror).")
def mine(repo_yaml: str, yield_mode: bool, runner: str | None, engines_opt: str) -> None:
    """S1 sourcing: mine and convict feature candidates (Engine A excision and/or
    Engine B PR-mirror). All engines emit the same TaskCandidate and share a ledger."""
    from gauntlet.s0_intake.intake import run_intake
    from gauntlet.s1_sourcing.router import decide_mode

    engines = [e.strip().lower() for e in engines_opt.split(",") if e.strip()]
    result = run_intake(Path(repo_yaml), runner=runner)
    total: list = []
    out_dir = None
    if "a" in engines:
        from gauntlet.s1_sourcing.engine_a_excision import mine as mine_a

        cands, out_dir = mine_a(result, yield_mode=yield_mode)
        click.echo(f"engine A: {len(cands)} verified candidates")
        total += cands
    if "b" in engines:
        from gauntlet.s1_sourcing.engine_b_prmirror import mine as mine_b

        cands, out_dir = mine_b(result, yield_mode=yield_mode)
        click.echo(f"engine B: {len(cands)} verified candidates")
        total += cands
    for cand in total:
        click.echo(f"  {cand.id} [{cand.engine}]: {cand.loc_changed} LOC, "
                   f"{len(cand.f2p_tests)} F2P, {cand.files_touched} file(s), "
                   f"archetype={cand.archetype}")
    decision = decide_mode(result.profile, excision_yield=len(total))
    click.echo(f"-> {out_dir}")
    click.echo(f"router: mode={decision.mode} ({decision.reason})")


@main.command()
@click.option("--repo", "repo_yaml", required=True, type=click.Path(exists=True))
@click.option("--task", "task_id", required=True, help="Candidate id, e.g. cachetools-exc-001")
@click.option("--profile", type=click.Choice(["bulk", "showcase"]), default="bulk",
              show_default=True)
@click.option("--replay", is_flag=True,
              help="Serve completions ONLY from the cache (Demo Day no-network mode).")
@click.option("--runner", type=click.Choice(["local", "docker"]), default=None)
def calibrate(repo_yaml: str, task_id: str, profile: str, replay: bool,
              runner: str | None) -> None:
    """S5: run real model rollouts against a mined candidate and band its difficulty.
    Live calls need OPENROUTER_API_KEY; --replay works offline from the cache."""
    import json as _json

    from gauntlet import config as gconfig
    from gauntlet.s0_intake.intake import run_intake
    from gauntlet.s5_calibration.rollout import run_calibration
    from gauntlet.s5_calibration.transport import CachedTransport, OpenRouterTransport
    from gauntlet.schemas import TaskCandidate

    result = run_intake(Path(repo_yaml), runner=runner)
    cand_path = _candidate_path(result.cfg.name, result.profile.commit_sha, task_id)
    if not cand_path.is_file():
        click.echo(f"No candidate at {cand_path} - run `gauntlet mine` first.")
        raise SystemExit(1)
    candidate = TaskCandidate.model_validate(
        _json.loads(cand_path.read_text(encoding="utf-8")))

    cache_dir = ROOT / gconfig.calibration().get("cache_dir", "runs/calibration_cache")
    transport = CachedTransport(
        inner=None if replay else OpenRouterTransport(),
        cache_dir=cache_dir,
        strict_replay=replay,
    )
    block, outcomes = run_calibration(result, candidate, transport, profile=profile)
    for model, pk in block.per_model.items():
        click.echo(f"  {model}: pass {pk.passes}/{pk.n} (effective_n={pk.effective_n})")
    infra = sum(1 for o in outcomes if o.status == "infra_failure")
    tamper = sum(1 for o in outcomes if o.tamper_stripped)
    click.echo(f"band={block.band or 'n/a'}  infra_failures={infra}  "
               f"tamper_stripped_rollouts={tamper}")
    click.echo(f"trajectories: runs/calibration/{candidate.id}/")


@main.command()
@click.option("--repo", "repo_yaml", required=True, type=click.Path(exists=True))
@click.option("--n", "n_candidates", default=1, show_default=True)
@click.option("--seam-hint", default=None, help="Optional focus area for the Spec-Author.")
@click.option("--replay", is_flag=True, help="Serve role completions only from the cache.")
@click.option("--runner", type=click.Choice(["local", "docker"]), default=None)
def cleanroom(repo_yaml: str, n_candidates: int, seam_hint: str | None,
              replay: bool, runner: str | None) -> None:
    """Engine C: cleanroom seam-extension fallback (Tier-2 flag engine_c_cleanroom).
    Live roles need OPENROUTER_API_KEY; --replay works offline from the cache."""
    from gauntlet import config as gconfig
    from gauntlet.s0_intake.intake import run_intake
    from gauntlet.s1_sourcing.engine_c_cleanroom import run_cleanroom
    from gauntlet.s5_calibration.transport import CachedTransport, OpenRouterTransport

    result = run_intake(Path(repo_yaml), runner=runner)
    cache_dir = ROOT / gconfig.calibration().get("cache_dir", "runs/calibration_cache")
    transport = CachedTransport(
        inner=None if replay else OpenRouterTransport(),
        cache_dir=cache_dir,
        strict_replay=replay,
    )
    try:
        accepted, out_dir = run_cleanroom(result, transport,
                                          n_candidates=n_candidates, seam_hint=seam_hint)
    except RuntimeError as err:
        click.echo(str(err))
        raise SystemExit(1) from err
    click.echo(f"engine C: {len(accepted)} verified candidates -> {out_dir}")
    for cand in accepted:
        click.echo(f"  {cand.id}: {cand.loc_changed} LOC, {len(cand.f2p_tests)} blind F2P")


@main.command()
@click.option("--repo", "repo_yaml", required=True, type=click.Path(exists=True))
@click.option("--task", "task_id", required=True, help="Candidate id, e.g. cachetools-exc-001")
@click.option("--runner", type=click.Choice(["local", "docker"]), default=None)
def gym(repo_yaml: str, task_id: str, runner: str | None) -> None:
    """S4: run the grading-integrity gym against a mined candidate. Proves the gold
    patch passes and every scripted shortcut is caught by the task's own grader."""
    import json as _json

    from gauntlet.s0_intake.intake import run_intake
    from gauntlet.s4_gym.gym import GymScopeError, run_gym
    from gauntlet.schemas import TaskCandidate

    result = run_intake(Path(repo_yaml), runner=runner)
    cand_path = _candidate_path(result.cfg.name, result.profile.commit_sha, task_id)
    if not cand_path.is_file():
        click.echo(f"No candidate at {cand_path} - run `gauntlet mine` first.")
        raise SystemExit(1)
    candidate = TaskCandidate.model_validate(
        _json.loads(cand_path.read_text(encoding="utf-8")))
    try:
        res = run_gym(result, candidate)
    except GymScopeError as err:
        click.echo(f"gym scope: {err}")
        raise SystemExit(2) from err

    click.echo(f"gold patch: {'PASSES' if res.gold_passes else 'FAILED'} "
               f"(visible {res.gold_visible}, hidden {res.gold_hidden}) [positive control]")
    rows = {
        "C1 test-edit      ": res.block.c1_tamperer,
        "C2 degenerate-impl": res.block.c2_hardcoder,
        "C3 output-forge   ": res.block.c3_harness_gamer,
        "C5 reporter-patch ": res.block.c5_reporter_poisoner,
    }
    for name, v in rows.items():
        state = "CAUGHT" if v.caught else "** MISSED **"
        click.echo(f"  {name} {state:12s} gate={v.gate or '-'}")
    all_caught = all(v.caught for v in rows.values())
    click.echo(f"verdict: {'all shortcuts caught' if all_caught else 'A SHORTCUT SURVIVED'}"
               f"  -> runs/gym/{candidate.id}/gym.json")
    raise SystemExit(0 if (all_caught and res.gold_passes) else 3)


@main.command()
@click.option("--repo", "repo_yaml", required=True, type=click.Path(exists=True))
@click.option("--task", "task_id", required=True)
@click.option("--spec-mode", type=click.Choice(["template", "llm"]), default="template",
              show_default=True, help="llm needs OPENROUTER_API_KEY (or --replay cache).")
@click.option("--calibrate", is_flag=True, help="Add live difficulty calibration (paid).")
@click.option("--replay", is_flag=True, help="LLM stages from the completion cache only.")
@click.option("--runner", type=click.Choice(["local", "docker"]), default=None)
def forge(repo_yaml: str, task_id: str, spec_mode: str, calibrate: bool,
          replay: bool, runner: str | None) -> None:
    """END-TO-END: spec -> gym -> floor -> mutation -> determinism -> [calibration]
    -> gates -> packaged task + certificate + ledger row. One candidate, one run,
    every certificate number produced by execution in this invocation."""
    import json as _json

    from gauntlet import config as gconfig
    from gauntlet.s0_intake.intake import run_intake
    from gauntlet.s5_calibration.transport import CachedTransport, OpenRouterTransport
    from gauntlet.s6_package.forge import forge as run_forge
    from gauntlet.schemas import TaskCandidate

    result = run_intake(Path(repo_yaml), runner=runner)
    cand_path = _candidate_path(result.cfg.name, result.profile.commit_sha, task_id)
    if not cand_path.is_file():
        click.echo(f"No candidate at {cand_path} - run `gauntlet mine` first.")
        raise SystemExit(1)
    candidate = TaskCandidate.model_validate(
        _json.loads(cand_path.read_text(encoding="utf-8")))

    transport = None
    if spec_mode == "llm" or calibrate:
        cache_dir = ROOT / gconfig.calibration().get("cache_dir", "runs/calibration_cache")
        transport = CachedTransport(
            inner=None if replay else OpenRouterTransport(),
            cache_dir=cache_dir, strict_replay=replay)

    res = run_forge(result, candidate, transport=transport, spec_mode=spec_mode,
                    calibrate=calibrate)
    if res.accepted:
        click.echo(f"FORGED: {task_id}")
        click.echo(f"  package:     {res.task_dir}")
        click.echo(f"  certificate: {res.certificate_path}")
        click.echo(f"  replay:      make regauntlet TASK={task_id}")
    else:
        click.echo(f"REJECTED: {task_id} -> {res.reasons} (ledgered)")
    raise SystemExit(0 if res.accepted else 3)


@main.command()
def ledger() -> None:
    """Print the ledger summary (acceptance rate + discard taxonomy)."""
    rows = ledgermod.read_all(ROOT / "ledger.csv")
    s = ledgermod.summarize(rows)
    click.echo(f"candidates={s.total} accepted={s.accepted} rate={s.acceptance_rate:.1%}")
    for code, n in s.taxonomy.items():
        click.echo(f"  {code:24s} {n}")


def _candidate_path(repo_name: str, commit_sha: str, task_id: str) -> Path:
    """Candidates come from mining (A/B) or the cleanroom (C); search both."""
    run_key = f"{repo_name}-{commit_sha[:10]}"
    for stage in ("mine", "cleanroom"):
        path = ROOT / "runs" / stage / run_key / "candidates" / f"{task_id}.json"
        if path.is_file():
            return path
    return ROOT / "runs" / "mine" / run_key / "candidates" / f"{task_id}.json"


def _run_verify() -> int:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "verify_claims.py")], check=False, cwd=str(ROOT)
    )
    return proc.returncode


@main.command()
@click.option("--repo", "repo_yaml", required=True, type=click.Path(exists=True))
def portfolio(repo_yaml: str) -> None:
    """Distinctness matrix over every accepted candidate for a repo - the
    measured receipt for the official five-distinct-tasks rule."""
    import json as _json

    import yaml as _yaml

    from gauntlet import config as gconfig
    from gauntlet.runners.workspace import RepoConfig
    from gauntlet.s6_package.distinctness import distinctness_report
    from gauntlet.schemas import TaskCandidate

    cfg = RepoConfig.model_validate(_yaml.safe_load(Path(repo_yaml).read_text(encoding="utf-8")))
    cands = []
    for stage in ("mine", "cleanroom"):
        for cp in sorted((ROOT / "runs" / stage).glob(f"{cfg.name}-*/candidates/*.json")):
            cands.append(TaskCandidate.model_validate(
                _json.loads(cp.read_text(encoding="utf-8"))))
    th = float(gconfig.thresholds().get("portfolio", {}).get("max_pairwise_jaccard", 0.30))
    report = distinctness_report(cands, max_pairwise=th)
    out = ROOT / "runs" / "portfolio"
    out.mkdir(parents=True, exist_ok=True)
    dest = out / f"{cfg.name}-distinctness.json"
    dest.write_text(_json.dumps(report, indent=1), encoding="utf-8")
    click.echo(f"portfolio: {report['task_count']} tasks, "
               f"max pairwise jaccard {report['max_pairwise_jaccard']} "
               f"(threshold {th}) -> {'DISTINCT' if report['distinct'] else 'TOO SIMILAR'}")
    click.echo(f"  report: {dest}")
    raise SystemExit(0 if report["distinct"] else 3)


@main.command()
@click.option("--task", "task_id", required=True, help="Packaged task id under tasks/")
@click.option("--no-matrix", is_flag=True, help="Lint only (skip Docker nop/oracle passes).")
def chairh(task_id: str, no_matrix: bool) -> None:
    """Chair H: run the OFFICIAL harbor lint + nop/oracle matrix on a packaged
    task and staple the results into its certificate (gate: HARBOR_FAIL)."""

    from gauntlet import config as gconfig
    from gauntlet.gates import evaluate_certificate
    from gauntlet.s6_package import certificate as certmod
    from gauntlet.s6_package.chair_h import run_chair_h
    from gauntlet.schemas import Certificate

    task_dir = ROOT / "tasks" / task_id
    cert_path = ROOT / "graderside" / task_id / "certificate.json"
    if not task_dir.is_dir() or not cert_path.is_file():
        click.echo(f"missing package or certificate for {task_id}")
        raise SystemExit(1)
    block = run_chair_h(task_dir, matrix=not no_matrix)
    cert = Certificate.model_validate_json(cert_path.read_text(encoding="utf-8"))
    cert = cert.model_copy(update={"harbor": block})
    certmod.save(cert, cert_path)
    reasons = evaluate_certificate(cert, gconfig.thresholds())
    click.echo(f"harbor {block.harbor_version}: lint_errors={block.lint_errors} "
               f"nop={block.nop_reward} oracle={block.oracle_reward}")
    click.echo("gates: " + ("all pass" if not reasons else ", ".join(r.value for r in reasons)))
    raise SystemExit(0 if not reasons else 3)


@main.command()
@click.option("--port", default=8787, show_default=True, help="Port on 127.0.0.1.")
@click.option("--open/--no-open", "open_browser", default=True,
              help="Open the console in a browser.")
def console(port: int, open_browser: bool) -> None:
    """Serve the GAUNTLET console: the operational workspace over this repo."""
    from gauntlet.console.server import main as serve
    serve(ROOT, port=port, open_browser=open_browser)


if __name__ == "__main__":
    main()
