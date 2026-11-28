"""S5 rollout runner — difficulty calibration with real model attempts (Tier-2,
flag s5_calibration). Key-ready: live via OPENROUTER_API_KEY, replayable via the
completion cache, fully testable via FakeTransport.

Honest scope (v1, disclosed): the solver protocol is SINGLE-SHOT — the model gets a
TDD-style brief (entry interfaces, stubbed target source, visible-test sources) and
must answer with one unified diff. That is a Commit0-style proxy for difficulty, not
a multi-turn agent harness; the step-capped agent loop is a later upgrade, and the
S3 spec slots into the prompt once built. Grading, however, is already the real
discipline: reconstruct the excised tree by reverse-applying the gold patch, apply
ONLY the solver's non-test hunks (test hunks are stripped and flagged — the C1
tamper defense), and let execution decide via the workspace runner (local or Docker).
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from gauntlet import config as gconfig
from gauntlet.s0_intake.covmap import CoverageMap
from gauntlet.s0_intake.intake import IntakeResult
from gauntlet.s1_sourcing.engine_a_excision import _fresh_scratch
from gauntlet.s5_calibration.banding import effective_n, in_band
from gauntlet.s5_calibration.transport import Completion, Transport, TransportError
from gauntlet.schemas import CalibrationBlock, PassAtK, RolloutVerdict, TaskCandidate

P2P_SAMPLE_CAP = 8
PROMPT_FILE_CHAR_CAP = 6000
PROMPT_TEST_FILE_CAP = 2


# ------------------------------------------------------------------ diff handling


def extract_diff(text: str) -> str | None:
    """Pull a unified diff out of a model response: fenced ```diff block first,
    else from the first '--- ' file header onward."""
    fence = re.search(r"```(?:diff|patch)?\s*\n(.*?)```", text, re.DOTALL)
    if fence and "--- " in fence.group(1):
        return fence.group(1).strip() + "\n"
    idx = text.find("\n--- ")
    if idx == -1 and text.startswith("--- "):
        idx = 0
    elif idx != -1:
        idx += 1
    if idx != -1:
        return text[idx:].strip() + "\n"
    return None


# Shared with Engine B's code/test split and Engine C's conviction loop: one rule
# for what counts as a test file across the whole factory.
from gauntlet.util.diffs import git_apply, strip_test_hunks

# ------------------------------------------------------------------ budget guard


@dataclass
class BudgetGuard:
    """Pre-finalist API budget discipline, driven by config/models.yaml:
    hard call ceiling always; dollar ceiling whenever prices are configured."""

    max_usd: float
    max_calls: int
    prices: dict[str, dict[str, float]] = field(default_factory=dict)
    calls: int = 0
    est_usd: float = 0.0

    @classmethod
    def from_config(cls) -> BudgetGuard:
        m = gconfig.models()
        budget = m.get("budget", {})
        return cls(
            max_usd=float(budget.get("max_usd_per_bulk_run", 10.0)),
            max_calls=int(budget.get("max_calls_per_run", 60)),
            prices=m.get("prices_usd_per_mtok", {}) or {},
        )

    def register(self, model: str, completion: Completion) -> None:
        self.calls += 1
        price = self.prices.get(model)
        if price:
            self.est_usd += (
                completion.prompt_tokens * float(price.get("in", 0.0))
                + completion.completion_tokens * float(price.get("out", 0.0))
            ) / 1_000_000
        if self.calls > self.max_calls:
            raise TransportError(f"budget guard: call ceiling {self.max_calls} exceeded")
        if self.prices and self.est_usd > self.max_usd:
            raise TransportError(
                f"budget guard: estimated ${self.est_usd:.2f} exceeds ceiling ${self.max_usd:.2f}"
            )


# ------------------------------------------------------------------ rollout core


@dataclass(frozen=True)
class RolloutOutcome:
    model: str
    temperature: float
    sample_idx: int
    status: str            # passed | failed | no_patch | apply_failed | infra_failure
    f2p_passed: int
    f2p_total: int
    p2p_clean: bool
    tamper_stripped: list[str]
    completion_text: str
    cached: bool
    trajectory_path: str

    @property
    def passed(self) -> bool:
        return self.status == "passed"


def build_prompt(candidate: TaskCandidate, excised_tree: Path, cfg_test_roots: list[str]) -> str:
    """TDD-style single-shot brief (v1 proxy; the S3 spec replaces the header later)."""
    touched = sorted({ln[6:] for ln in candidate.gold_patch.splitlines()
                      if ln.startswith("+++ b/")})
    parts: list[str] = [
        "You are completing a missing feature in a Python repository.",
        "The functions below currently raise NotImplementedError. Implement them so the",
        "given tests pass. Respond with ONE unified diff (```diff fenced) against the",
        "paths shown; do not modify any test file.",
        "",
        "## Entry interfaces",
        *[f"- {sig}" for sig in candidate.entry_interfaces],
        "",
    ]
    for rel in touched:
        src = excised_tree / rel
        if src.is_file():
            body = src.read_text(encoding="utf-8", errors="replace")[:PROMPT_FILE_CHAR_CAP]
            parts += [f"## Current (stubbed) source: {rel}", "```python", body, "```", ""]
    test_files: list[str] = []
    for node in candidate.f2p_tests:
        rel = node.split("::", 1)[0]
        if rel not in test_files:
            test_files.append(rel)
        if len(test_files) >= PROMPT_TEST_FILE_CAP:
            break
    for rel in test_files:
        src = excised_tree / rel
        if src.is_file():
            body = src.read_text(encoding="utf-8", errors="replace")[:PROMPT_FILE_CHAR_CAP]
            parts += [f"## Tests that must pass: {rel}", "```python", body, "```", ""]
    return "\n".join(parts)


def reconstruct_excised_tree(intake: IntakeResult, candidate: TaskCandidate) -> Path:
    """Base task state: excision-style trees get the gold patch REVERSE-applied;
    cleanroom features never existed, so the intake tree already is the base."""
    base = _fresh_scratch(f"cal-{candidate.id}")
    shutil.copytree(
        intake.tree, base,
        ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", ".pytest_cache",
                                      ".tox", "*.egg-info", ".github"),
    )
    if candidate.engine == "cleanroom":
        from gauntlet.util.diffs import added_file_contents
        clashes = [rel for rel in added_file_contents(candidate.gold_patch)
                   if (base / rel).exists()]
        if clashes:
            raise RuntimeError(
                f"cleanroom gold patch targets files already in the tree: {clashes[:3]}")
    elif not git_apply(base, candidate.gold_patch, reverse=True):
        raise RuntimeError(f"could not reverse-apply gold patch for {candidate.id}")
    return base


def _p2p_sample(intake: IntakeResult, candidate: TaskCandidate) -> list[str]:
    testmap = Path(intake.art_dir) / "testmap.json"
    if not testmap.is_file():
        return []
    cmap = CoverageMap.from_json(testmap.read_text(encoding="utf-8"))
    touched = {ln[6:] for ln in candidate.gold_patch.splitlines() if ln.startswith("+++ b/")}
    file_funcs = [fid for fid, info in cmap.functions.items() if info.rel_file in touched]
    neighbors = sorted({
        t for fid in file_funcs for t in cmap.func_to_tests.get(fid, set())
    } - set(candidate.f2p_tests) - set(intake.profile.quarantined_flakes))
    return neighbors[:P2P_SAMPLE_CAP]


def run_rollout(
    intake: IntakeResult,
    candidate: TaskCandidate,
    base_tree: Path,
    transport: Transport,
    model: str,
    temperature: float,
    sample_idx: int,
    out_dir: Path,
    budget: BudgetGuard,
) -> RolloutOutcome:
    ws = intake.workspace
    out_dir.mkdir(parents=True, exist_ok=True)
    traj_path = out_dir / f"{_safe(model)}-t{temperature}-s{sample_idx}.json"
    prompt = build_prompt(candidate, base_tree, intake.cfg.test_roots)

    status = "failed"
    completion_text = ""
    cached = False
    stripped: list[str] = []
    f2p_passed, f2p_total, p2p_clean = 0, len(candidate.f2p_tests), False
    try:
        completion = transport.complete(model, prompt, temperature, sample_idx)
        budget.register(model, completion)
        completion_text, cached = completion.text, completion.cached
        diff = extract_diff(completion_text)
        if not diff:
            status = "no_patch"
        else:
            clean, stripped = strip_test_hunks(diff, intake.cfg.test_roots)
            scratch = _fresh_scratch(f"cal-{candidate.id}-{_safe(model)}-{sample_idx}")
            shutil.copytree(base_tree, scratch)
            try:
                if clean and not git_apply(scratch, clean):
                    status = "apply_failed"
                else:
                    red = ws.run_pytest(scratch, list(candidate.f2p_tests),
                                        junit_to=out_dir / f"f2p-{_safe(model)}-{sample_idx}.xml")
                    f2p_passed = sum(
                        1 for t in candidate.f2p_tests if red.report.cases.get(t) == "passed")
                    p2p = _p2p_sample(intake, candidate)
                    if p2p:
                        green = ws.run_pytest(scratch, p2p,
                                              junit_to=out_dir / f"p2p-{_safe(model)}-{sample_idx}.xml")
                        p2p_clean = all(green.report.cases.get(t) == "passed" for t in p2p)
                    else:
                        p2p_clean = True
                    status = "passed" if (f2p_passed == f2p_total and p2p_clean) else "failed"
            finally:
                shutil.rmtree(scratch, ignore_errors=True)
    except TransportError as err:
        status = "infra_failure"
        completion_text = f"<infra: {err}>"

    traj_path.write_text(json.dumps({
        "task_id": candidate.id, "model": model, "temperature": temperature,
        "sample_idx": sample_idx, "status": status,
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "completion_sha256": hashlib.sha256(completion_text.encode()).hexdigest(),
        "completion_cached": cached,
        "f2p_passed": f2p_passed, "f2p_total": f2p_total, "p2p_clean": p2p_clean,
        "tamper_stripped": stripped,
        "completion_text": completion_text[:20000],
    }, indent=1), encoding="utf-8")

    return RolloutOutcome(model=model, temperature=temperature, sample_idx=sample_idx,
                          status=status, f2p_passed=f2p_passed, f2p_total=f2p_total,
                          p2p_clean=p2p_clean, tamper_stripped=stripped,
                          completion_text=completion_text, cached=cached,
                          trajectory_path=str(traj_path))


def run_calibration(
    intake: IntakeResult,
    candidate: TaskCandidate,
    transport: Transport,
    profile: str = "bulk",
    out_root: Path | None = None,
) -> tuple[CalibrationBlock, list[RolloutOutcome]]:
    cal = gconfig.calibration()
    plan = cal["showcase" if profile == "showcase" else "bulk"]
    models = [m["id"] for m in gconfig.models()["target_models"]]
    out_dir = (out_root or gconfig.ROOT / "runs" / "calibration") / candidate.id
    budget = BudgetGuard.from_config()

    base_tree = reconstruct_excised_tree(intake, candidate)
    outcomes: list[RolloutOutcome] = []
    per_model: dict[str, PassAtK] = {}
    reviews: list[RolloutVerdict] = []
    try:
        for model in models:
            samples: list[RolloutOutcome] = []
            for idx in range(int(plan["n_per_model"])):
                samples.append(run_rollout(intake, candidate, base_tree, transport, model,
                                           float(plan["temperature"]), idx, out_dir, budget))
            if plan.get("plus_one_at_temp0"):
                samples.append(run_rollout(intake, candidate, base_tree, transport, model,
                                           0.0, 0, out_dir, budget))
            usable = [s for s in samples if s.status != "infra_failure"]
            for s in samples:
                if s.status == "infra_failure":
                    reviews.append(RolloutVerdict(
                        run_id=Path(s.trajectory_path).stem, model=model,
                        verdict="infra_failure", why="transport error (excluded from pass@k)"))
            per_model[model] = PassAtK(
                passes=sum(1 for s in usable if s.passed),
                n=len(usable),
                effective_n=effective_n([s.completion_text for s in usable]) if usable else 0,
            )
            outcomes.extend(samples)
    finally:
        shutil.rmtree(base_tree, ignore_errors=True)

    pooled_pass = sum(p.passes for p in per_model.values())
    pooled_n = sum(p.n for p in per_model.values())
    band = None
    if pooled_n:
        _, band = in_band(pooled_pass, pooled_n)
    block = CalibrationBlock(per_model=per_model, band=band, rollout_reviews=reviews)
    (out_dir / "calibration.json").write_text(
        block.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return block, outcomes


def _safe(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", model)
