"""HTTP layer of the console: stdlib ThreadingHTTPServer on 127.0.0.1.

Routes /api/* JSON (read side -> api.py, write side -> jobs.py) and serves the
static SPA from gauntlet/console/static/. No external dependencies, no network
assets: the console works with Wi-Fi off.
"""

from __future__ import annotations

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from gauntlet.console import api
from gauntlet.console.jobs import JobManager

STATIC_DIR = Path(__file__).parent / "static"
_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}


def _job_json(job) -> dict:
    return {
        "id": job.id, "kind": job.kind, "status": job.status,
        "writer": job.writer, "returncode": job.returncode,
        "started_at": job.started_at, "ended_at": job.ended_at,
        "cmd": " ".join(job.argv),
    }


class _Handler(BaseHTTPRequestHandler):
    # set by create_server:
    root: Path
    jobs: JobManager

    server_version = "GauntletConsole"

    # -- plumbing ---------------------------------------------------------
    def log_message(self, fmt, *args):  # silence per-request stderr noise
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

    def _send_json(self, payload, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_static(self, rel: str) -> None:
        target = (STATIC_DIR / rel).resolve()
        if not target.is_relative_to(STATIC_DIR.resolve()) or not target.is_file():
            self._send_json({"error": "not found"}, 404)
            return
        body = target.read_bytes()
        self.send_response(200)
        ctype = _CONTENT_TYPES.get(target.suffix, "application/octet-stream")
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 1_000_000:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}

    # -- routing ----------------------------------------------------------
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        parts = [p for p in parsed.path.split("/") if p]
        q = parse_qs(parsed.query)
        try:
            if not parts:
                return self._send_static("index.html")
            if parts[0] != "api":
                return self._send_static("/".join(parts))
            match parts[1:]:
                case ["overview"]:
                    return self._send_json(api.overview(self.root))
                case ["pipeline"]:
                    return self._send_json(api.pipeline(self.root))
                case ["claims"]:
                    return self._send_json(api.claims(self.root))
                case ["budgets"]:
                    return self._send_json(api.budgets(self.root))
                case ["config"]:
                    return self._send_json(api.config_view(self.root))
                case ["activity"]:
                    return self._send_json(api.activity(self.root))
                case ["ledger"]:
                    return self._send_json(api.ledger_all(self.root))
                case ["repo", name]:
                    return self._send_json(api.repo_detail(self.root, name))
                case ["doc"]:
                    name = (q.get("name") or [""])[0]
                    return self._send_json(api.doc(self.root, name))
                case ["task", task_id]:
                    return self._send_json(api.task_detail(self.root, task_id))
                case ["task", task_id, "evidence"]:
                    return self._send_json(api.task_evidence(self.root, task_id))
                case ["task", task_id, "rollout"]:
                    name = (q.get("name") or [""])[0]
                    return self._send_json(api.rollout_transcript(self.root, task_id, name))
                case ["task", task_id, "file"]:
                    name = (q.get("name") or [""])[0]
                    return self._send_json(api.task_file(self.root, task_id, name))
                case ["jobs"]:
                    return self._send_json({
                        "jobs": [_job_json(j) for j in self.jobs.list()],
                        "writer_busy": self.jobs.writer_busy(),
                        "repos": sorted(r["name"] for r in api.overview(self.root)["repos"]),
                    })
                case ["jobs", job_id]:
                    job = self.jobs.get(job_id)
                    if job is None:
                        return self._send_json({"error": "no such job"}, 404)
                    offset = int((q.get("offset") or ["0"])[0])
                    chunk, end = self.jobs.log_chunk(job_id, offset)
                    return self._send_json({**_job_json(job),
                                            "log": chunk, "log_end": end})
            return self._send_json({"error": "no such route"}, 404)
        except KeyError as err:
            return self._send_json({"error": f"not found: {err}"}, 404)
        except ValueError as err:
            return self._send_json({"error": str(err)}, 400)
        except Exception as err:  # noqa: BLE001 - a handler must answer, not die
            return self._send_json({"error": f"internal: {err}"}, 500)

    def do_POST(self) -> None:
        parts = [p for p in urlparse(self.path).path.split("/") if p]
        try:
            match parts:
                case ["api", "jobs"]:
                    body = self._read_body()
                    kind = str(body.get("kind", ""))
                    if kind.startswith("_"):
                        return self._send_json({"error": "unknown job kind"}, 400)
                    jid = self.jobs.launch(kind, body.get("params") or {})
                    return self._send_json({"id": jid}, 201)
                case ["api", "jobs", job_id, "cancel"]:
                    ok = self.jobs.cancel(job_id)
                    return self._send_json({"cancelled": ok}, 200 if ok else 409)
            return self._send_json({"error": "no such route"}, 404)
        except ValueError as err:
            return self._send_json({"error": str(err)}, 400)
        except Exception as err:  # noqa: BLE001 - a handler must answer, not die
            return self._send_json({"error": f"internal: {err}"}, 500)


def create_server(root: Path, port: int = 8787) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (_Handler,),
                   {"root": root, "jobs": JobManager(root)})
    return ThreadingHTTPServer(("127.0.0.1", port), handler)


def main(root: Path, port: int = 8787, open_browser: bool = True) -> None:
    srv = create_server(root, port)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"GAUNTLET console serving {root}")
    print(f"  {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.6, webbrowser.open, args=(url,)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nconsole stopped")
    finally:
        srv.server_close()
