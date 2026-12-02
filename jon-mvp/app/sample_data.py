"""Sample requests for demos: a realistic mix at different stages.

Everything is created through the normal workflow rules (create, approve,
order...), so approval routes, timelines and notifications are all genuine.
"""
from datetime import datetime, timedelta

from app import db, notifier, workflow


def _line(line_type, item, price, qty=1, sku="", description="", cost_centre=""):
    return {"line_type": line_type, "item_name": item, "sku": sku,
            "description": description, "unit_price": str(price),
            "quantity": str(qty), "line_cost_centre": cost_centre}


def _quote_pdf(supplier, lines, heading="QUOTATION (prices ex VAT)"):
    """A tiny one-page PDF (quote or delivery note), so the samples have
    something to download (R7/R8)."""
    text = [supplier, heading, ""]
    for l in lines:
        text.append("{} x {} @ GBP {:,.2f}".format(
            l["quantity"], l["item_name"], float(l["unit_price"])))
    ops = ["BT /F1 14 Tf 72 760 Td 20 TL"]
    for t in text:
        ops.append("({}) Tj T*".format(t.replace("\\", "").replace("(", "").replace(")", "")))
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for n, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += str(n).encode() + b" 0 obj\n" + body + b"\nendobj\n"
    xref = len(out)
    out += "xref\n0 {}\n0000000000 65535 f \n".format(len(objects) + 1).encode()
    for off in offsets:
        out += "{:010d} 00000 n \n".format(off).encode()
    out += "trailer\n<< /Size {} /Root 1 0 R >>\nstartxref\n{}\n%%EOF\n".format(
        len(objects) + 1, xref).encode()
    return bytes(out)


# Samples that come with a supplier quote attached: title -> (file name, supplier)
QUOTES = {
    "Server room refresh": ("Quote Q-2291 Acme Servers.pdf", "Acme Servers Ltd"),
    "Core network switches": ("Acme Networks quote 48101.pdf", "Acme Networks Ltd"),
}


# Delivered samples that come with a delivery note: title -> (file name, supplier)
DELIVERY_NOTES = {
    "Core network switches": ("Delivery note DN-77120.pdf", "Acme Networks Ltd"),
}


# Each sample: (requester, title, cost centre, justification, lines, steps).
# Steps run in order: ("approve", name), ("reject"/"return", name, reason),
# ("order", name, po, supplier, expected), ("receive", name), ("deliver", name),
# ("bought", name).
SAMPLES = [
    ("Alex Engineer", "Server room refresh", "INF-001",
     "Replace end-of-life kit in server room 2",
     [_line("Hardware", "Rack server", 12500, 4, "SRV-2U", "2U, 256GB RAM"),
      _line("Software", "Hypervisor licence", 1500, 8, "HV-ENT", "Per socket", "CUS-101"),
      _line("Services", "Installation", 2400, 1, "", "Two engineers, one day", "CUS-102")],
     []),  # waiting for Sam (line manager)

    ("Alex Engineer", "Replacement cordless drills", "INF-002",
     "Two drills failed on site this week",
     [_line("Hardware", "Cordless drill", 375, 2, "DRL-18V-01", "18V, two batteries")],
     [("approve", "Sam Senior"), ("approve", "Sian Finance")]),  # Alex to buy it

    ("Sam Senior", "Core network switches", "NET-010",
     "Switch stack is out of support from January",
     [_line("Hardware", "48-port switch", 18000, 3, "SW-48P"),
      _line("Services", "Configuration and cut-over", 6000, 1)],
     [("approve", "Lee Lead"), ("approve", "Sian Finance"),
      ("order", "Priya Procurement", "PO-48101", "Acme Networks Ltd", "2026-12-10"),
      ("receive", "Gus Goods-in"), ("deliver", "Sam Senior")]),  # delivered

    ("Alex Engineer", "Conference tickets", "TRN-004",
     "Attend industry conference in London",
     [_line("Services", "Conference ticket", 1500, 2),
      _line("Other", "Hotel", 450, 2)],
     [("reject", "Sam Senior", "Not in this year's training plan. Please raise in April.")]),

    ("Lee Lead", "Storage array upgrade", "INF-001",
     "Current SAN is at 92% capacity",
     [_line("Hardware", "Storage array", 150000, 2, "SAN-500"),
      _line("Services", "Data migration", 12000, 1)],
     [("approve", "Pat Principal")]),  # waiting for Chris (business unit)

    ("Sian Finance", "Laptops for new finance starters", "FIN-002",
     "Three new starters in January",
     [_line("Hardware", "Laptop", 1400, 3, "LT-14"),
      _line("Software", "Office licence", 200, 3)],
     [("approve", "Lee Lead")]),  # waiting for Leo (not Sian: no self-approval)

    ("Alex Engineer", "Monitors for support desk", "INF-003",
     "Dual screens for the support team",
     [_line("Hardware", "27-inch monitor", 300, 20, "MON-27")],
     [("approve", "Sam Senior"), ("approve", "Sian Finance")]),  # waiting for Priya

    ("Sam Senior", "Patch cables and labels", "NET-010",
     "Stock for the switch cut-over",
     [_line("Consumables", "Cat6 patch cable", 4, 200, "C6-1M"),
      _line("Consumables", "Label printer tape", 25, 16)],
     [("approve", "Lee Lead"), ("approve", "Sian Finance"),
      ("order", "Priya Procurement", "PO-48117", "Cable World", "2026-12-05")]),  # waiting for Gus

    ("Alex Engineer", "Wireless access points", "NET-011",
     "Poor Wi-Fi coverage on the second floor",
     [_line("Hardware", "Wireless access point", 450, 6, "WAP-6E")],
     [("return", "Sam Senior",
       "Please add the mounting kits and installation, and attach the supplier quote.")]),  # back with Alex

    # R14: two laptops a day apart, each just under £1,000 inc VAT, so neither
    # goes through procurement - together they're over it. Gets flagged.
    ("Alex Engineer", "Laptop for new starter", "INF-002",
     "New starter in the field team",
     [_line("Hardware", "Laptop", 780, 1, "LT-14-PRO")],
     []),  # waiting for Sam
    ("Alex Engineer", "Laptop for contractor", "INF-002",
     "Contractor starting next week",
     [_line("Hardware", "Laptop", 795, 1, "LT-14-PRO")],
     []),  # waiting for Sam, flagged (split purchase, just under the limit)
]


# R13: so the metrics page has realistic timings and months, each sample is
# dated in the past: raised this many days ago, in the same order as SAMPLES...
DAYS_AGO = [3, 12, 70, 40, 6, 9, 18, 25, 5, 4, 3]
# ...and each step takes this long (in days) after the one before.
STEP_DAYS = {"approve": 1.5, "reject": 2, "return": 1, "order": 1, "receive": 6,
             "deliver": 1, "bought": 2}

_STAMPS = [("requests", "created_at", "id"), ("events", "at", "request_id"),
           ("approvals", "decided_at", "request_id"),
           ("attachments", "uploaded_at", "request_id"),
           ("notifications", "created_at", "request_id"),
           ("flags", "created_at", "request_id")]


def _backdate(request_id, when):
    """Give everything that just happened to this request the time `when`.

    Only rows still carrying today's real time are changed: rows already
    backdated are earlier than `when`, real ones are later."""
    stamp = when.strftime("%Y-%m-%d %H:%M:%S")
    with db.get_conn() as conn:
        for table, column, key in _STAMPS:
            conn.execute("UPDATE {0} SET {1} = ? WHERE {2} = ? AND {1} > ?".format(
                table, column, key), (stamp, request_id, stamp))


def load_sample_data():
    """Clear all requests, then create the sample set. Returns how many."""
    db.reset_demo_data()
    notifier.LOG_PATH.write_text("", encoding="utf-8")
    with db.get_conn() as conn:
        users = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM users")}

    today = datetime.utcnow().replace(hour=9, minute=0, second=0, microsecond=0)
    for n, (requester, title, cost_centre, justification, lines, steps) in enumerate(SAMPLES):
        when = today - timedelta(days=DAYS_AGO[n], hours=-n)
        files = []
        if title in QUOTES:
            filename, supplier = QUOTES[title]
            files = [(filename, _quote_pdf(supplier, lines))]
        rid = workflow.create_request(
            users[requester],
            {"title": title, "cost_centre": cost_centre, "justification": justification},
            lines, files)
        _backdate(rid, when)
        for step in steps:
            kind, who = step[0], users[step[1]]
            when += timedelta(days=STEP_DAYS[kind])
            if kind == "approve":
                workflow.decide(rid, who, "approved")
            elif kind == "reject":
                workflow.decide(rid, who, "rejected", step[2])
            elif kind == "return":
                workflow.decide(rid, who, "returned", step[2])
            elif kind == "order":
                workflow.advance(rid, who, po_number=step[2], supplier_name=step[3],
                                 expected_delivery=step[4])
            elif kind == "deliver" and title in DELIVERY_NOTES:
                filename, supplier = DELIVERY_NOTES[title]
                workflow.advance(rid, who, files=[
                    (filename, _quote_pdf(supplier, lines, "DELIVERY NOTE"))])
            else:  # receive, deliver, bought
                workflow.advance(rid, who)
            _backdate(rid, when)  # after every step
    return len(SAMPLES)
