"""Canary demo service with configurable faults that PASS health probes.

Behaviour is fixed at image build time (so each image tag = one "release"):
  APP_VERSION  reported in the X-App-Version header and metrics
  ERROR_RATE   probability (0-1) that GET / returns HTTP 500
  LATENCY_MS   artificial latency added to GET /
  APP_MODE     normal | crash (exits on start -> probes/crash-loop catch it)
/healthz and /readyz always return 200 (except crash mode), i.e. the faults are invisible to probes.
Metrics (Prometheus): app_requests_total{code}, app_request_duration_seconds histogram (only GET /).
"""
import json
import os
import random
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = os.getenv("APP_VERSION", "dev")
MODE = os.getenv("APP_MODE", "normal")
ERROR_RATE = float(os.getenv("ERROR_RATE", "0"))
LATENCY_MS = float(os.getenv("LATENCY_MS", "0"))
PORT = int(os.getenv("PORT", "8080"))
BUCKETS = [0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5]
LOCK = threading.Lock()
M = {"codes": {}, "hist": [0] * len(BUCKETS), "count": 0, "sum": 0.0}


def observe(code, dur):
    with LOCK:
        M["codes"][str(code)] = M["codes"].get(str(code), 0) + 1
        M["count"] += 1
        M["sum"] += dur
        for i, b in enumerate(BUCKETS):
            if dur <= b:
                M["hist"][i] += 1


def render_metrics():
    with LOCK:
        lines = ["# TYPE app_requests_total counter"]
        lines += [f'app_requests_total{{code="{c}"}} {n}' for c, n in sorted(M["codes"].items())]
        lines.append("# TYPE app_request_duration_seconds histogram")
        lines += [f'app_request_duration_seconds_bucket{{le="{b}"}} {M["hist"][i]}' for i, b in enumerate(BUCKETS)]
        lines += [f'app_request_duration_seconds_bucket{{le="+Inf"}} {M["count"]}',
                  f'app_request_duration_seconds_sum {M["sum"]:.6f}',
                  f'app_request_duration_seconds_count {M["count"]}',
                  "# TYPE app_info gauge", f'app_info{{version="{VERSION}"}} 1', ""]
    return "\n".join(lines)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-App-Version", VERSION)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/healthz" or self.path == "/readyz":
            return self._send(200, '{"ok":true}')
        if self.path == "/metrics":
            return self._send(200, render_metrics(), "text/plain; version=0.0.4")
        start = time.perf_counter()
        if LATENCY_MS:
            time.sleep(LATENCY_MS / 1000.0)
        code = 500 if random.random() < ERROR_RATE else 200
        dur = time.perf_counter() - start
        observe(code, dur)
        self._send(code, json.dumps({"version": VERSION, "pod": socket.gethostname()}))


def create_server(port=PORT):
    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


if __name__ == "__main__":
    if MODE == "crash":
        print("APP_MODE=crash: exiting", file=sys.stderr)
        sys.exit(1)
    print(f"canary-app {VERSION} err={ERROR_RATE} lat={LATENCY_MS}ms :{PORT}", flush=True)
    create_server().serve_forever()
