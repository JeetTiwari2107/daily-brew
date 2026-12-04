"""Serve a local Daily Brew support dashboard and read-only API."""

import argparse
import json
import sys
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import flags
import orders_db


DEMO_DATE = "2026-11-28"
STATIC_DIR = Path(__file__).parent / "static"
STATIC_FILES = {
    "/": (STATIC_DIR.joinpath("index.html").read_bytes(), "text/html; charset=utf-8"),
    "/app.css": (STATIC_DIR.joinpath("app.css").read_bytes(), "text/css; charset=utf-8"),
    "/app.js": (STATIC_DIR.joinpath("app.js").read_bytes(), "application/javascript; charset=utf-8"),
}
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'"
)


class SupportServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32

    def __init__(self, address, handler, today):
        self.today_date = flags._parse_today(today)
        self.today = self.today_date.isoformat()
        self.db_lock = threading.Lock()
        super().__init__(address, handler)
        try:
            with self.db_lock:
                self.conn = orders_db.build_db(check_same_thread=False)
        except Exception:
            super().server_close()
            raise

    def server_close(self):
        super().server_close()
        conn = getattr(self, "conn", None)
        if conn is not None:
            with self.db_lock:
                conn.close()
                self.conn = None


class SupportRequestHandler(BaseHTTPRequestHandler):
    server_version = "DailyBrewSupport/1.0"
    sys_version = ""

    def _send(self, status, body, content_type):
        self._response_status = status
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _valid_host(self):
        expected_port = self.server.server_port
        allowed = (f"127.0.0.1:{expected_port}", f"localhost:{expected_port}")
        host = self.headers.get("Host", "").strip().lower()
        return host in allowed

    def _method_not_allowed(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if 0 < length <= 4096:
            self.rfile.read(length)
        if not self._valid_host():
            self._send_json(403, {"error": "Forbidden host"})
        else:
            self._send_json(405, {"error": "Method not allowed"})

    def __getattr__(self, name):
        if name.startswith("do_"):
            return self._method_not_allowed
        raise AttributeError(name)

    def do_GET(self):
        try:
            if not self._valid_host():
                self._send_json(403, {"error": "Forbidden host"})
                return

            parsed = urlsplit(self.path)
            if parsed.path in STATIC_FILES:
                body, content_type = STATIC_FILES[parsed.path]
                self._send(200, body, content_type)
                return
            if parsed.path == "/api/search":
                self._handle_search(parse_qs(parsed.query, keep_blank_values=True))
                return
            if parsed.path == "/api/tickets":
                self._handle_tickets(parse_qs(parsed.query, keep_blank_values=True))
                return
            self._send_json(404, {"error": "Not found"})
        except Exception:
            self._send_json(500, {"error": "Internal server error"})

    def _handle_search(self, params):
        values = params.get("q")
        if values is None or len(values) != 1:
            self._send_json(400, {"error": "q must be provided once"})
            return
        query = values[0].strip()
        if not 1 <= len(query) <= 64:
            self._send_json(400, {"error": "q must be 1 to 64 characters"})
            return

        with self.server.db_lock:
            orders = orders_db.search(self.server.conn, query)
            if not orders:
                customer = None
                enriched_orders = []
            else:
                phone = orders[0]["customer_phone"]
                open_tickets = self.server.conn.execute(
                    "SELECT COUNT(*) FROM tickets "
                    "WHERE customer_phone = ? AND status = ?",
                    (phone, "open"),
                ).fetchone()[0]
                multiple_phones = {
                    row["customer_phone"]
                    for row in flags.customers_with_multiple_open_tickets(
                        self.server.conn
                    )
                }
                overdue_ids = {
                    row["order_id"]
                    for row in flags.shipped_overdue(
                        self.server.conn, self.server.today
                    )
                }
                customer = {
                    "phone": phone,
                    "name": orders[0]["customer_name"],
                    "open_tickets": open_tickets,
                    "multiple_open_tickets": phone in multiple_phones,
                }
                enriched_orders = []
                for order in orders:
                    age_days = (
                        self.server.today_date
                        - date.fromisoformat(order["created_at"][:10])
                    ).days
                    enriched_orders.append({
                        **order,
                        "age_days": age_days,
                        "overdue": order["order_id"] in overdue_ids,
                    })

        self._send_json(200, {
            "query": query,
            "today": self.server.today,
            "customer": customer,
            "orders": enriched_orders,
        })

    @staticmethod
    def _integer_param(params, name, default):
        values = params.get(name)
        if values is None:
            return default
        if len(values) != 1:
            raise ValueError("parameter must occur once")
        try:
            return int(values[0])
        except ValueError:
            raise ValueError("parameter must be an integer") from None

    def _handle_tickets(self, params):
        try:
            offset = self._integer_param(params, "offset", 0)
            limit = self._integer_param(params, "limit", 20)
        except ValueError:
            self._send_json(400, {"error": "offset and limit must be integers"})
            return
        if offset < 0 or not 1 <= limit <= 50:
            self._send_json(400, {"error": "offset or limit is out of range"})
            return

        with self.server.db_lock:
            total = self.server.conn.execute(
                "SELECT COUNT(*) FROM tickets WHERE status = ?", ("open",)
            ).fetchone()[0]
            rows = self.server.conn.execute(
                """SELECT ticket_id, customer_phone, created_at, channel, message
                   FROM tickets
                   WHERE status = ?
                   ORDER BY created_at, ticket_id
                   LIMIT ? OFFSET ?""",
                ("open", limit, offset),
            ).fetchall()
            suggestions = {
                item["ticket_id"]: item
                for item in flags.suggested_replies(self.server.conn)
            }
            overdue_ids = {
                item["order_id"]
                for item in flags.shipped_overdue(self.server.conn, self.server.today)
            }
            multiple_counts = {
                item["customer_phone"]: item["open_ticket_count"]
                for item in flags.customers_with_multiple_open_tickets(
                    self.server.conn
                )
            }
            tickets = []
            for row in rows:
                ticket = dict(row)
                suggestion = suggestions.get(ticket["ticket_id"], {})
                order_id = suggestion.get("order_id")
                order_created_at = None
                if order_id is not None:
                    latest_order = self.server.conn.execute(
                        "SELECT created_at FROM orders WHERE order_id = ?",
                        (order_id,),
                    ).fetchone()
                    if latest_order is not None:
                        order_created_at = latest_order["created_at"]
                age_days = None
                if order_created_at is not None:
                    age_days = (
                        self.server.today_date
                        - date.fromisoformat(order_created_at[:10])
                    ).days
                phone = ticket["customer_phone"]
                ticket.update({
                    "order_id": order_id,
                    "customer_name": suggestion.get("customer_name"),
                    "order_status": suggestion.get("order_status"),
                    "courier": suggestion.get("courier"),
                    "awb": suggestion.get("awb"),
                    "reply": suggestion.get("reply"),
                    "overdue": order_id in overdue_ids,
                    "multiple_open_tickets": phone in multiple_counts,
                    "open_tickets": multiple_counts.get(phone, 1),
                    "age_days": age_days,
                })
                tickets.append(ticket)

        self._send_json(200, {
            "today": self.server.today,
            "total": total,
            "tickets": tickets,
        })

    def log_message(self, _format, *args):
        status = getattr(self, "_response_status", 0)
        print(f"{self.command} {status}", file=sys.stderr)


def make_server(today, port=0):
    """Create a loopback-only server with one shared, lock-protected database."""
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
        raise ValueError("port must be an integer from 0 to 65535")
    parsed_today = flags._parse_today(today)
    return SupportServer(
        ("127.0.0.1", port), SupportRequestHandler, parsed_today.isoformat()
    )


def parse_port(value):
    try:
        port = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("port must be an integer") from None
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return port


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Run the local Daily Brew support page")
    parser.add_argument("--today", default=DEMO_DATE)
    parser.add_argument("--port", type=parse_port, default=8000)
    args = parser.parse_args(arguments)
    try:
        flags._parse_today(args.today)
    except ValueError as error:
        parser.error(str(error))

    httpd = make_server(args.today, args.port)
    try:
        print(f"Serving on http://127.0.0.1:{httpd.server_port}")
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
