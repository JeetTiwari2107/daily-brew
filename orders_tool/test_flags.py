"""Tests for order-aging flags and editable ticket reply drafts."""

import unittest

from flags import (
    customers_with_multiple_open_tickets,
    shipped_overdue,
    suggested_replies,
)
from orders_db import build_db


class OrderFlagTests(unittest.TestCase):
    def setUp(self):
        self.conn = build_db()

    def tearDown(self):
        self.conn.close()

    def _add_order_and_ticket(
        self, order_id, phone, name, status, courier, awb, ticket_id
    ):
        self.conn.execute(
            """INSERT INTO orders (
                order_id, customer_phone, customer_name, created_at, status,
                courier, awb, pincode, items, total
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                order_id, phone, name, "2026-11-27T10:00:00", status,
                courier, awb, "560034", "Cold Brew 6-pack x1", 540,
            ),
        )
        self.conn.execute(
            """INSERT INTO tickets
               (ticket_id, customer_phone, created_at, channel, message, status)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                ticket_id, phone, "2026-11-27T10:00:00", "email",
                "Please help with my order", "open",
            ),
        )
        self.conn.commit()

    def test_sample_shipment_overdue_uses_explicit_today(self):
        overdue_ids = {
            row["order_id"] for row in shipped_overdue(self.conn, "2026-11-28")
        }
        not_overdue_ids = {
            row["order_id"] for row in shipped_overdue(self.conn, "2026-11-26")
        }
        self.assertIn("DB10231", overdue_ids)
        self.assertNotIn("DB10231", not_overdue_ids)

    def test_seven_day_boundary_is_not_overdue_but_eight_days_is(self):
        rows = (
            ("BOUNDARY7", "9876519997", "Seven Day", "2026-11-21T08:00:00"),
            ("BOUNDARY8", "9876519998", "Eight Day", "2026-11-20T08:00:00"),
        )
        self.conn.executemany(
            """INSERT INTO orders (
                order_id, customer_phone, customer_name, created_at, status,
                courier, awb, pincode, items, total
            ) VALUES (?, ?, ?, ?, 'shipped', 'Delhivery', 'TESTAWB',
                      '560034', 'Beans 250g x1', 399)""",
            rows,
        )
        self.conn.commit()
        overdue_ids = {
            row["order_id"] for row in shipped_overdue(self.conn, "2026-11-28")
        }
        self.assertNotIn("BOUNDARY7", overdue_ids)
        self.assertIn("BOUNDARY8", overdue_ids)

    def test_multiple_open_ticket_result_matches_direct_counts(self):
        returned = {
            row["customer_phone"]: row["open_ticket_count"]
            for row in customers_with_multiple_open_tickets(self.conn)
        }
        self.assertGreater(len(returned), 0)
        phones = self.conn.execute(
            "SELECT DISTINCT customer_phone FROM tickets"
        ).fetchall()
        for result in phones:
            phone = result["customer_phone"]
            direct_count = self.conn.execute(
                """SELECT COUNT(*) FROM tickets
                   WHERE customer_phone = ? AND status = 'open'""",
                (phone,),
            ).fetchone()[0]
            if phone in returned:
                self.assertGreater(direct_count, 1)
                self.assertEqual(returned[phone], direct_count)
            else:
                self.assertLessEqual(direct_count, 1)

    def test_sample_tickets_use_latest_orders_and_status_replies(self):
        suggestions = {
            row["ticket_id"]: row for row in suggested_replies(self.conn)
        }
        self.assertEqual(suggestions["T501"]["order_id"], "DB10233")
        self.assertEqual(suggestions["T501"]["order_status"], "packed")
        self.assertIsNone(suggestions["T501"]["courier"])
        self.assertIsNone(suggestions["T501"]["awb"])
        self.assertEqual(suggestions["T502"]["order_id"], "DB10234")
        self.assertEqual(suggestions["T502"]["order_status"], "returned")
        self.assertEqual(suggestions["T502"]["courier"], "Delhivery")
        self.assertEqual(suggestions["T502"]["awb"], "DL883355")

    def test_each_order_status_reply_contains_name_and_order_id(self):
        fixtures = (
            ("TEST_PACKED", "9876520000", "Packed Name", "packed", None, None),
            ("TEST_SHIPPED", "9876520001", "Shipped Name", "shipped", "Delhivery", "AWB-SHIP"),
            ("TEST_DELIVERED", "9876520002", "Delivered Name", "delivered", "BlueDart", "AWB-DELIVER"),
            ("TEST_RETURNED", "9876520003", "Returned Name", "returned", "DTDC", "AWB-RETURN"),
            ("TEST_OTHER", "9876520004", "Other Name", "processing", None, None),
        )
        for index, fixture in enumerate(fixtures, start=1):
            order_id, phone, name, status, courier, awb = fixture
            self._add_order_and_ticket(
                order_id, phone, name, status, courier, awb, f"TSTATUS{index}"
            )

        suggestions = {
            row["ticket_id"]: row for row in suggested_replies(self.conn)
        }
        for index, fixture in enumerate(fixtures, start=1):
            order_id, phone, name, status, courier, awb = fixture
            with self.subTest(status=status):
                reply = suggestions[f"TSTATUS{index}"]["reply"]
                self.assertIn(name, reply)
                self.assertIn(order_id, reply)
                self.assertNotIn("contact the support team", reply.lower())
                self.assertNotIn("refund", reply.lower())

        self.assertEqual(
            suggestions["TSTATUS1"]["reply"],
            "Hi Packed Name, your order TEST_PACKED is packed. Orders ship within "
            "1-2 business days, and delivery then takes 3-7 business days depending "
            "on your pin code.",
        )
        self.assertEqual(
            suggestions["TSTATUS2"]["reply"],
            "Hi Shipped Name, your order TEST_SHIPPED has shipped with Delhivery "
            "(AWB AWB-SHIP). Delivery takes 3-7 business days depending on your pin code.",
        )
        self.assertEqual(
            suggestions["TSTATUS3"]["reply"],
            "Hi Delivered Name, our records show your order TEST_DELIVERED was "
            "delivered by BlueDart. If it has not reached you, reply here and we "
            "will look into it.",
        )
        self.assertEqual(
            suggestions["TSTATUS4"]["reply"],
            "Hi Returned Name, our records show your order TEST_RETURNED was "
            "returned. Reply here with the reason and we will help from there.",
        )
        self.assertEqual(
            suggestions["TSTATUS5"]["reply"],
            "Hi Other Name, we are looking into your order TEST_OTHER.",
        )

    def test_shipped_reply_omits_awb_bracket_when_detail_is_missing(self):
        self._add_order_and_ticket(
            "SHIP_NO_AWB", "9876520010", "Courier Only", "shipped",
            "Delhivery", None, "TNOAWB",
        )
        self._add_order_and_ticket(
            "SHIP_NO_COURIER", "9876520011", "Awb Only", "shipped",
            None, "AWB-ONLY", "TNOCARRIER",
        )
        suggestions = {
            row["ticket_id"]: row for row in suggested_replies(self.conn)
        }
        courier_reply = suggestions["TNOAWB"]["reply"]
        awb_reply = suggestions["TNOCARRIER"]["reply"]
        self.assertIn("with Delhivery", courier_reply)
        self.assertNotIn("(AWB", courier_reply)
        self.assertNotIn("with None", awb_reply)
        self.assertNotIn("(AWB", awb_reply)

    def test_all_replies_avoid_support_handoff_and_refund_wording(self):
        for suggestion in suggested_replies(self.conn):
            with self.subTest(ticket_id=suggestion["ticket_id"]):
                reply = suggestion["reply"].lower()
                self.assertNotIn("contact the support team", reply)
                self.assertNotIn("refund", reply)

    def test_ticket_without_orders_is_asked_for_order_number(self):
        self.conn.execute(
            """INSERT INTO tickets
               (ticket_id, customer_phone, created_at, channel, message, status)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                "TNOORDER", "9876519999", "2026-11-26T10:00:00",
                "email", "Need help", "open",
            ),
        )
        self.conn.commit()
        suggestion = next(
            row for row in suggested_replies(self.conn)
            if row["ticket_id"] == "TNOORDER"
        )
        self.assertIsNone(suggestion["order_id"])
        self.assertIsNone(suggestion["courier"])
        self.assertIsNone(suggestion["awb"])
        self.assertEqual(
            suggestion["reply"],
            "Hi, could you please share your order number so we can check?",
        )


if __name__ == "__main__":
    unittest.main()
