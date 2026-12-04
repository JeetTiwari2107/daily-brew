"""Serve a loopback-only Daily Brew storefront and customer chat."""

import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore
from urllib.parse import unquote, urlsplit

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STOREFRONT_ROOT = Path(__file__).resolve().parent
MAX_ACTIVE_HTTP_REQUESTS = 24
MAX_CONCURRENT_GEMINI_CALLS = 4
RETRY_AFTER_SECONDS = 2
MAX_REQUEST_HEADER_BYTES = 16384
MAX_OVERLOAD_BODY_BYTES = 65536
GEMINI_SLOTS = BoundedSemaphore(MAX_CONCURRENT_GEMINI_CALLS)
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import brewbuddy

STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/support.html": ("support.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/banner.js": ("banner.js", "application/javascript; charset=utf-8"),
    "/support.js": ("support.js", "application/javascript; charset=utf-8"),
    "/data/offer.json": ("data/offer.json", "application/json; charset=utf-8"),
    "/data/products.json": ("data/products.json", "application/json; charset=utf-8"),
    "/data/products/classic-cold-brew.json": (
        "data/products/classic-cold-brew.json", "application/json; charset=utf-8"
    ),
    "/data/products/coffee-beans.json": (
        "data/products/coffee-beans.json", "application/json; charset=utf-8"
    ),
    "/data/products/hazelnut-cold-brew.json": (
        "data/products/hazelnut-cold-brew.json", "application/json; charset=utf-8"
    ),
}
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; style-src 'self'; script-src 'self'; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


def _read_headers_before_overload_reply(request):
    """Let normal clients finish sending headers and a small request body."""
    request.settimeout(2)
    received = bytearray()
    marker = b"\r\n\r\n"
    while marker not in received and len(received) < MAX_REQUEST_HEADER_BYTES:
        chunk = request.recv(min(4096, MAX_REQUEST_HEADER_BYTES - len(received)))
        if not chunk:
            return
        received.extend(chunk)

    header_end = received.find(marker)
    if header_end < 0:
        return
    header_lines = bytes(received[:header_end]).split(b"\r\n")[1:]
    content_length = 0
    for line in header_lines:
        if line.lower().startswith(b"expect:"):
            return
        if line.lower().startswith(b"content-length:"):
            try:
                content_length = int(line.split(b":", 1)[1].strip())
            except ValueError:
                return
    if not 0 <= content_length <= MAX_OVERLOAD_BODY_BYTES:
        return

    body_received = len(received) - header_end - len(marker)
    while body_received < content_length:
        chunk = request.recv(min(4096, content_length - body_received))
        if not chunk:
            return
        body_received += len(chunk)


class BoundedThreadingHTTPServer(ThreadingHTTPServer):
    request_queue_size = 32
    active_slots = BoundedSemaphore(MAX_ACTIVE_HTTP_REQUESTS)

    def process_request(self, request, client_address):
        if not self.active_slots.acquire(blocking=False):
            try:
                _read_headers_before_overload_reply(request)
                response = (
                    b"HTTP/1.1 503 Service Unavailable\r\n"
                    b"Retry-After: 2\r\n"
                    b"Cache-Control: no-store\r\n"
                    b"X-Content-Type-Options: nosniff\r\n"
                    + f"Content-Security-Policy: {CONTENT_SECURITY_POLICY}\r\n".encode("ascii") +
                    b"Content-Length: 0\r\n"
                    b"Connection: close\r\n\r\n"
                )
                request.sendall(response)
            except OSError:
                pass
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.active_slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.active_slots.release()


class StorefrontHandler(BaseHTTPRequestHandler):
    server_version = "DailyBrewStorefront/1.0"
    sys_version = ""

    def log_message(self, format, *args):
        return

    def _send(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _valid_host(self):
        port = self.server.server_port
        allowed = (f"127.0.0.1:{port}", f"localhost:{port}")
        return self.headers.get("Host", "").strip().lower() in allowed

    def _path(self):
        return unquote(urlsplit(self.path).path)

    def do_GET(self):
        if not self._valid_host():
            self._send_json(403, {"error": "Forbidden host"})
            return
        resource = STATIC_FILES.get(self._path())
        if resource is None:
            self._send_json(404, {"error": "Not found"})
            return
        filename, content_type = resource
        try:
            body = (STOREFRONT_ROOT / filename).read_bytes()
        except OSError:
            self._send_json(404, {"error": "Not found"})
            return
        self._send(200, body, content_type)

    def do_POST(self):
        if not self._valid_host():
            # Consume the complete bounded body before closing the rejected request.
            self.close_connection = True
            try:
                remaining = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                remaining = 0
            if 0 < remaining <= 4096:
                while remaining:
                    chunk = self.rfile.read(remaining)
                    if not chunk:
                        break
                    remaining -= len(chunk)
            self._send_json(403, {"error": "Forbidden host"})
            return
        if self._path() != "/api/chat":
            self._send_json(404, {"error": "Not found"})
            return
        origin = self.headers.get("Origin")
        allowed_origins = {
            f"http://127.0.0.1:{self.server.server_port}",
            f"http://localhost:{self.server.server_port}",
        }
        if origin and origin.rstrip("/") not in allowed_origins:
            self._send_json(403, {"error": "Origin not allowed"})
            return
        if self.headers.get_content_type() != "application/json":
            self._send_json(415, {"error": "Send a JSON question"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if not 1 <= length <= 4096:
            self._send_json(413, {"error": "Question payload is empty or too large"})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "Invalid JSON"})
            return
        question = payload.get("question") if isinstance(payload, dict) else None
        if not isinstance(question, str) or not question.strip() or len(question) > 500:
            self._send_json(400, {"error": "Question must be 1 to 500 characters"})
            return
        if not GEMINI_SLOTS.acquire(blocking=False):
            self._send_json(
                429,
                {"error": "Brew Buddy is busy. Please try again shortly."},
                retry_after=RETRY_AFTER_SECONDS,
            )
            return
        try:
            result = brewbuddy.answer(question.strip())
            usage_record = {
                key: result.get(key)
                for key in (
                    "usage_metadata", "input_tokens", "output_tokens",
                    "candidates_tokens", "thinking_tokens", "cached_tokens",
                    "total_tokens", "retried_429", "retry_wait_s", "attempts",
                    "finish_reason", "block_reason",
                )
            }
            print("Brew Buddy usage: " + json.dumps(usage_record, ensure_ascii=False), flush=True)
            answer = result.get("answer", "")
            if not answer:
                answer = "I am not sure. Please contact the support team for help."
            self._send_json(200, {"answer": answer})
        except Exception as error:
            message = str(error)
            code = re.search(r"HTTP (\d{3})", message)
            attempts = re.search(r"after (\d+) attempts", message)
            if "GEMINI_API_KEY is missing or empty" in message:
                category = "missing_api_key"
            elif "timeout" in message.lower():
                category = "timeout"
            elif code:
                category = "http_error"
            else:
                category = type(error).__name__
            failure = {
                "category": category,
                "http_code": int(code.group(1)) if code else None,
                "attempts": int(attempts.group(1)) if attempts else None,
            }
            print("Brew Buddy call failed: " + json.dumps(failure), flush=True)
            self._send_json(
                503,
                {"error": "Brew Buddy is unavailable. Please try again later or contact support."},
                retry_after=RETRY_AFTER_SECONDS,
            )
        finally:
            GEMINI_SLOTS.release()

    def _send_json(self, status, payload, retry_after=None):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        if retry_after is not None:
            self.send_header("Retry-After", str(retry_after))
        self.end_headers()
        self.wfile.write(body)


def main():
    server = BoundedThreadingHTTPServer(("127.0.0.1", 8001), StorefrontHandler)
    print("Daily Brew storefront and chat: http://127.0.0.1:8001/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
