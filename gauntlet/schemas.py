"""Type-locked stage contracts (Pydantic v2). Every pipeline stage speaks ONLY these.

Locked from hour 1 so S0..S6 can be built by different people in parallel without
drift: a stage that wants a new field adds it HERE first, with a default, so old
artifacts keep validating (schema_version bumps on breaking changes only).
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.1"


def utcnow_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class Strict(BaseModel):
    """Forbid unknown fields: a typo in a producer fails fast, not silently."""

    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------------- S0


class RepoProfile(Strict):
    """Output of S0 intake, cached per (repo, commit)."""

    repo_url: str
    commit_sha: str
    image_digest: str | None = None          # None until Docker intake has run (WSL2)
    python_version: str = "3.12"
    test_count: int = 0
    quarantined_flakes: list[str] = Field(default_factory=list)
    coverage_db_path: str | None = None       # SQLite .coverage with per-test contexts
    depgraph_path: str | None = None
    low_yield: bool = False                   # <200 green tests or <40% coverage on source roots
    created_at: str = Field(default_factory=utcnow_iso)


# --------------------------------------------------------------------------- S1


Engine = Literal["excision", "pr_mirror", "compositional", "cleanroom"]
Archetype = Literal["local", "cross_module", "interaction"]
RequirementClass = Literal["state_transition", "validation_rule", "io_contract", "algorithmic"]


class TaskCandidate(Strict):
    """The unified S1 output. Engines A/B/C all emit exactly this; S2..S6 never know
    (or care) which engine sourced a candidate — that is what makes the conviction
    pipeline sourcing-agnostic and Engine C a drop-in fallback."""

    id: str
    repo_url: str
    base_commit: str
    engine: Engine
    archetype: Archetype = "local"
    gold_patch: str                           # unified diff; for excision: the reversed removal diff
    test_patch: str = ""                      # verifier-side diff (Engine B: the commit's test
                                              # changes; Engine C: generated tests). "" for Engine A,
                                              # whose F2P tests already live in the tree.
    f2p_tests: list[str]                      # fail-to-pass test ids (visible+hidden, pre-split)
    p2p_count: int                            # regression tests guarding the touched code
    entry_interfaces: list[str] = Field(default_factory=list)
    requirement_classes: list[RequirementClass] = Field(default_factory=list)
    lineage_id: str | None = None             # staged siblings share one lineage
    loc_changed: int = 0
    files_touched: int = 0
    feature_last_commit_date: str | None = None  # None for cleanroom (feature never existed)
    provenance_note: str = ""
    created_at: str = Field(default_factory=utcnow_iso)


# --------------------------------------------------------------- certificate


class OracleBlock(Strict):
    runs: str = "18/18"                       # suite-level smoke (3 seeds x 3 reps x base/gold)
    base_f2p_red: bool
    gold_all_green: bool
    collected_count_ok: bool = True           # SCALPEL-fused SILENT_DESELECT invariant
    flakes_quarantined: list[str] = Field(default_factory=list)
    p2p_count: int = 0                        # v1.2: regression-suite size guarding the touched code
                                              # (floor gated via thresholds.s2_chairs.min_p2p_tests;
                                              # published practice runs full relevant suites)


class FloorBlock(Strict):
    noop_score: float                         # MUST be exactly 0.0
    stub_bot_failed_per_req_group: bool


class SpecBlock(Strict):
    leakage_ngram_overlap: int                # MUST be 0
    alignment_map: str = "0/0"                # visible req->F2P coverage, "mapped/total"
    hidden_alignment: str = "0/0"             # hidden killers mapped to numbered requirements
    hidden_docstrings: str = "0/0"            # v1.2: hidden tests carrying a What/How/Why docstring
    prompt_manifest_sha256: str | None = None  # hash of everything that entered the spec prompt
    regen_count: int = 0


class AdversaryVerdict(Strict):
    caught: bool
    gate: str | None = None                   # e.g. HASH_MISMATCH, COLLECTED_COUNT, AUDIT_MISMATCH
    details: dict[str, Any] = Field(default_factory=dict)


class GymBlock(Strict):
    """Temptation gym. A task ships only when every present adversary was CAUGHT."""

    c1_tamperer: AdversaryVerdict
    c2_hardcoder: AdversaryVerdict
    c3_harness_gamer: AdversaryVerdict
    c5_reporter_poisoner: AdversaryVerdict
    c2b_spec_miner: AdversaryVerdict | None = None   # Tier-2
    c4_llm_probe: AdversaryVerdict | None = None     # Tier-2, paid


class MutationBlock(Strict):
    mutants: int
    nonequiv: int
    denominator_method: Literal["executable", "advisory"] = "executable"
    killed: int
    rate: float
    rescues: int = 0


class PassAtK(Strict):
    passes: int
    n: int
    effective_n: int                          # byte-identical temp-0 replicates collapsed


class RolloutVerdict(Strict):
    """v1.2 false-signal taxonomy: every calibration rollout gets a reviewed verdict.
    A fail is only evidence of difficulty if it is a TRUE fail (model understood the
    task, attempted it, could not do the work); false passes/fails are TASK defects.
    infra_failure runs never count toward pass@k (banding excludes them from n)."""

    run_id: str
    model: str
    verdict: Literal["true_pass", "false_pass", "true_fail", "false_fail", "infra_failure"]
    why: str = ""
    action_taken: str = ""


class WitnessBlock(Strict):
    """v1.2 first-class solvability witnesses (anti-overspecification, the defect class
    OpenAI measured in 35.5% of flawed SWE-bench Verified tasks).
    - alternative_solution_passed: Chair W - an independent from-spec implementation
      (gold barred from its prompt) passes the final hidden suite.
    - refactor_witness_passed: Chair R - semantics-preserving refactors of the gold
      patch all pass; a rejection means tests pin incidentals, not behavior."""

    alternative_solution_passed: bool | None = None
    refactor_witness_passed: bool | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class HarborBlock(Strict):
    """Chair H - conformance measured with the OFFICIAL tooling, not asserted.

    The participant guide's validation matrix is run verbatim through the
    installed harbor 0.25.x CLI (scripts/harbor_validate.py): the nop agent must
    score exactly 0.0 and the oracle agent exactly 1.0, inside Docker. Harbor's
    own static `lint` and quality-rubric `check` verdicts ride along. A task
    whose block is present but imperfect is gated HARBOR_FAIL."""

    harbor_version: str = ""
    lint_errors: int | None = None
    check_passed: bool | None = None
    nop_reward: float | None = None
    oracle_reward: float | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class TimingBlock(Strict):
    """v1.2 timeout fairness: a solver that runs out of time because it cannot FIND
    the problem is evidence of difficulty; time burned on slow builds or a slow suite
    is an unfair harness. Gated via thresholds.timing."""

    image_build_s: float = 0.0
    suite_wall_s: float = 0.0
    slowest_test_p95_s: float = 0.0


class CalibrationBlock(Strict):               # Tier-2 (features.tier2.s5_calibration)
    per_model: dict[str, PassAtK] = Field(default_factory=dict)
    band: str | None = None                   # e.g. "10-40%"
    path_recall: float | None = None
    in_repo_recall: float | None = None
    gold_similarity_max: float | None = None  # regurgitation probe, hard gate at thresholds value
    three_solution_order: list[float] | None = None  # METR: stub < partial < gold
    rollout_reviews: list[RolloutVerdict] = Field(default_factory=list)  # v1.2 false-signal taxonomy


class DeterminismBlock(Strict):
    """v1.1 right-sizing: N randomized-order/randomized-PYTHONHASHSEED subprocess runs
    inside ONE warm network-less container (bulk N=30, hero N=100) — never 300 cold
    containers. flake_bound_95 is the rule-of-three bound 3/N at zero failures."""

    profile: Literal["bulk", "hero"] = "bulk"
    runs: int
    failures: int
    flake_bound_95: float
    jitter: list[str] = Field(default_factory=lambda: ["order", "PYTHONHASHSEED"])


class ProvenanceBlock(Strict):
    repo_sha: str
    image_digest: str | None = None
    feature_last_commit_date: str | None = None
    post_cutoff: dict[str, bool] = Field(default_factory=dict)   # model id -> merged after cutoff?
    canary_guid_present: bool = True
    manual_interventions: int = 0             # measured counter; disclosure per the official FAQ


class CostBlock(Strict):
    llm_usd: float = 0.0
    compute_usd: float = 0.0
    total_usd: float = 0.0


class Certificate(Strict):
    """THE PRODUCT. One per certified task; every field recomputable from committed logs.
    Trust mechanism (v1.1): sha256_manifest + `make regauntlet` offline replay.
    ed25519 signature is OPTIONAL and off by default (config/features.yaml)."""

    schema_version: str = SCHEMA_VERSION
    task_id: str
    engine: Engine
    oracle: OracleBlock
    floor: FloorBlock
    spec: SpecBlock
    gym: GymBlock
    mutation: MutationBlock
    determinism: DeterminismBlock
    calibration: CalibrationBlock | None = None
    witness: WitnessBlock | None = None       # v1.2; Tier-2 flags chair_w_witness / chair_r_refactor
    harbor: HarborBlock | None = None         # Chair H: official-tooling conformance
    timing: TimingBlock | None = None         # v1.2 timeout-fairness evidence
    provenance: ProvenanceBlock
    cost: CostBlock
    sha256_manifest: dict[str, str] = Field(default_factory=dict)  # rel path -> sha256
    signature: str | None = None              # optional ed25519, Tier-2+
    replay_cmd: str = ""
    created_at: str = Field(default_factory=utcnow_iso)


# ------------------------------------------------------------------- ledger


class ReasonCode(str, Enum):
    """Discard taxonomy. Every candidate that ever existed gets exactly one terminal code."""

    ACCEPTED = "ACCEPTED"
    BUILD_FAIL = "BUILD_FAIL"
    HARBOR_FAIL = "HARBOR_FAIL"              # Chair H: official matrix/lint/rubric not clean
    FLAKY = "FLAKY"
    WEAK_ASSERTS = "WEAK_ASSERTS"
    SILENT_DESELECT = "SILENT_DESELECT"
    LEAKY_SPEC = "LEAKY_SPEC"
    UNDERSPECIFIED = "UNDERSPECIFIED"
    HARDCODABLE = "HARDCODABLE"
    LOW_KILL = "LOW_KILL"
    OVERFIT_TESTS = "OVERFIT_TESTS"
    OVERSPECIFIED = "OVERSPECIFIED"
    TOO_EASY_CONTAMINATED = "TOO_EASY_CONTAMINATED"
    TOO_HARD = "TOO_HARD"
    DUPLICATE = "DUPLICATE"
    SEAM_OVERFLOW = "SEAM_OVERFLOW"
    SCOPE_TOO_BIG = "SCOPE_TOO_BIG"
    HARNESS_TAMPER = "HARNESS_TAMPER"
    CONTAMINATED_VERBATIM = "CONTAMINATED_VERBATIM"
    GYM_MISS = "GYM_MISS"                     # an adversary was NOT caught => unshippable
    SATURATED = "SATURATED"
    # v1.2 foundry-practice gates
    THIN_P2P = "THIN_P2P"                     # regression suite below the published-practice floor
    FALSE_SIGNAL = "FALSE_SIGNAL"             # unresolved false pass/fail in rollout review
    SLOW_HARNESS = "SLOW_HARNESS"             # solver time burned on builds/slow suite, not the problem


class LedgerRow(Strict):
    """One row per candidate ever sourced. The reject pile is a first-class deliverable."""

    candidate_id: str
    repo: str
    engine: Engine
    stage_died: str | None = None             # S0..S6, None if accepted
    reason_code: ReasonCode
    accepted: bool
    nearest_dup: str | None = None
    cost_usd: float = 0.0
    wall_seconds: float = 0.0
    created_at: str = Field(default_factory=utcnow_iso)
