"""Quick wins from the NCSC secure design review (NCSC-REVIEW.md)."""
import os
import secrets
import tempfile
import unittest
from pathlib import Path

from app import audit, auth, config, db, notifier, workflow
from tests.test_login import call, set_cookies


class NcscQuickWinTests(unittest.TestCase):

    def setUp(self):
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.db_path = Path(path)
        self.original_path, db.DB_PATH = db.DB_PATH, self.db_path
        self.original_log = notifier.LOG_PATH
        notifier.LOG_PATH = self.db_path.with_suffix(".log")
        self.original_demo, config.DEMO_MODE = config.DEMO_MODE, False
        db.init_db()
        with db.get_conn() as conn:
            self.users = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM users")}
        self.password = secrets.token_urlsafe(18)
        auth.set_password("sam.senior@onebuy.test", self.password)

    def tearDown(self):
        config.DEMO_MODE = self.original_demo
        if audit.log_path().exists():
            audit.log_path().unlink()
        db.DB_PATH = self.original_path
        if notifier.LOG_PATH.exists():
            notifier.LOG_PATH.unlink()
        notifier.LOG_PATH = self.original_log
        self.db_path.unlink()

    def sign_in(self, email="sam.senior@onebuy.test", password=None):
        _, headers, _ = call("GET", "/login")
        login_csrf = set_cookies(headers)[auth.LOGIN_CSRF_COOKIE]
        return call("POST", "/login", cookies={auth.LOGIN_CSRF_COOKIE: login_csrf},
                    form={"email": email, "password": password or self.password,
                          "next": "/", "csrf_token": login_csrf})

    def events(self, name=None):
        return [e for e in audit.read_events() if name is None or e["event"] == name]

    # ----- 1. API pages closed (NCSC 2.2) -----

    def test_api_pages_are_closed(self):
        for path in ("/docs", "/redoc", "/openapi.json"):
            self.assertEqual(call("GET", path)[0], 404, path)

    # ----- 5. security headers (NCSC 2.2) -----

    def test_security_headers(self):
        _, headers, _ = call("GET", "/login")
        csp = headers["content-security-policy"][0]
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("default-src 'self'", csp)
        self.assertNotIn("unsafe-eval", csp)
        self.assertEqual(headers["x-frame-options"], ["DENY"])
        self.assertEqual(headers["x-content-type-options"], ["nosniff"])
        self.assertEqual(headers["referrer-policy"], ["same-origin"])
        self.assertEqual(headers["cache-control"], ["no-store"])

    # ----- 6. no public CDNs (NCSC 3.4) -----

    def test_scripts_and_fonts_are_served_by_the_app(self):
        _, _, body = call("GET", "/login")
        for outside in ("cdn.tailwindcss.com", "unpkg.com", "googleapis", "gstatic"):
            self.assertNotIn(outside, body)
        self.assertIn('src="/static/vendor/htmx-1.9.12.min.js"', body)
        status, headers, _ = call("GET", "/static/vendor/htmx-1.9.12.min.js")
        self.assertEqual(status, 200)
        self.assertNotIn("cache-control", headers)  # files can be cached; pages can't

    # ----- 3. slowing down password guessing -----

    def test_lockout_after_repeated_wrong_passwords(self):
        for _ in range(config.LOCKOUT_ATTEMPTS):
            self.assertEqual(self.sign_in(password="wrong password")[0], 401)
        status, _, body = self.sign_in()  # even the right password is paused
        self.assertEqual(status, 429)
        self.assertIn("paused for 15 minutes", body)
        self.assertEqual(len(self.events(audit.SIGN_IN_LOCKED)), 1)
        # Once the window has passed, the right password works again
        with db.get_conn() as conn:
            conn.execute("UPDATE login_failures SET failed_at = '2000-01-01 00:00:00'")
        self.assertEqual(self.sign_in()[0], 303)

    def test_lockout_works_the_same_for_unknown_emails(self):
        for _ in range(config.LOCKOUT_ATTEMPTS):
            self.sign_in(email="nobody@onebuy.test", password="guess")
        self.assertEqual(self.sign_in(email="nobody@onebuy.test", password="guess")[0], 429)
        self.assertEqual(self.sign_in()[0], 303)  # other people aren't affected

    def test_success_and_password_change_reset_the_count(self):
        for _ in range(config.LOCKOUT_ATTEMPTS - 1):
            self.sign_in(password="wrong password")
        self.assertEqual(self.sign_in()[0], 303)
        self.assertEqual(self.sign_in(password="wrong password")[0], 401)  # count restarted
        auth.set_password("sam.senior@onebuy.test", self.password)
        self.assertFalse(auth.is_locked("sam.senior@onebuy.test"))

    # ----- 2. security event log (NCSC 4.1) -----

    def test_security_events_are_logged(self):
        self.sign_in(password="not it")
        status, headers, _ = self.sign_in()
        token = set_cookies(headers)[auth.SESSION_COOKIE]
        cookies = {auth.SESSION_COOKIE: token}
        rid = workflow.create_request(
            self.users["Pat Principal"],
            {"title": "T", "cost_centre": "X", "justification": "Y"},
            [{"line_type": "Hardware", "item_name": "A", "unit_price": "10", "quantity": "1"}])
        call("GET", "/requests/{}".format(rid), cookies=cookies)            # not Sam's to see
        call("POST", "/logout", cookies=cookies, form={"csrf_token": "wrong"})  # bad token
        _, csrf = auth.get_session(token)
        call("POST", "/logout", cookies=cookies, form={"csrf_token": csrf})

        names = [e["event"] for e in self.events()]
        self.assertEqual(names, [audit.SIGN_IN_FAILED, audit.SIGN_IN, audit.ACCESS_DENIED,
                                 audit.CSRF_FAILED, audit.SIGN_OUT])
        denied = self.events(audit.ACCESS_DENIED)[0]
        self.assertEqual((denied["user"], denied["request_id"]), ("sam.senior@onebuy.test", rid))
        self.assertEqual(denied["ip"], "127.0.0.1")
        text = audit.log_path().read_text()
        for secret in (self.password, "not it", token, csrf):
            self.assertNotIn(secret, text)  # never log passwords or tokens

    def test_log_lines_cant_be_forged(self):
        self.sign_in(email='x@y.test\n{"event": "sign_in"}', password="nope")
        self.assertEqual([e["event"] for e in self.events()], [audit.SIGN_IN_FAILED])

    # ----- 4. separation of duties (NCSC 5.5) -----

    def test_procurement_and_goods_in_cant_handle_their_own_requests(self):
        for person, step in (("Priya Procurement", "order"), ("Gus Goods-in", "receive")):
            rid = workflow.create_request(
                self.users[person], {"title": "Desk", "cost_centre": "X", "justification": "Y"},
                [{"line_type": "Hardware", "item_name": "Desk", "unit_price": "1500",
                  "quantity": "1"}])
            while True:
                _, approvals, _ = workflow.get_request(rid)
                current = workflow.current_approval(approvals)
                if current is None:
                    break
                workflow.decide(rid, current["approver_id"], "approved")
            if step == "receive":
                workflow.advance(rid, self.users["Priya Procurement"], po_number="PO-9")
            req = workflow.get_request(rid)[0]
            with db.get_conn() as conn:
                me = conn.execute("SELECT * FROM users WHERE id = ?",
                                  (self.users[person],)).fetchone()
            action = workflow.next_action(req)
            self.assertFalse(workflow.can_do(action, req, me))
            self.assertTrue(workflow.own_request_blocked(action, req, me))
            self.assertNotIn(rid, [r["id"] for r in workflow.waiting_for(me["id"])])
            with self.assertRaises(workflow.WorkflowError) as e:
                workflow.advance(rid, me["id"], po_number="PO-1")
            self.assertIn("separation of duties", str(e.exception))


if __name__ == "__main__":
    unittest.main()
