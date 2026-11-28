"""Model transports for S5 calibration rollouts.

Three layers, so everything is testable and replayable without a network:
  OpenRouterTransport  real calls (needs OPENROUTER_API_KEY in the environment)
  FakeTransport        scripted completions for the test suite
  CachedTransport      wraps any transport; every completion is cached by content
                       hash and can be replayed byte-identically (strict replay mode
                       serves ONLY the cache - the Demo Day no-network guarantee).

Model ids and sample counts are NEVER hardcoded here - they come from
config/models.yaml and config/calibration.yaml via the caller.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


class TransportError(RuntimeError):
    """Infrastructure failure (network, auth, provider) - maps to RolloutVerdict
    'infra_failure': never counted as task difficulty."""


@dataclass(frozen=True)
class Completion:
    text: str
    prompt_tokens: int
    completion_tokens: int
    cached: bool = False


class Transport(Protocol):
    def complete(self, model: str, prompt: str, temperature: float, sample_idx: int,
                 max_tokens: int = 16384) -> Completion: ...


def _env_file_keys() -> dict[str, str]:
    """Read OPENROUTER_API_KEY* entries from the repo-root .env (gitignored).
    Process environment always wins; this only fills names the environment
    lacks, so every entry point (CLI, console, waiter) sees the same keys.
    Values are never logged anywhere."""
    found: dict[str, str] = {}
    try:
        from gauntlet import config as gconfig
        env_path = gconfig.ROOT / ".env"
        if env_path.is_file():
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith("OPENROUTER_API_KEY") and "=" in line:
                    name, _, value = line.partition("=")
                    found[name.strip()] = value.strip()
    except Exception:
        pass
    return found


class OpenRouterTransport:
    """Minimal stdlib client: POST chat/completions with retry on 429/5xx.

    Supports several API keys (OPENROUTER_API_KEY, then OPENROUTER_API_KEY_2..9,
    from the environment or the repo .env). A 429 carrying the free-tier
    PER-DAY cap marks that key exhausted until its advertised reset and rotates
    to the next key immediately; transient 429s (per-minute, upstream pool)
    keep the normal backoff on the same key, because switching keys does not
    help a shared upstream pool."""

    def __init__(self, api_key: str | None = None, timeout_s: int = 180, retries: int = 3):
        if api_key:
            keys = [api_key]
        else:
            filed = _env_file_keys()
            names = ["OPENROUTER_API_KEY"] + [f"OPENROUTER_API_KEY_{i}" for i in range(2, 10)]
            keys = [v for v in
                    (os.environ.get(n, "") or filed.get(n, "") for n in names) if v]
        self.api_keys = keys
        self.api_key = keys[0] if keys else ""   # backward-compat attribute
        self.timeout_s = timeout_s
        self.retries = retries
        self._active = 0
        self._exhausted: dict[int, float] = {}   # key index -> reset epoch (s)

    @staticmethod
    def _backoff_s(err: urllib.error.HTTPError, attempt: int) -> float:
        # Free-tier 429s are per-minute quotas: honor Retry-After, else wait long.
        if err.code == 429:
            retry_after = err.headers.get("Retry-After") if err.headers else None
            if retry_after:
                try:
                    return min(float(retry_after) + 1.0, 120.0)
                except ValueError:
                    pass
            return 20.0 * (attempt + 1)
        return 2.0 * (attempt + 1)

    @staticmethod
    def _daily_cap_reset(err_body: str) -> float | None:
        """Reset epoch-seconds iff this error is the per-DAY free-tier cap."""
        if "free-models-per-day" not in err_body:
            return None
        try:
            meta = json.loads(err_body)["error"]["metadata"]["headers"]
            return float(meta["X-RateLimit-Reset"]) / 1000.0
        except Exception:
            return time.time() + 6 * 3600.0      # conservative fallback

    def _pick_key(self) -> int:
        now = time.time()
        n = len(self.api_keys)
        for off in range(n):
            idx = (self._active + off) % n
            if self._exhausted.get(idx, 0.0) <= now:
                if idx != self._active:
                    print(f"[transport] API key #{self._active + 1} daily-capped; "
                          f"switching to key #{idx + 1}/{n}")
                self._active = idx
                return idx
        earliest = min(self._exhausted.values())
        raise TransportError(
            f"all {n} API keys daily-capped; earliest reset in "
            f"{max(earliest - now, 0) / 3600.0:.1f}h")

    def complete(self, model: str, prompt: str, temperature: float, sample_idx: int,
                 max_tokens: int = 16384) -> Completion:
        if not self.api_keys:
            raise TransportError(
                "OPENROUTER_API_KEY is not set - export it (or use --replay / FakeTransport)."
            )
        body = json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "reasoning": {"effort": "low"},
        }).encode("utf-8")
        last_err: Exception | None = None
        attempt = 0
        while attempt <= self.retries:
            idx = self._pick_key()               # raises when every key is capped
            req = urllib.request.Request(
                OPENROUTER_URL,
                data=body,
                headers={
                    "Authorization": f"Bearer {self.api_keys[idx]}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                if "error" in payload or not payload.get("choices"):
                    # OpenRouter reports upstream/provider errors in-body at HTTP 200.
                    raw = json.dumps(payload.get("error", {}))
                    reset = self._daily_cap_reset(raw)
                    if reset is not None:
                        self._exhausted[idx] = reset
                        continue                 # rotate; consumes no attempt
                    last_err = TransportError(f"OpenRouter in-body error: {raw}")
                    if attempt == self.retries:
                        raise last_err
                    time.sleep(10.0 * (attempt + 1))
                    attempt += 1
                    continue
                choice = payload["choices"][0]["message"]["content"] or ""
                usage = payload.get("usage", {})
                return Completion(
                    text=choice,
                    prompt_tokens=int(usage.get("prompt_tokens", 0)),
                    completion_tokens=int(usage.get("completion_tokens", 0)),
                )
            except urllib.error.HTTPError as err:  # retry only transient classes
                last_err = err
                if err.code == 429:
                    err_body = ""
                    try:
                        err_body = err.read().decode("utf-8", "replace")
                    except Exception:
                        pass
                    reset = self._daily_cap_reset(err_body)
                    if reset is not None:
                        self._exhausted[idx] = reset
                        continue                 # rotate; consumes no attempt
                if err.code not in (429, 500, 502, 503, 504) or attempt == self.retries:
                    raise TransportError(f"OpenRouter HTTP {err.code}: {err.reason}") from err
                time.sleep(self._backoff_s(err, attempt))
                attempt += 1
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError) as err:
                last_err = err
                if attempt == self.retries:
                    raise TransportError(f"OpenRouter transport failure: {err}") from err
                time.sleep(2.0 * (attempt + 1))
                attempt += 1
        raise TransportError(f"OpenRouter transport failure: {last_err}")


class FakeTransport:
    """Scripted transport for tests: responses keyed by (model, sample_idx) or a
    single default. Raises TransportError when scripted to, to test infra paths."""

    def __init__(self, default: str = "", by_key: dict[tuple[str, int], str] | None = None,
                 fail_keys: set[tuple[str, int]] | None = None):
        self.default = default
        self.by_key = by_key or {}
        self.fail_keys = fail_keys or set()
        self.calls: list[tuple[str, float, int]] = []

    def complete(self, model: str, prompt: str, temperature: float, sample_idx: int,
                 max_tokens: int = 16384) -> Completion:
        self.calls.append((model, temperature, sample_idx))
        if (model, sample_idx) in self.fail_keys:
            raise TransportError("scripted infra failure")
        text = self.by_key.get((model, sample_idx), self.default)
        return Completion(text=text, prompt_tokens=len(prompt) // 4,
                          completion_tokens=len(text) // 4)


class CachedTransport:
    """Content-addressed completion cache. Key = sha256(model|temp|sample_idx|prompt).

    strict_replay=True never touches the inner transport: a cache miss raises -
    exactly the Demo Day mode (cached, replayable LLM calls, network off)."""

    def __init__(self, inner: Transport | None, cache_dir: Path, strict_replay: bool = False):
        self.inner = inner
        self.cache_dir = cache_dir
        self.strict_replay = strict_replay
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _key(self, model: str, prompt: str, temperature: float, sample_idx: int) -> Path:
        h = hashlib.sha256(
            f"{model}|{temperature}|{sample_idx}|{prompt}".encode()
        ).hexdigest()
        return self.cache_dir / f"{h}.json"

    def complete(self, model: str, prompt: str, temperature: float, sample_idx: int,
                 max_tokens: int = 16384) -> Completion:
        path = self._key(model, prompt, temperature, sample_idx)
        if path.is_file():
            raw = json.loads(path.read_text(encoding="utf-8"))
            return Completion(text=raw["text"], prompt_tokens=raw["prompt_tokens"],
                              completion_tokens=raw["completion_tokens"], cached=True)
        if self.strict_replay or self.inner is None:
            raise TransportError(f"replay cache miss for {model} sample {sample_idx}")
        got = self.inner.complete(model, prompt, temperature, sample_idx, max_tokens)
        path.write_text(json.dumps({
            "model": model, "temperature": temperature, "sample_idx": sample_idx,
            "text": got.text, "prompt_tokens": got.prompt_tokens,
            "completion_tokens": got.completion_tokens,
        }, indent=1), encoding="utf-8")
        return got
