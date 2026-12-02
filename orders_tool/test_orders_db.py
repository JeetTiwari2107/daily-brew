"""Tests for the local Daily Brew orders database."""

import unittest

from orders_db import build_db, normalize_phone, search


class OrdersDatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = build_db()

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def test_loads_one_thousand_orders(self):
        count = self.conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        self.assertEqual(count, 1000)

    def test_phone_forms_find_the_same_orders(self):
        forms = (
            "9876500011",
            "+91 98765 00011",
            "98765-00011",
            "09876500011",
        )
        results = [search(self.conn, form) for form in forms]
        order_ids = [[row["order_id"] for row in rows] for rows in results]
        self.assertEqual(order_ids, [order_ids[0]] * len(forms))
        self.assertEqual(order_ids[0], ["DB10233", "DB10231"])
        self.assertEqual(
            [normalize_phone(form) for form in forms],
            ["9876500011"] * len(forms),
        )

    def test_phone_orders_are_newest_first(self):
        rows = search(self.conn, "9876500011")
        self.assertEqual([row["order_id"] for row in rows], ["DB10233", "DB10231"])

    def test_every_customer_search_returns_all_orders_in_date_order(self):
        phones = self.conn.execute(
            "SELECT DISTINCT customer_phone FROM orders"
        ).fetchall()
        for result in phones:
            phone = result["customer_phone"]
            with self.subTest(phone=phone):
                expected_count = self.conn.execute(
                    "SELECT COUNT(*) FROM orders WHERE customer_phone = ?",
                    (phone,),
                ).fetchone()[0]
                rows = search(self.conn, phone)
                self.assertEqual(len(rows), expected_count)
                dates = [row["created_at"] for row in rows]
                self.assertEqual(dates, sorted(dates, reverse=True))
                expected_ids = [
                    row["order_id"]
                    for row in self.conn.execute(
                        """SELECT order_id FROM orders
                           WHERE customer_phone = ?
                           ORDER BY created_at DESC, order_id DESC""",
                        (phone,),
                    ).fetchall()
                ]
                self.assertEqual([row["order_id"] for row in rows], expected_ids)

    def test_order_id_and_awb_find_the_same_customer_orders(self):
        expected = ["DB10233", "DB10231"]
        for query in ("DB10233", "db10233", "DL883201", "dl883201"):
            with self.subTest(query=query):
                self.assertEqual(
                    [row["order_id"] for row in search(self.conn, query)],
                    expected,
                )

    def test_packed_order_has_null_courier_and_awb(self):
        row = search(self.conn, "DB10233")[0]
        self.assertIsNone(row["courier"])
        self.assertIsNone(row["awb"])

    def test_invalid_or_unknown_queries_have_no_match(self):
        for query in ("DB99999", "", "123456789", "' OR 1=1 --"):
            with self.subTest(query=query):
                self.assertEqual(search(self.conn, query), [])

    def test_sample_orders_match_each_field(self):
        expected = [
            {
                "order_id": "DB10231", "customer_phone": "9876500011",
                "customer_name": "Asha R", "created_at": "2026-11-20T10:12:00",
                "status": "shipped", "courier": "Delhivery", "awb": "DL883201",
                "pincode": "560034", "items": "Cold Brew 6-pack x1", "total": 540,
            },
            {
                "order_id": "DB10232", "customer_phone": "9876500022",
                "customer_name": "Rohit K", "created_at": "2026-11-21T14:40:00",
                "status": "delivered", "courier": "BlueDart", "awb": "BD772110",
                "pincode": "400050", "items": "Beans 250g x2", "total": 798,
            },
            {
                "order_id": "DB10233", "customer_phone": "9876500011",
                "customer_name": "Asha R", "created_at": "2026-11-25T09:05:00",
                "status": "packed", "courier": None, "awb": None,
                "pincode": "560034", "items": "Instant Coffee x3", "total": 747,
            },
            {
                "order_id": "DB10234", "customer_phone": "9876500033",
                "customer_name": "Meera S", "created_at": "2026-11-18T18:22:00",
                "status": "returned", "courier": "Delhivery", "awb": "DL883355",
                "pincode": "110017", "items": "Cold Brew 6-pack x1", "total": 540,
            },
        ]
        columns = (
            "order_id", "customer_phone", "customer_name", "created_at", "status",
            "courier", "awb", "pincode", "items", "total",
        )
        for expected_row in expected:
            with self.subTest(order_id=expected_row["order_id"]):
                actual = self.conn.execute(
                    "SELECT " + ", ".join(columns) + " FROM orders WHERE order_id = ?",
                    (expected_row["order_id"],),
                ).fetchone()
                self.assertIsNotNone(actual)
                self.assertEqual(dict(actual), expected_row)

    def test_sample_tickets_match_each_field(self):
        expected = (
            {
                "ticket_id": "T501", "customer_phone": "9876500011",
                "created_at": "2026-11-26T11:00:00", "channel": "whatsapp",
                "message": "where is my order??", "status": "open",
            },
            {
                "ticket_id": "T502", "customer_phone": "9876500033",
                "created_at": "2026-11-26T12:30:00", "channel": "email",
                "message": "I never got my coffee, refund please", "status": "open",
            },
        )
        for expected_row in expected:
            with self.subTest(ticket_id=expected_row["ticket_id"]):
                actual = self.conn.execute(
                    """SELECT ticket_id, customer_phone, created_at, channel,
                              message, status FROM tickets WHERE ticket_id = ?""",
                    (expected_row["ticket_id"],),
                ).fetchone()
                self.assertIsNotNone(actual)
                self.assertEqual(dict(actual), expected_row)

    def test_query_plans_search_using_indexes(self):
        queries = (
            ("order_id", "SELECT * FROM orders WHERE order_id = ?", ("DB10233",)),
            ("awb", "SELECT * FROM orders WHERE awb = ?", ("DL883201",)),
            (
                "customer_phone newest first",
                """SELECT * FROM orders WHERE customer_phone = ?
                   ORDER BY created_at DESC, order_id DESC""",
                ("9876500011",),
            ),
        )
        for label, sql, values in queries:
            plan = self.conn.execute("EXPLAIN QUERY PLAN " + sql, values).fetchall()
            details = "; ".join(row["detail"] for row in plan)
            print(f"PLAN {label}: {details}", flush=True)
            self.assertIn("SEARCH", details.upper())
            self.assertIn("INDEX", details.upper())
            self.assertNotIn("SCAN", details.upper())


if __name__ == "__main__":
    unittest.main()
