"""Business flags and editable support replies for Daily Brew tickets."""

from datetime import date, timedelta


def _parse_today(today):
    if not isinstance(today, str):
        raise ValueError("today must be an ISO date string YYYY-MM-DD")
    try:
        parsed = date.fromisoformat(today)
    except ValueError:
        raise ValueError("today must be an ISO date string YYYY-MM-DD") from None
    if parsed.isoformat() != today:
        raise ValueError("today must be an ISO date string YYYY-MM-DD")
    return parsed


def shipped_overdue(conn, today):
    """Return shipped orders more than seven calendar days old."""
    cutoff = _parse_today(today) - timedelta(days=7)
    # created_at is used as the ship-date proxy because the data has no ship date.
    rows = conn.execute(
        """SELECT order_id, customer_phone, customer_name, created_at, status,
                  courier, awb, pincode, items, total
           FROM orders
           WHERE status = ? AND date(created_at) < ?
           ORDER BY created_at DESC, order_id DESC""",
        ("shipped", cutoff.isoformat()),
    ).fetchall()
    return [dict(row) for row in rows]


def customers_with_multiple_open_tickets(conn):
    """Return phones with more than one open ticket and their open counts."""
    rows = conn.execute(
        """SELECT customer_phone, COUNT(*) AS open_ticket_count
           FROM tickets
           WHERE status = ?
           GROUP BY customer_phone
           HAVING COUNT(*) > 1
           ORDER BY customer_phone""",
        ("open",),
    ).fetchall()
    return [dict(row) for row in rows]


def _reply_for_order(order):
    name = order["customer_name"]
    order_id = order["order_id"]
    status = order["status"]

    if status == "packed":
        return (
            f"Hi {name}, your order {order_id} is packed. Orders ship within 1-2 "
            "business days, and delivery then takes 3-7 business days depending "
            "on your pin code."
        )
    if status == "shipped":
        shipment_details = ""
        if order["courier"]:
            shipment_details = " with " + order["courier"]
            if order["awb"]:
                shipment_details += " (AWB " + order["awb"] + ")"
        return (
            f"Hi {name}, your order {order_id} has shipped{shipment_details}. "
            "Delivery takes 3-7 business days depending on your pin code."
        )
    if status == "delivered":
        courier_text = " by " + order["courier"] if order["courier"] else ""
        return (
            f"Hi {name}, our records show your order {order_id} was delivered"
            f"{courier_text}. If it has not reached you, reply here and we will "
            "look into it."
        )
    if status == "returned":
        return (
            f"Hi {name}, our records show your order {order_id} was returned. "
            "Reply here with the reason and we will help from there."
        )
    return f"Hi {name}, we are looking into your order {order_id}."


def suggested_replies(conn):
    """Return each open ticket with its customer's latest order and a draft reply."""
    tickets = conn.execute(
        """SELECT ticket_id, customer_phone, created_at, channel, message, status
           FROM tickets
           WHERE status = ?
           ORDER BY created_at, ticket_id""",
        ("open",),
    ).fetchall()
    suggestions = []
    for ticket in tickets:
        order = conn.execute(
            """SELECT order_id, customer_name, status, created_at, courier, awb
               FROM orders
               WHERE customer_phone = ?
               ORDER BY created_at DESC, order_id DESC
               LIMIT 1""",
            (ticket["customer_phone"],),
        ).fetchone()
        if order is None:
            order_id = None
            customer_name = None
            order_status = None
            courier = None
            awb = None
            reply = "Hi, could you please share your order number so we can check?"
        else:
            order_id = order["order_id"]
            customer_name = order["customer_name"]
            order_status = order["status"]
            courier = order["courier"]
            awb = order["awb"]
            reply = _reply_for_order(order)
        suggestions.append({
            "ticket_id": ticket["ticket_id"],
            "customer_phone": ticket["customer_phone"],
            "order_id": order_id,
            "customer_name": customer_name,
            "order_status": order_status,
            "courier": courier,
            "awb": awb,
            "reply": reply,
        })
    return suggestions
