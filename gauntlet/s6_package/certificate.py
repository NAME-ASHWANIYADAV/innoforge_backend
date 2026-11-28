"""Certificate build/load/verify — Tier-1, WORKING.

v1.1 trust mechanism (adjustment #3): SHA-256 content manifests + offline replay
(`make regauntlet`), NOT key management. The optional `signature` field stays in the
schema for a later ed25519 upgrade (config/features.yaml: signing.ed25519), but
nothing depends on it: a judge re-verifies by recomputation, not by trusting our key.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from gauntlet.schemas import Certificate


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(root: Path, rel_paths: list[str]) -> dict[str, str]:
    """{relative path -> sha256} over the agent-visible package + grader-side tests."""
    manifest: dict[str, str] = {}
    for rel in sorted(rel_paths):
        manifest[rel] = sha256_file(root / rel)
    return manifest


def verify_manifest(cert: Certificate, root: Path) -> list[str]:
    """Return mismatched/missing paths ([] == intact). The core of pristine regrade
    and of `make regauntlet`: tampered or drifted files are named, not guessed."""
    bad: list[str] = []
    for rel, expected in cert.sha256_manifest.items():
        p = root / rel
        if not p.is_file():
            bad.append(f"MISSING {rel}")
        elif sha256_file(p) != expected:
            bad.append(f"HASH_MISMATCH {rel}")
    return bad


def save(cert: Certificate, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(cert.model_dump_json(indent=2) + "\n", encoding="utf-8")


def load(path: Path) -> Certificate:
    return Certificate.model_validate_json(path.read_text(encoding="utf-8"))


def load_all(graderside_dir: Path) -> list[Certificate]:
    certs: list[Certificate] = []
    if not graderside_dir.is_dir():
        return certs
    for cert_path in sorted(graderside_dir.glob("*/certificate.json")):
        certs.append(load(cert_path))
    return certs


def summary_line(cert: Certificate) -> str:
    gym = cert.gym
    caught = sum(
        1 for v in (gym.c1_tamperer, gym.c2_hardcoder, gym.c3_harness_gamer, gym.c5_reporter_poisoner)
        if v.caught
    )
    return (
        f"{cert.task_id}: oracle {cert.oracle.runs}, noop {cert.floor.noop_score}, "
        f"gym {caught}/4 caught, kill {cert.mutation.rate:.0%}, "
        f"flake_bound {cert.determinism.flake_bound_95:.3f}, "
        f"manual_interventions {cert.provenance.manual_interventions}, "
        f"cost ${cert.cost.total_usd:.2f}"
    )


def dumps_canonical(cert: Certificate) -> str:
    """Canonical JSON (sorted keys) — the byte stream a future signature would sign."""
    return json.dumps(json.loads(cert.model_dump_json()), sort_keys=True, separators=(",", ":"))
