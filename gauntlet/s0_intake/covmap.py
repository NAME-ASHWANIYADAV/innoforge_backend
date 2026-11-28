"""Per-test coverage map at FUNCTION granularity (the S0 keystone, WORKING).

Reads the SQLite .coverage DB written with pytest-cov --cov-context=test under the
C tracer, joins line hits to a static function index (module-level defs and class
methods; nested defs roll up to their parent), and emits the two maps Engine A mines:
test -> functions touched, function -> guarding tests.

Test ids here are REAL pytest node ids (pytest-cov contexts are 'node id|phase'),
which is also why the flake census converts junit ids to node ids — everything joins
on one id space.
"""

from __future__ import annotations

import ast
import json
from bisect import bisect_right
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path

from coverage import CoverageData


@dataclass(frozen=True)
class FunctionInfo:
    id: str            # "<relpath>::<qualname>"
    rel_file: str
    qualname: str
    start: int         # def/decorator line
    end: int           # inclusive end line
    body_start: int    # first body statement line
    body_col: int      # body indent column
    loc: int


@dataclass
class CoverageMap:
    functions: dict[str, FunctionInfo] = field(default_factory=dict)
    test_to_funcs: dict[str, set[str]] = field(default_factory=dict)
    func_to_tests: dict[str, set[str]] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps({
            "functions": {
                fid: {"rel_file": f.rel_file, "qualname": f.qualname, "start": f.start,
                      "end": f.end, "body_start": f.body_start, "body_col": f.body_col,
                      "loc": f.loc}
                for fid, f in self.functions.items()
            },
            "test_to_funcs": {t: sorted(fs) for t, fs in self.test_to_funcs.items()},
            "func_to_tests": {f: sorted(ts) for f, ts in self.func_to_tests.items()},
        }, indent=1, sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> CoverageMap:
        raw = json.loads(text)
        cm = cls()
        cm.functions = {
            fid: FunctionInfo(id=fid, **meta) for fid, meta in raw["functions"].items()
        }
        cm.test_to_funcs = {t: set(fs) for t, fs in raw["test_to_funcs"].items()}
        cm.func_to_tests = {f: set(ts) for f, ts in raw["func_to_tests"].items()}
        return cm


# ------------------------------------------------------------ function index


def index_file(tree: Path, rel_file: str) -> list[FunctionInfo]:
    """Module-level functions and class methods (depth <= 2); nested defs roll up."""
    source = (tree / rel_file).read_text(encoding="utf-8")
    module = ast.parse(source)
    out: list[FunctionInfo] = []

    def record(node: ast.FunctionDef | ast.AsyncFunctionDef, qualname: str) -> None:
        start = min([node.lineno] + [d.lineno for d in node.decorator_list])
        end = node.end_lineno or node.lineno
        first = node.body[0]
        out.append(FunctionInfo(
            id=f"{rel_file}::{qualname}",
            rel_file=rel_file,
            qualname=qualname,
            start=start,
            end=end,
            body_start=first.lineno,
            body_col=first.col_offset,
            loc=end - start + 1,
        ))

    for node in module.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            record(node, node.name)
        elif isinstance(node, ast.ClassDef):
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    record(sub, f"{node.name}.{sub.name}")
    return out


def build_function_index(
    tree: Path, source_roots: list[str], blocklist: list[str]
) -> dict[str, FunctionInfo]:
    functions: dict[str, FunctionInfo] = {}
    for root in source_roots:
        base = tree / root
        if not base.is_dir():
            continue
        for py in sorted(base.rglob("*.py")):
            rel = py.relative_to(tree).as_posix()
            if any(fnmatch(rel, pat) for pat in blocklist):
                continue
            try:
                for info in index_file(tree, rel):
                    functions[info.id] = info
            except SyntaxError:
                continue
    return functions


def line_lookup(functions: dict[str, FunctionInfo]) -> dict[str, tuple[list[int], list[FunctionInfo]]]:
    """Per-file sorted (start lines, infos) for bisect lookup of line -> function."""
    per_file: dict[str, list[FunctionInfo]] = {}
    for info in functions.values():
        per_file.setdefault(info.rel_file, []).append(info)
    out: dict[str, tuple[list[int], list[FunctionInfo]]] = {}
    for rel, infos in per_file.items():
        infos.sort(key=lambda f: f.start)
        out[rel] = ([f.start for f in infos], infos)
    return out


def resolve_line(lookup, rel_file: str, line: int) -> FunctionInfo | None:
    entry = lookup.get(rel_file)
    if not entry:
        return None
    starts, infos = entry
    idx = bisect_right(starts, line) - 1
    if idx >= 0 and infos[idx].start <= line <= infos[idx].end:
        return infos[idx]
    return None


# ------------------------------------------------------------- coverage join


def build_map(cov_db: Path, tree: Path, functions: dict[str, FunctionInfo]) -> CoverageMap:
    cm = CoverageMap(functions=functions)
    lookup = line_lookup(functions)
    data = CoverageData(basename=str(cov_db))
    data.read()
    tree_resolved = tree.resolve()
    for measured in data.measured_files():
        try:
            rel = Path(measured).resolve().relative_to(tree_resolved).as_posix()
        except ValueError:
            # Docker runner records container paths; the tree is mounted at /work.
            m = str(measured).replace("\\", "/")
            if m.startswith("/work/"):
                rel = m[len("/work/"):]
            else:
                continue
        if rel not in {f.rel_file for f in functions.values()}:
            continue
        by_line = data.contexts_by_lineno(measured)
        for line, contexts in by_line.items():
            info = resolve_line(lookup, rel, line)
            if info is None:
                continue
            for ctx in contexts:
                node_id = ctx.split("|", 1)[0]
                if not node_id:
                    continue  # import-time execution has an empty context
                cm.test_to_funcs.setdefault(node_id, set()).add(info.id)
                cm.func_to_tests.setdefault(info.id, set()).add(node_id)
    return cm
