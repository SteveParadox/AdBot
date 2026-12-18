"""Own two strictly loopback servers outside the process running the application.

The host sends only one unsigned task specification and observed environment.
The isolated application receives neither the entire web fixture nor the
simulator's transport-failure schedule, grade or expected answers.
"""

from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import resource
import socket
import subprocess
import sys
import threading
import time

sys.path.insert(0, "/submission")
from simulation import wire  # noqa: E402


class Environment:
    def __init__(self, payload):
        self.routes = {"task": payload["routes"]}
        if payload["training"]:
            self.routes["training"] = payload["training"]["routes"]
        self.phase = "training" if payload["training"] else "task"
        self.provider = payload["provider"]
        self.lock = threading.Lock()
        self.requests = []
        self.calls = []
        self.errors = []

    def read(self, path, method):
        phase = self.phase
        routes = self.routes[phase]
        attempt = sum(r["phase"] == phase and r["path"] == path for r in self.requests)
        known = path in routes
        record = {"phase": phase, "method": method, "path": path if known else "other"}
        if method != "GET":
            status, body = 405, b""
        elif path == "/robots.txt":
            status, body = 200, b"User-agent: *\nAllow: /\nDisallow: /forbidden\n"
            record["path"] = path
        elif path == "/favicon.ico":
            status, body = 204, b""
            record["path"] = path
        elif known:
            choices = routes[path]
            part = choices[min(attempt, len(choices) - 1)]
            status, body = part["code"], part["html"].encode()
        else:
            status, body = 404, b""
        self.requests.append(dict(record, status=status, sha256=sha256(body).hexdigest()))
        return status, body

    def model(self, payload):
        phase = self.phase
        history = [c for c in self.calls if c["phase"] == phase]
        if len(history) >= 64 or self.provider == "off":
            self.errors.append("unexpected_provider_request")
            return 429, b"{}"
        try:
            receipt, content = wire(payload, history, self.provider)
        except Exception as exc:
            self.errors.append(type(exc).__name__)
            return 422, b"{}"
        self.calls.append({"phase": phase, **receipt})
        return receipt["code"], content


def handler(env, *, model):
    class Local(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self):
            if model:
                if self.command != "POST" or self.path != "/v1/chat/completions":
                    env.errors.append("invalid_provider_request")
                    code, body = 405, b"{}"
                else:
                    length = int(self.headers.get("Content-Length", "-1"))
                    if not 1 <= length <= (1 << 20):
                        env.errors.append("invalid_provider_payload")
                        code, body = 413, b"{}"
                    else:
                        data = self.rfile.read(length)
                        with env.lock:
                            code, body = env.model(data)
                content_type = "application/json"
            else:
                with env.lock:
                    code, body = env.read(self.path, self.command)
                content_type = "text/plain" if self.path == "/robots.txt" else "text/html"
            self.send_response(code)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = do_DELETE = do_HEAD = do_PATCH = do_PUT = do_OPTIONS = do_TRACE = do_CONNECT = respond

    return Local


@contextmanager
def serve(env, *, model):
    with ThreadingHTTPServer(("127.0.0.1", 0), handler(env, model=model)) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join(timeout=2)


def advance(connection, env):
    # One phase boundary for the reviewed-skill control. No data beyond
    # the phase transition crosses the private supervision socket.
    if connection.recv(1) == b"T":
        env.phase = "task"
        connection.sendall(b"K")


def run(request):
    env = Environment(request)
    started = time.monotonic()
    with serve(env, model=False) as port, serve(env, model=True) as model_port:
        job = {k: request[k] for k in ("objective", "criteria", "form", "steps", "parallel", "fault")}
        job.update(port=port, model_port=model_port, enabled=request["provider"] != "off")
        if request["training"]:
            job["source"] = request["training"]["objective"]
            job["approve"] = request["approve"]
        parent, child = socket.socketpair()
        with parent, child:
            if request["training"]:
                thread = threading.Thread(target=advance, args=(parent, env), daemon=True)
                thread.start()
            result = subprocess.run(
                [sys.executable, "-I", "-B", "/submission/application.py", str(child.fileno())],
                pass_fds=(child.fileno(),),
                cwd="/tmp",
                input=json.dumps(job).encode(),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                check=True,
                timeout=460,
            )
            child.close()
            if request["training"]:
                thread.join(timeout=1)
        data = json.loads(result.stdout)
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    return {
        "port": port,
        "app": data,
        "http": env.requests,
        "model": env.calls,
        "environment_errors": env.errors,
        "elapsed_s": round(time.monotonic() - started, 4),
        "app_cpu_s": round(used.ru_utime + used.ru_stime, 4),
    }


if __name__ == "__main__":
    public = os.dup(1)
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    os.dup2(null, 2)
    os.close(null)
    try:
        record = run(json.load(sys.stdin))
    except Exception as error:
        record = {"error": type(error).__name__}
    with os.fdopen(public, "wb") as result:
        result.write(json.dumps(record, allow_nan=False).encode())
