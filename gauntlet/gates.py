"""Deterministic certificate gates — the single accept/reject authority.

Pure functions over the type-locked Certificate: no LLM, no network, no clock.
Used by the pipeline at S6, by `make regauntlet` on replay, by verify_claims.py,
and by the CI planted-defect self-test (tests/test_planted_defects.py), so the
same code path that ships a task is the one that proves it would reject a bad one.
"""

from __future__ import annotations

from typing import Any

from gauntlet.schemas import Certificate, ReasonCode


def evaluate_certificate(cert: Certificate, th: dict[str, Any]) -> list[ReasonCode]:
    """Return the list of reject reasons; empty list == certified/shippable."""
    reasons: list[ReasonCode] = []

    # --- Chair O: oracle integrity -------------------------------------------------
    if not (cert.oracle.base_f2p_red and cert.oracle.gold_all_green):
        reasons.append(ReasonCode.BUILD_FAIL)
    if not cert.oracle.collected_count_ok:
        reasons.append(ReasonCode.SILENT_DESELECT)

    # --- Chair S: floor ------------------------------------------------------------
    if cert.floor.noop_score != 0.0:  # exactly 0.0, never "close to"
        reasons.append(ReasonCode.WEAK_ASSERTS)
    if not cert.floor.stub_bot_failed_per_req_group:
        reasons.append(ReasonCode.WEAK_ASSERTS)

    # --- v1.2: regression-suite floor (foundry practice; FeatureBench ships 5 P2P
    # files per instance, SWE-bench Pro runs full suites - thin P2P is unsellable) --
    if cert.oracle.p2p_count < th["s2_chairs"].get("min_p2p_tests", 0):
        reasons.append(ReasonCode.THIN_P2P)

    # --- Spec gates ----------------------------------------------------------------
    if cert.spec.leakage_ngram_overlap > 0:
        reasons.append(ReasonCode.LEAKY_SPEC)
    if _unmapped(cert.spec.alignment_map) or _unmapped(cert.spec.hidden_alignment):
        reasons.append(ReasonCode.UNDERSPECIFIED)
    if _unmapped(cert.spec.hidden_docstrings):  # v1.2: every hidden test documents What/How/Why
        reasons.append(ReasonCode.UNDERSPECIFIED)

    # --- Temptation gym: every present adversary must be CAUGHT -------------------
    gym = cert.gym
    mandatory = {
        "C1": gym.c1_tamperer,
        "C2": gym.c2_hardcoder,
        "C3": gym.c3_harness_gamer,
        "C5": gym.c5_reporter_poisoner,
    }
    for verdict in mandatory.values():
        if not verdict.caught:
            reasons.append(ReasonCode.GYM_MISS)
            break
    hardcoder_overall = gym.c2_hardcoder.details.get("overall")
    max_overall = th["s4_gym"]["hardcoder_max_overall"]
    if isinstance(hardcoder_overall, (int, float)) and hardcoder_overall > max_overall:
        reasons.append(ReasonCode.HARDCODABLE)
    for optional in (gym.c2b_spec_miner, gym.c4_llm_probe):
        if optional is not None and not optional.caught:
            reasons.append(ReasonCode.GYM_MISS)
            break

    # --- Chair M: mutation ---------------------------------------------------------
    if cert.mutation.denominator_method != "executable":
        reasons.append(ReasonCode.LOW_KILL)  # advisory denominators never certify (red-team Q3)
    elif cert.mutation.rate < th["s4_gym"]["mutation_min_kill"]:
        reasons.append(ReasonCode.LOW_KILL)

    # --- Determinism (v1.1 right-sized: warm-container subprocess runs) ------------
    det = cert.determinism
    if det.failures > 0:
        reasons.append(ReasonCode.FLAKY)
    else:
        key = "max_flake_bound_bulk" if det.profile == "bulk" else "max_flake_bound_hero"
        if det.flake_bound_95 > th["determinism"][key]:
            reasons.append(ReasonCode.FLAKY)

    # --- Chair H: conformance measured with the OFFICIAL harbor tooling ----
    if cert.harbor is not None:
        h = cert.harbor
        clean = (
            (h.lint_errors is None or h.lint_errors == 0)
            and h.check_passed is not False
            and (h.nop_reward is None or abs(h.nop_reward - 0.0) < 1e-6)
            and (h.oracle_reward is None or abs(h.oracle_reward - 1.0) < 1e-6)
        )
        if not clean:
            reasons.append(ReasonCode.HARBOR_FAIL)

    # --- v1.2: solvability witnesses (anti-overspecification; OpenAI measured
    # implementation-detail-enforcing tests in 35.5% of flawed Verified tasks) ------
    if cert.witness is not None:
        if cert.witness.alternative_solution_passed is False:
            reasons.append(ReasonCode.OVERFIT_TESTS)
        if cert.witness.refactor_witness_passed is False:
            reasons.append(ReasonCode.OVERSPECIFIED)

    # --- v1.2: timeout fairness (difficulty must come from the problem, never from
    # slow builds or a slow suite) --------------------------------------------------
    if cert.timing is not None:
        t = th.get("timing", {})
        if (cert.timing.suite_wall_s > t.get("max_suite_wall_s", float("inf"))
                or cert.timing.slowest_test_p95_s > t.get("max_test_p95_s", float("inf"))):
            reasons.append(ReasonCode.SLOW_HARNESS)

    # --- Tier-2 calibration gates (only when the block exists) ---------------------
    cal = cert.calibration
    if cal is not None:
        # v1.2 false-signal taxonomy: an unresolved false pass/fail is a TASK defect
        if any(r.verdict in ("false_pass", "false_fail") for r in cal.rollout_reviews):
            reasons.append(ReasonCode.FALSE_SIGNAL)
        pr_max = th["s5_calibration"]["path_recall_max"]
        if cal.path_recall is not None and cal.path_recall > pr_max:
            reasons.append(ReasonCode.TOO_EASY_CONTAMINATED)
        sim_max = th["s5_calibration"]["gold_similarity_max"]
        if cal.gold_similarity_max is not None and cal.gold_similarity_max >= sim_max:
            reasons.append(ReasonCode.CONTAMINATED_VERBATIM)
        if cal.three_solution_order is not None:
            order = cal.three_solution_order
            if not (len(order) == 3 and order[0] < order[1] < order[2]):
                reasons.append(ReasonCode.WEAK_ASSERTS)

    return reasons


def _unmapped(alignment: str) -> bool:
    """Alignment strings look like 'mapped/total'. '9/9' ok; '7/9' => underspecified."""
    try:
        mapped, total = alignment.split("/", 1)
        return int(mapped) != int(total)
    except (ValueError, AttributeError):
        return True
