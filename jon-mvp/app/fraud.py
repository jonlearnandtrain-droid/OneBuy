"""R14: simple rules that spot possible fraud or misuse.

Each request is checked when it's raised or resubmitted. If a rule matches,
the request is flagged: approvers see a warning, and the Deputy Directors
are notified with the reason. A flag is a warning only - it doesn't stop
or pause the request. The requester is never shown the flag.

The rules (numbers are in config.py):
1. Just under a limit - the total is within a few % below an approval limit
   or the £1,000 self-purchase threshold.
2. Split purchase - the same person asks for the same item several times in
   a short period, each request under a limit, but together over it.
3. Repeat self-purchases - lots of self-purchases by one person in a month.
4. Self-approval attempt - someone tries to approve their own request
   (it's already blocked by R2; this logs it).
"""
import re
from datetime import datetime, timedelta

from app import config, notifier

JUST_UNDER = "just_under_limit"
SPLIT = "split_purchase"
REPEAT_SELF = "repeat_self_purchase"
SELF_APPROVAL = "self_approval_attempt"

RULE_LABELS = {
    JUST_UNDER: "Just under a limit",
    SPLIT: "Possible split purchase",
    REPEAT_SELF: "Repeat self-purchases",
    SELF_APPROVAL: "Self-approval attempt",
}


def _pounds(pence):
    return "£{:,.2f}".format(pence / 100)


def _limits():
    """Every limit as (pence, label, inclusive), lowest first.

    Approval limits are inclusive (you can approve up to and including
    them); the self-purchase threshold isn't (under £1,000 is self-purchase).
    """
    found = {}
    for _role, pounds in config.BUSINESS_LIMITS + config.FINANCE_LIMITS:
        if pounds is not None:
            found[pounds * 100] = ("approval limit", True)
    found[config.SELF_PURCHASE_THRESHOLD * 100] = ("self-purchase limit", False)
    return [(p, label, inclusive) for p, (label, inclusive) in sorted(found.items())]


def _under(total, limit, inclusive):
    return total <= limit if inclusive else total < limit


def _when(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S")


def check(conn, request_id):
    """All the rules that match this request, as a list of (rule, reason)."""
    req = conn.execute(
        """SELECT r.*, u.name AS requester_name FROM requests r
           JOIN users u ON u.id = r.requester_id WHERE r.id = ?""",
        (request_id,)).fetchone()
    found = []
    total = req["total_pence"]
    raised = _when(req["created_at"])

    # 1. Just under a limit
    for limit, label, inclusive in _limits():
        if _under(total, limit, inclusive) and \
                total >= limit * (100 - config.FRAUD_JUST_UNDER_PERCENT) / 100:
            found.append((JUST_UNDER, "Total {} (inc VAT) is just under the {} {}.".format(
                _pounds(total), _pounds(limit).replace(".00", ""), label)))

    # 2. Split purchase: same person, same item, within a few days
    window = timedelta(days=config.FRAUD_SPLIT_DAYS)
    others = conn.execute(
        """SELECT * FROM requests WHERE requester_id = ? AND id != ?
           AND status NOT IN ('Rejected', 'Withdrawn')""", (req["requester_id"], request_id)).fetchall()
    items = {r["item_name"].strip().lower(): r["item_name"] for r in conn.execute(
        "SELECT item_name FROM request_lines WHERE request_id = ?", (request_id,))}
    for key, item in items.items():
        group = [req] + [o for o in others
                         if abs(_when(o["created_at"]) - raised) <= window
                         and conn.execute(
                             """SELECT 1 FROM request_lines WHERE request_id = ?
                                AND lower(trim(item_name)) = ?""", (o["id"], key)).fetchone()]
        if len(group) < 2:
            continue
        combined = sum(g["total_pence"] for g in group)
        for limit, label, inclusive in _limits():
            if all(_under(g["total_pence"], limit, inclusive) for g in group) \
                    and not _under(combined, limit, inclusive):
                refs = ", ".join(sorted(g["reference"] for g in group))
                found.append((SPLIT, (
                    "{} requests for '{}' within {} days ({}) add up to {} (inc VAT), "
                    "over the {} {}, though each one is under it.").format(
                        len(group), item, config.FRAUD_SPLIT_DAYS, refs,
                        _pounds(combined), _pounds(limit).replace(".00", ""), label)))
                break  # the lowest limit crossed is enough

    # 3. Repeat self-purchases
    if req["route"] == "self":
        since = raised - timedelta(days=config.FRAUD_SELF_PURCHASE_DAYS)
        count = 1 + len([o for o in others if o["route"] == "self"
                         and since <= _when(o["created_at"]) <= raised])
        if count >= config.FRAUD_SELF_PURCHASE_COUNT:
            found.append((REPEAT_SELF, "{} has raised {} self-purchases (under £{:,}) in {} days.".format(
                req["requester_name"], count, config.SELF_PURCHASE_THRESHOLD,
                config.FRAUD_SELF_PURCHASE_DAYS)))
    return found


def _ids_with_roles(conn, roles):
    marks = ",".join("?" * len(roles))
    return [r["id"] for r in conn.execute(
        "SELECT id FROM users WHERE role_title IN ({}) ORDER BY id".format(marks), roles)]


def _alert_ids(conn, requester_id=None):
    """Who to tell about a flag: the Deputy Directors, but never the person
    who raised the request. If the requester is one of them, the Director
    is told instead, so the alert still reaches someone above them."""
    ids = _ids_with_roles(conn, config.FRAUD_ALERT_ROLES)
    if requester_id in ids:
        ids += _ids_with_roles(conn, [config.FRAUD_ESCALATION_ROLE])
    return [i for i in ids if i != requester_id]


def record(conn, request_id, flags):
    """Save new flags and tell the Deputy Directors. Returns the new ones."""
    new = []
    for rule, reason in flags:
        exists = conn.execute(
            "SELECT 1 FROM flags WHERE request_id = ? AND rule = ? AND reason = ?",
            (request_id, rule, reason)).fetchone()
        if not exists:
            conn.execute("INSERT INTO flags (request_id, rule, reason) VALUES (?, ?, ?)",
                         (request_id, rule, reason))
            new.append((rule, reason))
    if new:
        req = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
        subject = "Possible fraud: {} {}".format(req["reference"], req["title"])
        body = "Flagged for review. " + " ".join(
            "{}: {}".format(RULE_LABELS[rule], reason) for rule, reason in new)
        notifier.notify(conn, request_id, _alert_ids(conn, req["requester_id"]), subject, body)
    return new


def check_and_record(conn, request_id):
    return record(conn, request_id, check(conn, request_id))


def record_self_approval(conn, request_id, user_name):
    return record(conn, request_id, [(SELF_APPROVAL,
        "{} tried to approve their own request (blocked).".format(user_name))])


def can_see_flags(user, req=None):
    """Anyone except the requester can see a request's flags (so they aren't
    tipped off). The list of all flags is for the alert roles only."""
    if req is not None:
        return req["requester_id"] != user["id"]
    return user["role_title"] in config.FRAUD_ALERT_ROLES


def flag_count(conn, viewer_id):
    """How many flagged requests the viewer can see (not their own)."""
    return conn.execute(
        """SELECT COUNT(DISTINCT f.request_id) FROM flags f
           JOIN requests r ON r.id = f.request_id WHERE r.requester_id != ?""",
        (viewer_id,)).fetchone()[0]


def flags_for(conn, request_id):
    return conn.execute("SELECT * FROM flags WHERE request_id = ? ORDER BY id",
                        (request_id,)).fetchall()


_REFS = re.compile(r" \(OB-\d+(?:, OB-\d+)*\)")


def without_references(reason):
    """The flag text without the list of request references, e.g. for an
    approver who can't open the requester's other requests (need to know).
    The count and combined total stay, as the approver needs them."""
    return _REFS.sub("", reason)


def flagged_requests(conn, viewer_id):
    """Every flagged request with its reasons, most recently flagged first.
    The viewer's own requests are left out, so nobody sees flags about
    themselves (security review fix)."""
    rows = conn.execute(
        """SELECT r.id, r.reference, r.title, r.total_pence, r.status,
                  u.name AS requester_name, MAX(f.created_at) AS last_flagged
           FROM flags f JOIN requests r ON r.id = f.request_id
           JOIN users u ON u.id = r.requester_id
           WHERE r.requester_id != ?
           GROUP BY r.id ORDER BY last_flagged DESC, r.id DESC""", (viewer_id,)).fetchall()
    return [{"req": r, "flags": flags_for(conn, r["id"])} for r in rows]
