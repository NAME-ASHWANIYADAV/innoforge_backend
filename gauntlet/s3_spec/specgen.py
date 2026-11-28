"""S3 — behavior-sourced spec synthesis (Tier-1, WORKING; LLM via the shared
cached Transport, so it is Fake-testable offline and live with OPENROUTER_API_KEY).

The non-negotiable rule (fused from the dossier): the gold-patch BODY never enters
any prompt. The model sees only BEHAVIOR: the stubbed (feature-absent) source, the
entry signatures, and the visible F2P test sources. Everything that does enter the
prompt is hashed into prompt_manifest_sha256, and deterministic linters gate the
output: zero n-gram leakage against the gold patch, and every F2P test mapped to a
numbered requirement (visible AND hidden alignment). One automatic regeneration with
linter feedback, then the candidate dies UNDERSPECIFIED/LEAKY_SPEC upstream.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from gauntlet import config as gconfig
from gauntlet.s1_sourcing.engine_a_excision import _fresh_scratch
from gauntlet.s3_spec.linters import leakage
from gauntlet.s4_gym import split as splitmod
from gauntlet.s5_calibration.transport import Transport, TransportError
from gauntlet.schemas import TaskCandidate
from gauntlet.util.diffs import git_apply

PROMPT_FILE_CAP = 7000
PROMPT_TEST_FILES = 2


def prompt_manifest_sha256(context_artifacts: dict[str, str]) -> str:
    """Hash of everything that entered the spec prompt: {artifact name -> content}."""
    canon = json.dumps(
        {name: hashlib.sha256(body.encode("utf-8")).hexdigest()
         for name, body in sorted(context_artifacts.items())},
        sort_keys=True,
    )
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


@dataclass
class SpecResult:
    instruction_md: str
    req_map: dict[str, list[str]]
    leakage_overlap: int
    alignment_map: str
    hidden_alignment: str
    prompt_manifest: str
    regen_count: int
    rejected: str | None = None        # "LEAKY_SPEC" | "UNDERSPECIFIED" | "INFRA"
    artifacts: dict[str, str] = field(default_factory=dict)


def _spec_prompt(candidate: TaskCandidate, stub_sources: dict[str, str],
                 test_sources: dict[str, str], feedback: str = "") -> tuple[str, dict[str, str]]:
    parts: list[str] = [
        "You are writing the task specification for a software-engineering evaluation",
        "task. A feature has been removed from the repository below (its functions",
        "currently raise NotImplementedError). Write the spec a solver would receive.",
        "",
        "Respond in EXACTLY this structure:",
        "## Problem",
        "<2-4 sentences, plain language, no file paths beyond the Interface section>",
        "## Requirements",
        "R1. <numbered, testable behavior statements - one per distinct behavior>",
        "## Interface",
        "<the exact entry signatures below, with their file paths>",
        "## Out of scope",
        "<one line>",
        "",
        "Then a fenced ```json block mapping every requirement id to the EXACT test",
        'node ids it is verified by, e.g. {"R1": ["tests/test_x.py::TestY::test_z"]}.',
        "EVERY test id listed below must appear under exactly one requirement.",
        "Do NOT quote implementation code; describe behavior only." ,
        "",
        "## Entry interfaces",
        *[f"- {sig}" for sig in candidate.entry_interfaces],
        "",
        "## Test ids to map",
        *[f"- {t}" for t in candidate.f2p_tests],
        "",
    ]
    artifacts: dict[str, str] = {"interfaces": "\n".join(candidate.entry_interfaces),
                                 "test_ids": "\n".join(candidate.f2p_tests)}
    for rel, src in sorted(stub_sources.items()):
        parts += [f"## Current (feature-absent) source: {rel}", "```python",
                  src[:PROMPT_FILE_CAP], "```", ""]
        artifacts[f"stub:{rel}"] = src[:PROMPT_FILE_CAP]
    for rel, src in sorted(test_sources.items()):
        parts += [f"## Tests the feature must satisfy: {rel}", "```python",
                  src[:PROMPT_FILE_CAP], "```", ""]
        artifacts[f"tests:{rel}"] = src[:PROMPT_FILE_CAP]
    if feedback:
        parts += ["## Reviewer feedback on your previous draft (fix ALL of it)",
                  feedback, ""]
        artifacts["feedback"] = feedback
    return "\n".join(parts), artifacts


def _parse_output(text: str) -> tuple[str, dict[str, list[str]]]:
    m = re.search(r"```json\s*\n(.*?)```", text, re.DOTALL)
    req_map: dict[str, list[str]] = {}
    if m:
        try:
            raw = json.loads(m.group(1))
            if isinstance(raw, dict):
                req_map = {str(k): [str(t) for t in v] for k, v in raw.items()
                           if isinstance(v, list)}
        except json.JSONDecodeError:
            req_map = {}
        spec_md = text[:m.start()].strip() + "\n"
    else:
        spec_md = text.strip() + "\n"
    return spec_md, req_map


def _alignment(req_map: dict[str, list[str]], subset: list[str]) -> str:
    mapped = {t for tests in req_map.values() for t in tests}
    return f"{sum(1 for t in subset if t in mapped)}/{len(subset)}"


def _leak_text(spec_md: str, entry_interfaces: list[str]) -> str:
    """Spec text as seen by the leak linter: the candidate's DECLARED public
    interfaces are exempt. A feature-development instruction must state the
    exact signature the agent implements against (the graded tests import it
    by name) - quoting it is the task statement, not a solution leak.
    Observed live: a perfectly behavioral instruction rejected LEAKY_SPEC
    solely for containing `def redact(...) -> str:`."""
    text = spec_md
    for sig in entry_interfaces:
        sig = sig.strip()
        if sig:
            text = text.replace(sig, " ")
    return text


def _target_module(candidate: TaskCandidate, intake) -> tuple[str, str]:
    """(repo-relative new file, dotted import path) from the gold patch -
    candidate data, never LLM output."""
    rel = ""
    for line in candidate.gold_patch.splitlines():
        if line.startswith("+++ b/"):
            rel = line[6:].strip()
            break
    module = rel
    cfg = getattr(intake, "cfg", None)
    for root in (getattr(cfg, "pythonpath_roots", None) or []):
        prefix = root.rstrip("/") + "/"
        if module.startswith(prefix):
            module = module[len(prefix):]
            break
    module = module[:-3].replace("/", ".") if module.endswith(".py") else module
    return rel, module


def _ensure_target_module(spec_md: str, candidate: TaskCandidate, intake) -> str:
    """Instructions must TELL the agent where the feature lives: the graded
    tests import a specific module, and an unstated (or - observed live - a
    HALLUCINATED '# File:' comment naming the wrong path) target makes an
    otherwise-solvable task a guessing game. The authoritative path comes from
    the gold patch; any LLM-written '# File:' line is dropped."""
    rel, module = _target_module(candidate, intake)
    if not rel:
        return spec_md
    lines = [ln for ln in spec_md.splitlines()
             if not ln.lstrip().startswith(("# File:", "#File:"))]
    spec_md = "\n".join(lines).rstrip()
    if rel not in spec_md:
        spec_md += (f"\n\n## Target module\nCreate the new file `{rel}`"
                    f" (importable as `{module}`). Do not modify existing files.\n")
    return spec_md


def generate_spec(
    intake,
    candidate: TaskCandidate,
    transport: Transport,
    out_root: Path | None = None,
) -> SpecResult:
    th = gconfig.thresholds()["s3_spec"]
    max_regen = int(th["max_regenerations"])
    model = str(gconfig.models().get("cleanroom_model", "anthropic/claude-sonnet-5.5"))
    visible, hidden = splitmod.split_f2p(
        candidate.f2p_tests, float(gconfig.thresholds()["s4_gym"]["hidden_split_fraction"]))

    # Behavior context = the feature-ABSENT tree (stubs visible, gold bodies not).
    base = _fresh_scratch(f"spec-{candidate.id}")
    shutil.copytree(intake.tree, base,
                    ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__",
                                                  ".pytest_cache", ".tox", "*.egg-info",
                                                  ".github"))
    try:
        reversible = git_apply(base, candidate.gold_patch, reverse=True)
        touched = sorted({ln[6:] for ln in candidate.gold_patch.splitlines()
                          if ln.startswith("+++ b/")})
        stub_sources = {}
        if reversible:
            for rel in touched:
                p = base / rel
                if p.is_file():
                    stub_sources[rel] = p.read_text(encoding="utf-8", errors="replace")
        test_sources = {}
        for rel in splitmod.test_files_of(visible)[:PROMPT_TEST_FILES]:
            p = intake.tree / rel
            if p.is_file():
                test_sources[rel] = p.read_text(encoding="utf-8", errors="replace")
    finally:
        shutil.rmtree(base, ignore_errors=True)

    feedback = ""
    regen = 0
    last: SpecResult | None = None
    # (leak comparison uses _leak_text below: declared interfaces are exempt)
    while regen <= max_regen:
        prompt, artifacts = _spec_prompt(candidate, stub_sources, test_sources, feedback)
        manifest = prompt_manifest_sha256(artifacts)
        try:
            text = transport.complete(model, prompt, 0.7, regen).text
        except TransportError:
            return SpecResult("", {}, 0, "0/0", "0/0", manifest, regen, rejected="INFRA")
        spec_md, req_map = _parse_output(text)
        spec_md = _ensure_target_module(spec_md, candidate, intake)
        rel, module = _target_module(candidate, intake)
        report = leakage(
            _leak_text(spec_md, candidate.entry_interfaces + [rel, module]),
            candidate.gold_patch, n=int(th["leakage_ngram"]))
        align_vis = _alignment(req_map, visible)
        align_hid = _alignment(req_map, hidden)
        last = SpecResult(spec_md, req_map, report.ngram_overlap, align_vis, align_hid,
                          manifest, regen, artifacts=artifacts)
        problems: list[str] = []
        if report.ngram_overlap:
            problems.append(
                "Your spec quotes implementation code (n-gram overlap with the hidden "
                f"solution on: {'; '.join(report.offending[:3])}). Describe behavior, "
                "never code.")
        unmapped = [t for t in candidate.f2p_tests
                    if t not in {x for v in req_map.values() for x in v}]
        if unmapped:
            problems.append("These test ids are not mapped to any requirement: "
                            + ", ".join(unmapped[:8]))
        if not problems:
            break
        feedback = "\n".join(f"- {p}" for p in problems)
        regen += 1
    assert last is not None
    if last.leakage_overlap:
        last.rejected = "LEAKY_SPEC"
    elif last.alignment_map.split("/")[0] != last.alignment_map.split("/")[1] or \
            last.hidden_alignment.split("/")[0] != last.hidden_alignment.split("/")[1]:
        last.rejected = "UNDERSPECIFIED"
    if out_root is not None:
        out_dir = out_root / candidate.id
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "instruction.md").write_text(last.instruction_md, encoding="utf-8")
        (out_dir / "req_map.json").write_text(
            json.dumps(last.req_map, indent=1, sort_keys=True), encoding="utf-8")
    return last
