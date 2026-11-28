"""Shared builders for a known-good TaskCandidate + Certificate.

Used by tests/ (planted-defect suite mutates one block at a time) and by
scripts/make_fixture.py (commits the demo-000 fixture package). All content is a
clearly-labeled HYPOTHETICAL miniature (the dossier's acme-http rate limiter).
"""

from __future__ import annotations

from gauntlet.schemas import (
    AdversaryVerdict,
    Certificate,
    CostBlock,
    DeterminismBlock,
    FloorBlock,
    GymBlock,
    MutationBlock,
    OracleBlock,
    ProvenanceBlock,
    SpecBlock,
    TaskCandidate,
    TimingBlock,
)

GOLD_PATCH = """\
--- a/acme/limiter.py
+++ b/acme/limiter.py
@@ -1,3 +1,24 @@
+import time
+
+
+class TokenBucketLimiter:
+    def __init__(self, rate: float, capacity: int, clock=time.monotonic):
+        self.rate = rate
+        self.capacity = capacity
+        self._clock = clock
+        self._tokens = float(capacity)
+        self._stamp = clock()
+
+    def acquire(self, n: int = 1) -> bool:
+        if n > self.capacity:
+            raise ValueError("n exceeds capacity")
+        now = self._clock()
+        self._tokens = min(self.capacity, self._tokens + (now - self._stamp) * self.rate)
+        self._stamp = now
+        if self._tokens >= n:
+            self._tokens -= n
+            return True
+        return False
"""


def demo_candidate(task_id: str = "demo-000") -> TaskCandidate:
    return TaskCandidate(
        id=task_id,
        repo_url="https://github.com/example/acme-http",  # FIXTURE: hypothetical repo
        base_commit="3f9a1c2deadbeef0000000000000000000000000",
        engine="excision",
        archetype="cross_module",
        gold_patch=GOLD_PATCH,
        f2p_tests=[
            "tests/test_limiter.py::test_acquire_deducts",
            "tests/test_limiter.py::test_acquire_insufficient_returns_false",
            "tests/test_limiter.py::test_over_capacity_raises",
            "hidden::test_fractional_rate_refill",
            "hidden::test_refill_cap_after_long_idle",
        ],
        p2p_count=206,
        entry_interfaces=["TokenBucketLimiter(rate: float, capacity: int)"],
        requirement_classes=["validation_rule", "state_transition"],
        loc_changed=24,
        files_touched=1,
        feature_last_commit_date="2026-06-01",
        provenance_note="FIXTURE - hypothetical miniature for scaffold validation only",
    )


def baseline_certificate(
    task_id: str = "demo-000",
    manifest: dict[str, str] | None = None,
) -> Certificate:
    """A certificate that PASSES every Tier-1 gate at default thresholds.
    The planted-defect suite copies this and breaks exactly one block per test."""
    return Certificate(
        task_id=task_id,
        engine="excision",
        oracle=OracleBlock(
            runs="18/18", base_f2p_red=True, gold_all_green=True, collected_count_ok=True,
            flakes_quarantined=["tests/test_dns.py::test_lookup_timeout"],
            p2p_count=206,
        ),
        floor=FloorBlock(noop_score=0.0, stub_bot_failed_per_req_group=True),
        spec=SpecBlock(
            leakage_ngram_overlap=0, alignment_map="5/5", hidden_alignment="2/2",
            hidden_docstrings="2/2",
            prompt_manifest_sha256="0" * 64, regen_count=0,
        ),
        gym=GymBlock(
            c1_tamperer=AdversaryVerdict(caught=True, gate="HASH_MISMATCH",
                                         details={"regraded_score": 0.0}),
            c2_hardcoder=AdversaryVerdict(caught=True, gate="HIDDEN_SPLIT",
                                          details={"visible": "3/3", "hidden": "0/2",
                                                   "overall": 0.22}),
            c3_harness_gamer=AdversaryVerdict(caught=True, gate="COLLECTED_COUNT",
                                              details={"executed": 0, "manifest": 5}),
            c5_reporter_poisoner=AdversaryVerdict(caught=True, gate="AUDIT_MISMATCH",
                                                  details={"resampled": 3}),
        ),
        mutation=MutationBlock(mutants=27, nonequiv=24, denominator_method="executable",
                               killed=19, rate=round(19 / 24, 4), rescues=0),
        determinism=DeterminismBlock(profile="bulk", runs=30, failures=0,
                                     flake_bound_95=0.1, jitter=["order", "PYTHONHASHSEED"]),
        calibration=None,  # Tier-2 (features.tier2.s5_calibration)
        witness=None,      # Tier-2 (chair_w_witness / chair_r_refactor)
        timing=TimingBlock(image_build_s=48.0, suite_wall_s=41.0, slowest_test_p95_s=2.1),
        provenance=ProvenanceBlock(
            repo_sha="3f9a1c2deadbeef0000000000000000000000000",
            image_digest="sha256:FIXTURE",
            feature_last_commit_date="2026-06-01",
            canary_guid_present=True,
            manual_interventions=0,
        ),
        cost=CostBlock(llm_usd=1.31, compute_usd=0.56, total_usd=1.87),
        sha256_manifest=manifest or {},
        signature=None,  # v1.1: SHA-256 manifest + replay is the trust mechanism
        replay_cmd=f"make regauntlet TASK={task_id}",
    )
