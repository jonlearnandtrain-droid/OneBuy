"""Tests for the approval rules.

Run from the jon-mvp folder with:  .venv/bin/python -m unittest -v
"""
import os
import tempfile
import unittest
from pathlib import Path

from app import attachments, config, db, fraud, metrics, notifier, workflow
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
        self.original_uploads = db.UPLOAD_DIR
        db.UPLOAD_DIR = Path(tempfile.mkdtemp())
        db.init_db()
        with db.get_conn() as conn:
            self.users = {r["name"]: r["id"]
                          for r in conn.execute("SELECT id, name FROM users")}

    def tearDown(self):
        import shutil
        shutil.rmtree(str(db.UPLOAD_DIR), ignore_errors=True)
        db.UPLOAD_DIR = self.original_uploads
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

    def raise_request(self, price, qty=1, requester="Alex Engineer", lines=None, files=None):
        """Raise a request with one line (or the given lines)."""
        if lines is None:
            lines = [{"line_type": "Hardware", "item_name": "Thing",
                      "unit_price": str(price), "quantity": str(qty)}]
        return workflow.create_request(
            self.users[requester],
            {"title": "Test request", "cost_centre": "INF-001",
             "justification": "Needed"},
            lines, files)

    def route(self, request_id):
        """The approvers' names in order."""
        return [a["approver_name"] for a in workflow.get_request(request_id)[1]]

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
        with self.assertRaises(workflow.WorkflowError):  # PO number needed
            workflow.advance(rid, self.users["Priya Procurement"])
        workflow.advance(rid, self.users["Priya Procurement"], po_number="PO-123")
        self.assertEqual(self.status(rid), workflow.ORDERED)
        workflow.advance(rid, self.users["Gus Goods-in"])
        self.assertEqual(self.status(rid), workflow.RECEIVED_AT_OFFICE)
        workflow.advance(rid, self.users["Alex Engineer"])
        self.assertEqual(self.status(rid), workflow.DELIVERED)
        self.assertEqual(workflow.get_request(rid)[0]["po_number"], "PO-123")

    def test_750_self_purchase_skips_procurement(self):
        rid = self.raise_request(375, 2)
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        workflow.decide(rid, self.users["Sian Finance"], "approved")
        with self.assertRaises(workflow.WorkflowError):  # procurement can't act
            workflow.advance(rid, self.users["Priya Procurement"], po_number="X")
        workflow.advance(rid, self.users["Alex Engineer"], files=[("receipt.pdf", b"%PDF-1.4")])
        self.assertEqual(self.status(rid), workflow.BOUGHT)

    def test_wrong_person_cannot_mark_received(self):
        rid = self.raise_request(5_000)
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        workflow.decide(rid, self.users["Sian Finance"], "approved")
        workflow.advance(rid, self.users["Priya Procurement"], po_number="PO-9")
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
        col = {name: i for i, name in enumerate(workflow.CSV_HEADERS)}
        self.assertEqual(rows[0], workflow.CSV_HEADERS)
        self.assertEqual([r[0] for r in rows[1:]], ["OB-0001", "OB-0002"])
        self.assertEqual(rows[2][col["Request total inc VAT (£)"]], "360000.00")
        self.assertIn("Sam Senior (Senior Engineer): pending", rows[2][col["Approvals"]])

    def test_csv_has_one_row_per_line(self):
        import csv
        import io
        self.raise_request(0, lines=[
            {"line_type": "Hardware", "item_name": "Server", "unit_price": "5000", "quantity": "2"},
            {"line_type": "Software", "item_name": "Licence", "unit_price": "250", "quantity": "4"},
        ])
        rows = list(csv.reader(io.StringIO(workflow.export_csv())))
        col = {name: i for i, name in enumerate(workflow.CSV_HEADERS)}
        self.assertEqual(len(rows), 3)  # header + 2 lines
        self.assertEqual([r[col["Item"]] for r in rows[1:]], ["Server", "Licence"])
        self.assertEqual([r[col["Line total ex VAT (£)"]] for r in rows[1:]], ["10000.00", "1000.00"])
        self.assertEqual(rows[1][col["Request total inc VAT (£)"]], "13200.00")

    def test_csv_export_blocks_spreadsheet_formulas(self):
        import csv
        import io
        self.raise_request(0, lines=[{"line_type": "Other",
                                      "item_name": "=HYPERLINK(\"http://evil\")",
                                      "unit_price": "10", "quantity": "1"}])
        rows = list(csv.reader(io.StringIO(workflow.export_csv())))
        self.assertTrue(rows[1][workflow.CSV_HEADERS.index("Item")].startswith("'="))

    # ----- R1: multiple lines -----

    def test_multi_line_total_drives_approval_route(self):
        rid = self.raise_request(0, lines=[
            {"line_type": "Hardware", "item_name": "Server", "unit_price": "15000", "quantity": "4"},
            {"line_type": "Software", "item_name": "Licence", "unit_price": "1000", "quantity": "15"},
        ])  # £60,000 + £15,000 = £75,000 ex VAT, £90,000 inc VAT
        req = workflow.get_request(rid)[0]
        self.assertEqual(req["subtotal_pence"], pounds(75_000))
        self.assertEqual(req["total_pence"], pounds(90_000))
        self.assertEqual(req["route"], "procurement")
        self.assertEqual(self.route(rid), ["Sam Senior", "Lee Lead", "Sian Finance"])
        self.assertEqual([l["item_name"] for l in workflow.get_lines(rid)],
                         ["Server", "Licence"])

    def test_small_lines_adding_up_to_1000_go_to_procurement(self):
        rid = self.raise_request(0, lines=[
            {"line_type": "Consumables", "item_name": "Cables", "unit_price": "500", "quantity": "1"},
            {"line_type": "Consumables", "item_name": "Labels", "unit_price": "500", "quantity": "1"},
        ])
        self.assertEqual(workflow.get_request(rid)[0]["route"], "procurement")

    def test_blank_lines_are_ignored_but_one_line_is_needed(self):
        rid = self.raise_request(0, lines=[
            {"line_type": "Hardware", "item_name": "Mouse", "unit_price": "20", "quantity": "1"},
            {"line_type": "Hardware", "item_name": "", "unit_price": "", "quantity": "1"},
        ])
        self.assertEqual(len(workflow.get_lines(rid)), 1)
        with self.assertRaises(workflow.ValidationError):
            self.raise_request(0, lines=[{"line_type": "Hardware", "quantity": "1"}])

    def test_bad_line_says_which_line(self):
        with self.assertRaises(workflow.ValidationError) as ctx:
            self.raise_request(0, lines=[
                {"line_type": "Hardware", "item_name": "Mouse", "unit_price": "20", "quantity": "1"},
                {"line_type": "Hardware", "item_name": "Desk", "unit_price": "abc", "quantity": "1"},
            ])
        self.assertIn("Line 2", str(ctx.exception))

    def test_request_needs_a_title(self):
        with self.assertRaises(workflow.ValidationError):
            workflow.create_request(self.users["Alex Engineer"],
                                    {"cost_centre": "X", "justification": "Y"},
                                    [{"line_type": "Other", "item_name": "Z",
                                      "unit_price": "1", "quantity": "1"}])

    # ----- R2: no self-approval -----

    def test_requester_is_never_an_approver(self):
        # Sian (Senior Finance Partner) raises £50k: she can't be the finance
        # approver, so it goes to the next finance role up (Leo).
        # (Her line manager Lee's £100k limit covers it, so no extra approver.)
        rid = self.raise_request(50_000, requester="Sian Finance")
        self.assertEqual(self.route(rid), ["Lee Lead", "Leo Finance"])
        self.assertNotIn("Sian Finance", self.route(rid))

    def test_requester_cannot_approve_own_request(self):
        rid = self.raise_request(50_000, requester="Sian Finance")
        workflow.decide(rid, self.users["Lee Lead"], "approved")
        with self.assertRaises(workflow.WorkflowError) as ctx:
            workflow.decide(rid, self.users["Sian Finance"], "approved")
        self.assertIn("own request", str(ctx.exception))

    def test_same_person_never_approves_twice(self):
        # Lee (Lead Engineer) raises £300k. His line manager is Pat (Principal,
        # £250k), so a Chief/Head Engineer is added; nobody appears twice.
        rid = self.raise_request(300_000, requester="Lee Lead")
        route = self.route(rid)
        self.assertEqual(route, ["Pat Principal", "Chris Chief", "Leo Finance"])
        self.assertEqual(len(route), len(set(route)))

    # ----- R3: send back for changes -----

    def test_send_back_needs_a_comment(self):
        rid = self.raise_request(5_000)
        with self.assertRaises(workflow.WorkflowError):
            workflow.decide(rid, self.users["Sam Senior"], "returned", "")

    def test_send_back_then_resubmit_starts_approval_again(self):
        rid = self.raise_request(5_000)
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        workflow.decide(rid, self.users["Sian Finance"], "returned", "Please add a quote")
        self.assertEqual(self.status(rid), workflow.RETURNED)
        self.assertIn("Please add a quote", self.inbox("Alex Engineer")[-1])
        self.assertEqual([r["id"] for r in workflow.waiting_for(self.users["Alex Engineer"])], [rid])

        workflow.resubmit(rid, self.users["Alex Engineer"],
                          {"title": "Test request v2", "cost_centre": "INF-001",
                           "justification": "Quote attached"},
                          [{"line_type": "Hardware", "item_name": "Thing",
                            "unit_price": "4000", "quantity": "1"}])
        req, approvals, events = workflow.get_request(rid)
        self.assertEqual(req["status"], workflow.AWAITING_LINE_MANAGER)
        self.assertEqual(req["title"], "Test request v2")
        self.assertEqual(req["total_pence"], pounds(4_800))
        self.assertEqual([a["decision"] for a in approvals], ["pending", "pending"])
        actions = [e["action"] for e in events]
        self.assertIn("Finance partner sent back for changes", actions)
        self.assertEqual(actions[-1], "Resubmitted after changes")
        self.assertIn("£6,000.00 to £4,800.00", events[-1]["note"])
        self.assertIn("approval is needed", self.inbox("Sam Senior")[-1])

    def test_resubmit_works_out_a_new_route(self):
        rid = self.raise_request(5_000)
        workflow.decide(rid, self.users["Sam Senior"], "returned", "Add the installation")
        workflow.resubmit(rid, self.users["Alex Engineer"],
                          {"title": "T", "cost_centre": "X", "justification": "Y"},
                          [{"line_type": "Hardware", "item_name": "Thing",
                            "unit_price": "75000", "quantity": "1"}])
        self.assertEqual(self.route(rid), ["Sam Senior", "Lee Lead", "Sian Finance"])

    def test_only_requester_can_resubmit_and_only_when_returned(self):
        rid = self.raise_request(5_000)
        header = {"title": "T", "cost_centre": "X", "justification": "Y"}
        lines = [{"line_type": "Other", "item_name": "Z", "unit_price": "1", "quantity": "1"}]
        with self.assertRaises(workflow.WorkflowError):  # not sent back yet
            workflow.resubmit(rid, self.users["Alex Engineer"], header, lines)
        workflow.decide(rid, self.users["Sam Senior"], "returned", "Fix it")
        with self.assertRaises(workflow.WorkflowError):  # not the requester
            workflow.resubmit(rid, self.users["Sam Senior"], header, lines)

    # ----- R4: live route preview -----

    def test_preview_matches_real_route_and_saves_nothing(self):
        line = lambda p, q: {"unit_price": str(p), "quantity": str(q)}
        p = workflow.preview_route(self.users["Alex Engineer"], [line(150_000, 2)])
        self.assertEqual([s[1] for s in p["steps"]],
                         ["Sam Senior", "Chris Chief", "Leo Finance"])
        self.assertEqual(p["route"], "procurement")
        self.assertEqual(workflow.list_requests(), [])  # nothing saved

    def test_preview_ignores_half_typed_lines(self):
        p = workflow.preview_route(self.users["Alex Engineer"], [
            {"unit_price": "375", "quantity": "2"},
            {"unit_price": "12.", "quantity": ""},      # still typing
            {"unit_price": "abc", "quantity": "1"},
        ])
        self.assertEqual(p["subtotal_pence"], pounds(750))
        self.assertEqual(p["total_pence"], pounds(900))
        self.assertEqual(p["route"], "self")
        self.assertEqual(len(p["steps"]), 2)

    def test_preview_empty_form_has_no_steps(self):
        p = workflow.preview_route(self.users["Alex Engineer"], [{"unit_price": "", "quantity": "1"}])
        self.assertEqual(p["steps"], [])

    # ----- R10: VAT -----

    def test_vat_breakdown_rounds_to_nearest_penny(self):
        self.assertEqual(workflow.vat_breakdown(pounds(100)), (pounds(20), pounds(120)))
        self.assertEqual(workflow.vat_breakdown(2), (0, 2))   # 0.4p rounds down
        self.assertEqual(workflow.vat_breakdown(3), (1, 4))   # 0.6p rounds up

    def test_request_stores_subtotal_vat_and_total(self):
        rid = self.raise_request(500, 2)
        req = workflow.get_request(rid)[0]
        self.assertEqual((req["subtotal_pence"], req["vat_pence"], req["total_pence"]),
                         (pounds(1_000), pounds(200), pounds(1_200)))

    def test_vat_can_push_request_over_self_purchase_threshold(self):
        rid = self.raise_request(850)  # £1,020 inc VAT
        self.assertEqual(workflow.get_request(rid)[0]["route"], "procurement")

    def test_vat_can_push_request_over_line_manager_limit(self):
        rid = self.raise_request(17_000)  # £20,400 inc VAT; Sam's limit is £20,000
        self.assertEqual(self.route(rid), ["Sam Senior", "Lee Lead", "Sian Finance"])

    def test_csv_includes_vat_columns(self):
        import csv
        import io
        self.raise_request(1_000)
        rows = list(csv.reader(io.StringIO(workflow.export_csv())))
        col = {name: i for i, name in enumerate(workflow.CSV_HEADERS)}
        self.assertEqual([rows[1][col[c]] for c in ("Request subtotal ex VAT (£)",
                                                     "Request VAT (£)",
                                                     "Request total inc VAT (£)")],
                         ["1000.00", "200.00", "1200.00"])

    # ----- R7: attach the supplier quote -----

    PDF = b"%PDF-1.4 pretend quote"

    def stored_files(self):
        return sorted(f.name for f in db.UPLOAD_DIR.iterdir())

    def test_quote_is_saved_with_a_random_name(self):
        rid = self.raise_request(500, files=[("Dell quote.pdf", self.PDF)])
        [att] = attachments.list_for(rid)
        self.assertEqual(att["original_name"], "Dell quote.pdf")
        self.assertEqual(att["uploaded_by_name"], "Alex Engineer")
        self.assertEqual(self.stored_files(), [att["stored_name"]])
        self.assertNotIn("Dell", att["stored_name"])
        row, path, content_type = attachments.get(att["id"])
        self.assertEqual(path.read_bytes(), self.PDF)
        self.assertEqual(content_type, "application/pdf")
        actions = [e["action"] for e in workflow.get_request(rid)[2]]
        self.assertIn("Supplier quote attached", actions)

    def test_quote_is_optional_and_empty_file_box_is_ignored(self):
        rid = self.raise_request(500, files=[("", b"")])
        self.assertEqual(attachments.list_for(rid), [])

    def test_wrong_file_type_is_rejected_and_nothing_is_saved(self):
        with self.assertRaises(workflow.ValidationError):
            self.raise_request(500, files=[("setup.exe", b"MZ...")])
        self.assertEqual(workflow.list_requests(), [])
        self.assertEqual(self.stored_files(), [])

    def test_renamed_file_is_rejected(self):
        with self.assertRaises(workflow.ValidationError) as e:
            self.raise_request(500, files=[("quote.pdf", b"MZ really a program")])
        self.assertIn("doesn't look like a real PDF", str(e.exception))

    def test_office_and_image_files_are_accepted(self):
        rid = self.raise_request(500, files=[
            ("q.docx", b"PK\x03\x04..."), ("q.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1..."),
            ("photo.JPG", b"\xff\xd8\xff...")])
        self.assertEqual(len(attachments.list_for(rid)), 3)

    def test_file_over_size_limit_is_rejected(self):
        big = self.PDF + b"0" * attachments.max_bytes()
        with self.assertRaises(workflow.ValidationError) as e:
            self.raise_request(500, files=[("big.pdf", big)])
        self.assertIn("too big", str(e.exception))

    def test_too_many_files_is_rejected(self):
        files = [("q{}.pdf".format(i), self.PDF) for i in range(config.MAX_ATTACHMENTS + 1)]
        with self.assertRaises(workflow.ValidationError):
            self.raise_request(500, files=files)

    def test_folder_names_are_stripped_from_file_names(self):
        rid = self.raise_request(500, files=[("../../etc/quote.pdf", self.PDF),
                                             ("C:\\Users\\me\\q2.pdf", self.PDF)])
        self.assertEqual([a["original_name"] for a in attachments.list_for(rid)],
                         ["quote.pdf", "q2.pdf"])
        self.assertEqual(len(self.stored_files()), 2)  # both inside the uploads folder

    def test_resubmit_can_replace_the_quote(self):
        rid = self.raise_request(500, files=[("old.pdf", self.PDF)])
        [old] = attachments.list_for(rid)
        workflow.decide(rid, self.users["Sam Senior"], "returned", "Wrong quote")
        workflow.resubmit(rid, self.users["Alex Engineer"],
                          {"title": "T", "cost_centre": "X", "justification": "Y"},
                          [{"line_type": "Other", "item_name": "Z", "unit_price": "500",
                            "quantity": "1"}],
                          files=[("new.pdf", self.PDF)], remove_ids=[old["id"]])
        [new] = attachments.list_for(rid)
        self.assertEqual(new["original_name"], "new.pdf")
        self.assertEqual(self.stored_files(), [new["stored_name"]])  # old file deleted
        actions = [e["action"] for e in workflow.get_request(rid)[2]]
        self.assertIn("Supplier quote removed", actions)

    def test_resubmit_cannot_remove_another_requests_file(self):
        other = self.raise_request(500, requester="Sam Senior", files=[("theirs.pdf", self.PDF)])
        [theirs] = attachments.list_for(other)
        rid = self.raise_request(500)
        workflow.decide(rid, self.users["Sam Senior"], "returned", "Fix it")
        workflow.resubmit(rid, self.users["Alex Engineer"],
                          {"title": "T", "cost_centre": "X", "justification": "Y"},
                          [{"line_type": "Other", "item_name": "Z", "unit_price": "500",
                            "quantity": "1"}], remove_ids=[theirs["id"]])
        self.assertEqual(len(attachments.list_for(other)), 1)

    def test_reset_deletes_uploaded_files(self):
        self.raise_request(500, files=[("q.pdf", self.PDF)])
        db.reset_demo_data()
        self.assertEqual(self.stored_files(), [])

    # ----- R8: receipts and delivery notes -----

    def self_purchase_ready(self):
        rid = self.raise_request(375, 2)
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        workflow.decide(rid, self.users["Sian Finance"], "approved")
        return rid

    def test_self_purchase_needs_a_receipt(self):
        rid = self.self_purchase_ready()
        action = workflow.next_action(workflow.get_request(rid)[0])
        self.assertEqual((action["file_kind"], action["file_required"]), ("receipt", True))
        with self.assertRaises(workflow.WorkflowError) as e:
            workflow.advance(rid, self.users["Alex Engineer"])
        self.assertIn("attach the receipt", str(e.exception))
        self.assertEqual(self.status(rid), workflow.APPROVED_SELF_PURCHASE)

    def test_receipt_is_saved_with_who_added_it(self):
        rid = self.self_purchase_ready()
        workflow.advance(rid, self.users["Alex Engineer"],
                         files=[("Screwfix receipt.jpg", b"\xff\xd8\xff...")])
        [att] = attachments.list_for(rid)
        self.assertEqual((att["kind"], att["original_name"], att["uploaded_by_name"]),
                         ("receipt", "Screwfix receipt.jpg", "Alex Engineer"))
        actions = [e["action"] for e in workflow.get_request(rid)[2]]
        self.assertEqual(actions[-2:], ["Receipt attached", workflow.BOUGHT])

    def test_bad_receipt_file_is_rejected(self):
        rid = self.self_purchase_ready()
        with self.assertRaises(workflow.WorkflowError):
            workflow.advance(rid, self.users["Alex Engineer"], files=[("receipt.pdf", b"MZ")])
        self.assertEqual(self.status(rid), workflow.APPROVED_SELF_PURCHASE)
        self.assertEqual(self.stored_files(), [])

    def received_at_office(self):
        rid = self.raise_request(5_000)
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        workflow.decide(rid, self.users["Sian Finance"], "approved")
        workflow.advance(rid, self.users["Priya Procurement"], po_number="PO-1")
        workflow.advance(rid, self.users["Gus Goods-in"])
        return rid

    def test_delivery_note_is_optional(self):
        rid = self.received_at_office()
        action = workflow.next_action(workflow.get_request(rid)[0])
        self.assertEqual((action["file_kind"], action["file_required"]),
                         ("delivery_note", False))
        workflow.advance(rid, self.users["Alex Engineer"])
        self.assertEqual(self.status(rid), workflow.DELIVERED)

    def test_delivery_note_can_be_attached(self):
        rid = self.received_at_office()
        workflow.advance(rid, self.users["Alex Engineer"],
                         files=[("delivery note.pdf", self.PDF)])
        self.assertEqual([a["kind"] for a in attachments.list_for(rid)], ["delivery_note"])

    def test_files_ignored_on_steps_without_attachments(self):
        rid = self.raise_request(5_000)
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        workflow.decide(rid, self.users["Sian Finance"], "approved")
        workflow.advance(rid, self.users["Priya Procurement"], po_number="PO-1",
                         files=[("x.pdf", self.PDF)])
        self.assertEqual(attachments.list_for(rid), [])

    def test_quote_limit_does_not_block_receipt(self):
        rid = self.raise_request(375, 2, files=[("q{}.pdf".format(i), self.PDF)
                                                 for i in range(config.MAX_ATTACHMENTS)])
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        workflow.decide(rid, self.users["Sian Finance"], "approved")
        workflow.advance(rid, self.users["Alex Engineer"], files=[("r.pdf", self.PDF)])
        self.assertEqual(self.status(rid), workflow.BOUGHT)

    # ----- sample data -----

    def test_sample_data_loads_at_expected_stages(self):
        from app import sample_data
        self.assertEqual(sample_data.load_sample_data(), 11)
        statuses = [r["status"] for r in reversed(workflow.list_requests())]
        self.assertEqual(statuses, [
            workflow.AWAITING_LINE_MANAGER, workflow.APPROVED_SELF_PURCHASE,
            workflow.DELIVERED, workflow.REJECTED, workflow.AWAITING_BUSINESS_UNIT,
            workflow.AWAITING_FINANCE, workflow.AWAITING_ORDER, workflow.ORDERED,
            workflow.RETURNED, workflow.AWAITING_LINE_MANAGER, workflow.AWAITING_LINE_MANAGER,
        ])
        # Loading twice gives the same set again (it replaces, not adds)
        sample_data.load_sample_data()
        self.assertEqual(len(workflow.list_requests()), 11)

    def test_sample_data_is_spread_over_past_months(self):
        from app import sample_data
        sample_data.load_sample_data()
        req, approvals, events = workflow.get_request(3)  # delivered sample
        self.assertLess(req["created_at"], events[-1]["at"])
        self.assertEqual([e["at"] for e in events], sorted(e["at"] for e in events))
        self.assertGreater(len(metrics.summary()["by_month"]), 1)

    # ----- withdraw a request (Apple "Agency") -----

    def test_requester_can_withdraw_during_approval(self):
        rid = self.raise_request(150_000, 2)  # Sam -> Chris -> Leo
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        workflow.withdraw(rid, self.users["Alex Engineer"], "Found a cheaper option")
        self.assertEqual(self.status(rid), workflow.WITHDRAWN)
        approvals = workflow.get_request(rid)[1]
        self.assertEqual([a["decision"] for a in approvals], ["approved", "not needed", "not needed"])
        # Who approved it, and who was next, are told; later approvers aren't
        self.assertIn("Withdrawn by the requester. No action needed. Reason: Found a cheaper option",
                      self.inbox("Sam Senior")[-1])
        self.assertIn("Withdrawn", self.inbox("Chris Chief")[-1])
        self.assertFalse([m for m in self.inbox("Leo Finance") if "Withdrawn" in m])
        self.assertEqual(workflow.waiting_for(self.users["Chris Chief"]), [])
        events = workflow.get_request(rid)[2]
        self.assertEqual(events[-1]["action"], "Withdrawn by requester")

    def test_only_the_requester_can_withdraw(self):
        rid = self.raise_request(100)
        with self.assertRaises(workflow.WorkflowError):
            workflow.withdraw(rid, self.users["Sam Senior"])
        self.assertEqual(self.status(rid), workflow.AWAITING_LINE_MANAGER)

    def test_withdraw_awaiting_order_tells_procurement(self):
        rid = self.raise_request(5000)
        self.approve_fully(rid)
        self.assertEqual(self.status(rid), workflow.AWAITING_ORDER)
        workflow.withdraw(rid, self.users["Alex Engineer"])
        self.assertIn("No action needed.", self.inbox("Priya Procurement")[-1])
        self.assertEqual(workflow.waiting_for(self.users["Priya Procurement"]), [])

    def test_cannot_withdraw_once_ordered_or_closed(self):
        rid = self.raise_request(5000)
        self.approve_fully(rid)
        workflow.advance(rid, self.users["Priya Procurement"], po_number="PO-1")
        with self.assertRaisesRegex(workflow.WorkflowError, "contact procurement"):
            workflow.withdraw(rid, self.users["Alex Engineer"])
        rid2 = self.raise_request(100)
        workflow.decide(rid2, self.users["Sam Senior"], "rejected", "No")
        with self.assertRaises(workflow.WorkflowError):
            workflow.withdraw(rid2, self.users["Alex Engineer"])
        rid3 = self.raise_request(100)
        workflow.withdraw(rid3, self.users["Alex Engineer"])
        with self.assertRaises(workflow.WorkflowError):
            workflow.withdraw(rid3, self.users["Alex Engineer"])

    def test_can_withdraw_after_being_sent_back(self):
        rid = self.raise_request(100)
        workflow.decide(rid, self.users["Sam Senior"], "returned", "Wrong item")
        workflow.withdraw(rid, self.users["Alex Engineer"])
        self.assertEqual(self.status(rid), workflow.WITHDRAWN)

    def test_withdrawn_left_out_of_spend(self):
        rid = self.raise_request(300)
        workflow.withdraw(rid, self.users["Alex Engineer"])
        m = metrics.summary()
        self.assertEqual((m["withdrawn_count"], m["by_line_type"]), (1, []))
        self.assertEqual([b["label"] for b in m["by_status"]], [workflow.WITHDRAWN])

    # ----- search and filters -----

    def refs(self, rows):
        return sorted(r["reference"] for r in rows)

    def test_search_text_matches_title_item_sku_and_person(self):
        a = self.raise_request(0, lines=[{"line_type": "Hardware", "item_name": "Cordless drill",
                                          "sku": "DRL-18V", "unit_price": "90", "quantity": "1"}])
        b = self.raise_request(50, requester="Sam Senior")
        ref = lambda rid: workflow.get_request(rid)[0]["reference"]
        self.assertEqual(self.refs(workflow.list_requests(filters={"q": "DRILL"})), [ref(a)])
        self.assertEqual(self.refs(workflow.list_requests(filters={"q": "drl-18"})), [ref(a)])
        self.assertEqual(self.refs(workflow.list_requests(filters={"q": "sam"})), [ref(b)])
        self.assertEqual(self.refs(workflow.list_requests(filters={"q": ref(b)})), [ref(b)])
        self.assertEqual(len(workflow.list_requests(filters={"q": "  "})), 2)  # blank = no filter

    def test_search_treats_percent_and_underscore_as_text(self):
        self.raise_request(10)
        self.assertEqual(workflow.list_requests(filters={"q": "%"}), [])
        self.assertEqual(workflow.list_requests(filters={"q": "_"}), [])

    def test_status_filters(self):
        open_id = self.raise_request(10)
        done_id = self.raise_request(10)
        workflow.decide(done_id, self.users["Sam Senior"], "rejected", "No")
        ids = lambda f: [r["id"] for r in workflow.list_requests(filters=f)]
        self.assertEqual(ids({"status": "open"}), [open_id])
        self.assertEqual(ids({"status": "closed"}), [done_id])
        self.assertEqual(ids({"status": workflow.REJECTED}), [done_id])
        self.assertEqual(ids({"status": workflow.AWAITING_LINE_MANAGER}), [open_id])

    def test_cost_centre_and_mine_filters_combine(self):
        self.raise_request(10)
        workflow.create_request(self.users["Sam Senior"],
                                {"title": "Other", "cost_centre": "NET-011", "justification": "x"},
                                [{"line_type": "Hardware", "item_name": "Cable",
                                  "unit_price": "5", "quantity": "1"}])
        self.assertEqual(workflow.cost_centres(), ["INF-001", "NET-011"])
        self.assertEqual(len(workflow.list_requests(filters={"cost_centre": "net-011"})), 1)
        self.assertEqual(workflow.list_requests(self.users["Alex Engineer"],
                                                {"cost_centre": "NET-011"}), [])

    def test_date_filters_and_bad_dates_ignored(self):
        rid = self.raise_request(10)
        with db.get_conn() as conn:
            conn.execute("UPDATE requests SET created_at = '2026-11-15 10:00:00' WHERE id = ?", (rid,))
        ids = lambda f: [r["id"] for r in workflow.list_requests(filters=f)]
        self.assertEqual(ids({"raised_from": "2026-11-15", "raised_to": "2026-11-15"}), [rid])
        self.assertEqual(ids({"raised_from": "2026-11-16"}), [])
        self.assertEqual(ids({"raised_to": "2026-11-14"}), [])
        self.assertEqual(workflow.clean_filters({"raised_from": "15/11/2026", "x": "y"}), {})
        self.assertEqual(ids({"raised_from": "not a date"}), [rid])

    def test_csv_follows_the_filters(self):
        self.raise_request(10)
        rid = self.raise_request(0, lines=[{"line_type": "Hardware", "item_name": "Monitor",
                                            "unit_price": "150", "quantity": "1"}])
        rows = workflow.export_csv(filters={"q": "monitor"}).strip().splitlines()
        self.assertEqual(len(rows), 2)  # header + one line
        self.assertIn(workflow.get_request(rid)[0]["reference"], rows[1])

    # ----- questions and comments -----

    def test_approver_question_tells_requester_and_keeps_status(self):
        rid = self.raise_request(150_000, 2)  # Sam -> Chris -> Leo
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        told = workflow.add_comment(rid, self.users["Chris Chief"], "Which model is this?")
        self.assertEqual(told, 2)  # the requester and Sam (who approved); not Chris himself
        self.assertEqual(self.status(rid), workflow.AWAITING_BUSINESS_UNIT)
        self.assertIn("Chris Chief commented: Which model is this?", self.inbox("Alex Engineer")[-1])
        self.assertIn("commented", self.inbox("Sam Senior")[-1])
        self.assertFalse([m for m in self.inbox("Leo Finance") if "commented" in m])  # not their turn yet
        events = workflow.get_request(rid)[2]
        self.assertEqual((events[-1]["action"], events[-1]["note"]), (workflow.COMMENT, "Which model is this?"))

    def test_requester_reply_tells_current_approver_and_earlier_commenters(self):
        rid = self.raise_request(100)
        workflow.add_comment(rid, self.users["Dana Deputy"], "Is this urgent?")
        workflow.add_comment(rid, self.users["Alex Engineer"], "Yes, by Friday please.")
        self.assertIn("Alex Engineer commented: Yes, by Friday please.", self.inbox("Sam Senior")[-1])
        self.assertIn("Alex Engineer commented", self.inbox("Dana Deputy")[-1])

    def test_comment_reaches_procurement_when_waiting_to_order(self):
        rid = self.raise_request(5000)
        self.approve_fully(rid)
        workflow.add_comment(rid, self.users["Alex Engineer"], "Any supplier is fine.")
        self.assertIn("Any supplier is fine.", self.inbox("Priya Procurement")[-1])

    def test_comment_must_have_text_and_not_be_too_long(self):
        rid = self.raise_request(100)
        with self.assertRaisesRegex(workflow.WorkflowError, "write a comment"):
            workflow.add_comment(rid, self.users["Sam Senior"], "   ")
        with self.assertRaisesRegex(workflow.WorkflowError, "up to 2,000"):
            workflow.add_comment(rid, self.users["Sam Senior"], "x" * 2001)
        long = "y" * 500
        workflow.add_comment(rid, self.users["Sam Senior"], long)
        self.assertTrue(self.inbox("Alex Engineer")[-1].endswith("..."))  # shortened in the alert
        self.assertEqual(workflow.get_request(rid)[2][-1]["note"], long)  # but saved in full

    # ----- R13: metrics -----

    def approve_fully(self, rid):
        for a in workflow.get_request(rid)[1]:
            workflow.decide(rid, a["approver_id"], "approved")

    def test_metrics_empty(self):
        m = metrics.summary()
        self.assertEqual((m["total_requests"], m["committed_pence"]), (0, 0))
        self.assertIsNone(m["avg_days_to_approve"])
        self.assertEqual(m["by_month"], [])

    def test_metrics_split_approved_waiting_and_rejected(self):
        self.approve_fully(self.raise_request(1_000))           # £1,200 approved
        self.raise_request(500)                                 # £600 waiting
        rejected = self.raise_request(2_000)
        workflow.decide(rejected, self.users["Sam Senior"], "rejected", "No budget")
        m = metrics.summary()
        self.assertEqual((m["committed_count"], m["committed_pence"]), (1, pounds(1_200)))
        self.assertEqual((m["in_approval_count"], m["in_approval_pence"]), (1, pounds(600)))
        self.assertEqual(m["rejected_count"], 1)
        self.assertEqual([b["label"] for b in m["by_status"]],
                         [workflow.AWAITING_LINE_MANAGER, workflow.AWAITING_ORDER,
                          workflow.REJECTED])

    def test_metrics_line_types_and_top_items_are_ex_vat(self):
        self.raise_request(0, lines=[
            {"line_type": "Hardware", "item_name": "Switch", "unit_price": "1000", "quantity": "2"},
            {"line_type": "Services", "item_name": "Install", "unit_price": "500", "quantity": "1"},
        ])
        m = metrics.summary()
        self.assertEqual([(b["label"], b["pence"], b["count"]) for b in m["by_line_type"]],
                         [("Hardware", pounds(2_000), 2), ("Services", pounds(500), 1)])
        self.assertEqual(m["top_items"][0]["label"], "Switch")
        self.assertEqual(m["by_line_type"][0]["pct"], 100)
        self.assertEqual(m["by_line_type"][1]["pct"], 25)

    def test_metrics_rejected_lines_are_left_out(self):
        rid = self.raise_request(2_000)
        workflow.decide(rid, self.users["Sam Senior"], "rejected", "No")
        self.assertEqual(metrics.summary()["by_line_type"], [])

    def test_metrics_average_time_to_approve(self):
        rid = self.raise_request(1_000)
        self.approve_fully(rid)
        with db.get_conn() as conn:  # pretend it was raised 2 days before approval
            conn.execute("UPDATE requests SET created_at = datetime(created_at, '-2 days')")
        self.assertAlmostEqual(metrics.summary()["avg_days_to_approve"], 2, places=2)

    def test_metrics_months_include_empty_ones(self):
        self.assertEqual(metrics._month_range(["2026-11", "2027-01"]),
                         ["2026-11", "2026-12", "2027-01"])

    def test_days_text(self):
        self.assertEqual(metrics.days_text(None), "–")
        self.assertEqual(metrics.days_text(0.01), "under 1 hour")
        self.assertEqual(metrics.days_text(0.5), "12 hours")
        self.assertEqual(metrics.days_text(3.25), "3.2 days")

    # ----- R14: fraud checks -----

    def flags(self, rid):
        with db.get_conn() as conn:
            return [f["rule"] for f in fraud.flags_for(conn, rid)]

    def laptop(self, price, requester="Alex Engineer"):
        return self.raise_request(0, requester=requester, lines=[
            {"line_type": "Hardware", "item_name": "Laptop", "unit_price": str(price),
             "quantity": "1"}])

    def test_normal_request_is_not_flagged(self):
        self.assertEqual(self.flags(self.raise_request(5_000)), [])

    def test_just_under_self_purchase_limit_is_flagged(self):
        rid = self.raise_request(795)            # £954 inc VAT
        self.assertEqual(self.flags(rid), [fraud.JUST_UNDER])
        self.assertEqual(self.flags(self.raise_request(780, requester="Sam Senior")), [])  # £936

    def test_just_under_approval_limit_is_flagged(self):
        rid = self.raise_request(16_500)         # £19,800 inc VAT, limit £20,000
        self.assertEqual(self.flags(rid), [fraud.JUST_UNDER])
        self.assertEqual(self.flags(self.raise_request(17_000)), [])  # £20,400: over, not under

    def test_split_purchase_is_flagged(self):
        first = self.laptop(700)                 # £840
        second = self.laptop(700)                # £840, together £1,680
        self.assertEqual(self.flags(first), [])
        self.assertEqual(self.flags(second), [fraud.SPLIT])
        with db.get_conn() as conn:
            reason = fraud.flags_for(conn, second)[0]["reason"]
        self.assertIn("OB-0001, OB-0002", reason)
        self.assertIn("£1,000 self-purchase limit", reason)

    def test_split_needs_same_person_same_item_and_recent(self):
        self.laptop(700)
        self.assertEqual(self.flags(self.laptop(700, requester="Sam Senior")), [])
        self.assertEqual(self.flags(self.raise_request(700)), [])   # item "Thing"
        with db.get_conn() as conn:
            conn.execute("UPDATE requests SET created_at = datetime(created_at, '-30 days')")
        self.assertEqual(self.flags(self.laptop(700, requester="Sam Senior")), [])

    def test_rejected_requests_do_not_count_towards_split(self):
        first = self.laptop(700)
        workflow.decide(first, self.users["Sam Senior"], "rejected", "No")
        self.assertEqual(self.flags(self.laptop(700)), [])

    def test_repeat_self_purchases_are_flagged(self):
        rids = [self.raise_request(100 + i) for i in range(config.FRAUD_SELF_PURCHASE_COUNT)]
        self.assertEqual([fraud.REPEAT_SELF in self.flags(r) for r in rids],
                         [False] * (config.FRAUD_SELF_PURCHASE_COUNT - 1) + [True])

    def test_self_approval_attempt_is_logged(self):
        rid = self.raise_request(5_000)
        with self.assertRaises(workflow.WorkflowError):
            workflow.decide(rid, self.users["Alex Engineer"], "approved")
        self.assertEqual(self.flags(rid), [fraud.SELF_APPROVAL])

    def test_flag_alerts_deputy_directors_only(self):
        self.raise_request(795)
        self.assertIn("Flagged for review", self.inbox("Dana Deputy")[-1])
        self.assertIn("Flagged for review", self.inbox("Dee Finance")[-1])
        self.assertFalse(any("Flagged" in m for m in self.inbox("Alex Engineer")))
        self.assertFalse(any("Flagged" in m for m in self.inbox("Sam Senior")))

    # Security review fix: a Deputy Director never learns their own request is flagged

    def test_deputy_directors_own_flag_goes_to_others_not_them(self):
        rid = self.raise_request(795, requester="Dana Deputy")  # just under £1,000 inc VAT
        self.assertFalse(any("Possible fraud" in m for m in self.inbox("Dana Deputy")))
        self.assertIn("Flagged for review", self.inbox("Dee Finance")[-1])
        self.assertIn("Flagged for review", self.inbox("Drew Director")[-1])  # told instead
        with db.get_conn() as conn:
            self.assertEqual(fraud.flagged_requests(conn, self.users["Dana Deputy"]), [])
            self.assertEqual(fraud.flag_count(conn, self.users["Dana Deputy"]), 0)
            self.assertEqual([f["req"]["id"] for f in fraud.flagged_requests(
                conn, self.users["Dee Finance"])], [rid])
            self.assertEqual(fraud.flag_count(conn, self.users["Dee Finance"]), 1)

    def test_director_not_told_about_other_peoples_flags(self):
        self.raise_request(795)  # Alex, not a Deputy Director
        self.assertFalse(any("Possible fraud" in m for m in self.inbox("Drew Director")))

    def test_deputy_directors_self_approval_attempt_not_sent_to_them(self):
        rid = self.raise_request(100, requester="Dana Deputy")
        with self.assertRaises(workflow.WorkflowError):
            workflow.decide(rid, self.users["Dana Deputy"], "approved")
        self.assertFalse(any("Possible fraud" in m for m in self.inbox("Dana Deputy")))
        self.assertIn("Self-approval attempt", self.inbox("Dee Finance")[-1])

    def test_flag_does_not_stop_the_request(self):
        rid = self.raise_request(795)
        self.approve_fully(rid)
        self.assertEqual(self.status(rid), workflow.APPROVED_SELF_PURCHASE)

    def test_resubmit_is_checked_again_without_duplicates(self):
        rid = self.raise_request(795)
        workflow.decide(rid, self.users["Sam Senior"], "returned", "Add a quote")
        workflow.resubmit(rid, self.users["Alex Engineer"],
                          {"title": "T", "cost_centre": "X", "justification": "Y"},
                          [{"line_type": "Other", "item_name": "Thing", "unit_price": "795",
                            "quantity": "1"}])
        self.assertEqual(self.flags(rid), [fraud.JUST_UNDER])

    def test_who_can_see_flags(self):
        with db.get_conn() as conn:
            users = {r["name"]: r for r in conn.execute("SELECT * FROM users")}
        req = {"requester_id": users["Alex Engineer"]["id"]}
        self.assertFalse(fraud.can_see_flags(users["Alex Engineer"], req))
        self.assertTrue(fraud.can_see_flags(users["Sam Senior"], req))
        self.assertTrue(fraud.can_see_flags(users["Dana Deputy"]))
        self.assertTrue(fraud.can_see_flags(users["Dee Finance"]))
        self.assertFalse(fraud.can_see_flags(users["Sam Senior"]))

    def test_sample_data_has_flagged_laptops(self):
        from app import sample_data
        sample_data.load_sample_data()
        with db.get_conn() as conn:
            flagged = fraud.flagged_requests(conn, viewer_id=0)
        self.assertEqual([f["req"]["reference"] for f in flagged], ["OB-0011"])
        self.assertEqual(sorted(x["rule"] for x in flagged[0]["flags"]),
                         [fraud.JUST_UNDER, fraud.SPLIT])

    # ----- R9: PO details -----

    def test_po_details_are_saved(self):
        rid = self.raise_request(5_000)
        workflow.decide(rid, self.users["Sam Senior"], "approved")
        workflow.decide(rid, self.users["Sian Finance"], "approved")
        with self.assertRaises(workflow.WorkflowError):
            workflow.advance(rid, self.users["Priya Procurement"], po_number="PO-1",
                             expected_delivery="next week")
        workflow.advance(rid, self.users["Priya Procurement"], po_number="PO-777",
                         supplier_name="Acme Ltd", expected_delivery="2026-12-20")
        req = workflow.get_request(rid)[0]
        self.assertEqual((req["po_number"], req["supplier_name"], req["expected_delivery"]),
                         ("PO-777", "Acme Ltd", "2026-12-20"))
        self.assertIn("PO-777", self.inbox("Alex Engineer")[-1])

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


class FriendlyTextTests(unittest.TestCase):
    """Apple-principle quick wins: friendly dates and clear feedback."""

    def test_when(self):
        from datetime import datetime, timedelta
        from app.main import when
        now = datetime.utcnow().replace(hour=17, minute=5)
        fmt = "%Y-%m-%d %H:%M:%S"
        self.assertEqual(when(now.strftime(fmt)), "Today, 5:05pm")
        self.assertEqual(when((now - timedelta(days=1)).strftime(fmt)), "Yesterday, 5:05pm")
        self.assertEqual(when("2019-03-04 09:00:00"), "4 Mar 2019")
        self.assertEqual(when(""), "")
        self.assertEqual(when("not a date"), "not a date")

    def test_day(self):
        from app.main import day
        self.assertEqual(day("2026-12-10"), "Thu 10 Dec 2026")
        self.assertEqual(day(None), "")

    def test_done_message(self):
        from app.main import done_message
        req = {"reference": "OB-0001", "requester_name": "Alex Engineer",
               "status": workflow.AWAITING_ORDER}
        step = {"approver_name": "Sam Senior", "step_type": workflow.LINE_MANAGER}
        self.assertEqual(done_message("raised", req, step, None),
                         "OB-0001 raised. Sam Senior (line manager) has been asked to approve it.")
        self.assertIn("procurement has been asked", done_message("approved", req, None, None))
        self.assertEqual(done_message("rejected", req, None, None),
                         "Rejected. Alex Engineer has been told why.")
        self.assertEqual(done_message("<script>", req, None, None), "")

    def _render(self, name, **ctx):
        from app.main import templates
        return templates.env.get_template(name).render(**ctx)

    def test_preview_says_what_happens_next(self):
        steps = [("Line manager", "Sam Senior", "Senior Engineer")]
        html = self._render("partials/route_preview.html", threshold=1000,
                            p={"total_pence": 60000, "route": "self", "steps": steps, "error": None})
        self.assertIn("What happens next", html)
        self.assertIn("Sam Senior is notified as soon as you submit", html)
        self.assertIn("upload the receipt", html)
        html = self._render("partials/route_preview.html", threshold=1000,
                            p={"total_pence": 600000, "route": "procurement", "steps": steps, "error": None})
        self.assertIn("procurement orders it", html)
        # Nothing to say until there's a route
        html = self._render("partials/route_preview.html", threshold=1000,
                            p={"total_pence": 0, "route": "self", "steps": [], "error": None})
        self.assertNotIn("What happens next", html)

    def test_dark_mode_follows_computer_only_when_automatic(self):
        auto = self._render("themes/dark.html", mode="auto")
        self.assertIn("prefers-color-scheme: dark", auto)
        for mode in ("light", "dark"):
            self.assertNotIn("prefers-color-scheme", self._render("themes/dark.html", mode=mode))
        from app.main import MODES
        self.assertEqual(list(MODES), ["auto", "light", "dark"])

    def test_more_details_opens_only_when_filled_in(self):
        from app.main import templates
        card = templates.env.get_template("partials/line_card.html").module.line_card
        closed = str(card({"line_type": "Hardware", "quantity": "1"}, ["Hardware"]))
        opened = str(card({"line_type": "Hardware", "sku": "ABC-1"}, ["Hardware"]))
        self.assertIn("More details", closed)
        self.assertNotIn("open>", closed.replace(" ", "").replace("\n", ""))
        self.assertIn('value="ABC-1"', opened)
        self.assertRegex(opened, r"<details[^>]*\bopen\b")
        self.assertNotRegex(closed, r"<details[^>]*\bopen\b")
