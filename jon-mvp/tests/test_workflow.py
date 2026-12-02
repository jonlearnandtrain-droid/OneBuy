"""Tests for the approval rules.

Run from the jon-mvp folder with:  .venv/bin/python -m unittest -v
"""
import os
import tempfile
import unittest
from pathlib import Path

from app import db, notifier, workflow
from app.workflow import BUSINESS_UNIT, FINANCE, LINE_MANAGER, plan_route


def pounds(amount):
    return int(round(amount * 100))


class PlanRouteTests(unittest.TestCase):
    """The worked examples from PLAN.md (line manager is a Senior Engineer)."""

    def test_750_line_manager_and_senior_finance_partner(self):
        steps = plan_route(pounds(750), "Senior Engineer")
        self.assertEqual(
            [(s[0], s[1]) for s in steps],
            [(LINE_MANAGER, "Senior Engineer"),
             (FINANCE, "Senior Finance Partner")],
        )

    def test_75k_adds_lead_engineer(self):
        steps = plan_route(pounds(75_000), "Senior Engineer")
        self.assertEqual(
            [(s[0], s[1]) for s in steps],
            [(LINE_MANAGER, "Senior Engineer"),
             (BUSINESS_UNIT, "Lead Engineer"),
             (FINANCE, "Senior Finance Partner")],
        )

    def test_300k_adds_chief_engineer_and_lead_finance_partner(self):
        steps = plan_route(pounds(300_000), "Senior Engineer")
        self.assertEqual(
            [(s[0], s[1]) for s in steps],
            [(LINE_MANAGER, "Senior Engineer"),
             (BUSINESS_UNIT, "Chief/Head Engineer"),
             (FINANCE, "Lead Finance Partner")],
        )

    def test_limit_is_inclusive(self):
        steps = plan_route(pounds(20_000), "Senior Engineer")
        self.assertNotIn(BUSINESS_UNIT, [s[0] for s in steps])

    def test_just_over_limit_escalates(self):
        steps = plan_route(pounds(20_000.01), "Senior Engineer")
        self.assertEqual(steps[1][1], "Lead Engineer")

    def test_over_1m_needs_director_and_deputy_director_finance(self):
        steps = plan_route(pounds(2_000_000), "Senior Engineer")
        self.assertEqual(steps[1][1], "Director")
        self.assertEqual(steps[2][1], "Deputy Director (Finance)")

    def test_senior_line_manager_needs_no_extra_approver(self):
        steps = plan_route(pounds(75_000), "Lead Engineer")
        self.assertEqual([s[0] for s in steps], [LINE_MANAGER, FINANCE])


class DecisionTests(unittest.TestCase):
    """Approve/reject against a throwaway database."""

    def setUp(self):
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.db_path = Path(path)
        self.original_path = db.DB_PATH
        db.DB_PATH = self.db_path
        self.original_log = notifier.LOG_PATH
        self.log_path = self.db_path.with_suffix(".log")
        notifier.LOG_PATH = self.log_path
        db.init_db()
        with db.get_conn() as conn:
            self.users = {r["name"]: r["id"]
                          for r in conn.execute("SELECT id, name FROM users")}

    def tearDown(self):
        db.DB_PATH = self.original_path
        notifier.LOG_PATH = self.original_log
        self.db_path.unlink()
        if self.log_path.exists():
            self.log_path.unlink()

    def inbox(self, name):
        with db.get_conn() as conn:
            return [r["message"] for r in conn.execute(
                "SELECT message FROM notifications WHERE to_user_id = ? ORDER BY id",
                (self.users[name],))]

    def raise_request(self, price, qty=1):
        return workflow.create_request(self.users["Alex Engineer"], {
            "item_name": "Thing", "cost_centre": "INF-001",
            "justification": "Needed", "unit_price": str(price),
            "quantity": str(qty),
        })

    def status(self, request_id):
        return workflow.get_request(request_id)[0]["status"]

    def test_750_goes_to_self_purchase_after_approvals(self):
        rid = self.raise_request(375, 2)
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        self.assertEqual(self.status(rid), workflow.AWAITING_FINANCE)
        workflow.decide(rid, self.users["Sian Finance"], "approved")
        self.assertEqual(self.status(rid), workflow.APPROVED_SELF_PURCHASE)

    def test_300k_full_approval_chain_goes_to_procurement(self):
        rid = self.raise_request(150_000, 2)
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        self.assertEqual(self.status(rid), workflow.AWAITING_BUSINESS_UNIT)
        workflow.decide(rid, self.users["Chris Chief"], "approved")
        self.assertEqual(self.status(rid), workflow.AWAITING_FINANCE)
        workflow.decide(rid, self.users["Leo Finance"], "approved")
        self.assertEqual(self.status(rid), workflow.AWAITING_ORDER)

    def test_wrong_person_cannot_approve(self):
        rid = self.raise_request(150_000, 2)
        with self.assertRaises(workflow.WorkflowError):
            workflow.decide(rid, self.users["Chris Chief"], "approved")

    def test_reject_needs_reason_and_closes_request(self):
        rid = self.raise_request(5_000)
        with self.assertRaises(workflow.WorkflowError):
            workflow.decide(rid, self.users["Sam Senior"], "rejected", "")
        workflow.decide(rid, self.users["Sam Senior"], "rejected", "Not needed")
        self.assertEqual(self.status(rid), workflow.REJECTED)
        with self.assertRaises(workflow.WorkflowError):
            workflow.decide(rid, self.users["Sian Finance"], "approved")

    # ----- fulfilment (step 6) -----

    def test_300k_ordered_received_delivered(self):
        rid = self.raise_request(150_000, 2)
        for name in ("Sam Senior", "Chris Chief", "Leo Finance"):
            workflow.decide(rid, self.users[name], "approved")
        with self.assertRaises(workflow.WorkflowError):  # supplier ref needed
            workflow.advance(rid, self.users["Priya Procurement"])
        workflow.advance(rid, self.users["Priya Procurement"], supplier_ref="PO-123")
        self.assertEqual(self.status(rid), workflow.ORDERED)
        workflow.advance(rid, self.users["Gus Goods-in"])
        self.assertEqual(self.status(rid), workflow.RECEIVED_AT_OFFICE)
        workflow.advance(rid, self.users["Alex Engineer"])
        self.assertEqual(self.status(rid), workflow.DELIVERED)
        self.assertEqual(workflow.get_request(rid)[0]["supplier_ref"], "PO-123")

    def test_750_self_purchase_skips_procurement(self):
        rid = self.raise_request(375, 2)
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        workflow.decide(rid, self.users["Sian Finance"], "approved")
        with self.assertRaises(workflow.WorkflowError):  # procurement can't act
            workflow.advance(rid, self.users["Priya Procurement"], supplier_ref="X")
        workflow.advance(rid, self.users["Alex Engineer"])
        self.assertEqual(self.status(rid), workflow.BOUGHT)

    def test_wrong_person_cannot_mark_received(self):
        rid = self.raise_request(5_000)
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        workflow.decide(rid, self.users["Sian Finance"], "approved")
        workflow.advance(rid, self.users["Priya Procurement"], supplier_ref="PO-9")
        with self.assertRaises(workflow.WorkflowError):
            workflow.advance(rid, self.users["Alex Engineer"])

    def test_waiting_for_lists_fulfilment_tasks(self):
        rid = self.raise_request(5_000)
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        workflow.decide(rid, self.users["Sian Finance"], "approved")
        waiting = workflow.waiting_for(self.users["Priya Procurement"])
        self.assertEqual([r["id"] for r in waiting], [rid])
        self.assertEqual(workflow.waiting_for(self.users["Gus Goods-in"]), [])

    # ----- CSV export (step 8) -----

    def test_csv_export_has_header_and_rows(self):
        import csv
        import io
        self.raise_request(375, 2)
        self.raise_request(150_000, 2)
        rows = list(csv.reader(io.StringIO(workflow.export_csv())))
        self.assertEqual(rows[0], workflow.CSV_HEADERS)
        self.assertEqual([r[0] for r in rows[1:]], ["OB-0001", "OB-0002"])
        self.assertEqual(rows[2][8], "300000.00")
        self.assertIn("Sam Senior (Senior Engineer): pending", rows[2][14])

    def test_csv_export_blocks_spreadsheet_formulas(self):
        import csv
        import io
        workflow.create_request(self.users["Alex Engineer"], {
            "item_name": "=HYPERLINK(\"http://evil\")", "cost_centre": "X",
            "justification": "x", "unit_price": "10", "quantity": "1"})
        rows = list(csv.reader(io.StringIO(workflow.export_csv())))
        self.assertTrue(rows[1][3].startswith("'="))

    def test_csv_my_requests_only(self):
        self.raise_request(10)
        self.assertEqual(workflow.export_csv(self.users["Sam Senior"]).count("\n"), 1)

    # ----- notifications (step 7) -----

    def test_each_next_person_is_notified(self):
        rid = self.raise_request(150_000, 2)
        self.assertEqual(len(self.inbox("Sam Senior")), 1)
        self.assertEqual(self.inbox("Chris Chief"), [])  # not their turn yet
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        self.assertIn("approval is needed", self.inbox("Chris Chief")[0])
        workflow.decide(rid, self.users["Chris Chief"], "approved")
        workflow.decide(rid, self.users["Leo Finance"], "approved")
        self.assertIn("place the order", self.inbox("Priya Procurement")[0])
        self.assertIn("OB-0001", self.log_path.read_text())

    def test_rejection_tells_requester_the_reason(self):
        rid = self.raise_request(5_000)
        workflow.decide(rid, self.users["Sam Senior"], "rejected", "Use existing stock")
        self.assertIn("Use existing stock", self.inbox("Alex Engineer")[-1])


if __name__ == "__main__":
    unittest.main()
