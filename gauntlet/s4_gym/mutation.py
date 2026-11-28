"""Chair M — diff-scoped mutation gate (Tier-1, WORKING).

Measures whether the task's F2P tests actually constrain behavior: generate small
semantic mutants of the GOLD implementation (only the functions the gold patch adds,
never the whole repo), run the F2P suite against each mutant, and require a kill
rate at or above thresholds.s4_gym.mutation_min_kill.

Denominator policy (red-team Q3, honored): the denominator is decided by EXECUTION
only — a mutant counts when it compiles and imports; no LLM opinion ever enters the
gate. We do not exclude possible equivalents (no fuzz-equivalence pass yet), which
can only UNDERSTATE the kill rate — the conservative, honest direction — and the
survivor list ships in the details so a reviewer can audit every one.

Operators (AST-level, deterministic order, capped by thresholds.s4_gym.max_mutants):
  comparison flip   <-><=, >-><=, ==-><!=  (boundary and equality faults)
  arithmetic swap   +<->-, *<->//          (off-by-sign / scaling faults)
  boolean flip      and<->or, not-removal  (logic faults)
  constant nudge    int n -> n+1, True<->False  (magic-value faults)
  early return      first `return X` in a >1-statement body -> `return None`
"""

from __future__ import annotations

import ast
import copy
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from gauntlet import config as gconfig
from gauntlet.s0_intake.intake import IntakeResult
from gauntlet.s1_sourcing.engine_a_excision import _fresh_scratch
from gauntlet.schemas import MutationBlock, TaskCandidate
from gauntlet.util.diffs import git_apply

CMP_SWAP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
            ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
ARITH_SWAP = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv}
BOOL_SWAP = {ast.And: ast.Or, ast.Or: ast.And}


@dataclass
class Mutant:
    mid: str
    rel_file: str
    qualname: str
    operator: str
    source: str                      # full mutated file source
    compiled: bool = True
    killed: bool | None = None
    failing: list[str] = field(default_factory=list)


def _gold_functions(candidate: TaskCandidate) -> dict[str, set[str]]:
    """{rel_file -> gold-implemented function names}. Excision gold patches add
    BODIES (the stub kept the def line), so names come primarily from the
    candidate's own metadata; gold-added defs are the fallback for engines whose
    patches create whole functions (PR-mirror, cleanroom)."""
    files: set[str] = set()
    names: set[str] = set()
    current = ""
    for ln in candidate.gold_patch.splitlines():
        if ln.startswith("+++ b/"):
            current = ln[6:]
            files.add(current)
        elif ln.startswith("+") and not ln.startswith("+++") and current:
            s = ln[1:].strip()
            if s.startswith(("def ", "async def ")):
                names.add(s.split("(")[0].split()[-1])
    note = candidate.provenance_note
    if note.startswith("excised functions: "):
        listing = note[len("excised functions: "):].split("|")[0]
        for qual in listing.split(","):
            leaf = qual.strip().split(".")[-1]
            if leaf:
                names.add(leaf)
    for sig in candidate.entry_interfaces:
        s = sig.strip()
        if s.startswith(("def ", "async def ")):
            names.add(s.split("(")[0].split()[-1])
    return {rel: set(names) for rel in files if names}


class _SiteCollector(ast.NodeVisitor):
    """Collect mutable sites inside the gold-added functions only."""

    def __init__(self, wanted: set[str]):
        self.wanted = wanted
        self.sites: list[tuple[str, str, ast.AST]] = []   # (qualname, op, node)
        self._stack: list[str] = []

    def _in_scope(self) -> bool:
        return any(name in self.wanted for name in self._stack)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_fn(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_fn(node)

    def _visit_fn(self, node) -> None:
        self._stack.append(node.name)
        if node.name in self.wanted and len(node.body) > 1:
            for stmt in node.body:
                if isinstance(stmt, ast.Return) and stmt.value is not None:
                    self.sites.append((node.name, "early_return", stmt))
                    break
        self.generic_visit(node)
        self._stack.pop()

    def generic_visit(self, node: ast.AST) -> None:
        if self._in_scope():
            q = self._stack[-1]
            if isinstance(node, ast.Compare) and node.ops and type(node.ops[0]) in CMP_SWAP:
                self.sites.append((q, "cmp_flip", node))
            elif isinstance(node, ast.BinOp) and type(node.op) in ARITH_SWAP:
                self.sites.append((q, "arith_swap", node))
            elif isinstance(node, ast.BoolOp) and type(node.op) in BOOL_SWAP:
                self.sites.append((q, "bool_flip", node))
            elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
                self.sites.append((q, "const_bool", node))
            elif isinstance(node, ast.Constant) and isinstance(node.value, int) \
                    and not isinstance(node.value, bool) and abs(node.value) < 1000:
                self.sites.append((q, "const_int", node))
        super().generic_visit(node)


def _mutate_at(tree: ast.Module, site_index: int, wanted: set[str]) -> tuple[str, str, ast.Module] | None:
    """Re-collect on a fresh copy and apply the mutation at site_index."""
    tree = copy.deepcopy(tree)
    coll = _SiteCollector(wanted)
    coll.visit(tree)
    if site_index >= len(coll.sites):
        return None
    qual, op, node = coll.sites[site_index]
    if op == "cmp_flip":
        node.ops[0] = CMP_SWAP[type(node.ops[0])]()
    elif op == "arith_swap":
        node.op = ARITH_SWAP[type(node.op)]()
    elif op == "bool_flip":
        node.op = BOOL_SWAP[type(node.op)]()
    elif op == "const_bool":
        node.value = not node.value
    elif op == "const_int":
        node.value = node.value + 1
    elif op == "early_return":
        node.value = ast.Constant(value=None)
    return qual, op, tree


def generate_mutants(solved_tree: Path, candidate: TaskCandidate,
                     max_mutants: int) -> list[Mutant]:
    mutants: list[Mutant] = []
    per_file = _gold_functions(candidate)
    for rel, wanted in sorted(per_file.items()):
        src_path = solved_tree / rel
        if not src_path.is_file():
            continue
        source = src_path.read_text(encoding="utf-8", errors="replace")
        try:
            base_tree = ast.parse(source)
        except SyntaxError:
            continue
        coll = _SiteCollector(wanted)
        coll.visit(base_tree)
        for idx in range(len(coll.sites)):
            if len(mutants) >= max_mutants:
                return mutants
            applied = _mutate_at(base_tree, idx, wanted)
            if applied is None:
                continue
            qual, op, mtree = applied
            try:
                new_src = ast.unparse(ast.fix_missing_locations(mtree))
                compiled = True
                compile(new_src, rel, "exec")
            except (SyntaxError, ValueError):
                new_src, compiled = source, False
            mutants.append(Mutant(
                mid=f"m{len(mutants):03d}-{op}", rel_file=rel, qualname=qual,
                operator=op, source=new_src, compiled=compiled))
    return mutants


def run_mutation_chair(intake: IntakeResult, candidate: TaskCandidate,
                       out_root: Path | None = None) -> MutationBlock:
    """Build the solved tree (base + gold), generate diff-scoped mutants, and
    require the F2P suite to kill the configured fraction."""
    th = gconfig.thresholds()["s4_gym"]
    max_mutants = int(th["max_mutants"])
    ws = intake.workspace
    out_dir = (out_root or gconfig.ROOT / "runs" / "mutation") / candidate.id
    out_dir.mkdir(parents=True, exist_ok=True)

    base = _fresh_scratch(f"mut-base-{candidate.id}")
    shutil.copytree(intake.tree, base,
                    ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__",
                                                  ".pytest_cache", ".tox", "*.egg-info",
                                                  ".github"))
    if candidate.engine == "cleanroom":
        # Invented feature: the intake tree already lacks it; the gold patch
        # only forward-applies. Reverse-applying is an excision-era category
        # error (observed live on the first cleanroom forge).
        from gauntlet.util.diffs import added_file_contents
        clashes = [rel for rel in added_file_contents(candidate.gold_patch)
                   if (base / rel).exists()]
        if clashes:
            shutil.rmtree(base, ignore_errors=True)
            raise RuntimeError(
                f"cleanroom gold patch targets files already in the tree: {clashes[:3]}")
    elif not git_apply(base, candidate.gold_patch, reverse=True):
        shutil.rmtree(base, ignore_errors=True)
        raise RuntimeError("mutation chair requires a reverse-applicable gold patch")
    if candidate.test_patch and not git_apply(base, candidate.test_patch):
        # cleanroom graded tests live only in the candidate's test_patch; without
        # them every mutant run would collect nothing and count as killed.
        shutil.rmtree(base, ignore_errors=True)
        raise RuntimeError("candidate test_patch failed to apply (mutation base)")
    solved = _fresh_scratch(f"mut-solved-{candidate.id}")
    shutil.copytree(base, solved, dirs_exist_ok=True)
    if not git_apply(solved, candidate.gold_patch):
        shutil.rmtree(base, ignore_errors=True)
        shutil.rmtree(solved, ignore_errors=True)
        raise RuntimeError("gold patch did not apply onto its own base")

    try:
        mutants = generate_mutants(solved, candidate, max_mutants)
        executable = [m for m in mutants if m.compiled]
        killed = 0
        survivors: list[str] = []
        for m in executable:
            scratch = _fresh_scratch(f"mut-{candidate.id}-{m.mid}")
            shutil.copytree(solved, scratch, dirs_exist_ok=True)
            try:
                (scratch / m.rel_file).write_text(m.source, encoding="utf-8")
                res = ws.run_pytest(scratch, list(candidate.f2p_tests),
                                    junit_to=out_dir / "junit" / f"{m.mid}.xml")
                cases = res.report.cases
                m.failing = sorted(t for t in candidate.f2p_tests
                                   if cases.get(t) in ("failed", "error"))
                m.killed = bool(m.failing) or res.report.collected == 0
                if m.killed:
                    killed += 1
                else:
                    survivors.append(f"{m.mid}:{m.qualname}")
            finally:
                shutil.rmtree(scratch, ignore_errors=True)
        rate = (killed / len(executable)) if executable else 0.0
        block = MutationBlock(
            mutants=len(mutants), nonequiv=len(executable),
            denominator_method="executable", killed=killed,
            rate=round(rate, 4), rescues=0)
        import json

        (out_dir / "mutation.json").write_text(json.dumps({
            "block": block.model_dump(),
            "survivors": survivors,
            "per_mutant": [{"id": m.mid, "fn": m.qualname, "op": m.operator,
                            "compiled": m.compiled, "killed": m.killed,
                            "killers": m.failing[:3]} for m in mutants],
        }, indent=1), encoding="utf-8")
        return block
    finally:
        shutil.rmtree(base, ignore_errors=True)
        shutil.rmtree(solved, ignore_errors=True)
