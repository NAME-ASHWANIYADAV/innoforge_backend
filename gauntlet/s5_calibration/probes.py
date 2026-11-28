"""S5 contamination probes.

Tier-1 scaffold / Tier-2 execution:
  path_recall       spec-only probe: ask a target model to name the touched files from
                    instruction.md alone; recall > thresholds.path_recall_max flags
                    TOO_EASY_CONTAMINATED. (SWE-Bench Illusion precedent: 60-76% recall
                    on contaminated benchmarks.)
  in_repo_recall    temp-0 completion of the bare excised stub given the repo tree
                    (no spec) — measures the conditional the solver actually faces.
  regurgitation     (flag: regurgitation_probe) AST-normalized similarity between every
                    PASSING calibration/C4 transcript diff and the gold patch
                    (identifier-anonymized token LCS + tree-edit distance);
                    >= thresholds.gold_similarity_max is a HARD reject
                    (CONTAMINATED_VERBATIM) — the committed answer to red-team Q1.
"""

from __future__ import annotations


def path_recall(instruction_md: str, gold_paths: list[str]) -> float:
    raise NotImplementedError("Path-recall probe lands with S5 (needs model call, cached).")


def in_repo_recall(stub_context: str, gold_patch: str) -> float:
    raise NotImplementedError("In-repo recall probe lands with S5.")


def gold_similarity(transcript_diff: str, gold_patch: str) -> float:
    raise NotImplementedError(
        "AST-normalized similarity lands behind features.tier2.regurgitation_probe "
        "(build days 7-8): identifier-anonymized token LCS + tree-edit distance."
    )
