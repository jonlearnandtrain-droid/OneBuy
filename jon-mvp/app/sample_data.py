"""Sample requests for demos: a realistic mix at different stages.

Everything is created through the normal workflow rules (create, approve,
order...), so approval routes, timelines and notifications are all genuine.
"""
from app import db, notifier, workflow


def _line(line_type, item, price, qty=1, sku="", description=""):
    return {"line_type": line_type, "item_name": item, "sku": sku,
            "description": description, "unit_price": str(price),
            "quantity": str(qty)}


# Each sample: (requester, title, cost centre, justification, lines, steps).
# Steps run in order: ("approve", name), ("reject"/"return", name, reason),
# ("order", name, po, supplier, expected), ("receive", name), ("deliver", name),
# ("bought", name).
SAMPLES = [
    ("Alex Engineer", "Server room refresh", "INF-001",
     "Replace end-of-life kit in server room 2",
     [_line("Hardware", "Rack server", 12500, 4, "SRV-2U", "2U, 256GB RAM"),
      _line("Software", "Hypervisor licence", 1500, 8, "HV-ENT", "Per socket"),
      _line("Services", "Installation", 2400, 1, "", "Two engineers, one day")],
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
]


def load_sample_data():
    """Clear all requests, then create the sample set. Returns how many."""
    db.reset_demo_data()
    notifier.LOG_PATH.write_text("", encoding="utf-8")
    with db.get_conn() as conn:
        users = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM users")}

    for requester, title, cost_centre, justification, lines, steps in SAMPLES:
        rid = workflow.create_request(
            users[requester],
            {"title": title, "cost_centre": cost_centre, "justification": justification},
            lines)
        for step in steps:
            kind, who = step[0], users[step[1]]
            if kind == "approve":
                workflow.decide(rid, who, "approved")
            elif kind == "reject":
                workflow.decide(rid, who, "rejected", step[2])
            elif kind == "return":
                workflow.decide(rid, who, "returned", step[2])
            elif kind == "order":
                workflow.advance(rid, who, po_number=step[2], supplier_name=step[3],
                                 expected_delivery=step[4])
            else:  # receive, deliver, bought
                workflow.advance(rid, who)
    return len(SAMPLES)
