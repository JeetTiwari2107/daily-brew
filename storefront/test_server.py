"""Offline tests for the allowlisted product pages and local chat endpoint."""

import json
import sys
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from storefront import server


class StorefrontTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server.BoundedThreadingHTTPServer(("127.0.0.1", 0), server.StorefrontHandler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = "http://127.0.0.1:" + str(cls.httpd.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=2)

    def get(self, path, host=None):
        headers = {"Host": host} if host else {}
        request = Request(self.url + path, headers=headers)
        try:
            with urlopen(request, timeout=3) as response:
                return response.status, response.headers, response.read()
        except HTTPError as error:
            return error.code, error.headers, error.read()

    def post(self, value, host=None):
        headers = {"Content-Type": "application/json"}
        if host:
            headers["Host"] = host
        request = Request(
            self.url + "/api/chat",
            data=json.dumps(value).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=3) as response:
                return response.status, json.loads(response.read().decode("utf-8")), response.headers
        except HTTPError as error:
            return error.code, json.loads(error.read().decode("utf-8")), error.headers

    def test_allowed_pages_assets_and_json_return_200(self):
        for path in (
            "/", "/index.html", "/support.html", "/styles.css?v=3",
            "/app.js?v=3", "/support.js?v=3", "/banner.js?v=3", "/data/offer.json",
            "/data/products.json", "/data/products/classic-cold-brew.json",
            "/data/products/coffee-beans.json",
            "/data/products/hazelnut-cold-brew.json",
        ):
            with self.subTest(path=path):
                status, _, _ = self.get(path)
                self.assertEqual(status, 200)

    def test_non_allowlisted_files_and_directories_return_404(self):
        for path in ("/server.py", "/test_server.py", "/data/", "/../README.md"):
            with self.subTest(path=path):
                status, _, _ = self.get(path)
                self.assertEqual(status, 404)

    def test_wrong_host_is_rejected_for_get_and_post(self):
        status, _, _ = self.get("/", host="attacker.example")
        self.assertEqual(status, 403)
        status, body, _ = self.post({"question": "hello"}, host="attacker.example")
        self.assertEqual(status, 403)
        self.assertEqual(body["error"], "Forbidden host")

    def test_allowed_host_names_and_security_headers(self):
        status, headers, _ = self.get("/support.html", host=f"localhost:{self.httpd.server_port}")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        self.assertIn("frame-ancestors 'none'", headers.get("Content-Security-Policy", ""))

    def test_chat_reuses_brewbuddy_and_returns_only_answer_text(self):
        with patch.object(
            server.brewbuddy,
            "answer",
            return_value={"answer": "Store beans in an airtight container."},
        ) as answer:
            status, body, headers = self.post({"question": "How should I store beans?"})
        self.assertEqual(status, 200)
        self.assertEqual(body, {"answer": "Store beans in an airtight container."})
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        answer.assert_called_once_with("How should I store beans?")

    def test_chat_rejects_empty_or_oversized_questions(self):
        status, _, _ = self.post({"question": "  "})
        self.assertEqual(status, 400)
        status, _, _ = self.post({"question": "x" * 501})
        self.assertEqual(status, 400)

    def test_http_overload_returns_retry_after(self):
        slots = self.httpd.active_slots
        for _ in range(server.MAX_ACTIVE_HTTP_REQUESTS):
            slots.acquire()
        try:
            for _ in range(3):
                status, headers, _ = self.get("/")
                self.assertEqual(status, 503)
                self.assertEqual(headers.get("Retry-After"), "2")
        finally:
            for _ in range(server.MAX_ACTIVE_HTTP_REQUESTS):
                slots.release()

    def test_chat_returns_retry_after_when_gemini_slots_are_full(self):
        slots = server.BoundedSemaphore(server.MAX_CONCURRENT_GEMINI_CALLS)
        for _ in range(server.MAX_CONCURRENT_GEMINI_CALLS):
            slots.acquire()
        try:
            with patch.object(server, "GEMINI_SLOTS", slots):
                status, _, headers = self.post({"question": "How do I store beans?"})
            self.assertEqual(status, 429)
            self.assertEqual(headers.get("Retry-After"), "2")
        finally:
            for _ in range(server.MAX_CONCURRENT_GEMINI_CALLS):
                slots.release()

    def test_product_catalog_has_separate_beans_json(self):
        catalog = json.loads((PROJECT_ROOT / "storefront/data/products.json").read_text(encoding="utf-8"))
        item = next(p for p in catalog["products"] if p["id"] == "coffee-beans")
        details = json.loads((PROJECT_ROOT / "storefront/data/products" / item["file"]).read_text(encoding="utf-8"))
        self.assertEqual(details["price_inr"], 399)
        self.assertEqual(details["size"], "One 250 g pack")


if __name__ == "__main__":
    unittest.main()