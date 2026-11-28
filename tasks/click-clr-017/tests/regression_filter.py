"""Verifier-side collection filter: the regression phase runs EXACTLY the
pass_to_pass list. A whole-tree run would include tests the census
quarantined (order-sensitive, platform- or container-environment-dependent)
and fail honest oracles on environment noise - observed live: upstream pager
tests failing in the slim image and zeroing a correct oracle's reward."""
import json
from pathlib import Path

_P2P = None


def _keep():
    global _P2P
    if _P2P is None:
        raw = json.loads(Path("/tests/pass_to_pass.json").read_text())
        _P2P = {t[len("/tests/"):] if t.startswith("/tests/") else t for t in raw}
        extra = Path("/tests/container_quarantine.txt")
        if extra.is_file():
            _P2P -= {ln.strip() for ln in extra.read_text().splitlines() if ln.strip()}
    return _P2P


def pytest_collection_modifyitems(config, items):
    keep = _keep()
    kept, dropped = [], []
    for item in items:
        (kept if item.nodeid in keep else dropped).append(item)
    if dropped:
        config.hook.pytest_deselected(items=dropped)
    items[:] = kept
