"""Signing out after IDLE_MINUTES (30) with no activity."""
import os
import secrets
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from app import audit, auth, config, db, notifier
from tests.test_login import call, set_cookies


def minutes_ago(n):
    return (datetime.utcnow() - timedelta(minutes=n)).strftime("%Y-%m-%d %H:%M:%S")


class IdleTimeoutTests(unittest.TestCase):

    def setUp(self):
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.db_path = Path(path)
        self.original_path, db.DB_PATH = db.DB_PATH, self.db_path
        self.original_log = notifier.LOG_PATH
        notifier.LOG_PATH = self.db_path.with_suffix(".log")
        db.init_db()
        with db.get_conn() as conn:
            self.sam = conn.execute("SELECT id FROM users WHERE name = 'Sam Senior'").fetchone()[0]
        self.token = auth.start_session(self.sam)
        self.cookies = {auth.SESSION_COOKIE: self.token}

    def tearDown(self):
        if audit.log_path().exists():
            audit.log_path().unlink()
        db.DB_PATH = self.original_path
        if notifier.LOG_PATH.exists():
            notifier.LOG_PATH.unlink()
        notifier.LOG_PATH = self.original_log
        self.db_path.unlink()

    def last_seen(self, when):
        with db.get_conn() as conn:
            conn.execute("UPDATE sessions SET last_seen_at = ?", (when,))

    def test_signed_out_after_30_minutes_without_activity(self):
        self.assertEqual(config.IDLE_MINUTES, 30)
        self.last_seen(minutes_ago(31))
        status, headers, _ = call("GET", "/requests/new", cookies=self.cookies)
        self.assertEqual(status, 303)
        self.assertEqual(headers["location"], ["/login?next=%2Frequests%2Fnew&idle=1"])
        self.assertEqual(auth.get_session(self.token), (None, None))  # gone on the server
        event = audit.read_events()[-1]
        self.assertEqual((event["event"], event["user_id"]), (audit.SIGNED_OUT_IDLE, self.sam))

    def test_sign_in_page_explains_why(self):
        _, _, body = call("GET", "/login?idle=1")
        self.assertIn("signed out after 30 minutes without any activity", body)
        self.assertNotIn("signed out after", call("GET", "/login")[2])

    def test_activity_keeps_you_signed_in(self):
        self.last_seen(minutes_ago(29))
        self.assertEqual(call("GET", "/", cookies=self.cookies)[0], 200)
        with db.get_conn() as conn:
            seen = conn.execute("SELECT last_seen_at FROM sessions").fetchone()[0]
        self.assertGreater(seen, minutes_ago(1))  # the clock restarted
        self.assertEqual(call("GET", "/", cookies=self.cookies)[0], 200)

    def test_the_8_hour_limit_still_applies_when_active(self):
        with db.get_conn() as conn:
            conn.execute("UPDATE sessions SET expires_at = ?", (minutes_ago(1),))
        status, headers, _ = call("GET", "/", cookies=self.cookies)
        self.assertEqual((status, headers["location"]), (303, ["/login"]))

    def test_live_updates_load_the_sign_in_page(self):
        self.last_seen(minutes_ago(45))
        status, headers, body = call("POST", "/requests/preview", cookies=self.cookies,
                                     form={"unit_price": "10"},
                                     headers={"HX-Request": "true", "X-CSRF-Token": "any",
                                              "HX-Current-URL": "http://testserver/requests/new"})
        self.assertEqual(status, 200)
        self.assertEqual(headers["hx-redirect"], ["/login?next=%2Frequests%2Fnew&idle=1"])
        self.assertEqual(body, "")

    def test_live_update_cant_redirect_to_another_site(self):
        self.last_seen(minutes_ago(45))
        _, headers, _ = call("POST", "/requests/preview", cookies=self.cookies,
                             form={"unit_price": "10"},
                             headers={"HX-Request": "true", "X-CSRF-Token": "any",
                                      "HX-Current-URL": "https://evil.example//evil.example/x"})
        self.assertEqual(headers["hx-redirect"], ["/login?idle=1"])

    def test_signing_in_again_starts_a_fresh_clock(self):
        password = secrets.token_urlsafe(18)
        auth.set_password("sam.senior@onebuy.test", password)
        _, headers, _ = call("GET", "/login")
        login_csrf = set_cookies(headers)[auth.LOGIN_CSRF_COOKIE]
        _, headers, _ = call("POST", "/login", cookies={auth.LOGIN_CSRF_COOKIE: login_csrf},
                             form={"email": "sam.senior@onebuy.test", "password": password,
                                   "next": "/", "csrf_token": login_csrf})
        token = set_cookies(headers)[auth.SESSION_COOKIE]
        self.assertEqual(call("GET", "/", cookies={auth.SESSION_COOKIE: token})[0], 200)


if __name__ == "__main__":
    unittest.main()
