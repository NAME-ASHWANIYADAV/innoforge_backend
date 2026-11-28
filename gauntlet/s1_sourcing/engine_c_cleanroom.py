"""Engine C — Cleanroom Seam-Extension fallback (Tier-2 flag: engine_c_cleanroom).

For small/starter supplied repos where excision (A) and PR-mirror (B) starve. Three
ISOLATED LLM roles with disjoint, hash-manifested contexts, all through the same
cached Transport stack as the rollout runner (key-ready, replayable, Fake-testable):

  Spec-Author   sees ONLY the package's public interface digest (signatures, never
                bodies) -> proposes ONE new feature: Requirements + Interface + a NEW
                target module path.
  Implementer   sees ONLY the spec -> answers with a unified diff creating the
                reference implementation. Never sees the tests.
  Test-Author   sees ONLY the spec + interface digest -> answers with a pytest file.
                Never sees the implementation.

The barrier is auditable (per-role prompt SHA-256 manifest) and honest about what it
is: it decorrelates WORKFLOWS, not pretraining knowledge — which is why acceptance is
still decided by the same execution conviction as every other engine:

  GREEN   reference implementation passes the blind tests (cross-validation: the
          implementation satisfies tests it never saw -> measured spec clarity)
  RED     with the implementation reverse-applied, every blind test fails
  COUNT   collected == base + number of new tests (SILENT_DESELECT invariant)
  GUARDS  a sample of the existing suite still passes with the feature applied
"""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from gauntlet import config as gconfig
from gauntlet.s0_intake import covmap
from gauntlet.s0_intake.intake import IntakeResult
from gauntlet.s1_sourcing.engine_a_excision import _fresh_scratch
from gauntlet.s3_spec.specgen import prompt_manifest_sha256
from gauntlet.s5_calibration.rollout import extract_diff
from gauntlet.s5_calibration.transport import Transport, TransportError
from gauntlet.s6_package import ledger as ledgermod
from gauntlet.s6_package.emit_format import hidden_test_filename
from gauntlet.schemas import LedgerRow, ReasonCode, TaskCandidate

P2P_SAMPLE = 10
INTERFACE_CHAR_CAP = 9000


@dataclass
class CleanroomArtifacts:
    spec_md: str = ""
    impl_diff: str = ""
    test_source: str = ""
    target_file: str = ""
    interfaces: list[str] = field(default_factory=list)
    manifests: dict[str, str] = field(default_factory=dict)  # role -> context sha256
    reserved: bool = False  # this candidate holds the used_targets.txt reservation
    fail_detail: str = ""   # one line of evidence for the reason code (trace only)
    impl_raw: str = ""      # raw implementer reply (persisted for extraction triage)
    test_raw: str = ""      # raw test-author reply


# ------------------------------------------------------------------ contexts


def interface_digest(intake: IntakeResult) -> str:
    """Public signatures only - bodies never enter any cleanroom prompt."""
    functions = covmap.build_function_index(
        intake.tree, intake.cfg.source_roots, intake.cfg.excision_blocklist)
    per_file: dict[str, list[str]] = {}
    for info in functions.values():
        lines = (intake.tree / info.rel_file).read_text(
            encoding="utf-8", errors="replace").splitlines()
        sig = ""
        for line in lines[info.start - 1 : info.body_start - 1]:
            s = line.strip()
            if s.startswith(("def ", "async def ", "class ")):
                sig = s
                break
        per_file.setdefault(info.rel_file, []).append(f"  {sig or info.qualname}")
    parts: list[str] = []
    for rel in sorted(per_file):
        parts.append(rel)
        parts.extend(sorted(set(per_file[rel])))
    return "\n".join(parts)[:INTERFACE_CHAR_CAP]


# Per-candidate territory steering. Observed live (round 6): with a free
# choice, half the candidates independently invent the same "obvious" feature
# (a spinner - timing-dependent, so blind agreement AND the determinism chair
# both reject it) or try to extend existing modules. Twelve deterministic,
# pure input->output territories; candidate k gets THEMES[(k-1) % 12].
THEMES = [
    "a new parameter type that parses a structured string (such as key=value "
    "pairs or byte sizes) into Python data",
    "a pure text-formatting helper for CLI output (tables, columns, "
    "indentation) returning deterministic strings",
    "validation helpers for option values that raise precise, exactly-worded "
    "error messages",
    "a pure function that renders a command's options as a Markdown reference "
    "section",
    "a deterministic masking/redaction helper for sensitive values in command "
    "output",
    "a parser that validates environment-variable mapping declarations and "
    "reports exact errors",
    "a pure string helper that shell-quotes a command invocation for display",
    "a deterministic resolver that expands unambiguous command-name prefixes "
    "against a fixed list",
    "a pure helper that compares two argument lists and reports their "
    "differences as stable text",
    "a converter that serializes a mapping of parameter values to a sorted, "
    "stable JSON string",
    "a pure sanitizer that turns arbitrary command paths into file-safe slug "
    "strings",
    "a duration-string parser (such as '1h30m') returning exact numeric "
    "results with precise error messages",
]


def spec_prompt(digest: str, seam_hint: str | None,
                taken: list[str] | None = None) -> str:
    hint = f"\nFocus area requested by the operator: {seam_hint}\n" if seam_hint else ""
    if taken:
        hint += ("\nAlready produced by this factory (your feature must differ in"
                 " behaviour and target area, not just wording):\n"
                 + "".join(f"- {t}\n" for t in taken))
    return (
        "You are the Spec-Author in a cleanroom task factory. Below is the PUBLIC\n"
        "interface digest of a Python package (signatures only - you cannot see any\n"
        "implementation). Propose ONE small, realistic NEW feature that extends this\n"
        "package: new behavior that does not already exist in the digest.\n"
        "\nHARD CONSTRAINTS (violations are auto-rejected by the pipeline):\n"
        "1. target_file must be a path that does NOT appear anywhere in the digest -\n"
        "   you are creating a brand-new module, never extending an existing file.\n"
        "2. The feature must be PURE and DETERMINISTIC: plain input -> output.\n"
        "   No timers, threads, animation, randomness, clocks, terminal size or\n"
        "   cursor state, network, or filesystem. Identical calls must produce\n"
        "   byte-identical results on every run.\n" + hint +
        "\nRespond in EXACTLY this structure:\n"
        "## Feature\n<one line>\n"
        "## Requirements\nR1. ...\nR2. ...\nR3. ...\n"
        "## Interface\n"
        "target_file: <a NEW .py path under the package source tree; the module\n"
        "name must be PUBLIC - it must not start with an underscore>\n"
        "def <name>(<args>)   (one line per new public function, full defaults)\n"
        "## Examples\n"
        "EXACT doctest-style examples - at least one per requirement, three or\n"
        "more total. These are the BINDING CONTRACT: the implementation must\n"
        "reproduce them byte-for-byte and the tests will assert them verbatim.\n"
        ">>> func(arg)\n"
        "'exact return value'\n"
        "Pin every detail a test could check: exact spacing, exact exception\n"
        "types and messages, exact return types. Leave NOTHING to taste.\n"
        "## Out of scope\n<one line>\n"
        "\nPUBLIC INTERFACE DIGEST:\n" + digest
    )


def impl_prompt(spec_md: str) -> str:
    # Full-file output, not a diff: cleanroom features are NEW modules, and
    # weak models reliably produce complete files while fumbling hunk headers
    # (observed live: BUILD_FAIL on malformed diffs). We synthesize the
    # new-file diff ourselves, so gold_patch quality is structural, not luck.
    return (
        "You are the Implementer in a cleanroom task factory. Implement the feature\n"
        "specified below. You see ONLY the spec - no tests exist yet. Respond with ONE\n"
        "```python fenced block: the COMPLETE contents of the new module named by\n"
        "target_file in the Interface section. Implement exactly the Requirements;\n"
        "no extra features, no commentary outside the code block.\n"
        "The module's FIRST line must be: from __future__ import annotations\n"
        "(so class-name annotations inside the class body never NameError).\n"
        "\nSPEC:\n" + spec_md
    )


def test_prompt(spec_md: str, digest: str) -> str:
    return (
        "You are the Test-Author in a cleanroom task factory. Write pytest tests for\n"
        "the feature specified below. You see ONLY the spec and the package's public\n"
        "interface digest - NOT the implementation. Respond with ONE ```python fenced\n"
        "block: a complete pytest file importing the new interface from the\n"
        "target_file's module path. Write ONE focused test per numbered requirement\n"
        "(two only when a requirement truly has two distinct cases) - never more than\n"
        "ten tests total. Assert ONLY what the spec pins, byte-for-byte where it does;\n"
        "where the spec leaves a detail unpinned (spacing, ordering, wording), do NOT\n"
        "assert it. Each test carries a docstring with What/How/Why lines.\n"
        "\nSPEC:\n" + spec_md + "\n\nPUBLIC INTERFACE DIGEST (context only):\n" + digest
    )


# ------------------------------------------------------------------- parsing


def parse_spec(spec_md: str) -> tuple[str, list[str]]:
    """Returns (target_file, interface signatures). Empty target on parse failure."""
    target = ""
    m = re.search(r"target_file:\s*(\S+\.py)", spec_md)
    if m:
        target = m.group(1).strip().lstrip("./")
    sigs = [ln.strip() for ln in spec_md.splitlines()
            if ln.strip().startswith(("def ", "async def "))]
    return target, sigs


def extract_python_block(text: str) -> str | None:
    """Code from a model reply, whatever its wrapping: ```python / ```py /
    bare ``` fences (the largest parseable block wins), or the whole reply
    when it is directly valid Python - observed live: the implementer
    returning a clean, fence-free module, which the old fence-only extractor
    rejected as BUILD_FAIL for two full rounds. Every path must survive
    ast.parse, so prose never gets through."""
    import ast
    cleaned = re.sub(r"<think>.*?</think>", "", text,
                     flags=re.DOTALL | re.IGNORECASE)
    best: str | None = None
    for m in re.finditer(r"```[ \t]*([A-Za-z0-9_+-]*)[ \t]*\r?\n(.*?)(?:```|\Z)",
                         cleaned, re.DOTALL):
        lang = (m.group(1) or "").lower()
        if lang not in ("", "python", "py", "python3"):
            continue
        body = m.group(2).strip()
        if not body:
            continue
        try:
            ast.parse(body)
        except SyntaxError:
            continue
        if best is None or len(body) > len(best):
            best = body
    if best:
        return best + "\n"
    whole = cleaned.strip()
    if whole:
        try:
            ast.parse(whole)
            return whole + "\n"
        except SyntaxError:
            pass
        # Salvage: a short preamble line before an otherwise-clean module.
        lines = whole.splitlines()
        for i, ln in enumerate(lines):
            if ln.startswith(("from ", "import ", "def ", "class ", '"""')):
                cand = "\n".join(lines[i:]).strip()
                try:
                    ast.parse(cand)
                    return cand + "\n"
                except SyntaxError:
                    break
    return None


def new_file_diff(rel_path: str, content: str) -> str:
    body = content.splitlines()
    plus = "\n".join("+" + ln for ln in body)
    return (f"--- /dev/null\n+++ b/{rel_path}\n"
            f"@@ -0,0 +1,{len(body)} @@\n{plus}\n")


def _count_tests(source: str) -> int:
    import ast
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return 0
    return sum(1 for node in ast.walk(tree)
               if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
               and node.name.startswith("test_"))


# ---------------------------------------------------------------------- run


def run_cleanroom(
    intake: IntakeResult,
    transport: Transport,
    n_candidates: int = 1,
    seam_hint: str | None = None,
) -> tuple[list[TaskCandidate], Path]:
    if not gconfig.tier2_enabled("engine_c_cleanroom"):
        raise RuntimeError(
            "Engine C is Tier-2: set tier2.engine_c_cleanroom: true in config/features.yaml")
    model = str(gconfig.models().get("cleanroom_model", "anthropic/claude-sonnet-5.5"))
    out_dir = (gconfig.ROOT / "runs" / "cleanroom" /
               f"{intake.cfg.name}-{intake.profile.commit_sha[:10]}")
    (out_dir / "candidates").mkdir(parents=True, exist_ok=True)
    ledger_path = out_dir / "ledger.csv"
    digest = interface_digest(intake)

    accepted: list[TaskCandidate] = []
    # Seed from prior rounds: earlier accepts steer new specs away from taken
    # territory at the PROMPT level (used_targets.txt only guards file paths),
    # and candidate numbering continues after them, so a new round can never
    # overwrite an accepted candidate's artifacts (observed live: a round-11
    # accept silently replaced round-10's under the same id).
    import json as _json
    start = 1
    for p in sorted((out_dir / "candidates").glob(f"{intake.cfg.name}-clr-*.json")):
        try:
            prior = TaskCandidate.model_validate(
                _json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            continue
        accepted.append(prior)
        tail = prior.id.rsplit("-", 1)[-1]
        if tail.isdigit():
            start = max(start, int(tail) + 1)
    prior_n = len(accepted)

    for idx in range(start, start + n_candidates):
        cand_id = f"{intake.cfg.name}-clr-{idx:03d}"
        reason = _one_candidate(intake, transport, model, digest, seam_hint,
                                cand_id, out_dir, accepted)
        ledgermod.append(ledger_path, LedgerRow(
            candidate_id=cand_id, repo=intake.cfg.name, engine="cleanroom",
            stage_died=None if reason is None else "S1-cleanroom",
            reason_code=reason if reason else ReasonCode.ACCEPTED,
            accepted=reason is None,
        ))
    return accepted[prior_n:], out_dir


def _one_candidate(
    intake: IntakeResult,
    transport: Transport,
    model: str,
    digest: str,
    seam_hint: str | None,
    cand_id: str,
    out_dir: Path,
    accepted: list[TaskCandidate],
) -> ReasonCode | None:
    """Wrapper: run one candidate and ALWAYS persist its role artifacts under
    out_dir/trace/<cand_id>/ - rejects must be diagnosable, not vanish."""
    art = CleanroomArtifacts()
    reason: ReasonCode | None = ReasonCode.BUILD_FAIL
    try:
        try:
            reason = _one_candidate_impl(intake, transport, model, digest,
                                         seam_hint, cand_id, out_dir, accepted, art)
        except Exception as exc:  # noqa: BLE001 - one candidate's crash must
            # never kill the round (observed live: a GUARDS-stage KeyError
            # aborted all remaining candidates). Ledgered, evidenced, moved on.
            art.fail_detail = f"crash: {type(exc).__name__}: {str(exc)[:180]}"
            reason = ReasonCode.BUILD_FAIL
        return reason
    finally:
        trace = out_dir / "trace" / cand_id
        trace.mkdir(parents=True, exist_ok=True)
        (trace / "spec.md").write_text(art.spec_md or "", encoding="utf-8")
        (trace / "impl.diff").write_text(art.impl_diff or "", encoding="utf-8")
        (trace / "tests.py").write_text(art.test_source or "", encoding="utf-8")
        if art.impl_raw and not art.impl_diff:
            (trace / "impl_raw.txt").write_text(art.impl_raw, encoding="utf-8")
        if art.test_raw and not art.test_source:
            (trace / "test_raw.txt").write_text(art.test_raw, encoding="utf-8")
        outcome = (f"target_file: {art.target_file}\n"
                   f"reason: {reason.value if reason else 'ACCEPTED'}\n")
        if art.fail_detail:
            outcome += f"detail: {art.fail_detail}\n"
        (trace / "outcome.txt").write_text(outcome, encoding="utf-8")
        if reason is not None and art.reserved and art.target_file:
            # Release the dedupe reservation on ANY failure (transport included):
            # a later round must be free to retry this target. Accepted targets
            # keep their reservation across rounds.
            used = out_dir / "used_targets.txt"
            seen = set(used.read_text(encoding="utf-8").split()) if used.exists() else set()
            seen.discard(art.target_file)
            used.write_text(" ".join(sorted(seen)), encoding="utf-8")


def _one_candidate_impl(
    intake: IntakeResult,
    transport: Transport,
    model: str,
    digest: str,
    seam_hint: str | None,
    cand_id: str,
    out_dir: Path,
    accepted: list[TaskCandidate],
    art: CleanroomArtifacts,
) -> ReasonCode | None:
    try:
        # Role 1 - Spec-Author (context: digest only). Per-candidate sample
        # indexes keep completions cache-distinct; the taken-list forces the
        # official "substantively different tasks" rule at the source.
        idx = int(cand_id.rsplit("-", 1)[-1])
        taken = [f"{c.entry_interfaces[0]} (in {c.id})" if c.entry_interfaces else c.id
                 for c in accepted]
        # Each candidate explores its own territory unless the operator pinned one.
        seam = seam_hint or THEMES[(idx - 1) % len(THEMES)]
        p_spec = spec_prompt(digest, seam, taken)
        art.manifests["spec_author"] = prompt_manifest_sha256({"prompt": p_spec})
        art.spec_md = transport.complete(model, p_spec, 0.7, idx * 3).text
        art.target_file, art.interfaces = parse_spec(art.spec_md)
        if not art.target_file or not art.interfaces:
            art.fail_detail = "spec parse: no target_file or no interface signatures"
            return ReasonCode.UNDERSPECIFIED
        if (intake.tree / art.target_file).exists():
            art.fail_detail = f"target already exists in repo: {art.target_file}"
            return ReasonCode.DUPLICATE  # must be genuinely new
        used = (out_dir / "used_targets.txt")
        seen = set(used.read_text(encoding="utf-8").split()) if used.exists() else set()
        if art.target_file in seen:
            return ReasonCode.DUPLICATE  # same module as an earlier candidate this run
        used.write_text(" ".join(sorted(seen | {art.target_file})), encoding="utf-8")
        art.reserved = True

        # Role 2 - Implementer (context: spec only; never tests)
        p_impl = impl_prompt(art.spec_md)
        art.manifests["implementer"] = prompt_manifest_sha256({"prompt": p_impl})
        impl_text = transport.complete(model, p_impl, 0.7, idx * 3 + 1).text
        art.impl_raw = impl_text
        impl_source = extract_python_block(impl_text) or ""
        if not impl_source.strip():
            # tolerate a model that answered in diff form anyway
            art.impl_diff = extract_diff(impl_text) or ""
        else:
            art.impl_diff = new_file_diff(art.target_file, impl_source)
        if not art.impl_diff:
            art.fail_detail = (f"implementer: no python block or diff extracted "
                               f"from {len(impl_text)}-char reply")
            return ReasonCode.BUILD_FAIL

        # Role 3 - Test-Author (context: spec + digest; never the implementation)
        p_test = test_prompt(art.spec_md, digest)
        if art.impl_diff.strip() and art.impl_diff.strip() in p_test:
            raise RuntimeError("cleanroom barrier violated: implementation leaked into test prompt")
        art.manifests["test_author"] = prompt_manifest_sha256({"prompt": p_test})
        test_text = transport.complete(model, p_test, 0.7, idx * 3 + 2).text
        art.test_raw = test_text
        art.test_source = extract_python_block(test_text) or ""
        n_tests = _count_tests(art.test_source)
        if not art.test_source or n_tests == 0:
            art.fail_detail = (f"test author: no tests extracted from "
                               f"{len(test_text)}-char reply")
            return ReasonCode.WEAK_ASSERTS
    except TransportError as terr:
        art.fail_detail = f"transport: {str(terr)[:200]}"
        return ReasonCode.BUILD_FAIL

    # ---------------- conviction: execution decides, barrier only decorates -----
    ws = intake.workspace
    scratch = _fresh_scratch(f"clr-{cand_id}")
    shutil.copytree(
        intake.tree, scratch,
        ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", ".pytest_cache",
                                      ".tox", "*.egg-info", ".github"),
    )
    junit_dir = out_dir / "junit" / cand_id
    try:
        from gauntlet.util.diffs import git_apply

        base_collected = ws.collect_count(scratch)
        if not git_apply(scratch, art.impl_diff):
            art.fail_detail = "git apply: synthesized impl diff rejected"
            return ReasonCode.BUILD_FAIL
        test_rel = f"{intake.cfg.test_roots[0]}/{hidden_test_filename('test_cleanroom', cand_id)}"
        (scratch / test_rel).parent.mkdir(parents=True, exist_ok=True)
        (scratch / test_rel).write_text(art.test_source, encoding="utf-8")

        # IMPORT SMOKE - the new module must import at all; a hallucinated
        # internal import (observed live: click._compat.hide_cursor) is an
        # implementation defect, classified BUILD_FAIL, not a count anomaly.
        module = art.target_file
        for proot in intake.cfg.pythonpath_roots:
            prefix = proot.rstrip("/") + "/"
            if module.startswith(prefix):
                module = module[len(prefix):]
                break
        module = module[:-3].replace("/", ".")
        import subprocess as _sp
        smoke = _sp.run([str(ws.python), "-c", f"import {module}"],
                        cwd=scratch, env=ws.env_for(scratch), capture_output=True,
                        text=True, encoding="utf-8", errors="replace",
                        timeout=120, check=False)
        if smoke.returncode != 0:
            err_lines = (smoke.stderr or "").strip().splitlines()
            art.fail_detail = "import smoke: " + (
                err_lines[-1][:200] if err_lines else "failed with no stderr")
            return ReasonCode.BUILD_FAIL

        # COUNT - the new tests must all be collected. Parametrization expands
        # one def into many collected items, so the invariant is measured by
        # pytest's own per-file collection, not by AST def-counting: the file
        # must collect at least as many items as it defines test functions,
        # and the whole-tree count must grow by exactly that file's items.
        file_count = ws.collect_count(scratch, target=test_rel)
        chk = ws.collect_count(scratch)
        if file_count < n_tests or chk != base_collected + file_count:
            art.fail_detail = (f"collection: file={file_count} defs={n_tests} "
                               f"tree={chk} base={base_collected}")
            return ReasonCode.SILENT_DESELECT

        # GREEN - the reference passes tests it never saw
        green = ws.run_pytest(scratch, [test_rel], junit_to=junit_dir / "green.xml")
        g = green.report
        if g.collected == 0 or not g.clean_pass:
            failing = [t.rsplit("::", 1)[-1] for t, s in sorted(g.cases.items())
                       if s != "passed"][:3]
            art.fail_detail = ("blind agreement: tests failing on reference: "
                              + (", ".join(failing) or "none collected"))
            return ReasonCode.UNDERSPECIFIED  # blind agreement failed: spec too ambiguous
        f2p = sorted(g.cases)  # the blind test ids, proven green on the reference

        # GUARDS - a sample of the existing suite stays green with the feature in
        existing = _existing_sample(intake)
        if existing:
            guard = ws.run_pytest(scratch, existing, junit_to=junit_dir / "guards.xml")
            if not all(guard.report.cases.get(t) == "passed" for t in existing):
                return ReasonCode.SEAM_OVERFLOW

        # RED - without the implementation, every blind test must fail
        if not git_apply(scratch, art.impl_diff, reverse=True):
            return ReasonCode.BUILD_FAIL
        # Without the feature the module may fail at import (collection error) - that
        # still means every blind test fails; what can never happen is a PASS.
        red = ws.run_pytest(scratch, [test_rel], junit_to=junit_dir / "red.xml")
        r = red.report
        if r.collected == 0 or r.passed > 0 or any(
            r.cases.get(t) == "passed" for t in f2p
        ):
            return ReasonCode.WEAK_ASSERTS  # tests (partially) pass without the feature
        candidate = TaskCandidate(
            id=cand_id,
            repo_url=intake.profile.repo_url,
            base_commit=intake.profile.commit_sha,
            engine="cleanroom",
            archetype="local",
            gold_patch=art.impl_diff,
            test_patch=new_file_diff(test_rel, art.test_source),
            f2p_tests=f2p,
            p2p_count=intake.profile.test_count,
            entry_interfaces=art.interfaces[:5],
            loc_changed=sum(1 for ln in art.impl_diff.splitlines()
                            if ln.startswith("+") and not ln.startswith("+++")),
            files_touched=1,
            feature_last_commit_date=None,  # the feature never existed anywhere
            provenance_note=("cleanroom triple (spec/impl/tests in isolated contexts); "
                            f"barrier manifests: {json.dumps(art.manifests)[:220]}"),
        )
        (out_dir / "candidates" / f"{cand_id}.json").write_text(
            candidate.model_dump_json(indent=2) + "\n", encoding="utf-8")
        (out_dir / "candidates" / f"{cand_id}.spec.md").write_text(
            art.spec_md, encoding="utf-8")
        accepted.append(candidate)
        return None
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _existing_sample(intake: IntakeResult) -> list[str]:
    """A small sample of existing suite ids for the GUARDS pass. Repos with
    skip_covmap write an empty testmap ("{}"), so fall back to the census
    test ids; full-suite protection still lands in forge's Harbor regression
    phase either way."""
    testmap = Path(intake.art_dir) / "testmap.json"
    quarantined = set(intake.profile.quarantined_flakes)
    if testmap.is_file():
        try:
            cmap = covmap.CoverageMap.from_json(testmap.read_text(encoding="utf-8"))
            ids = [t for t in sorted(cmap.test_to_funcs) if t not in quarantined]
            if ids:
                return ids[:P2P_SAMPLE]
        except (KeyError, ValueError):
            pass    # empty/old-format map: use the census fallback below
    try:
        from gauntlet.runners.junit import parse_junit
        report = parse_junit(Path(intake.art_dir) / "suite-seed1.xml",
                             tree_root=intake.tree)
        ids = [t for t, status in sorted(report.cases.items())
               if status == "passed" and t not in quarantined]
        return ids[:P2P_SAMPLE]
    except (OSError, ValueError, KeyError):
        return []   # no census junit either: GUARDS is skipped, forge's
                    # full-suite Harbor regression still protects the repo
