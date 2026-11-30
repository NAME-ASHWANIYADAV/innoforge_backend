"""INNOFORGE backend - cloud deployment entry point.

Read-only JSON API over the GAUNTLET artifact snapshot in this repository
(certificates, ledgers, claims, task packages). The interactive frontend is
deployed separately and talks to this service over CORS.

Differences from the local console server (gauntlet/console/server.py):
  * binds 0.0.0.0 and honours the PORT env var (Render sets it)
  * CORS headers on every response (the frontend lives on another origin)
  * read-only: job-launching endpoints are disabled with a clear message
  * /api/ping health endpoint
  * keep-alive thread: on Render's free tier the service spins down after
    idle time, so every 120 s this process requests its own public URL
    (RENDER_EXTERNAL_URL), which counts as inbound traffic and keeps the
    demo responsive.

Run locally:  python server.py          (serves on http://127.0.0.1:8787)
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from gauntlet.console import api

ROOT = Path(__file__).parent.resolve()
PING_INTERVAL_S = 120


class Handler(BaseHTTPRequestHandler):
    server_version = "InnoforgeBackend"

    def log_message(self, fmt, *args):  # quiet request log
        pass

    def handle_one_request(self):
        """Serve one request, treating a client disconnect as routine.

        The console polls /api/jobs every two seconds, so a page reload almost
        always aborts a request that is mid-flight. The stdlib handler prints
        a full traceback for that, which buries real errors in the log and is
        alarming in a demo. A dropped connection is the client's business.
        """
        try:
            super().handle_one_request()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            self.close_connection = True

    # ------------------------------------------------------------- plumbing
    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send_json(self, payload, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    # -------------------------------------------------------------- routing
    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        parts = [p for p in parsed.path.split("/") if p]
        q = parse_qs(parsed.query)
        try:
            if not parts or parts[0] != "api":
                return self._send_json({
                    "service": "INNOFORGE backend",
                    "tagline": api.TAGLINE,
                    "endpoints": ["/api/ping", "/api/overview", "/api/pipeline",
                                   "/api/claims", "/api/ledger", "/api/task/<id>"],
                })
            match parts[1:]:
                case ["ping"]:
                    return self._send_json({"ok": True, "ts": int(time.time())})
                case ["overview"]:
                    return self._send_json(api.overview(ROOT))
                case ["pipeline"]:
                    return self._send_json(api.pipeline(ROOT))
                case ["claims"]:
                    return self._send_json(api.claims(ROOT))
                case ["budgets"]:
                    return self._send_json(api.budgets(ROOT))
                case ["config"]:
                    return self._send_json(api.config_view(ROOT))
                case ["activity"]:
                    return self._send_json(api.activity(ROOT))
                case ["ledger"]:
                    return self._send_json(api.ledger_all(ROOT))
                case ["repo", name]:
                    return self._send_json(api.repo_detail(ROOT, name))
                case ["doc"]:
                    name = (q.get("name") or [""])[0]
                    return self._send_json(api.doc(ROOT, name))
                case ["task", task_id]:
                    return self._send_json(api.task_detail(ROOT, task_id))
                case ["task", task_id, "evidence"]:
                    return self._send_json(api.task_evidence(ROOT, task_id))
                case ["task", task_id, "rollout"]:
                    name = (q.get("name") or [""])[0]
                    return self._send_json(api.rollout_transcript(ROOT, task_id, name))
                case ["task", task_id, "file"]:
                    name = (q.get("name") or [""])[0]
                    return self._send_json(api.task_file(ROOT, task_id, name))
                case ["jobs"]:
                    return self._send_json({"jobs": [], "writer_busy": False,
                                            "repos": [], "read_only": True})
                case ["jobs", _]:
                    return self._send_json({"error": "read-only deployment"}, 404)
            return self._send_json({"error": "no such route"}, 404)
        except KeyError as err:
            return self._send_json({"error": f"not found: {err}"}, 404)
        except ValueError as err:
            return self._send_json({"error": str(err)}, 400)
        except Exception as err:  # noqa: BLE001 - a handler must answer, not die
            return self._send_json({"error": f"internal: {err}"}, 500)

    def do_POST(self) -> None:
        self._send_json({"error": "This is the read-only demo deployment; "
                                   "runs are launched from the local console."}, 403)


def _keep_alive() -> None:
    """Ping our own public URL so Render's free tier never idles out."""
    url = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    if not url:
        return
    target = url + "/api/ping"
    while True:
        time.sleep(PING_INTERVAL_S)
        try:
            with urllib.request.urlopen(target, timeout=20) as r:
                r.read(64)
        except Exception as err:  # noqa: BLE001 - a keep-alive must outlive any
            # transport error. DNS blips, cold starts and 5xx are all expected
            # here; print rather than swallow so a persistent failure is
            # visible in the Render log instead of silently letting the
            # service idle out.
            print(f"keep-alive ping failed ({type(err).__name__}: {err})", flush=True)


def main() -> None:
    port = int(os.environ.get("PORT", "8787"))
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    threading.Thread(target=_keep_alive, daemon=True).start()
    print(f"INNOFORGE backend serving {ROOT} on :{port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
