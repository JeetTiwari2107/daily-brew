"""Run the storefront, customer chat, and order tool on one local port."""

import argparse
import importlib.util
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlsplit, urlunsplit

PROJECT_ROOT = Path(__file__).resolve().parent
ORDERS_DIR = PROJECT_ROOT / "orders_tool"
STOREFRONT_FILE = PROJECT_ROOT / "storefront" / "server.py"
DEMO_DATE = "2026-11-28"


def _load_server_module(name, path, search_directory):
    for directory in (PROJECT_ROOT, search_directory):
        if str(directory) not in sys.path:
            sys.path.insert(0, str(directory))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


orders_server = _load_server_module(
    "daily_brew_orders_server", ORDERS_DIR / "server.py", ORDERS_DIR
)
storefront_server = _load_server_module(
    "daily_brew_storefront_server",
    STOREFRONT_FILE,
    PROJECT_ROOT / "storefront",
)


class CombinedHandler(
    orders_server.SupportRequestHandler,
    storefront_server.StorefrontHandler,
):
    def _send_json(self, status, payload, retry_after=None):
        return storefront_server.StorefrontHandler._send_json(
            self, status, payload, retry_after
        )

    def _is_orders_path(self):
        path = urlsplit(self.path).path
        return path == "/orders" or path.startswith("/orders/")

    def _valid_host(self):
        return orders_server.SupportRequestHandler._valid_host(self)

    def _rewrite_order_path(self):
        parsed = urlsplit(self.path)
        path = parsed.path[len("/orders"):] or "/"
        self.path = urlunsplit(("", "", path, parsed.query, ""))

    def _redirect_orders_root(self):
        parsed = urlsplit(self.path)
        location = urlunsplit(("", "", "/orders/", parsed.query, ""))
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy", orders_server.CONTENT_SECURITY_POLICY
        )
        self.end_headers()

    def do_GET(self):
        if not self._valid_host():
            return orders_server.SupportRequestHandler._send_json(
                self, 403, {"error": "Forbidden host"}
            )

        path = urlsplit(self.path).path
        if path == "/orders":
            return self._redirect_orders_root()

        if path.startswith("/orders/"):
            try:
                self._rewrite_order_path()
                parsed = urlsplit(self.path)
                if parsed.path in orders_server.STATIC_FILES:
                    body, content_type = orders_server.STATIC_FILES[parsed.path]
                    return orders_server.SupportRequestHandler._send(
                        self, 200, body, content_type
                    )
                if parsed.path == "/api/search":
                    return orders_server.SupportRequestHandler._handle_search(
                        self, parse_qs(parsed.query, keep_blank_values=True)
                    )
                if parsed.path == "/api/tickets":
                    return orders_server.SupportRequestHandler._handle_tickets(
                        self, parse_qs(parsed.query, keep_blank_values=True)
                    )
                return orders_server.SupportRequestHandler._send_json(
                    self, 404, {"error": "Not found"}
                )
            except Exception:
                return self._send_json(500, {"error": "Internal server error"})

        return storefront_server.StorefrontHandler.do_GET(self)

    def do_POST(self):
        if self._is_orders_path():
            return orders_server.SupportRequestHandler._method_not_allowed(self)
        return storefront_server.StorefrontHandler.do_POST(self)


class CombinedServer(
    orders_server.SupportServer,
    storefront_server.BoundedThreadingHTTPServer,
):
    pass


def make_server(today=DEMO_DATE, port=8000):
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
        raise ValueError("port must be an integer from 0 to 65535")
    parsed_today = orders_server.flags._parse_today(today)
    return CombinedServer(
        ("127.0.0.1", port), CombinedHandler, parsed_today.isoformat()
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
    parser = argparse.ArgumentParser(
        description="Run all Daily Brew local demos on one port."
    )
    parser.add_argument("--port", type=parse_port, default=8000)
    parser.add_argument("--today", default=DEMO_DATE)
    args = parser.parse_args(arguments)

    try:
        server = make_server(args.today, args.port)
    except ValueError as error:
        parser.error(str(error))

    print(f"Storefront: http://127.0.0.1:{args.port}/")
    print(f"Customer chat: http://127.0.0.1:{args.port}/support.html")
    print(f"Order tool: http://127.0.0.1:{args.port}/orders")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
