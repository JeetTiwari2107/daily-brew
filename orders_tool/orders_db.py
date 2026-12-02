"""Load the generated CSV fixtures into SQLite and search customer orders."""

import csv
import sqlite3
import sys
from pathlib import Path


ORDERS_CSV = Path(__file__).parent / "orders.csv"
TICKETS_CSV = Path(__file__).parent / "tickets.csv"
ORDER_COLUMNS = (
    "order_id", "customer_phone", "customer_name", "created_at", "status",
    "courier", "awb", "pincode", "items", "total",
)
TICKET_COLUMNS = (
    "ticket_id", "customer_phone", "created_at", "channel", "message", "status",
)


def _read_csv(path, columns):
    with path.open("r", encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != list(columns):
            raise ValueError("Unexpected CSV columns in " + path.name)
        return list(reader)


def build_db(path=":memory:", check_same_thread=True):
    """Create and populate the orders and tickets tables from the CSV files."""
    orders = _read_csv(ORDERS_CSV, ORDER_COLUMNS)
    tickets = _read_csv(TICKETS_CSV, TICKET_COLUMNS)
    conn = sqlite3.connect(path, check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                customer_phone TEXT NOT NULL,
                customer_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL,
                courier TEXT,
                awb TEXT,
                pincode TEXT NOT NULL,
                items TEXT NOT NULL,
                total INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tickets (
                ticket_id TEXT PRIMARY KEY,
                customer_phone TEXT NOT NULL,
                created_at TEXT NOT NULL,
                channel TEXT NOT NULL,
                message TEXT NOT NULL,
                status TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_orders_awb ON orders(awb);
            CREATE INDEX IF NOT EXISTS idx_orders_customer_phone_created_at
                ON orders(customer_phone, created_at);
            CREATE INDEX IF NOT EXISTS idx_tickets_customer_phone_status
                ON tickets(customer_phone, status);
            """
        )
        order_sql = """INSERT INTO orders (
            order_id, customer_phone, customer_name, created_at, status,
            courier, awb, pincode, items, total
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"""
        order_values = [
            (
                row["order_id"], row["customer_phone"], row["customer_name"],
                row["created_at"], row["status"], row["courier"] or None,
                row["awb"] or None, row["pincode"], row["items"],
                int(row["total"]),
            )
            for row in orders
        ]
        ticket_sql = """INSERT INTO tickets (
            ticket_id, customer_phone, created_at, channel, message, status
        ) VALUES (?, ?, ?, ?, ?, ?)"""
        ticket_values = [
            tuple(row[column] for column in TICKET_COLUMNS)
            for row in tickets
        ]
        conn.executemany(order_sql, order_values)
        conn.executemany(ticket_sql, ticket_values)
        conn.commit()
        return conn
    except Exception:
        conn.close()
        raise


def normalize_phone(text):
    """Return a ten-digit Indian phone number, or None for invalid input."""
    if not isinstance(text, str):
        return None

    compact = "".join(
        character
        for character in text.strip()
        if not character.isspace() and character not in "-()[]{}"
    )
    if compact.startswith("+91"):
        digits = compact[3:]
    elif compact.startswith("91") and len(compact) > 10:
        digits = compact[2:]
    elif compact.startswith("0") and len(compact) > 10:
        digits = compact[1:]
    else:
        digits = compact

    if len(digits) != 10 or not digits.isdigit() or digits[0] not in "6789":
        return None
    return digits


def search(conn, query):
    """Find all orders for the customer identified by ID, AWB, or phone."""
    if not isinstance(query, str):
        return []
    query = query.strip().upper()
    if not query:
        return []

    customer = conn.execute(
        "SELECT customer_phone FROM orders "
        "WHERE order_id = ?",
        (query,),
    ).fetchone()
    if customer is None:
        customer = conn.execute(
            "SELECT customer_phone FROM orders WHERE awb = ?",
            (query,),
        ).fetchone()

    phone = customer["customer_phone"] if customer is not None else normalize_phone(query)
    if phone is None:
        return []

    rows = conn.execute(
        """SELECT order_id, customer_phone, customer_name, created_at,
                  status, courier, awb, pincode, items, total
           FROM orders
           WHERE customer_phone = ?
           ORDER BY created_at DESC, order_id DESC""",
        (phone,),
    ).fetchall()
    return [dict(row) for row in rows]


def _print_table(rows):
    columns = ORDER_COLUMNS
    print(" | ".join(columns))
    print("-+-".join("-" * len(column) for column in columns))
    for row in rows:
        print(" | ".join(
            "-" if row[column] in (None, "") else str(row[column])
            for column in columns
        ))


def main(arguments=None):
    arguments = sys.argv[1:] if arguments is None else arguments
    if len(arguments) != 2 or arguments[0] != "search":
        print('Usage: python orders_tool\\orders_db.py search "<query>"')
        return 2

    conn = build_db()
    try:
        rows = search(conn, arguments[1])
        if rows:
            _print_table(rows)
        else:
            print("No match")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
