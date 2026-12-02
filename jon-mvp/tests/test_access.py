"""Need to know: people only see the requests they're involved in.

Oversight roles (finance partners, Deputy Directors, Director) see everything.
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from app import audit, auth, config, db, fraud, notifier, workflow
from tests.test_login import call

PDF = b"%PDF-1.4\n% test quote\n%%EOF\n"


class AccessTests(unittest.TestCase):

    def setUp(self):
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.db_path = Path(path)
        self.original_path, db.DB_PATH = db.DB_PATH, self.db_path
        self.original_log = notifier.LOG_PATH
        notifier.LOG_PATH = self.db_path.with_suffix(".log")
        self.original_uploads = db.UPLOAD_DIR
        db.UPLOAD_DIR = Path(tempfile.mkdtemp())
        self.original_demo, config.DEMO_MODE = config.DEMO_MODE, False
        db.init_db()
        with db.get_conn() as conn:
            self.users = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM users")}
            self.rows = {r["name"]: r for r in conn.execute(
                "SELECT id, name, role_title, email, line_manager_id FROM users")}

    def tearDown(self):
        config.DEMO_MODE = self.original_demo
        if audit.log_path().exists():
            audit.log_path().unlink()
        db.DB_PATH = self.original_path
        if notifier.LOG_PATH.exists():
            notifier.LOG_PATH.unlink()
        notifier.LOG_PATH = self.original_log
        shutil.rmtree(str(db.UPLOAD_DIR))
        db.UPLOAD_DIR = self.original_uploads
        self.db_path.unlink()

    def raise_request(self, price, requester="Alex Engineer", files=None):
        return workflow.create_request(
            self.users[requester],
            {"title": "Kit", "cost_centre": "INF-001", "justification": "Needed"},
            [{"line_type": "Hardware", "item_name": "Thing",
              "unit_price": str(price), "quantity": "1"}], files)

    def approve_all(self, rid):
        while True:
            _, approvals, _ = workflow.get_request(rid)
            step = workflow.current_approval(approvals)
            if step is None:
                return
            workflow.decide(rid, step["approver_id"], "approved")

    def who_can_see(self, rid):
        return {name for name, row in self.rows.items() if workflow.can_view(rid, row)}

    # ----- the rules -----

    def test_requester_line_manager_and_oversight_only(self):
        rid = self.raise_request(100)  # Alex; line manager Sam
        seen = self.who_can_see(rid)
        self.assertIn("Alex Engineer", seen)
        self.assertIn("Sam Senior", seen)
        for oversight in ("Sian Finance", "Leo Finance", "Dee Finance", "Dana Deputy", "Drew Director"):
            self.assertIn(oversight, seen)
        for outsider in ("Lee Lead", "Pat Principal", "Chris Chief", "Priya Procurement",
                         "Gus Goods-in"):
            self.assertNotIn(outsider, seen)

    def test_later_approvers_can_see_it_before_their_turn(self):
        rid = self.raise_request(30000)  # over Sam's limit, so Lee Lead approves too
        self.assertIn("Lee Lead", self.who_can_see(rid))
        self.assertNotIn("Pat Principal", self.who_can_see(rid))

    def test_procurement_and_goods_in_see_it_when_its_their_turn(self):
        rid = self.raise_request(1500)
        self.assertFalse({"Priya Procurement", "Gus Goods-in"} & self.who_can_see(rid))
        self.approve_all(rid)  # now awaiting order
        self.assertIn("Priya Procurement", self.who_can_see(rid))
        self.assertNotIn("Gus Goods-in", self.who_can_see(rid))
        workflow.advance(rid, self.users["Priya Procurement"], po_number="PO-1")
        self.assertTrue({"Priya Procurement", "Gus Goods-in"} <= self.who_can_see(rid))

    def test_procurement_keeps_seeing_a_request_withdrawn_before_ordering(self):
        rid = self.raise_request(1500)
        self.approve_all(rid)
        workflow.withdraw(rid, self.users["Alex Engineer"], "Not needed")
        self.assertIn("Priya Procurement", self.who_can_see(rid))  # they were told
        early = self.raise_request(1500)
        workflow.withdraw(early, self.users["Alex Engineer"])
        self.assertNotIn("Priya Procurement", self.who_can_see(early))

    def test_self_purchases_never_go_to_procurement(self):
        rid = self.raise_request(100)
        self.approve_all(rid)
        self.assertNotIn("Priya Procurement", self.who_can_see(rid))

    def test_lists_search_and_csv_only_show_what_you_can_see(self):
        alex = self.raise_request(100)
        pat = self.raise_request(200, requester="Pat Principal")
        alex_row, sian_row = self.rows["Alex Engineer"], self.rows["Sian Finance"]
        self.assertEqual([r["id"] for r in workflow.list_requests(viewer=alex_row)], [alex])
        self.assertEqual(workflow.list_requests(filters={"q": "Pat"}, viewer=alex_row), [])
        self.assertEqual(len(workflow.list_requests(viewer=sian_row)), 2)
        self.assertEqual(workflow.export_csv(viewer=alex_row).count("Pat Principal"), 0)
        self.assertNotEqual(pat, alex)

    def test_outsiders_cant_comment(self):
        rid = self.raise_request(100)
        with self.assertRaises(workflow.WorkflowError):
            workflow.add_comment(rid, self.users["Pat Principal"], "Nosy question")

    def test_people_who_lose_access_stop_getting_comments(self):
        # £30,000: Sam (line manager), then Lee Lead (business unit), then finance
        rid = self.raise_request(30000)
        workflow.add_comment(rid, self.users["Lee Lead"], "Which model is this?")
        workflow.decide(rid, self.users["Sam Senior"], "returned", "Cheaper please")
        workflow.resubmit(rid, self.users["Alex Engineer"],
                          {"title": "Kit", "cost_centre": "INF-001", "justification": "Needed"},
                          [{"line_type": "Hardware", "item_name": "Thing",
                            "unit_price": "100", "quantity": "1"}])
        self.assertNotIn("Lee Lead", self.who_can_see(rid))  # off the new, smaller route

        def comments_to(name):
            with db.get_conn() as conn:
                return conn.execute(
                    "SELECT COUNT(*) FROM notifications WHERE to_user_id = ? AND message LIKE ?",
                    (self.users[name], "%commented%")).fetchone()[0]
        before = comments_to("Lee Lead")
        workflow.add_comment(rid, self.users["Alex Engineer"], "Updated to the cheaper one")
        self.assertEqual(comments_to("Lee Lead"), before)  # not told any more
        self.assertGreater(comments_to("Sam Senior"), 0)   # still involved

    def test_split_warning_hides_other_references_from_approvers(self):
        laptop = [{"line_type": "Hardware", "item_name": "Laptop", "unit_price": "600",
                   "quantity": "1"}]
        header = {"title": "Laptop", "cost_centre": "INF-001", "justification": "Needed"}
        workflow.create_request(self.users["Alex Engineer"], header, laptop)
        second = workflow.create_request(self.users["Alex Engineer"], header, laptop)
        refs = "(OB-0001, OB-0002)"
        with db.get_conn() as conn:
            stored = [f["reason"] for f in fraud.flags_for(conn, second)]
        self.assertTrue(any(refs in r for r in stored))
        url = "/requests/{}".format(second)
        sam_body = call("GET", url, cookies=self.as_user("Sam Senior")[0])[2]   # approver
        self.assertIn("add up to", sam_body)
        self.assertNotIn(refs, sam_body)
        sian_body = call("GET", url, cookies=self.as_user("Sian Finance")[0])[2]  # oversight
        self.assertIn(refs, sian_body)

    def test_csv_guard_covers_tab_and_carriage_return(self):
        for start in ("=", "+", "-", "@", "\t", "\r"):
            self.assertTrue(workflow._csv_safe(start + "cmd").startswith("'"), repr(start))
        self.assertEqual(workflow._csv_safe("Laptop"), "Laptop")

    # ----- through the web pages (as a browser would) -----

    def as_user(self, name):
        token = auth.start_session(self.users[name])
        _, csrf = auth.get_session(token)
        return {auth.SESSION_COOKIE: token}, csrf

    def test_pages_hide_other_peoples_requests(self):
        rid = self.raise_request(1500, files=[("quote.pdf", PDF)])
        with db.get_conn() as conn:
            file_id = conn.execute("SELECT id FROM attachments WHERE request_id = ?",
                                   (rid,)).fetchone()[0]
        pat, pat_csrf = self.as_user("Pat Principal")
        # Changing the number in the address doesn't work
        self.assertEqual(call("GET", "/requests/{}".format(rid), cookies=pat)[0], 404)
        self.assertEqual(call("GET", "/attachments/{}".format(file_id), cookies=pat)[0], 404)
        self.assertEqual(call("POST", "/requests/{}/comment".format(rid), cookies=pat,
                              form={"body": "Hi", "csrf_token": pat_csrf})[0], 404)
        self.assertEqual(call("GET", "/export.csv?scope=all", cookies=pat)[0], 404)
        self.assertEqual(call("GET", "/metrics", cookies=pat)[0], 404)
        status, _, body = call("GET", "/", cookies=pat)
        self.assertNotIn("All requests", body)
        self.assertIn("Shared with you", body)
        self.assertNotIn('href="/metrics"', body)

        sam, _ = self.as_user("Sam Senior")  # Alex's line manager
        self.assertEqual(call("GET", "/requests/{}".format(rid), cookies=sam)[0], 200)
        self.assertEqual(call("GET", "/attachments/{}".format(file_id), cookies=sam)[0], 200)
        self.assertIn("Kit", call("GET", "/", cookies=sam)[2])

        # Sent back for changes: the ↩ symbol shows, not a code like "&#xFE0E;"
        workflow.decide(rid, self.users["Sam Senior"], "returned", "Add a second quote")
        body = call("GET", "/requests/{}".format(rid), cookies=sam)[2]
        self.assertIn("↩&#xFE0E;</span>", body)
        self.assertNotIn("&amp;#xFE0E;", body)

        sian, _ = self.as_user("Sian Finance")  # oversight
        self.assertEqual(call("GET", "/metrics", cookies=sian)[0], 200)
        self.assertEqual(call("GET", "/export.csv?scope=all", cookies=sian)[0], 200)
        self.assertIn("All requests", call("GET", "/", cookies=sian)[2])


if __name__ == "__main__":
    unittest.main()
