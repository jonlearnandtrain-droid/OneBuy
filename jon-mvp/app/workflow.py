"""The purchase request workflow: statuses and the rules for moving between them.

Approval route (worked out when a request is submitted):
  1. Line manager - always.
  2. Business unit - only if the total is above the line manager's limit:
     the lowest business role whose limit covers the total.
  3. Finance partner - the lowest finance role whose limit covers the total.
Then: procurement (£1,000 and above) or self-purchase (under £1,000).
"""
from decimal import Decimal, InvalidOperation

from app import attachments, config, fraud, notifier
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
RETURNED = "Returned for changes"   # R3: sent back to the requester to edit
WITHDRAWN = "Withdrawn"             # the requester no longer needs it

CLOSED_STATUSES = {DELIVERED, BOUGHT, REJECTED, WITHDRAWN}
# Not spent: left out of spend figures and fraud checks
NOT_SPENT = (REJECTED, WITHDRAWN)

# Approval step types, and the status a request has while waiting for each
LINE_MANAGER = "line_manager"
BUSINESS_UNIT = "business_unit"
FINANCE = "finance"
STEP_STATUS = {
    LINE_MANAGER: AWAITING_LINE_MANAGER,
    BUSINESS_UNIT: AWAITING_BUSINESS_UNIT,
    FINANCE: AWAITING_FINANCE,
}
STEP_LABELS = {
    LINE_MANAGER: "Line manager",
    BUSINESS_UNIT: "Business unit",
    FINANCE: "Finance partner",
}


class ValidationError(Exception):
    pass


class WorkflowError(Exception):
    """Someone tried an action that isn't allowed right now."""
    pass


# ---------- approval route ----------

def _limits_in_pence(limits):
    return [(role, config.pounds_to_pence(limit)) for role, limit in limits]


def _covers(limit_pence, total_pence):
    return limit_pence is None or total_pence <= limit_pence


def lowest_role_covering(limits, total_pence):
    """The first (lowest) role in the list whose limit covers the total."""
    for role, limit in _limits_in_pence(limits):
        if _covers(limit, total_pence):
            return role, limit
    raise WorkflowError("No role has a high enough limit")


def role_limit(limits, role_title):
    """A role's limit in pence. Roles not in the table have a limit of 0."""
    for role, limit in _limits_in_pence(limits):
        if role == role_title:
            return limit
    return 0


def plan_route(total_pence, line_manager_role):
    """Work out the approval steps for a request.

    Returns a list of (step_type, role_title, limit_pence).
    This doesn't touch the database, so it's easy to test.
    """
    lm_limit = role_limit(config.BUSINESS_LIMITS, line_manager_role)
    steps = [(LINE_MANAGER, line_manager_role, lm_limit)]
    if not _covers(lm_limit, total_pence):
        role, limit = lowest_role_covering(config.BUSINESS_LIMITS, total_pence)
        steps.append((BUSINESS_UNIT, role, limit))
    role, limit = lowest_role_covering(config.FINANCE_LIMITS, total_pence)
    steps.append((FINANCE, role, limit))
    return steps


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


def vat_breakdown(subtotal_pence):
    """R10: (VAT, total inc VAT) for an ex-VAT subtotal, in pence.

    VAT is rounded to the nearest penny (half a penny rounds up).
    """
    vat = (subtotal_pence * config.VAT_RATE + 50) // 100
    return vat, subtotal_pence + vat


def route_for(total_pence):
    """'self' for purchases under the threshold (inc VAT), otherwise 'procurement'."""
    threshold = config.pounds_to_pence(config.SELF_PURCHASE_THRESHOLD)
    return "self" if total_pence < threshold else "procurement"


def _clean(value):
    return (value or "").strip()


def validate_lines(lines):
    """Check each line and work out its total. Returns a list of clean lines."""
    clean = []
    for n, line in enumerate(lines, start=1):
        # Skip completely empty rows (e.g. an unused blank line on the form)
        if not any(_clean(line.get(k)) for k in
                   ("item_name", "sku", "description", "unit_price")):
            continue
        where = "Line {}: ".format(n)
        if not _clean(line.get("item_name")):
            raise ValidationError(where + "item name is required")
        line_type = _clean(line.get("line_type")) or "Other"
        if line_type not in config.LINE_TYPES:
            raise ValidationError(where + "unknown type '{}'".format(line_type))
        try:
            price = parse_price_to_pence(line.get("unit_price"))
            qty = parse_quantity(line.get("quantity"))
        except ValidationError as e:
            raise ValidationError(where + str(e)[0].lower() + str(e)[1:])
        clean.append({
            "line_type": line_type,
            "item_name": _clean(line.get("item_name")),
            "sku": _clean(line.get("sku")),
            "description": _clean(line.get("description")),
            "unit_price_pence": price,
            "quantity": qty,
            "line_total_pence": price * qty,
        })
    if not clean:
        raise ValidationError("Add at least one item line")
    return clean


def pick_approver(conn, limits, total_pence, exclude_ids, from_role=None):
    """Find someone to approve, starting at the lowest role covering the total.

    R2 (no self-approval): people in exclude_ids are skipped. If nobody in a
    role is available, it goes to the next role up.
    Returns (role, limit_pence, user_id).
    """
    started = False
    for role, limit in _limits_in_pence(limits):
        if not started:
            if from_role is not None:
                started = role == from_role
            else:
                started = _covers(limit, total_pence)
            if not started:
                continue
        for user_id in _users_with_role(conn, role):
            if user_id not in exclude_ids:
                return role, limit, user_id
    raise WorkflowError("No one is available with a high enough limit to approve this")


def resolve_route(conn, requester_id, total_pence):
    """The approval steps with real people: [(step_type, role, limit, user_id)].

    Uses plan_route() for the rules, then picks people who aren't the requester
    and haven't already approved this request.
    """
    manager = conn.execute(
        """SELECT m.id, m.role_title FROM users u
           JOIN users m ON m.id = u.line_manager_id WHERE u.id = ?""",
        (requester_id,),
    ).fetchone()
    if manager is None:
        raise ValidationError("You need a line manager to raise a request")

    steps = []
    used = {requester_id, manager["id"]}
    for step_type, role, limit in plan_route(total_pence, manager["role_title"]):
        if step_type == LINE_MANAGER:
            steps.append((step_type, role, limit, manager["id"]))
            continue
        limits = config.BUSINESS_LIMITS if step_type == BUSINESS_UNIT else config.FINANCE_LIMITS
        role, limit, user_id = pick_approver(conn, limits, total_pence, used, from_role=role)
        used.add(user_id)
        steps.append((step_type, role, limit, user_id))
    return steps


def preview_route(requester_id, lines):
    """R4: who would approve these lines, without saving anything.

    Lines that aren't filled in properly yet are ignored, so the preview
    works while the form is half-typed.
    Returns a dict: subtotal_pence, vat_pence, total_pence (inc VAT),
    route ('self'/'procurement'), steps [(label, approver name, role)],
    error (or None).
    """
    subtotal = 0
    for line in lines:
        try:
            subtotal += parse_price_to_pence(line.get("unit_price")) * \
                parse_quantity(line.get("quantity"))
        except ValidationError:
            continue
    vat, total = vat_breakdown(subtotal)
    result = {"subtotal_pence": subtotal, "vat_pence": vat, "total_pence": total,
              "route": route_for(total), "steps": [], "error": None}
    if total == 0:
        return result
    try:
        with get_conn() as conn:
            for step_type, role, _limit, user_id in resolve_route(conn, requester_id, total):
                name = conn.execute("SELECT name FROM users WHERE id = ?",
                                    (user_id,)).fetchone()["name"]
                result["steps"].append((STEP_LABELS[step_type], name, role))
    except (ValidationError, WorkflowError) as e:
        result["error"] = str(e)
    return result


def _validate_header(header):
    labels = {"title": "Request title", "cost_centre": "Cost centre",
              "justification": "Justification"}
    for field, label in labels.items():
        if not _clean(header.get(field)):
            raise ValidationError("{} is required".format(label))


def _save_lines_and_route(conn, request_id, requester_id, clean_lines, total):
    """Save a request's lines and approval route (used on create and resubmit)."""
    steps = resolve_route(conn, requester_id, total)
    for n, line in enumerate(clean_lines, start=1):
        conn.execute(
            """INSERT INTO request_lines (request_id, line_no, line_type,
                   item_name, sku, description, unit_price_pence, quantity,
                   line_total_pence) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (request_id, n, line["line_type"], line["item_name"], line["sku"],
             line["description"], line["unit_price_pence"], line["quantity"],
             line["line_total_pence"]),
        )
    for order, (step_type, role, limit, approver_id) in enumerate(steps, start=1):
        conn.execute(
            """INSERT INTO approvals (request_id, step_order, step_type,
                   approver_id, approver_role, approver_limit_pence)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (request_id, order, step_type, approver_id, role, limit),
        )


def _check_quotes(files, existing_count=0):
    try:
        return attachments.check_files(files or [], existing_count)
    except attachments.AttachmentError as e:
        raise ValidationError(str(e))


def create_request(requester_id, header, lines, files=None):
    """Validate and save a new request with its lines. Returns the new request id.

    header: dict with title, cost_centre, justification
    lines:  list of dicts with line_type, item_name, sku, description,
            unit_price, quantity
    files:  optional supplier quotes, as a list of (filename, bytes) (R7)
    """
    _validate_header(header)
    clean_lines = validate_lines(lines)
    quotes = _check_quotes(files)
    subtotal = sum(l["line_total_pence"] for l in clean_lines)
    vat, total = vat_breakdown(subtotal)  # approvals use the total inc VAT

    with get_conn() as conn:
        resolve_route(conn, requester_id, total)  # check a route exists first
        cur = conn.execute(
            """INSERT INTO requests (requester_id, title, cost_centre,
                   justification, subtotal_pence, vat_pence, total_pence,
                   route, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (requester_id, _clean(header["title"]), _clean(header["cost_centre"]),
             _clean(header["justification"]), subtotal, vat, total,
             route_for(total), AWAITING_LINE_MANAGER),
        )
        request_id = cur.lastrowid
        conn.execute("UPDATE requests SET reference = ? WHERE id = ?",
                     ("OB-{:04d}".format(request_id), request_id))
        _save_lines_and_route(conn, request_id, requester_id, clean_lines, total)
        conn.execute(
            """INSERT INTO events (request_id, user_id, action, to_status)
               VALUES (?, ?, 'Request raised', ?)""",
            (request_id, requester_id, AWAITING_LINE_MANAGER),
        )
        attachments.save(conn, request_id, requester_id, "quote", quotes)
        _announce(conn, request_id, AWAITING_LINE_MANAGER)
        fraud.check_and_record(conn, request_id)  # R14
    return request_id


def resubmit(request_id, user_id, header, lines, files=None, remove_ids=()):
    """R3: the requester edits a returned request and sends it again.

    Lines and approvals are replaced, the route is worked out again from the
    new total, and approval starts again from the line manager. The timeline
    keeps the full history. Quotes can be added (files) or removed
    (remove_ids) at the same time (R7).
    """
    _validate_header(header)
    clean_lines = validate_lines(lines)
    subtotal = sum(l["line_total_pence"] for l in clean_lines)
    vat, total = vat_breakdown(subtotal)

    with get_conn() as conn:
        req = conn.execute("SELECT * FROM requests WHERE id = ?",
                           (request_id,)).fetchone()
        if req is None:
            raise WorkflowError("Request not found")
        if req["requester_id"] != user_id:
            raise WorkflowError("Only the person who raised this request can edit it")
        if req["status"] != RETURNED:
            raise WorkflowError("This request can only be edited after it's been sent back")
        keep = attachments.count_for(conn, request_id, "quote") - len(
            [i for i in remove_ids if conn.execute(
                "SELECT 1 FROM attachments WHERE id = ? AND request_id = ? AND kind = 'quote'",
                (i, request_id)).fetchone()])
        quotes = _check_quotes(files, keep)

        old_total = req["total_pence"]
        conn.execute("DELETE FROM request_lines WHERE request_id = ?", (request_id,))
        conn.execute("DELETE FROM approvals WHERE request_id = ?", (request_id,))
        conn.execute(
            """UPDATE requests SET title = ?, cost_centre = ?, justification = ?,
                   subtotal_pence = ?, vat_pence = ?, total_pence = ?, route = ?,
                   status = ? WHERE id = ?""",
            (_clean(header["title"]), _clean(header["cost_centre"]),
             _clean(header["justification"]), subtotal, vat, total,
             route_for(total), AWAITING_LINE_MANAGER, request_id))
        _save_lines_and_route(conn, request_id, user_id, clean_lines, total)
        note = "" if total == old_total else \
            "Total (inc VAT) changed from £{:,.2f} to £{:,.2f}".format(
                old_total / 100, total / 100)
        conn.execute(
            """INSERT INTO events (request_id, user_id, action, from_status,
                   to_status, note) VALUES (?, ?, 'Resubmitted after changes', ?, ?, ?)""",
            (request_id, user_id, RETURNED, AWAITING_LINE_MANAGER, note))
        attachments.remove(conn, request_id, user_id, remove_ids)
        attachments.save(conn, request_id, user_id, "quote", quotes)
        _announce(conn, request_id, AWAITING_LINE_MANAGER)
        fraud.check_and_record(conn, request_id)  # R14


def _users_with_role(conn, role):
    return [r["id"] for r in conn.execute(
        "SELECT id FROM users WHERE role_title = ? ORDER BY id", (role,))]


def _announce(conn, request_id, status, comment=""):
    """Notify whoever needs to know that a request has reached a new status."""
    req = conn.execute("SELECT * FROM requests WHERE id = ?",
                       (request_id,)).fetchone()
    subject = "{} {} (£{:,.2f})".format(
        req["reference"], req["title"], req["total_pence"] / 100)
    requester = [req["requester_id"]]

    if status in STEP_STATUS.values():
        step = conn.execute(
            """SELECT * FROM approvals WHERE request_id = ? AND decision = 'pending'
               ORDER BY step_order LIMIT 1""", (request_id,)).fetchone()
        notifier.notify(conn, request_id, [step["approver_id"]], subject,
                        "Your approval is needed ({} step).".format(
                            STEP_LABELS[step["step_type"]].lower()))
    elif status == REJECTED:
        notifier.notify(conn, request_id, requester, subject,
                        "Your request was rejected. Reason: {}".format(comment))
    elif status == RETURNED:
        notifier.notify(conn, request_id, requester, subject,
                        "Sent back for changes: {} Please edit and resubmit.".format(comment))
    elif status == AWAITING_ORDER:
        notifier.notify(conn, request_id, _users_with_role(conn, "Procurement"),
                        subject, "Fully approved. Please place the order.")
        notifier.notify(conn, request_id, requester, subject,
                        "Your request is fully approved and has gone to procurement.")
    elif status == APPROVED_SELF_PURCHASE:
        notifier.notify(conn, request_id, requester, subject,
                        "Approved. You can now buy it yourself, then mark it as bought.")
    elif status == ORDERED:
        eta = (" Expected by {}.".format(req["expected_delivery"])
               if req["expected_delivery"] else "")
        notifier.notify(conn, request_id, _users_with_role(conn, "Goods-in"),
                        subject, "Ordered on PO {}.{} Please book it in when it arrives."
                        .format(req["po_number"], eta))
        notifier.notify(conn, request_id, requester, subject,
                        "Your request has been ordered. PO number: {}.{}".format(
                            req["po_number"], eta))
    elif status == RECEIVED_AT_OFFICE:
        notifier.notify(conn, request_id, requester, subject,
                        "Your item has arrived at the office. Please confirm when you have it.")


# ---------- approve / reject ----------

def decide(request_id, user_id, decision, comment=""):
    """Record a decision on the current approval step.

    decision: 'approved', 'rejected' (final) or 'returned' (R3: sent back to
    the requester for changes).
    """
    if decision not in ("approved", "rejected", "returned"):
        raise WorkflowError("Decision must be approved, rejected or returned")
    comment = (comment or "").strip()
    if decision == "rejected" and not comment:
        raise WorkflowError("Please give a reason for rejecting")
    if decision == "returned" and not comment:
        raise WorkflowError("Please say what needs changing")

    with get_conn() as conn:
        req = conn.execute(
            "SELECT * FROM requests WHERE id = ?", (request_id,)
        ).fetchone()
    if req is not None and req["requester_id"] == user_id and decision == "approved":
        with get_conn() as conn:  # R14: log the attempt (saved even though we stop here)
            name = conn.execute("SELECT name FROM users WHERE id = ?",
                                (user_id,)).fetchone()["name"]
            fraud.record_self_approval(conn, request_id, name)

    with get_conn() as conn:
        req = conn.execute(
            "SELECT * FROM requests WHERE id = ?", (request_id,)
        ).fetchone()
        if req is None:
            raise WorkflowError("Request not found")
        step = conn.execute(
            """SELECT * FROM approvals WHERE request_id = ? AND decision = 'pending'
               ORDER BY step_order LIMIT 1""",
            (request_id,),
        ).fetchone()
        if step is None or req["status"] not in STEP_STATUS.values():
            raise WorkflowError("This request isn't waiting for approval")
        if req["requester_id"] == user_id:  # R2: never approve your own request
            raise WorkflowError("You can't approve your own request")
        if step["approver_id"] != user_id:
            raise WorkflowError("It's not your turn to approve this request")

        conn.execute(
            """UPDATE approvals SET decision = ?, comment = ?,
                   decided_at = datetime('now') WHERE id = ?""",
            (decision, comment, step["id"]),
        )

        if decision in ("rejected", "returned"):
            new_status = REJECTED if decision == "rejected" else RETURNED
            # Later steps aren't needed (a resubmission builds a fresh route)
            conn.execute(
                """UPDATE approvals SET decision = 'not needed'
                   WHERE request_id = ? AND decision = 'pending'""",
                (request_id,),
            )
        else:
            next_step = conn.execute(
                """SELECT step_type FROM approvals
                   WHERE request_id = ? AND decision = 'pending'
                   ORDER BY step_order LIMIT 1""",
                (request_id,),
            ).fetchone()
            if next_step is not None:
                new_status = STEP_STATUS[next_step["step_type"]]
            elif req["route"] == "self":
                new_status = APPROVED_SELF_PURCHASE
            else:
                new_status = AWAITING_ORDER

        conn.execute("UPDATE requests SET status = ? WHERE id = ?",
                     (new_status, request_id))
        action = "{} {}".format(STEP_LABELS[step["step_type"]],
                                "sent back for changes" if decision == "returned" else decision)
        conn.execute(
            """INSERT INTO events (request_id, user_id, action, from_status,
                   to_status, note) VALUES (?, ?, ?, ?, ?, ?)""",
            (request_id, user_id, action, req["status"], new_status, comment),
        )
        _announce(conn, request_id, new_status, comment)
    return new_status


# ---------- withdraw (Apple "Agency": let people undo a mistake) ----------

# A request can be withdrawn until it's ordered or bought. After that money has
# been spent, and it would need cancelling with the supplier instead.
WITHDRAWABLE = set(STEP_STATUS.values()) | {RETURNED, AWAITING_ORDER, APPROVED_SELF_PURCHASE}


def can_withdraw(req, user):
    return req["requester_id"] == user["id"] and req["status"] in WITHDRAWABLE


def withdraw(request_id, user_id, reason=""):
    """The requester withdraws their own request. Anyone who has approved it,
    or was about to, is told (and procurement, if it was waiting to order)."""
    reason = (reason or "").strip()
    with get_conn() as conn:
        req = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
        if req is None:
            raise WorkflowError("Request not found")
        if req["requester_id"] != user_id:
            raise WorkflowError("Only the person who raised this request can withdraw it")
        if req["status"] not in WITHDRAWABLE:
            raise WorkflowError(
                "This request can't be withdrawn now. Once it's ordered or bought, "
                "please contact procurement or your line manager.")
        told = [r["approver_id"] for r in conn.execute(
            """SELECT approver_id FROM approvals WHERE request_id = ?
               AND (decision = 'approved' OR step_order = (SELECT MIN(step_order)
                    FROM approvals WHERE request_id = ? AND decision = 'pending'))
               ORDER BY step_order""", (request_id, request_id))]
        if req["status"] == AWAITING_ORDER:
            told += _users_with_role(conn, "Procurement")
        conn.execute("""UPDATE approvals SET decision = 'not needed'
                        WHERE request_id = ? AND decision = 'pending'""", (request_id,))
        conn.execute("UPDATE requests SET status = ? WHERE id = ?", (WITHDRAWN, request_id))
        conn.execute(
            """INSERT INTO events (request_id, user_id, action, from_status,
                   to_status, note) VALUES (?, ?, 'Withdrawn by requester', ?, ?, ?)""",
            (request_id, user_id, req["status"], WITHDRAWN, reason))
        told = list(dict.fromkeys(i for i in told if i != user_id))
        if told:
            notifier.notify(
                conn, request_id, told,
                "{} {} (£{:,.2f})".format(req["reference"], req["title"], req["total_pence"] / 100),
                "Withdrawn by the requester. No action needed." +
                (" Reason: {}".format(reason) if reason else ""))
    return WITHDRAWN


# ---------- questions and comments ----------

COMMENT = "Comment"         # event action used for comments
MAX_COMMENT = 2000          # characters


def add_comment(request_id, user_id, body):
    """Ask a question or add a note without changing the request's status.

    Saved in the timeline (events). Everyone involved is told: the requester,
    approvers who have already decided, the approver whose turn it is, the
    team for the next delivery step, and anyone who has commented before.
    Returns the number of people notified.
    """
    body = (body or "").strip()
    if not body:
        raise WorkflowError("Please write a comment first")
    if len(body) > MAX_COMMENT:
        raise WorkflowError("Comments can be up to {:,} characters".format(MAX_COMMENT))
    with get_conn() as conn:
        req = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if req is None or user is None:
            raise WorkflowError("Request not found")
    if not can_view(request_id, user):  # need to know
        raise WorkflowError("Request not found")
    with get_conn() as conn:
        involved = [req["requester_id"]]
        involved += [r["approver_id"] for r in conn.execute(
            """SELECT approver_id FROM approvals WHERE request_id = ?
               AND (decision IN ('approved', 'rejected', 'returned')
                    OR step_order = (SELECT MIN(step_order) FROM approvals
                                     WHERE request_id = ? AND decision = 'pending'))
               ORDER BY step_order""", (request_id, request_id))]
        action = next_action(req)
        if action and action["actor"] != REQUESTER:
            involved += _users_with_role(conn, action["actor"])
        involved += [r["user_id"] for r in conn.execute(
            "SELECT user_id FROM events WHERE request_id = ? AND action = ? ORDER BY id",
            (request_id, COMMENT))]
        candidates = [i for i in dict.fromkeys(involved) if i != user_id]
        people = {r["id"]: r for r in conn.execute(
            "SELECT * FROM users WHERE id IN ({})".format(",".join("?" * len(candidates))),
            candidates)} if candidates else {}
    # Need to know: someone who has dropped off the route (e.g. after a resubmit)
    # isn't sent comments on a request they can no longer open
    told = [i for i in candidates if i in people and can_view(request_id, people[i])]
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO events (request_id, user_id, action, note)
               VALUES (?, ?, ?, ?)""", (request_id, user_id, COMMENT, body))
        if told:
            short = body if len(body) <= 200 else body[:197] + "..."
            notifier.notify(
                conn, request_id, told,
                "{} {} (£{:,.2f})".format(req["reference"], req["title"], req["total_pence"] / 100),
                "{} commented: {}".format(user["name"], short))
    return len(told)


# ---------- after approval: ordering, receiving, delivery ----------

REQUESTER = "requester"  # special actor: the person who raised the request

# status -> (who acts, button label, next status, needs PO details)
FULFILMENT = {
    AWAITING_ORDER: ("Procurement", "Mark as ordered", ORDERED, True),
    ORDERED: ("Goods-in", "Mark as received at office", RECEIVED_AT_OFFICE, False),
    RECEIVED_AT_OFFICE: (REQUESTER, "Confirm I've received it", DELIVERED, False),
    APPROVED_SELF_PURCHASE: (REQUESTER, "Mark as bought and received", BOUGHT, False),
}


# R8: steps where a file can be attached: status -> (kind, required)
FULFILMENT_FILES = {
    APPROVED_SELF_PURCHASE: ("receipt", True),
    RECEIVED_AT_OFFICE: ("delivery_note", False),
}


def next_action(req):
    """The fulfilment step a request is waiting for, or None.

    Returns a dict: actor, label, next_status, needs_po, file_kind,
    file_label, file_required.
    """
    step = FULFILMENT.get(req["status"])
    if step is None:
        return None
    actor, label, next_status, needs_po = step
    file_kind, file_required = FULFILMENT_FILES.get(req["status"], (None, False))
    return {"actor": actor, "label": label, "next_status": next_status,
            "needs_po": needs_po, "file_kind": file_kind,
            "file_label": attachments.KIND_LABELS.get(file_kind),
            "file_required": file_required}


def can_do(action, req, user):
    """Can this user carry out this fulfilment action?"""
    if action is None:
        return False
    if action["actor"] == REQUESTER:
        return req["requester_id"] == user["id"]
    if req["requester_id"] == user["id"]:
        return False  # separation of duties: you can't order or receive your own request
    return user["role_title"] == action["actor"]


def own_request_blocked(action, req, user):
    """True when this person's team would normally act, but they raised the
    request, so someone else in the team must (separation of duties)."""
    return (action is not None and action["actor"] != REQUESTER
            and user["role_title"] == action["actor"] and req["requester_id"] == user["id"])


def _check_date(text):
    """Accept '' or a YYYY-MM-DD date."""
    if not text:
        return ""
    from datetime import datetime
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        raise WorkflowError("Expected delivery must be a date, e.g. 2026-12-24")
    return text


def advance(request_id, user_id, note="", po_number="", supplier_name="",
            expected_delivery="", files=None):
    """Move a request on to its next fulfilment status.

    When procurement marks it ordered, the PO number is required (R9);
    supplier name and expected delivery date are optional.
    When the requester marks a self-purchase as bought, a receipt is
    required; when they confirm delivery, a delivery note is optional (R8).
    files: list of (filename, bytes).
    """
    note = _clean(note)
    po_number = _clean(po_number)
    supplier_name = _clean(supplier_name)
    expected_delivery = _check_date(_clean(expected_delivery))
    with get_conn() as conn:
        req = conn.execute(
            "SELECT * FROM requests WHERE id = ?", (request_id,)
        ).fetchone()
        user = conn.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if req is None or user is None:
            raise WorkflowError("Request not found")
        action = next_action(req)
        if action is None:
            raise WorkflowError("There's nothing to do on this request right now")
        if own_request_blocked(action, req, user):
            raise WorkflowError("You raised this request, so someone else in {} must do "
                                "this (separation of duties)".format(action["actor"]))
        if not can_do(action, req, user):
            raise WorkflowError("It's not your turn to update this request")
        uploads = []
        if action["file_kind"]:
            try:
                uploads = attachments.check_files(
                    files or [], attachments.count_for(conn, request_id, action["file_kind"]))
            except attachments.AttachmentError as e:
                raise WorkflowError(str(e))
            if action["file_required"] and not uploads:
                raise WorkflowError("Please attach the {}".format(action["file_label"].lower()))
        if action["needs_po"]:
            if not po_number:
                raise WorkflowError("Please enter the PO number")
            conn.execute(
                """UPDATE requests SET po_number = ?, supplier_name = ?,
                       expected_delivery = ? WHERE id = ?""",
                (po_number, supplier_name or None, expected_delivery or None,
                 request_id))
            details = ["PO " + po_number]
            if supplier_name:
                details.append("supplier " + supplier_name)
            if expected_delivery:
                details.append("expected " + expected_delivery)
            note = (", ".join(details) + ". " + note).strip()
        if uploads:
            attachments.save(conn, request_id, user_id, action["file_kind"], uploads)
        conn.execute("UPDATE requests SET status = ? WHERE id = ?",
                     (action["next_status"], request_id))
        conn.execute(
            """INSERT INTO events (request_id, user_id, action, from_status,
                   to_status, note) VALUES (?, ?, ?, ?, ?, ?)""",
            (request_id, user_id, action["next_status"], req["status"],
             action["next_status"], note),
        )
        _announce(conn, request_id, action["next_status"])
    return action["next_status"]


_LIST_SQL = """SELECT r.*, u.name AS requester_name,
                      (SELECT COUNT(*) FROM request_lines l
                       WHERE l.request_id = r.id) AS line_count
               FROM requests r JOIN users u ON u.id = r.requester_id"""


# ---------- need to know: who can see which requests ----------

def sees_everything(user):
    """Oversight roles (config.FULL_VIEW_ROLES) can see every request."""
    return user is not None and user["role_title"] in config.FULL_VIEW_ROLES


def _visible_sql(user):
    """A WHERE clause (and its values) for the requests this user may see.
    Used for lists, CSVs and single requests, so there's one set of rules.

    - their own requests
    - requests raised by people they line-manage
    - requests where they are on the approval route
    - Procurement: requests that reached ordering (including any withdrawn
      after being fully approved, as they were told about those)
    - Goods-in: requests that have been ordered
    """
    if sees_everything(user):
        return "1 = 1", []
    me = user["id"]
    parts = ["r.requester_id = ?", "u.line_manager_id = ?",
             "EXISTS (SELECT 1 FROM approvals va WHERE va.request_id = r.id AND va.approver_id = ?)"]
    params = [me, me, me]
    if user["role_title"] == "Procurement":
        statuses = [AWAITING_ORDER, ORDERED, RECEIVED_AT_OFFICE, DELIVERED]
        parts.append("""(r.route = 'procurement' AND (r.status IN ({}) OR (r.status = ?
                         AND NOT EXISTS (SELECT 1 FROM approvals va WHERE va.request_id = r.id
                                         AND va.decision != 'approved'))))""".format(
            ",".join("?" * len(statuses))))
        params += statuses + [WITHDRAWN]
    elif user["role_title"] == "Goods-in":
        statuses = [ORDERED, RECEIVED_AT_OFFICE, DELIVERED]
        parts.append("(r.route = 'procurement' AND r.status IN ({}))".format(
            ",".join("?" * len(statuses))))
        params += statuses
    return "(" + " OR ".join(parts) + ")", params


def can_view(request_id, user):
    """Can this user see this request (and its files and comments)?"""
    if user is None:
        return False
    clause, params = _visible_sql(user)
    with get_conn() as conn:
        return conn.execute(
            "SELECT 1 FROM requests r JOIN users u ON u.id = r.requester_id "
            "WHERE r.id = ? AND " + clause, [request_id] + params).fetchone() is not None


# ---------- search and filters ----------

FILTER_KEYS = ("q", "status", "cost_centre", "raised_from", "raised_to")
OPEN, CLOSED = "open", "closed"  # status filter groups


def clean_filters(raw):
    """Keep only filters we understand, trimmed; drop blanks and bad dates."""
    out = {}
    for key in FILTER_KEYS:
        value = _clean((raw or {}).get(key))
        if not value:
            continue
        if key in ("raised_from", "raised_to"):
            try:
                value = _check_date(value)
            except (ValidationError, WorkflowError):
                continue
        out[key] = value[:100]
    return out


def _like(text):
    """Text for a LIKE search, with % and _ treated as ordinary characters."""
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def list_requests(requester_id=None, filters=None, viewer=None):
    """Requests, newest first: everyone's or one requester's, optionally
    filtered by search text, status, cost centre and date raised.
    With a viewer, only the requests that person is allowed to see."""
    where, params = [], []
    if viewer is not None:
        clause, values = _visible_sql(viewer)
        where.append(clause)
        params += values
    if requester_id is not None:
        where.append("r.requester_id = ?")
        params.append(requester_id)
    f = clean_filters(filters)
    if "q" in f:
        like = _like(f["q"].lower())
        cols = ["r.reference", "r.title", "u.name", "r.cost_centre", "r.justification",
                "r.po_number", "r.supplier_name"]
        where.append("(" + " OR ".join("lower(coalesce({}, '')) LIKE ? ESCAPE '\\'".format(c)
                                       for c in cols) +
                     """ OR EXISTS (SELECT 1 FROM request_lines l WHERE l.request_id = r.id
                          AND (lower(l.item_name) LIKE ? ESCAPE '\\'
                               OR lower(coalesce(l.sku, '')) LIKE ? ESCAPE '\\')))""")
        params += [like] * (len(cols) + 2)
    status = f.get("status")
    if status in (OPEN, CLOSED):
        marks = ",".join("?" * len(CLOSED_STATUSES))
        where.append("r.status {} IN ({})".format("NOT" if status == OPEN else "", marks))
        params += sorted(CLOSED_STATUSES)
    elif status:
        where.append("r.status = ?")
        params.append(status)
    if "cost_centre" in f:
        where.append("lower(r.cost_centre) = lower(?)")
        params.append(f["cost_centre"])
    if "raised_from" in f:
        where.append("date(r.created_at) >= ?")
        params.append(f["raised_from"])
    if "raised_to" in f:
        where.append("date(r.created_at) <= ?")
        params.append(f["raised_to"])
    sql = _LIST_SQL + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY r.id DESC"
    with get_conn() as conn:
        return conn.execute(sql, params).fetchall()


def cost_centres(viewer=None):
    """Every cost centre used so far (on requests the viewer can see),
    for the filter list."""
    clause, params = _visible_sql(viewer) if viewer is not None else ("1 = 1", [])
    with get_conn() as conn:
        return [r[0] for r in conn.execute(
            "SELECT DISTINCT r.cost_centre FROM requests r JOIN users u ON u.id = r.requester_id "
            "WHERE " + clause + " ORDER BY r.cost_centre", params)]


ALL_STATUSES = [AWAITING_LINE_MANAGER, AWAITING_BUSINESS_UNIT, AWAITING_FINANCE, RETURNED,
                AWAITING_ORDER, ORDERED, RECEIVED_AT_OFFICE, DELIVERED,
                APPROVED_SELF_PURCHASE, BOUGHT, REJECTED, WITHDRAWN]


def waiting_for(user_id):
    """Requests where it's this user's turn to act: approvals, then fulfilment."""
    with get_conn() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?",
                            (user_id,)).fetchone()
        approvals = conn.execute(
            _LIST_SQL + """
            JOIN approvals a ON a.request_id = r.id
            WHERE a.approver_id = ? AND a.decision = 'pending'
              AND a.step_order = (SELECT MIN(step_order) FROM approvals
                                  WHERE request_id = r.id AND decision = 'pending')
              AND r.status != ?
            ORDER BY r.id""",
            (user_id, REJECTED),
        ).fetchall()
        statuses = list(FULFILMENT)
        candidates = conn.execute(
            _LIST_SQL + " WHERE r.status IN ({}) ORDER BY r.id".format(
                ",".join("?" * len(statuses))),
            statuses,
        ).fetchall()
        returned = conn.execute(  # R3: requests sent back to this user to edit
            _LIST_SQL + " WHERE r.status = ? AND r.requester_id = ? ORDER BY r.id",
            (RETURNED, user_id),
        ).fetchall()
    fulfilment = [r for r in candidates if can_do(next_action(r), r, user)]
    return list(returned) + list(approvals) + fulfilment


CSV_HEADERS = [
    "Reference", "Raised", "Requester", "Title", "Cost centre", "Justification",
    "Route", "Status", "PO number", "Supplier", "Expected delivery",
    "Line", "Type", "Item", "SKU / part no.", "Description",
    "Price per unit ex VAT (£)", "Quantity", "Line total ex VAT (£)",
    "Request subtotal ex VAT (£)", "Request VAT (£)", "Request total inc VAT (£)",
    "Approvals",
]


def _csv_safe(value):
    """Stop spreadsheet programs treating a cell as a formula (CSV injection)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def export_csv(requester_id=None, filters=None, viewer=None):
    """All requests (or one requester's) as CSV text: one row per line.
    The same search and filters as the lists can be applied, and with a
    viewer only the requests they're allowed to see."""
    import csv
    import io

    rows = list_requests(requester_id, filters, viewer)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(CSV_HEADERS)
    with get_conn() as conn:
        for r in reversed(rows):  # oldest first
            approvals = conn.execute(
                """SELECT a.*, u.name FROM approvals a JOIN users u ON u.id = a.approver_id
                   WHERE a.request_id = ? ORDER BY a.step_order""", (r["id"],)).fetchall()
            summary = "; ".join("{} ({}): {}".format(a["name"], a["approver_role"],
                                                     a["decision"]) for a in approvals)
            header = [
                r["reference"], r["created_at"], r["requester_name"], r["title"],
                r["cost_centre"], r["justification"],
                "Self-purchase" if r["route"] == "self" else "Procurement",
                r["status"], r["po_number"], r["supplier_name"], r["expected_delivery"],
            ]
            for l in _lines(conn, r["id"]):
                writer.writerow([_csv_safe(v) for v in header + [
                    l["line_no"], l["line_type"], l["item_name"], l["sku"],
                    l["description"], "{:.2f}".format(l["unit_price_pence"] / 100),
                    l["quantity"], "{:.2f}".format(l["line_total_pence"] / 100),
                    "{:.2f}".format(r["subtotal_pence"] / 100),
                    "{:.2f}".format(r["vat_pence"] / 100),
                    "{:.2f}".format(r["total_pence"] / 100), summary,
                ]])
    return out.getvalue()


def _lines(conn, request_id):
    return conn.execute(
        "SELECT * FROM request_lines WHERE request_id = ? ORDER BY line_no",
        (request_id,)).fetchall()


def get_lines(request_id):
    with get_conn() as conn:
        return _lines(conn, request_id)


def current_approval(approvals):
    """The first pending approval step, or None."""
    for a in approvals:
        if a["decision"] == "pending":
            return a
    return None


def get_request(request_id):
    with get_conn() as conn:
        req = conn.execute(
            """SELECT r.*, u.name AS requester_name
               FROM requests r JOIN users u ON u.id = r.requester_id
               WHERE r.id = ?""",
            (request_id,),
        ).fetchone()
        if req is None:
            return None, [], []
        approvals = conn.execute(
            """SELECT a.*, u.name AS approver_name
               FROM approvals a JOIN users u ON u.id = a.approver_id
               WHERE a.request_id = ? ORDER BY a.step_order""",
            (request_id,),
        ).fetchall()
        events = conn.execute(
            """SELECT e.*, u.name AS user_name
               FROM events e LEFT JOIN users u ON u.id = e.user_id
               WHERE e.request_id = ? ORDER BY e.id""",
            (request_id,),
        ).fetchall()
    return req, approvals, events
