"""OneBuy settings: all the approval rules live here, so they're easy to change.

Amounts are in pounds here for readability. The app converts them to pence.
A limit of None means "no upper limit".
"""

# UK VAT rate, in percent. Prices are entered ex VAT; VAT is added on top.
VAT_RATE = 20

# Approval limits and the self-purchase threshold below are compared with the
# total INCLUDING VAT (Jon's decisions for R10, 2 Dec 2026).

# Purchases below this go to self-purchase instead of procurement
# (they still need approval).
SELF_PURCHASE_THRESHOLD = 1_000

# Business approvers, lowest to highest. Each can approve up to and
# including their limit.
BUSINESS_LIMITS = [
    ("Senior Engineer", 20_000),
    ("Lead Engineer", 100_000),
    ("Principal Engineer", 250_000),
    ("Chief/Head Engineer", 500_000),
    ("Deputy Director", 1_000_000),
    ("Director", None),
]

# Finance partners, lowest to highest.
FINANCE_LIMITS = [
    ("Senior Finance Partner", 100_000),
    ("Lead Finance Partner", 500_000),
    ("Deputy Director (Finance)", None),
]

# R7/R8: attached files (supplier quotes, receipts, delivery notes).
MAX_ATTACHMENT_MB = 10   # per file
MAX_ATTACHMENTS = 5      # per request, of each kind (quotes, receipts...)

# R14: fraud checks. A flag warns approvers and alerts these roles;
# it never stops a request.
FRAUD_ALERT_ROLES = ["Deputy Director", "Deputy Director (Finance)"]
# Security review fix: if a Deputy Director's own request is flagged, they
# aren't told (they're the suspect); this role is told instead.
FRAUD_ESCALATION_ROLE = "Director"
FRAUD_JUST_UNDER_PERCENT = 5     # total within 5% below a limit
FRAUD_SPLIT_DAYS = 14            # same item asked for again within 14 days
FRAUD_SELF_PURCHASE_COUNT = 4    # this many self-purchases...
FRAUD_SELF_PURCHASE_DAYS = 30    # ...within this many days

# Need to know: these roles can see every request, the "All requests" list
# and CSV, and the Metrics page (they need oversight). Everyone else only
# sees requests they're involved in (see workflow.can_view).
FULL_VIEW_ROLES = ["Senior Finance Partner", "Lead Finance Partner",
                   "Deputy Director (Finance)", "Deputy Director", "Director"]

# Types of line on a purchase request.
LINE_TYPES = ["Hardware", "Software", "Services", "Consumables", "Other"]

# Other roles in the process (no approval limits).
OTHER_ROLES = ["Engineer", "Procurement", "Goods-in"]


def pounds_to_pence(pounds):
    return None if pounds is None else int(round(pounds * 100))


# ---------- sign-in (real logins) ----------
import os as _os

# Demo mode adds one-click "sign in as" buttons and the Setup reset/sample
# buttons. Off unless the app is started with ONEBUY_DEMO=1, so a real
# deployment can't use them by accident.
DEMO_MODE = _os.environ.get("ONEBUY_DEMO") == "1"

SESSION_HOURS = 8           # you always sign in again after this long
IDLE_MINUTES = 30           # ...or sooner, after this long with no activity
PASSWORD_MIN_LENGTH = 12
LOCKOUT_ATTEMPTS = 5        # wrong passwords in a row for one email...
LOCKOUT_MINUTES = 15        # ...pause sign-in for that email for this long
EMAIL_DOMAIN = "onebuy.test"  # demo users' emails: first.last@onebuy.test
