"""A tiny notes service using only the Python standard library, with Prometheus metrics."""
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

NOTES = [
    {"id": 1, "text": "Buy milk"},
    {"id": 2, "text": "Finish INF 345 week 3 lab"},
    {"id": 3, "text": "Read about containers"},
]

# Blank 1: a counter only goes up.
REQUESTS = Counter("http_requests_total", "Requests served, by method, route and status code.",
                   ["method", "route", "code"])
# Blank 2: a histogram keeps durations in buckets.
DURATION = Histogram("http_request_duration_seconds", "Time to answer a request, in seconds.",
                     ["method", "route"])
# Blank 3: a small fixed set of routes; every other path is "unmatched".
ROUTES = {"/", "/healthz", "/notes", "/metrics"}

_LOG_LOCK = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, body, content_type="application/json"):
        self._status = status
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        start = time.perf_counter()
        path = self.path.split("?", 1)[0]
        if path == "/":
            greeting = os.environ.get("GREETING", "Hello from the notes service!")
            self._send(200, greeting + "\n", "text/plain; charset=utf-8")
        elif path == "/healthz":
            self._send(200, "ok\n", "text/plain; charset=utf-8")
        elif path == "/notes":
            self._send(200, json.dumps(NOTES))
        elif path == "/metrics":
            self._send(200, generate_latest().decode("utf-8"), CONTENT_TYPE_LATEST)
        else:
            self._send(404, json.dumps({"error": "not found"}))
        self._record(path, time.perf_counter() - start)

    def _record(self, path, seconds):
        route = path if path in ROUTES else "unmatched"
        REQUESTS.labels("GET", route, str(self._status)).inc()
        DURATION.labels("GET", route).observe(seconds)
        line = json.dumps({"level": "info", "msg": "request", "method": "GET", "route": route,
                           "status": self._status, "duration_s": round(seconds, 4)})
        with _LOG_LOCK:
            sys.stdout.write(line + "\n")
            sys.stdout.flush()

    def log_message(self, fmt, *args):
        pass  # the JSON line in _record replaces the default access log


def make_server(port, host="0.0.0.0"):
    return ThreadingHTTPServer((host, port), Handler)


def main():
    port = int(os.environ.get("PORT", "8080"))
    server = make_server(port)
    print(f"Listening on port {port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
