"""R13: metrics page - what's being bought, where, and how long it takes.

Money figures for whole requests use the total INCLUDING VAT (the same figure
approvals use). Figures per line (line type, top items) are EX VAT, because
VAT is only worked out for the whole request.
"""
from collections import OrderedDict
from datetime import datetime

from app import db, workflow

# Requests that have been fully approved (money is committed)
COMMITTED = [workflow.AWAITING_ORDER, workflow.ORDERED, workflow.RECEIVED_AT_OFFICE,
             workflow.DELIVERED, workflow.APPROVED_SELF_PURCHASE, workflow.BOUGHT]
# Still going through approval (including sent back for changes)
IN_APPROVAL = [workflow.AWAITING_LINE_MANAGER, workflow.AWAITING_BUSINESS_UNIT,
               workflow.AWAITING_FINANCE, workflow.RETURNED]
# The order statuses are shown in, following the journey of a request
STATUS_ORDER = IN_APPROVAL + COMMITTED + [workflow.REJECTED]

APPROVED_STATUSES = (workflow.AWAITING_ORDER, workflow.APPROVED_SELF_PURCHASE)
FINISHED_STATUSES = (workflow.DELIVERED, workflow.BOUGHT)


def _when(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S")


def _days_between(start, end):
    return (_when(end) - _when(start)).total_seconds() / 86400


def _average(values):
    return sum(values) / len(values) if values else None


def _month_range(keys):
    """Every month from the first to the last 'YYYY-MM' key, so empty months
    still show on the chart."""
    if not keys:
        return []
    year, month = map(int, min(keys).split("-"))
    last = max(keys)
    out = []
    while "{:04d}-{:02d}".format(year, month) <= last:
        out.append("{:04d}-{:02d}".format(year, month))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out


def _bars(rows, top=None):
    """Turn (label, count, pence) rows into bars, largest first, with a width
    for each bar as a percentage of the largest."""
    rows = sorted(rows, key=lambda r: r[2], reverse=True)
    if top:
        rows = rows[:top]
    biggest = max([r[2] for r in rows] or [0])
    return [{"label": label, "count": count, "pence": pence,
             "pct": round(100 * pence / biggest) if biggest else 0}
            for label, count, pence in rows]


def summary():
    with db.get_conn() as conn:
        requests = conn.execute("SELECT * FROM requests").fetchall()
        lines = conn.execute(
            """SELECT l.* FROM request_lines l JOIN requests r ON r.id = l.request_id
               WHERE r.status != ?""", (workflow.REJECTED,)).fetchall()
        events = conn.execute(
            "SELECT request_id, to_status, at FROM events ORDER BY id").fetchall()

    # ----- headline numbers -----
    committed = [r for r in requests if r["status"] in COMMITTED]
    in_approval = [r for r in requests if r["status"] in IN_APPROVAL]

    # ----- by status (every status that has requests, in journey order) -----
    by_status = OrderedDict()
    for status in STATUS_ORDER:
        rows = [r for r in requests if r["status"] == status]
        if rows:
            by_status[status] = (len(rows), sum(r["total_pence"] for r in rows))
    biggest = max([v[1] for v in by_status.values()] or [0])
    status_bars = [{"label": s, "count": c, "pence": p,
                    "pct": round(100 * p / biggest) if biggest else 0}
                   for s, (c, p) in by_status.items()]

    # ----- committed spend by cost centre and by month -----
    def group(rows, key):
        groups = OrderedDict()
        for r in rows:
            count, pence = groups.get(key(r), (0, 0))
            groups[key(r)] = (count + 1, pence + r["total_pence"])
        return [(k, c, p) for k, (c, p) in groups.items()]

    # R6: a request split across cost centres counts towards each one's share
    by_cc = OrderedDict()
    with db.get_conn() as conn:
        for r in committed:
            for part in workflow.cost_centre_split(conn.execute(
                    "SELECT * FROM request_lines WHERE request_id = ?", (r["id"],)).fetchall(),
                    r["vat_pence"]):
                count, pence = by_cc.get(part["cost_centre"], (0, 0))
                by_cc[part["cost_centre"]] = (count + 1, pence + part["total"])
    cost_centres = _bars([(k, c, p) for k, (c, p) in by_cc.items()])
    months = dict((k, (c, p)) for k, c, p in group(committed, lambda r: r["created_at"][:7]))
    months = [(k,) + months.get(k, (0, 0)) for k in _month_range(list(months))]
    biggest_month = max([m[2] for m in months] or [0])
    month_bars = [{"label": datetime.strptime(k, "%Y-%m").strftime("%b %Y"),
                   "count": c, "pence": p,
                   "pct": round(100 * p / biggest_month) if biggest_month else 0}
                  for k, c, p in months]

    # ----- lines: by type and top items (ex VAT, not rejected) -----
    def group_lines(key):
        groups = OrderedDict()
        for l in lines:
            count, pence = groups.get(key(l), (0, 0))
            groups[key(l)] = (count + l["quantity"], pence + l["line_total_pence"])
        return [(k, c, p) for k, (c, p) in groups.items()]

    line_types = _bars(group_lines(lambda l: l["line_type"]))
    top_items = _bars(group_lines(lambda l: l["item_name"]), top=5)

    # ----- suppliers (from procurement's order details) -----
    suppliers = _bars(group([r for r in committed if r["supplier_name"]],
                            lambda r: r["supplier_name"]), top=5)

    # ----- how long things take -----
    raised = {r["id"]: r["created_at"] for r in requests}
    approved_at, finished_at = {}, {}
    for e in events:
        if e["to_status"] in APPROVED_STATUSES:
            approved_at[e["request_id"]] = e["at"]   # last approval wins (resubmits)
        elif e["to_status"] in FINISHED_STATUSES:
            finished_at[e["request_id"]] = e["at"]
    to_approve = [_days_between(raised[i], at) for i, at in approved_at.items()]
    to_deliver = [_days_between(approved_at[i], at) for i, at in finished_at.items()
                  if i in approved_at]

    return {
        "total_requests": len(requests),
        "committed_count": len(committed),
        "committed_pence": sum(r["total_pence"] for r in committed),
        "in_approval_count": len(in_approval),
        "in_approval_pence": sum(r["total_pence"] for r in in_approval),
        "rejected_count": len([r for r in requests if r["status"] == workflow.REJECTED]),
        "avg_days_to_approve": _average(to_approve),
        "approved_sample": len(to_approve),
        "avg_days_to_deliver": _average(to_deliver),
        "delivered_sample": len(to_deliver),
        "by_status": status_bars,
        "by_cost_centre": cost_centres,
        "by_month": month_bars,
        "by_line_type": line_types,
        "top_items": top_items,
        "top_suppliers": suppliers,
    }


def days_text(days):
    """e.g. 0.02 -> 'under 1 hour', 0.5 -> '12 hours', 3.25 -> '3.3 days'."""
    if days is None:
        return "–"
    if days < 1 / 24:
        return "under 1 hour"
    if days < 1:
        return "{} hours".format(round(days * 24))
    return "{:.1f} days".format(days)
