"""HTTP and page security tests for the local support server."""

import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import server


class SupportServerTests(unittest.TestCase):
    def setUp(self):
        self.httpd = server.make_server("2026-11-28")
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.httpd.server_port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.thread.join(timeout=3)
        self.httpd.server_close()

    @staticmethod
    def request(base_url, path, method="GET", headers=None, data=None):
        request = Request(
            base_url + path,
            data=data,
            headers=headers or {},
            method=method,
        )
        try:
            with urlopen(request, timeout=5) as response:
                body = response.read()
                return response.status, response.headers, body
        except HTTPError as error:
            body = error.read()
            response_headers = error.headers
            status = error.code
            error.close()
            return status, response_headers, body

    def json_request(self, path, method="GET", headers=None, data=None):
        status, response_headers, body = self.request(
            self.base_url, path, method, headers, data
        )
        return status, response_headers, json.loads(body.decode("utf-8"))

    @classmethod
    def json_request_from(cls, base_url, path):
        status, headers, body = cls.request(base_url, path)
        return status, headers, json.loads(body.decode("utf-8"))

    def test_static_pages_are_served(self):
        for path, expected_type in (
            ("/", "text/html"),
            ("/app.css", "text/css"),
            ("/app.js", "application/javascript"),
        ):
            with self.subTest(path=path):
                status, headers, body = self.request(self.base_url, path)
                self.assertEqual(status, 200)
                self.assertIn(expected_type, headers["Content-Type"])
                self.assertIn("utf-8", headers["Content-Type"].lower())
                self.assertTrue(body)

    def test_search_orders_and_uses_requested_demo_date(self):
        status, _, result = self.json_request("/api/search?q=9876500011")
        self.assertEqual(status, 200)
        self.assertEqual(
            [row["order_id"] for row in result["orders"]],
            ["DB10233", "DB10231"],
        )
        overdue = next(row for row in result["orders"] if row["order_id"] == "DB10231")
        self.assertTrue(overdue["overdue"])
        self.assertEqual(result["today"], "2026-11-28")

        other_server = server.make_server("2026-11-26")
        other_thread = threading.Thread(
            target=other_server.serve_forever, daemon=True
        )
        other_thread.start()
        try:
            other_url = f"http://127.0.0.1:{other_server.server_port}"
            status, _, other_result = self.json_request_from(
                other_url, "/api/search?q=9876500011"
            )
            self.assertEqual(status, 200)
            other_overdue = next(
                row for row in other_result["orders"]
                if row["order_id"] == "DB10231"
            )
            self.assertFalse(other_overdue["overdue"])
        finally:
            other_server.shutdown()
            other_thread.join(timeout=3)
            other_server.server_close()

    def test_unknown_query_is_successful_with_no_customer_or_orders(self):
        status, _, result = self.json_request("/api/search?q=DB999999")
        self.assertEqual(status, 200)
        self.assertIsNone(result["customer"])
        self.assertEqual(result["orders"], [])

    def test_search_query_validation(self):
        paths = (
            "/api/search",
            "/api/search?q=%20%20",
            "/api/search?q=" + ("x" * 65),
        )
        for path in paths:
            with self.subTest(path=path):
                status, _, _ = self.json_request(path)
                self.assertEqual(status, 400)

    def test_ticket_pagination_validation(self):
        for query in (
            "limit=0", "limit=51", "limit=-1", "limit=abc",
            "offset=-1", "offset=abc",
        ):
            with self.subTest(query=query):
                status, _, _ = self.json_request("/api/tickets?" + query)
                self.assertEqual(status, 400)

    def test_ticket_t501_is_linked_to_latest_order(self):
        found = None
        for offset in range(0, 1000, 50):
            status, _, result = self.json_request(
                f"/api/tickets?offset={offset}&limit=50"
            )
            self.assertEqual(status, 200)
            found = next(
                (ticket for ticket in result["tickets"] if ticket["ticket_id"] == "T501"),
                None,
            )
            if found is not None or offset >= result["total"]:
                break
        self.assertIsNotNone(found)
        self.assertEqual(found["order_id"], "DB10233")

    def test_unlisted_paths_are_not_served(self):
        for path in ("/../server.py", "/orders.csv", "/static/app.js"):
            with self.subTest(path=path):
                status, _, result = self.json_request(path)
                self.assertEqual(status, 404)
                self.assertEqual(result, {"error": "Not found"})

    def test_post_is_not_allowed(self):
        status, _, result = self.json_request(
            "/api/search?q=9876500011", method="POST", data=b"{}"
        )
        self.assertEqual(status, 405)
        self.assertEqual(result["error"], "Method not allowed")

    def test_wrong_host_is_forbidden(self):
        status, _, result = self.json_request(
            "/", headers={"Host": "example.com"}
        )
        self.assertEqual(status, 403)
        self.assertEqual(result["error"], "Forbidden host")

    def test_security_headers_are_present(self):
        paths = ("/", "/api/search?q=9876500011", "/missing")
        for path in paths:
            with self.subTest(path=path):
                status, headers, _ = self.request(self.base_url, path)
                self.assertIn(status, (200, 404))
                self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
                self.assertEqual(headers["Cache-Control"], "no-store")
                self.assertEqual(
                    headers["Content-Security-Policy"],
                    "default-src 'self'; style-src 'self'; script-src 'self'; "
                    "frame-ancestors 'none'",
                )
                self.assertIn("utf-8", headers["Content-Type"].lower())

    def test_server_binds_only_to_loopback(self):
        self.assertEqual(self.httpd.server_address[0], "127.0.0.1")

    def test_ten_parallel_searches_succeed(self):
        def search_once(_index):
            status, _, result = self.json_request("/api/search?q=9876500011")
            return status, [row["order_id"] for row in result["orders"]]

        with ThreadPoolExecutor(max_workers=10) as executor:
            results = list(executor.map(search_once, range(10)))
        self.assertEqual(
            results,
            [(200, ["DB10233", "DB10231"])] * 10,
        )

    def test_empty_search_message_is_present_in_page_script(self):
        app_script = (Path(__file__).parent / "static" / "app.js").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            "Enter a phone number, order ID or AWB.",
            app_script,
        )

    def test_dynamic_page_code_avoids_html_injection_apis(self):
        static_dir = Path(__file__).parent / "static"
        forbidden = (
            "innerHTML", "outerHTML", "insertAdjacentHTML",
            "document.write", "eval",
        )
        for filename in ("app.js", "index.html"):
            content = (static_dir / filename).read_text(encoding="utf-8")
            for pattern in forbidden:
                with self.subTest(filename=filename, pattern=pattern):
                    self.assertNotIn(pattern, content)


if __name__ == "__main__":
    unittest.main()
