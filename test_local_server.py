"""Tests for the combined, loopback-only demo server."""

from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
import json
import re
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import local_server


PROJECT_ROOT = Path(__file__).resolve().parent


class CombinedServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = local_server.make_server("2026-11-28", 0)
        cls.port = cls.server.server_port
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def assert_security_headers(self, response):
        self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        self.assertTrue(response.headers.get("Content-Security-Policy"))

    def get(self, path):
        with urlopen(self.base_url + path, timeout=5) as response:
            self.assert_security_headers(response)
            return response.status, response.read()
    def test_server_binds_to_loopback(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_storefront_pages_and_allowlisted_assets(self):
        paths = (
            "/", "/index.html", "/support.html", "/styles.css", "/app.js",
            "/banner.js", "/support.js", "/data/offer.json",
            "/data/products.json",
            "/data/products/classic-cold-brew.json",
            "/data/products/coffee-beans.json",
            "/data/products/hazelnut-cold-brew.json",
        )
        for path in paths:
            with self.subTest(path=path):
                status, _body = self.get(path)
                self.assertEqual(status, 200)

    def test_chat_api_route_without_network(self):
        with patch.object(
            local_server.storefront_server.brewbuddy,
            "answer",
            return_value={"answer": "Test response"},
        ):
            request = Request(
                self.base_url + "/api/chat",
                data=json.dumps({"question": "Test?"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(request, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(
                    json.loads(response.read().decode("utf-8")),
                    {"answer": "Test response"},
                )

    def test_chat_runtime_error_returns_503_with_retry_after(self):
        with patch.object(
            local_server.storefront_server.brewbuddy,
            "answer",
            side_effect=RuntimeError("offline test failure"),
        ):
            request = Request(
                self.base_url + "/api/chat",
                data=b'{"question":"Test?"}',
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(HTTPError) as caught:
                urlopen(request, timeout=5)
        error = caught.exception
        self.assertEqual(error.code, 503)
        self.assertEqual(error.headers.get("Retry-After"), "2")
        self.assert_security_headers(error)
        payload = json.loads(error.read().decode("utf-8"))
        self.assertIn("error", payload)

    def test_exhausted_gemini_slots_return_429_with_retry_after(self):
        slots = local_server.storefront_server.GEMINI_SLOTS
        with patch.object(slots, "acquire", return_value=False):
            request = Request(
                self.base_url + "/api/chat",
                data=b'{"question":"Test?"}',
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(HTTPError) as caught:
                urlopen(request, timeout=5)
        error = caught.exception
        self.assertEqual(error.code, 429)
        self.assertEqual(error.headers.get("Retry-After"), "2")
        self.assert_security_headers(error)
        self.assertIn("error", json.loads(error.read().decode("utf-8")))

    def test_post_to_orders_returns_405(self):
        request = Request(
            self.base_url + "/orders",
            data=b"",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as caught:
            urlopen(request, timeout=5)
        error = caught.exception
        self.assertEqual(error.code, 405)
        self.assert_security_headers(error)

    def test_order_page_assets_and_api_under_orders(self):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request(
            "GET", "/orders",
            headers={"Host": f"127.0.0.1:{self.port}"},
        )
        redirect = connection.getresponse()
        redirect.read()
        self.assertEqual(redirect.status, 302)
        self.assertEqual(redirect.headers.get("Location"), "/orders/")
        self.assert_security_headers(redirect)
        connection.close()

        status, body = self.get("/orders/")
        self.assertEqual(status, 200)
        page = body.decode("utf-8")
        self.assertIn('href="app.css"', page)
        self.assertIn('src="app.js"', page)
        for path in ("/orders/app.css", "/orders/app.js"):
            with self.subTest(path=path):
                self.assertEqual(self.get(path)[0], 200)
        self.assertEqual(self.get("/orders/api/tickets")[0], 200)
        status, body = self.get("/orders/api/search?q=9876500011")
        self.assertEqual(status, 200)
        result = json.loads(body.decode("utf-8"))
        self.assertEqual(result["orders"][0]["order_id"], "DB10233")

    def test_order_search_exception_returns_generic_500(self):
        with patch.object(
            local_server.orders_server.SupportRequestHandler,
            "_handle_search",
            side_effect=RuntimeError("private traceback detail"),
        ):
            with self.assertRaises(HTTPError) as caught:
                urlopen(
                    self.base_url + "/orders/api/search?q=9876500011",
                    timeout=5,
                )
        error = caught.exception
        self.assertEqual(error.code, 500)
        self.assert_security_headers(error)
        body = error.read().decode("utf-8")
        self.assertEqual(json.loads(body), {"error": "Internal server error"})
        self.assertNotIn("traceback", body.lower())
        self.assertNotIn("private traceback detail", body)

    def test_non_allowlisted_paths_return_404(self):
        for path in ("/local_server.py", "/orders_tool/server.py", "/data/"):
            with self.subTest(path=path):
                with self.assertRaises(HTTPError) as caught:
                    urlopen(self.base_url + path, timeout=5)
                self.assertEqual(caught.exception.code, 404)

        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request(
            "GET", "/../README.md",
            headers={"Host": f"127.0.0.1:{self.port}"},
        )
        response = connection.getresponse()
        response.read()
        self.assertEqual(response.status, 404)
        connection.close()

    def test_wrong_host_is_rejected_for_get_and_post(self):
        request = Request(
            self.base_url + "/orders/", headers={"Host": "example.invalid"}
        )
        with self.assertRaises(HTTPError) as caught:
            urlopen(request, timeout=5)
        self.assertEqual(caught.exception.code, 403)
        self.assert_security_headers(caught.exception)

        request = Request(
            self.base_url + "/api/chat",
            data=b'{"question":"not sent"}',
            headers={"Host": "example.invalid", "Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as caught:
            urlopen(request, timeout=5)
        self.assertEqual(caught.exception.code, 403)
        self.assert_security_headers(caught.exception)

    def test_ten_parallel_requests_succeed(self):
        def request_page(_number):
            return self.get("/support.html")[0]

        with ThreadPoolExecutor(max_workers=10) as pool:
            statuses = list(pool.map(request_page, range(10)))
        self.assertEqual(statuses, [200] * 10)

    def test_standalone_orders_server_serves_page_assets_and_search(self):
        server = local_server.orders_server.make_server("2026-11-28", 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base_url = f"http://127.0.0.1:{server.server_port}"
        try:
            for path in ("/", "/app.css", "/app.js"):
                with self.subTest(path=path):
                    with urlopen(base_url + path, timeout=5) as response:
                        self.assertEqual(response.status, 200)
                        self.assert_security_headers(response)
                        body = response.read().decode("utf-8")
                        if path == "/":
                            self.assertIn('href="app.css"', body)
                            self.assertIn('src="app.js"', body)
            with urlopen(
                base_url + "/api/search?q=9876500011", timeout=5
            ) as response:
                self.assertEqual(response.status, 200)
                self.assert_security_headers(response)
                result = json.loads(response.read().decode("utf-8"))
                self.assertEqual(result["orders"][0]["order_id"], "DB10233")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_order_page_uses_relative_asset_and_api_urls(self):
        page = (PROJECT_ROOT / "orders_tool" / "static" / "index.html").read_text(
            encoding="utf-8"
        )
        script = (PROJECT_ROOT / "orders_tool" / "static" / "app.js").read_text(
            encoding="utf-8"
        )
        for attribute in re.findall(r'(?:href|src)="([^"]+)"', page):
            self.assertFalse(attribute.startswith("/"), attribute)
            self.assertFalse(attribute.startswith("http:"), attribute)
            self.assertFalse(attribute.startswith("https:"), attribute)
        self.assertIn("fetchJson(`api/search?", script)
        self.assertIn("fetchJson(`api/tickets?", script)


if __name__ == "__main__":
    unittest.main()
