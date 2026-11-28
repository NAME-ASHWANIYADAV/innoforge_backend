"""S0 — hermetic repo intake (Tier-1). WORKING in local-venv mode; the Docker backend
implements the same RepoWorkspace surface on build days 1-2 (docker 28.x confirmed on
this host), adding digest-pinned images, --network=none, and tmpfs scratch.

Per (repo, commit), cached under runs/intake/<name>-<shortsha>/:
  1. ensure tree (clone + checkout pinned commit if config gives url/commit),
  2. venv with test deps only (package never installed; PYTHONPATH imports the tree),
  3. collected-count manifest (pytest --collect-only),
  4. flake census: 3 suite runs with different pytest-randomly seeds; any test that
     fails, errors, skips, or flips across runs is quarantined,
  5. per-test coverage pass (pytest-cov --cov-context=test, C tracer asserted) ->
     function-level CoverageMap (testmap.json),
  6. RepoProfile written to profile.json.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from gauntlet import config as gconfig
from gauntlet.runners.docker_backend import make_workspace
from gauntlet.runners.workspace import RepoConfig, RepoWorkspace, load_repo_config
from gauntlet.s0_intake import covmap
from gauntlet.schemas import RepoProfile

SHUFFLE_SEEDS = (1, 2, 3)


@dataclass(frozen=True)
class IntakeResult:
    profile: RepoProfile
    art_dir: Path
    cfg: RepoConfig
    tree: Path
    workspace: RepoWorkspace


def ensure_tree(cfg: RepoConfig, root: Path) -> tuple[Path, str]:
    tree = Path(cfg.path) if cfg.path else root / "dryrun_repos" / cfg.name
    if not tree.is_absolute():
        tree = root / tree
    if not tree.exists():
        if not cfg.url:
            raise FileNotFoundError(f"repo tree {tree} missing and no url configured")
        subprocess.run(["git", "clone", "--quiet", cfg.url, str(tree)], check=True)
    if cfg.commit:
        subprocess.run(["git", "-C", str(tree), "checkout", "--quiet", cfg.commit], check=True)
    sha = subprocess.run(
        ["git", "-C", str(tree), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    return tree, sha


def run_intake(
    repo_yaml: Path,
    root: Path | None = None,
    reuse: bool = True,
    runner: str | None = None,
) -> IntakeResult:
    root = (root or gconfig.ROOT).resolve()
    cfg = load_repo_config(repo_yaml)
    tree, sha = ensure_tree(cfg, root)
    art_dir = root / "runs" / "intake" / f"{cfg.name}-{sha[:10]}"
    ws = make_workspace(cfg, tree, venv_dir=root / "runs" / "venvs" / cfg.name, runner=runner)
    ws.ensure_venv()

    profile_path = art_dir / "profile.json"
    if reuse and profile_path.is_file() and (art_dir / "testmap.json").is_file():
        profile = RepoProfile.model_validate_json(profile_path.read_text(encoding="utf-8"))
        return IntakeResult(profile, art_dir, cfg, tree, ws)
    art_dir.mkdir(parents=True, exist_ok=True)

    # 3 — collected-count manifest
    collected = ws.collect_count(tree)

    # 4 — flake census across shuffled runs
    outcomes: list[dict[str, str]] = []
    for seed in SHUFFLE_SEEDS:
        res = ws.run_pytest(
            tree,
            ["-p", "randomly", f"--randomly-seed={seed}"],
            junit_to=art_dir / f"suite-seed{seed}.xml",
        )
        outcomes.append(res.report.cases)
    all_ids = sorted(set().union(*[set(o) for o in outcomes]))
    if len(all_ids) < 5:
        # A real suite never collapses to a handful of ids; this is a broken
        # environment (import/collection error), and silently proceeding would
        # hollow out every later stage. Surface the junit's own error.
        raise RuntimeError(
            f"flake census collapsed to {len(all_ids)} test id(s) - the suite "
            f"did not import. Inspect {art_dir / 'suite-seed1.xml'} "
            "(likely missing dist metadata: set install_editable: true, or a "
            "missing test dependency)."
        )
    quarantined = sorted(
        tid for tid in all_ids
        if any(o.get(tid, "missing") != "passed" for o in outcomes)
    )

    # 5 — per-test coverage map (C tracer: COVERAGE_CORE=ctrace is set by the workspace).
    # Skippable for very large parametrized suites (click: 33k tests, where a
    # --cov-context run takes hours): the map feeds only Engine A clustering;
    # the AST function index below still supports the cleanroom digest.
    functions = covmap.build_function_index(tree, cfg.source_roots, cfg.excision_blocklist)
    if cfg.skip_covmap:
        cov_db = art_dir / "coverage.sqlite"          # not produced in this mode
        (art_dir / "testmap.json").write_text("{}", encoding="utf-8")
        covered_funcs = 0
    else:
        cov_file = tree / ".coverage"
        if cov_file.exists():
            cov_file.unlink()
        cov_args: list[str] = ["-p", "no:randomly"]
        for target in ws.detect_cov_targets():
            cov_args += [f"--cov={target}"]
        cov_args += ["--cov-context=test", "--cov-report="]
        ws.run_pytest(tree, cov_args, junit_to=art_dir / "suite-coverage.xml")
        if not cov_file.is_file():
            raise RuntimeError("coverage run produced no .coverage data file")
        cov_db = art_dir / "coverage.sqlite"
        shutil.copy2(cov_file, cov_db)
        cov_file.unlink()
        cmap = covmap.build_map(cov_db, tree, functions)
        (art_dir / "testmap.json").write_text(cmap.to_json(), encoding="utf-8")
        covered_funcs = len(cmap.func_to_tests)
    profile = RepoProfile(
        repo_url=cfg.url or str(tree),
        commit_sha=sha,
        image_digest=getattr(ws, "image_digest", None),  # set by the Docker runner
        test_count=collected,
        quarantined_flakes=quarantined,
        coverage_db_path=str(cov_db),
        depgraph_path=str(art_dir / "testmap.json"),
        low_yield=(collected < 200 or covered_funcs < 20),
    )
    profile_path.write_text(profile.model_dump_json(indent=2) + "\n", encoding="utf-8")
    (art_dir / "intake_summary.json").write_text(json.dumps({
        "collected": collected,
        "quarantined": len(quarantined),
        "functions_indexed": len(functions),
        "functions_covered": covered_funcs,
        "tests_with_footprint": 0 if cfg.skip_covmap else len(cmap.test_to_funcs),
    }, indent=2), encoding="utf-8")
    return IntakeResult(profile, art_dir, cfg, tree, ws)
