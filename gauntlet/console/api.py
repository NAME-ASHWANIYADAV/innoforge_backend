"""Read-side of the console: pure functions, repo artifacts in, JSON-safe dicts out.

Every number the UI shows is read from an artifact produced by execution
(claims.yaml, certificates, ledger, run outputs) - nothing is invented here.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

import yaml

from gauntlet import __version__
from gauntlet.config import thresholds
from gauntlet.console.jobs import TASK_ID_RE, repo_choices
from gauntlet.gates import evaluate_certificate
from gauntlet.schemas import Certificate

TAGLINE = "We don't trust generated tasks; we convict them."

# Stage stepper derived from certificate blocks (name, certificate attribute).
STAGES = [
    ("S0 Intake", "provenance"),
    ("S1 Sourcing", "engine"),
    ("S2 Floor", "floor"),
    ("S3 Spec", "spec"),
    ("S4 Gym + Mutation", "gym"),
    ("S5 Calibration", "calibration"),
    ("S6 Package", "sha256_manifest"),
]

_VIEWER_FILES = {
    "instruction.md": "markdown",
    "task.toml": "toml",
    "solution/patch.diff": "diff",
    "environment/Dockerfile": "docker",
    "tests/VISIBLE_TEST_IDS.txt": "text",
    "certificate.json": "json",
    "hidden_ids.json": "json",
}


def _ledger_rows(root: Path) -> list[dict[str, str]]:
    path = root / "ledger.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _load_certificate(root: Path, task_id: str) -> Certificate | None:
    path = root / "graderside" / task_id / "certificate.json"
    if not path.exists():
        return None
    return Certificate.model_validate_json(path.read_text(encoding="utf-8"))


def _certified_ids(root: Path) -> list[str]:
    base = root / "graderside"
    if not base.is_dir():
        return []
    return sorted(p.parent.name for p in base.glob("*/certificate.json"))


def _claims_dict(root: Path) -> dict[str, Any]:
    path = root / "claims.yaml"
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def overview(root: Path) -> dict[str, Any]:
    rows = _ledger_rows(root)
    funnel: dict[str, int] = {}
    for r in rows:
        code = r.get("reason_code") or "UNKNOWN"
        funnel[code] = funnel.get(code, 0) + 1
    certified = []
    for tid in _certified_ids(root):
        cert = _load_certificate(root, tid)
        if cert is None:
            continue
        certified.append({
            "id": tid,
            "engine": cert.engine,
            "band": cert.calibration.band if cert.calibration else None,
            "p2p": cert.oracle.p2p_count,
            "mutation_rate": cert.mutation.rate if cert.mutation else None,
            "created_at": cert.created_at,
        })
    return {
        "version": __version__,
        "tagline": TAGLINE,
        "stats": _claims_dict(root),
        "repos": [{"name": n, "path": p} for n, p in repo_choices(root).items()],
        "funnel": [{"code": c, "count": n}
                   for c, n in sorted(funnel.items(), key=lambda kv: -kv[1])],
        "certified": certified,
        "recent": rows[-12:][::-1],
    }


def pipeline(root: Path) -> dict[str, Any]:
    rows = _ledger_rows(root)
    certified_ids = set(_certified_ids(root))
    rejected = []
    seen: dict[str, dict] = {}
    for r in rows:
        cid = r.get("candidate_id", "")
        seen[cid] = r  # last ledger row wins per candidate
    for cid, r in seen.items():
        if cid in certified_ids or r.get("accepted") == "1":
            continue  # certified queue, or a conviction that later certified
        rejected.append({
            "id": cid,
            "repo": r.get("repo", ""),
            "engine": r.get("engine", ""),
            "reason": r.get("reason_code", ""),
            "created_at": r.get("created_at", ""),
        })
    # Verified-but-unforged candidates live in the mine run artifacts, not the
    # ledger (the ledger records conviction fates; forging writes its row).
    #
    # A mined candidate file is written when sourcing produces the candidate and
    # is never deleted, so it outlives a later rejection. The ledger is the
    # authority on fate: if a gate rejected this id, it is NOT an open
    # candidate. Without this the same id appears in two queues at once with
    # contradictory verdicts, and every total counts it twice.
    rejected_ids = {r["id"] for r in rejected}
    candidates = []
    for cand_path in sorted((root / "runs" / "mine").glob("*/candidates/*.json")):
        try:
            c = json.loads(cand_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        cid = str(c.get("id", ""))
        if not cid or cid in certified_ids or cid in rejected_ids:
            continue
        f2p = c.get("f2p_tests") or []
        candidates.append({
            "id": cid,
            "engine": c.get("engine", ""),
            "loc": c.get("loc_changed"),
            "f2p": len(f2p) if isinstance(f2p, list) else f2p,
            "p2p": c.get("p2p_count"),
        })
    certified = []
    for tid in sorted(certified_ids):
        cert = _load_certificate(root, tid)
        if cert is None:
            continue
        reasons = evaluate_certificate(cert, thresholds())
        certified.append({
            "id": tid,
            "engine": cert.engine,
            "band": cert.calibration.band if cert.calibration else None,
            "p2p": cert.oracle.p2p_count,
            "gates_clean": not reasons,
            "reasons": [str(r) for r in reasons],
            "created_at": cert.created_at,
        })
    return {"queues": {"candidates": candidates, "certified": certified,
                       "rejected": rejected}}


def _gate_table(cert: Certificate) -> list[dict[str, Any]]:
    th = thresholds()
    s2 = th.get("s2_chairs", {})
    s4 = th.get("s4_gym", {})
    det = th.get("determinism", {})
    tim = th.get("timing", {})
    gates: list[dict[str, Any]] = []

    def add(name: str, value: Any, threshold: str, passed: bool, note: str = ""):
        gates.append({"name": name, "value": value, "threshold": threshold,
                      "passed": bool(passed), "note": note})

    o = cert.oracle
    runs_ok = o.base_f2p_red and o.gold_all_green and o.collected_count_ok
    add("oracle_runs", o.runs, "base red · gold green · counts match", runs_ok)
    add("noop_floor", cert.floor.noop_score, "== 0.0", cert.floor.noop_score == 0.0)
    add("stub_bot", cert.floor.stub_bot_failed_per_req_group, "fails per req group",
        bool(cert.floor.stub_bot_failed_per_req_group))
    add("p2p_floor", o.p2p_count, f">= {s2.get('min_p2p_tests', 15)}",
        o.p2p_count >= int(s2.get("min_p2p_tests", 15)))
    if cert.spec:
        add("spec_leakage", cert.spec.leakage_ngram_overlap, "== 0",
            cert.spec.leakage_ngram_overlap == 0)
        vis = cert.spec.alignment_map or "0/0"
        hid = cert.spec.hidden_alignment or "0/0"
        aligned = all(a.split("/")[0] == a.split("/")[1] for a in (vis, hid))
        add("spec_alignment", f"{vis} · {hid}", "all requirements mapped", aligned)
    if cert.gym:
        probes = {k: v for k, v in cert.gym.model_dump().items() if isinstance(v, dict)}
        caught = sum(1 for v in probes.values() if v.get("caught"))
        add("gym_probes", f"{caught}/{len(probes)}", "all probes caught",
            caught == len(probes), note=", ".join(sorted(probes)))
    if cert.mutation:
        m = cert.mutation
        advisory = m.denominator_method != "executable"
        add("mutation_kill", m.rate, f">= {s4.get('mutation_min_kill', 0.6)}",
            m.rate >= float(s4.get("mutation_min_kill", 0.6)) and not advisory,
            note="advisory denominator" if advisory else f"{m.killed}/{m.nonequiv} killed")
    d = cert.determinism
    bound = float(det.get("max_flake_bound_bulk", 0.10))
    add("determinism", f"{d.runs - d.failures}/{d.runs}",
        f"0 failures · bound <= {bound}", d.failures == 0 and d.flake_bound_95 <= bound)
    if cert.timing:
        t = cert.timing
        add("timing_fairness", f"wall {t.suite_wall_s}s · p95 {t.slowest_test_p95_s}s",
            f"wall <= {tim.get('max_suite_wall_s', 600)}s · p95 <= {tim.get('max_test_p95_s', 30)}s",
            t.suite_wall_s <= float(tim.get("max_suite_wall_s", 600))
            and t.slowest_test_p95_s <= float(tim.get("max_test_p95_s", 30)))
    if cert.calibration:
        add("calibration_band", cert.calibration.band or "-", "measured (2-70% target)",
            cert.calibration.band is not None,
            note=f"{len(cert.calibration.rollout_reviews)} rollouts flagged for review")
    add("manual_interventions", cert.provenance.manual_interventions, "== 0 (measured)",
        cert.provenance.manual_interventions == 0)
    if cert.harbor is not None:
        hb = cert.harbor
        hb_ok = ((hb.lint_errors in (None, 0)) and hb.check_passed is not False
                 and (hb.nop_reward is None or abs(hb.nop_reward) < 1e-6)
                 and (hb.oracle_reward is None or abs(hb.oracle_reward - 1.0) < 1e-6))
        add("harbor_matrix",
            f"nop={hb.nop_reward} oracle={hb.oracle_reward} lint={hb.lint_errors}",
            "official harbor 0.25.x: nop==0.0, oracle==1.0, lint clean", hb_ok,
            note=f"harbor {hb.harbor_version}")
    return gates


def _stage_states(cert: Certificate) -> list[dict[str, str]]:
    out = []
    for label, attr in STAGES:
        val = getattr(cert, attr, None)
        state = "done" if val not in (None, {}, []) else "skipped"
        out.append({"label": label, "state": state})
    return out


def task_detail(root: Path, task_id: str) -> dict[str, Any]:
    if not TASK_ID_RE.match(task_id):
        raise ValueError("invalid task id")
    cert = _load_certificate(root, task_id)
    if cert is None:
        raise KeyError(task_id)
    reasons = evaluate_certificate(cert, thresholds())
    files = [name for name in _VIEWER_FILES
             if (root / "tasks" / task_id / name).exists()
             or (root / "graderside" / task_id / name).exists()]
    hidden_dir = root / "graderside" / task_id / "hidden_tests"
    hidden = [f"hidden_tests/{p.name}" for p in sorted(hidden_dir.glob("*.py"))] \
        if hidden_dir.is_dir() else []
    return {
        "id": task_id,
        "certificate": json.loads(cert.model_dump_json()),
        "verdict": "CERTIFIED" if not reasons else "REJECTED",
        "reasons": [str(r) for r in reasons],
        "gates": _gate_table(cert),
        "stages": _stage_states(cert),
        "files": files + hidden,
        "replay_cmd": cert.replay_cmd,
    }


def task_file(root: Path, task_id: str, name: str) -> dict[str, Any]:
    if not TASK_ID_RE.match(task_id):
        raise ValueError("invalid task id")
    kind = _VIEWER_FILES.get(name)
    if kind is None and name.startswith("hidden_tests/") and name.endswith(".py") \
            and "/" not in name[len("hidden_tests/"):]:
        kind = "python"
    if kind is None:
        raise ValueError("file not in viewer whitelist")
    for base in (root / "tasks" / task_id, root / "graderside" / task_id):
        candidate = (base / name).resolve()
        if not candidate.is_relative_to(base.resolve()):
            raise ValueError("path escapes task directory")
        if candidate.exists():
            return {"name": name, "kind": kind,
                    "content": candidate.read_text(encoding="utf-8", errors="replace")}
    raise KeyError(name)


def claims(root: Path) -> dict[str, Any]:
    """Each claim beside its recomputation from artifacts — the audit itself.

    `verify_claims.recompute` is the same pure function the CLI audit uses, so
    the console shows the real verdict rather than a second implementation of
    it. A claim with no recomputation is reported honestly as unaudited.
    """
    data = _claims_dict(root)
    try:
        import verify_claims
        actual = verify_claims.recompute(root)
        tol = verify_claims.FLOAT_TOL
    except Exception:  # noqa: BLE001 - the page must render without the audit
        actual, tol = {}, 0.005

    def verdict(key: str, claimed: Any) -> tuple[str, Any]:
        if key not in actual:
            return "unaudited", None
        got = actual[key]
        if isinstance(claimed, (int, float)) and isinstance(got, (int, float)):
            return ("match" if abs(float(claimed) - float(got)) <= tol
                    else "mismatch"), got
        return ("match" if str(claimed) == str(got) else "mismatch"), got

    rows = []
    for k in sorted(data):
        status, got = verdict(k, data[k])
        rows.append({"name": k, "value": data[k],
                     "recomputed": got, "status": status})
    for k in sorted(set(actual) - set(data)):
        rows.append({"name": k, "value": None,
                     "recomputed": actual[k], "status": "unclaimed"})
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return {"rows": rows, "summary": counts, "audited": bool(actual),
            "source": "claims.yaml", "recomputed_from": "ledger.csv + graderside/*/certificate.json",
            "verify_cmd": "python verify_claims.py"}


# ---------------------------------------------------------------------------
# Evidence drill-down: the raw per-stage artifacts behind the certificate.
# ---------------------------------------------------------------------------

def _first_existing(*paths: Path) -> Path | None:
    for p in paths:
        if p.exists():
            return p
    return None


def _load_json(path: Path | None) -> Any:
    if path is None:
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


TRAJ_NAME_RE = re.compile(r"^[A-Za-z0-9._=-]+\.json$")


def task_evidence(root: Path, task_id: str) -> dict[str, Any]:
    """Every number on the certificate, traced to its raw artifact."""
    if not TASK_ID_RE.match(task_id):
        raise ValueError("invalid task id")
    if _load_certificate(root, task_id) is None:
        raise KeyError(task_id)
    forge = root / "runs" / "forge" / task_id

    gym = _load_json(_first_existing(
        forge / "gym" / task_id / "gym.json",
        root / "runs" / "gym" / task_id / "gym.json"))
    probes = None
    if isinstance(gym, dict):
        probes = [{"name": k, **v} for k, v in gym.items() if isinstance(v, dict)]

    mutation = _load_json(_first_existing(
        forge / "mutation" / task_id / "mutation.json",
        root / "runs" / "mutation" / task_id / "mutation.json"))

    determinism = []
    junit_dir = forge / "junit"
    if junit_dir.is_dir():
        from gauntlet.runners.junit import parse_junit
        for det in sorted(junit_dir.glob("det-*.xml")):
            try:
                rep = parse_junit(det)
            except Exception:  # noqa: BLE001 - one bad file must not hide the rest
                determinism.append({"run": det.stem, "parse_error": True})
                continue
            determinism.append({"run": det.stem, "collected": rep.collected,
                                "passed": rep.passed, "failed": rep.failed,
                                "errors": rep.errors, "skipped": rep.skipped,
                                "clean": rep.clean_pass})

    rollouts = []
    cal_dir = root / "runs" / "calibration" / task_id
    if cal_dir.is_dir():
        for p in sorted(cal_dir.glob("*.json")):
            if p.name == "calibration.json":
                continue
            t = _load_json(p)
            if not isinstance(t, dict):
                continue
            rollouts.append({
                "file": p.name,
                "model": t.get("model"),
                "temperature": t.get("temperature"),
                "sample_idx": t.get("sample_idx"),
                "status": t.get("status"),
                "f2p_passed": t.get("f2p_passed"),
                "f2p_total": t.get("f2p_total"),
                "p2p_clean": t.get("p2p_clean"),
                "cached": t.get("completion_cached"),
                "completion_chars": len(t.get("completion_text") or ""),
            })

    req_map = _load_json(forge / "spec" / task_id / "req_map.json")
    history = [r for r in _ledger_rows(root) if r.get("candidate_id") == task_id]

    return {"id": task_id, "probes": probes, "mutation": mutation,
            "determinism": determinism, "rollouts": rollouts,
            "req_map": req_map, "history": history}


def rollout_transcript(root: Path, task_id: str, name: str) -> dict[str, Any]:
    """One rollout's full record, completion text included."""
    if not TASK_ID_RE.match(task_id):
        raise ValueError("invalid task id")
    if not TRAJ_NAME_RE.match(name) or name == "calibration.json":
        raise ValueError("invalid trajectory name")
    path = (root / "runs" / "calibration" / task_id / name).resolve()
    base = (root / "runs" / "calibration" / task_id).resolve()
    if not path.is_relative_to(base):
        raise ValueError("path escapes trajectory directory")
    data = _load_json(path)
    if data is None:
        raise KeyError(name)
    return data


def budgets(root: Path) -> dict[str, Any]:
    """Configured ceilings beside measured spend - the honesty meters."""
    from gauntlet import config as gconfig
    mdl = gconfig.models()
    budget = dict(mdl.get("budget") or {})
    certs = [_load_certificate(root, t) for t in _certified_ids(root)]
    llm_spend = sum(c.cost.llm_usd for c in certs if c)
    total_spend = sum(c.cost.total_usd for c in certs if c)
    ledger_cost = 0.0
    for r in _ledger_rows(root):
        try:
            ledger_cost += float(r.get("cost_usd") or 0)
        except ValueError:
            pass
    cache_dir = root / "runs" / "calibration_cache"
    cached = len(list(cache_dir.glob("*.json"))) if cache_dir.is_dir() else 0
    return {
        "ceilings": budget,
        "target_models": mdl.get("target_models") or [],
        "cleanroom_model": mdl.get("cleanroom_model"),
        "measured": {
            "llm_usd_certified": round(llm_spend, 4),
            "total_usd_certified": round(total_spend, 4),
            "ledger_usd_all_candidates": round(ledger_cost, 4),
            "completions_cached": cached,
        },
    }


def config_view(root: Path) -> dict[str, Any]:
    """The product's control surface: every gate threshold, model and flag."""
    from gauntlet import config as gconfig
    return {
        "thresholds": {"path": "config/thresholds.yaml", "data": gconfig.thresholds()},
        "models": {"path": "config/models.yaml", "data": gconfig.models()},
        "features": {"path": "config/features.yaml", "data": gconfig.features()},
    }


def repo_detail(root: Path, name: str) -> dict[str, Any]:
    """One repository's standing: intake profile, mine funnel, candidates."""
    if not re.match(r"^[a-z0-9._-]{1,60}$", name):
        raise ValueError("invalid repo name")
    if name not in repo_choices(root):
        raise KeyError(name)
    profiles = []
    for pdir in sorted((root / "runs" / "intake").glob(f"{name}-*")):
        prof = _load_json(pdir / "profile.json")
        if prof:
            profiles.append({k: prof.get(k) for k in
                             ("commit_sha", "image_digest", "python_version",
                              "test_count", "quarantined_flakes", "low_yield",
                              "created_at")})
    mines = []
    for mdir in sorted((root / "runs" / "mine").glob(f"{name}-*")):
        summary = _load_json(mdir / "summary.json") or {}
        pr = _load_json(mdir / "summary_prmirror.json") or {}
        cands = []
        for cp in sorted((mdir / "candidates").glob("*.json")):
            c = _load_json(cp) or {}
            f2p = c.get("f2p_tests") or []
            cands.append({"id": c.get("id"), "engine": c.get("engine"),
                          "loc": c.get("loc_changed"),
                          "f2p": len(f2p) if isinstance(f2p, list) else f2p,
                          "p2p": c.get("p2p_count")})
        mines.append({"run": mdir.name, "excision": summary, "pr_mirror": pr,
                      "candidates": cands})
    certified = [t for t in _certified_ids(root) if t.startswith(f"{name}-")]
    return {"name": name, "config_path": repo_choices(root)[name],
            "profiles": profiles, "mines": mines, "certified": certified}


def ledger_all(root: Path) -> dict[str, Any]:
    """The whole ledger, newest first, plus the taxonomy distribution."""
    rows = _ledger_rows(root)
    taxonomy: dict[str, int] = {}
    accepted = 0
    for r in rows:
        code = r.get("reason_code") or "UNKNOWN"
        taxonomy[code] = taxonomy.get(code, 0) + 1
        accepted += 1 if r.get("accepted") == "1" else 0
    return {
        "rows": rows[::-1],
        "total": len(rows),
        "accepted": accepted,
        "taxonomy": [{"code": c, "count": n}
                     for c, n in sorted(taxonomy.items(), key=lambda kv: -kv[1])],
    }


_DOCS = {
    "submission": "SUBMISSION.md",
    "readme": "README.md",
    "architecture": "docs/ARCHITECTURE_V1_1.md",
}


def doc(root: Path, name: str) -> dict[str, Any]:
    """Whitelisted project documents, rendered by the client.

    The cloud snapshot keeps its copies under docs/, while the repository has
    SUBMISSION.md and README.md at the root, so each whitelisted name is
    looked for in both places. The whitelist is still the only thing that can
    be served: the fallback varies the directory, never the filename.
    """
    rel = _DOCS.get(name)
    if rel is None:
        raise ValueError(f"unknown doc (choices: {sorted(_DOCS)})")
    path = _first_existing(root / rel, root / "docs" / Path(rel).name)
    if path is None:
        raise KeyError(rel)
    return {"name": name, "path": str(path.relative_to(root)).replace("\\", "/"),
            "content": path.read_text(encoding="utf-8", errors="replace")}


def activity(root: Path) -> dict[str, Any]:
    """Per-day conviction counts from the ledger, for the activity strip."""
    counts: dict[str, int] = {}
    for r in _ledger_rows(root):
        day = (r.get("created_at") or "")[:10]
        if day:
            counts[day] = counts.get(day, 0) + 1
    return {"days": counts}
