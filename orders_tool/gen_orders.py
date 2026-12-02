"""Generate deterministic fictional Daily Brew orders and support tickets."""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path


OUTPUT_DIR = Path(__file__).resolve().parent
SEED = 20261128
ORDER_COLUMNS = (
    "order_id", "customer_phone", "customer_name", "created_at", "status",
    "courier", "awb", "pincode", "items", "total",
)
TICKET_COLUMNS = (
    "ticket_id", "customer_phone", "created_at", "channel", "message", "status",
)
SAMPLE_ORDER_LINES = (
    'DB10231,9876500011,Asha R,2026-11-20T10:12:00,shipped,Delhivery,DL883201,560034,"Cold Brew 6-pack x1",540',
    'DB10232,9876500022,Rohit K,2026-11-21T14:40:00,delivered,BlueDart,BD772110,400050,"Beans 250g x2",798',
    'DB10233,9876500011,Asha R,2026-11-25T09:05:00,packed,,,560034,"Instant Coffee x3",747',
    'DB10234,9876500033,Meera S,2026-11-18T18:22:00,returned,Delhivery,DL883355,110017,"Cold Brew 6-pack x1",540',
)
SAMPLE_TICKETS = (
    ("T501", "9876500011", "2026-11-26T11:00:00", "whatsapp", "where is my order??", "open"),
    ("T502", "9876500033", "2026-11-26T12:30:00", "email", "I never got my coffee, refund please", "open"),
)
STATUSES = ("packed", "shipped", "delivered", "returned")
PRODUCTS = (
    ("Cold Brew 6-pack", 540),
    ("Beans 250g", 399),
    ("Instant Coffee", 249),
)
COURIERS = (("Delhivery", "DL"), ("BlueDart", "BD"), ("DTDC", "DT"))
PIN_CODES = (
    "110017", "560034", "400050", "700091", "201301", "302001",
    "411001", "600018", "500081", "682001", "226010", "380015",
)
CUSTOMER_NAMES = (
    "Aarav Sharma", "Ananya Iyer", "Arjun Nair", "Aditi Rao",
    "Kabir Mehta", "Isha Kulkarni", "Vivaan Shah", "Meera Menon",
    "Rohan Das", "Priya Joshi", "Ishaan Gupta", "Kavya Reddy",
    "Aditya Pillai", "Nisha Kapoor", "Rahul Verma", "Sana Khan",
    "Dev Malhotra", "Pooja Shetty", "Karan Bhat", "Neha Chawla",
    "Siddharth Bose", "Tara Krishnan", "Manav Jain", "Riya Fernandes",
)
TICKET_MESSAGES = (
    "Could you check the latest update on my order?",
    "My parcel has not arrived yet.",
    "Please help me with a delivery update.",
    "I need help with an item in my order.",
    "Can someone from support get back to me?",
    "I received the wrong product.",
    "Please share the status of my shipment.",
    "I would like help with a return request.",
)
START_TIME = datetime(2026, 9, 1, 0, 0, 0)
END_TIME = datetime(2026, 11, 26, 23, 59, 59)
OLD_SHIPPED_START = datetime(2026, 10, 1, 0, 0, 0)
OLD_SHIPPED_END = datetime(2026, 11, 18, 23, 59, 59)


def random_timestamp(rng, start=START_TIME, end=END_TIME):
    seconds = int((end - start).total_seconds())
    moment = start + timedelta(seconds=rng.randrange(seconds + 1))
    return moment.strftime("%Y-%m-%dT%H:%M:%S")


def make_orders(rng):
    phones = [str(9876510000 + index) for index in range(180)]
    names = {phone: rng.choice(CUSTOMER_NAMES) for phone in phones}
    rows = []

    for index in range(996):
        order_number = 10235 + index
        phone = phones[index % 20] if index < 80 else rng.choice(phones)
        if index < 12:
            status = "shipped"
            created_at = random_timestamp(rng, OLD_SHIPPED_START, OLD_SHIPPED_END)
        else:
            status = rng.choices(STATUSES, weights=(20, 25, 49, 6), k=1)[0]
            created_at = random_timestamp(rng)

        product, unit_price = rng.choice(PRODUCTS)
        quantity = rng.randint(1, 4)
        if status == "packed":
            courier = ""
            awb = ""
        else:
            courier, prefix = rng.choice(COURIERS)
            awb = f"{prefix}{order_number:06d}"

        rows.append((
            f"DB{order_number}", phone, names[phone], created_at, status,
            courier, awb, rng.choice(PIN_CODES), f"{product} x{quantity}",
            unit_price * quantity,
        ))
    return rows, phones


def make_tickets(rng, phones):
    rows = []
    for index in range(118):
        ticket_number = 503 + index
        if index < 12:
            phone = phones[index // 2]
            status = "open"
        else:
            phone = rng.choice(phones)
            status = rng.choice(("open", "open", "closed"))
        rows.append((
            f"T{ticket_number}", phone, random_timestamp(rng),
            rng.choice(("whatsapp", "email")), rng.choice(TICKET_MESSAGES), status,
        ))
    return rows


def write_orders(rows):
    path = OUTPUT_DIR / "orders.csv"
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(ORDER_COLUMNS)
        for line in SAMPLE_ORDER_LINES:
            output.write(line + "\n")
        writer.writerows(rows)


def write_tickets(rows):
    path = OUTPUT_DIR / "tickets.csv"
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(TICKET_COLUMNS)
        writer.writerows(SAMPLE_TICKETS)
        writer.writerows(rows)


def main():
    rng = random.Random(SEED)
    orders, phones = make_orders(rng)
    tickets = make_tickets(rng, phones)
    write_orders(orders)
    write_tickets(tickets)
    print(f"Wrote {len(orders) + 4} orders and {len(tickets) + 2} tickets.")


if __name__ == "__main__":
    main()
