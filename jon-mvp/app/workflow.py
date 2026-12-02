"""The purchase request workflow: statuses and the rules for moving between them.

Step 3 only creates requests. Step 4 adds the approval route and approve/reject.
"""
from decimal import Decimal, InvalidOperation

from app import config
from app.db import get_conn

# Statuses
AWAITING_LINE_MANAGER = "Awaiting line manager"
AWAITING_BUSINESS_UNIT = "Awaiting business unit approval"
AWAITING_FINANCE = "Awaiting finance"
AWAITING_ORDER = "Awaiting order"
ORDERED = "Ordered"
RECEIVED_AT_OFFICE = "Received at office"
DELIVERED = "Delivered"
APPROVED_SELF_PURCHASE = "Approved to self-purchase"
BOUGHT = "Bought and received"
REJECTED = "Rejected"

CLOSED_STATUSES = {DELIVERED, BOUGHT, REJECTED}


class ValidationError(Exception):
    pass


def parse_price_to_pence(text):
    """Turn '1,234.50' or '£1234.5' into 123450 pence."""
    cleaned = (text or "").replace("£", "").replace(",", "").strip()
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        raise ValidationError("Price per unit must be a number, e.g. 375.00")
    if value <= 0:
        raise ValidationError("Price per unit must be more than zero")
    if value != value.quantize(Decimal("0.01")):
        raise ValidationError("Price per unit can't have more than 2 decimal places")
    return int(value * 100)


def parse_quantity(text):
    try:
        qty = int((text or "").strip())
    except ValueError:
        raise ValidationError("Quantity must be a whole number")
    if qty < 1:
        raise ValidationError("Quantity must be at least 1")
    return qty


def route_for(total_pence):
    """'self' for purchases under the threshold, otherwise 'procurement'."""
    threshold = config.pounds_to_pence(config.SELF_PURCHASE_THRESHOLD)
    return "self" if total_pence < threshold else "procurement"


def create_request(requester_id, form):
    """Validate the form and save a new request. Returns the new request id."""
    required = ["item_name", "cost_centre", "justification"]
    labels = {"item_name": "Item name", "cost_centre": "Cost centre",
              "justification": "Justification"}
    for field in required:
        if not (form.get(field) or "").strip():
            raise ValidationError("{} is required".format(labels[field]))

    unit_price = parse_price_to_pence(form.get("unit_price"))
    quantity = parse_quantity(form.get("quantity"))
    total = unit_price * quantity

    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO requests (requester_id, item_name, sku, description,
                   unit_price_pence, quantity, total_pence, cost_centre,
                   justification, route, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (requester_id, form["item_name"].strip(),
             (form.get("sku") or "").strip(),
             (form.get("description") or "").strip(),
             unit_price, quantity, total, form["cost_centre"].strip(),
             form["justification"].strip(), route_for(total),
             AWAITING_LINE_MANAGER),
        )
        request_id = cur.lastrowid
        conn.execute("UPDATE requests SET reference = ? WHERE id = ?",
                     ("OB-{:04d}".format(request_id), request_id))
        conn.execute(
            """INSERT INTO events (request_id, user_id, action, to_status)
               VALUES (?, ?, 'Request raised', ?)""",
            (request_id, requester_id, AWAITING_LINE_MANAGER),
        )
    return request_id


def list_requests():
    with get_conn() as conn:
        return conn.execute(
            """SELECT r.*, u.name AS requester_name
               FROM requests r JOIN users u ON u.id = r.requester_id
               ORDER BY r.id DESC"""
        ).fetchall()


def get_request(request_id):
    with get_conn() as conn:
        req = conn.execute(
            """SELECT r.*, u.name AS requester_name
               FROM requests r JOIN users u ON u.id = r.requester_id
               WHERE r.id = ?""",
            (request_id,),
        ).fetchone()
        if req is None:
            return None, []
        events = conn.execute(
            """SELECT e.*, u.name AS user_name
               FROM events e LEFT JOIN users u ON u.id = e.user_id
               WHERE e.request_id = ? ORDER BY e.id""",
            (request_id,),
        ).fetchall()
    return req, events
