"""Real logins: passwords, sessions, the sign-in guard and CSRF protection.

These send real HTTP requests into the app (no browser or extra libraries),
so they test the same code path a browser uses.
"""
import asyncio
import os
import secrets
import tempfile
import unittest
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlencode

from app import audit, auth, config, db, notifier, workflow
from app.main import app


def call(method, path, cookies=None, form=None, headers=None):
    """Send one request into the app. Returns (status, headers dict, body text)."""
    body = urlencode(form or {}).encode()
    raw_headers = [(b"host", b"testserver")]
    if cookies:
        raw_headers.append((b"cookie", "; ".join(
            "{}={}".format(k, v) for k, v in cookies.items()).encode()))
    if form is not None:
        raw_headers.append((b"content-type", b"application/x-www-form-urlencoded"))
        raw_headers.append((b"content-length", str(len(body)).encode()))
    for k, v in (headers or {}).items():
        raw_headers.append((k.lower().encode(), v.encode()))
    path_only, _, query = path.partition("?")
    scope = {"type": "http", "http_version": "1.1", "method": method, "scheme": "http",
             "path": path_only, "raw_path": path_only.encode(), "query_string": query.encode(),
             "root_path": "", "headers": raw_headers, "server": ("testserver", 80),
             "client": ("127.0.0.1", 1234)}
    sent = {"done": False}
    out = {"status": None, "headers": [], "body": b""}

    async def receive():
        if not sent["done"]:
            sent["done"] = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == "http.response.start":
            out["status"] = message["status"]
            out["headers"] = message["headers"]
        elif message["type"] == "http.response.body":
            out["body"] += message.get("body", b"")

    asyncio.get_event_loop().run_until_complete(app(scope, receive, send))
    hdrs = {}
    for k, v in out["headers"]:
        hdrs.setdefault(k.decode().lower(), []).append(v.decode())
    return out["status"], hdrs, out["body"].decode("utf-8", "replace")


def set_cookies(headers):
    jar = {}
    for line in headers.get("set-cookie", []):
        c = SimpleCookie()
        c.load(line)
        for k, m in c.items():
            jar[k] = m.value
    return jar


class LoginTests(unittest.TestCase):

    def setUp(self):
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.db_path = Path(path)
        self.original_path, db.DB_PATH = db.DB_PATH, self.db_path
        self.original_log = notifier.LOG_PATH
        notifier.LOG_PATH = self.db_path.with_suffix(".log")
        self.original_demo = config.DEMO_MODE
        config.DEMO_MODE = False
        db.init_db()
        with db.get_conn() as conn:
            self.users = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM users")}
        self.password = secrets.token_urlsafe(18)  # a fresh test password each run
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

    def sign_in(self, email="sam.senior@onebuy.test", password=None, next_path="/"):
        status, headers, _ = call("GET", "/login")
        login_csrf = set_cookies(headers)[auth.LOGIN_CSRF_COOKIE]
        return call("POST", "/login", cookies={auth.LOGIN_CSRF_COOKIE: login_csrf},
                    form={"email": email, "password": password or self.password,
                          "next": next_path, "csrf_token": login_csrf})

    def session(self):
        status, headers, _ = self.sign_in()
        token = set_cookies(headers)[auth.SESSION_COOKIE]
        user, csrf = auth.get_session(token)
        return {auth.SESSION_COOKIE: token}, csrf

    # ----- passwords -----

    def test_password_is_hashed_not_stored(self):
        with db.get_conn() as conn:
            stored = conn.execute("SELECT password_hash FROM users WHERE id = ?",
                                  (self.users["Sam Senior"],)).fetchone()[0]
        self.assertNotIn(self.password, stored)
        self.assertTrue(stored.startswith("pbkdf2_sha256$600000$"))
        self.assertTrue(auth.verify_password(self.password, stored))
        self.assertFalse(auth.verify_password(self.password + "x", stored))
        # The same password hashes differently each time (random salt)
        self.assertNotEqual(auth.hash_password("same password!"), auth.hash_password("same password!"))

    def test_short_passwords_refused(self):
        with self.assertRaises(auth.AuthError):
            auth.set_password("sam.senior@onebuy.test", "short")

    def test_authenticate(self):
        sam = self.users["Sam Senior"]
        self.assertEqual(auth.authenticate("Sam.Senior@onebuy.test ", self.password), sam)
        self.assertIsNone(auth.authenticate("sam.senior@onebuy.test", "wrong password"))
        self.assertIsNone(auth.authenticate("nobody@onebuy.test", self.password))
        self.assertIsNone(auth.authenticate("alex.engineer@onebuy.test", ""))  # no password set

    def test_every_user_has_an_email(self):
        self.assertEqual(db.demo_email("Gus Goods-in"), "gus.goodsin@onebuy.test")
        self.assertTrue(all(u["email"] for u in db.list_users()))

    # ----- signing in and out -----

    def test_pages_need_sign_in(self):
        status, headers, _ = call("GET", "/requests/new")
        self.assertEqual(status, 303)
        self.assertEqual(headers["location"], ["/login?next=%2Frequests%2Fnew"])
        status, _, _ = call("GET", "/", cookies={auth.SESSION_COOKIE: "made-up-token"})
        self.assertEqual(status, 303)

    def test_sign_in_and_out(self):
        status, headers, _ = self.sign_in(next_path="/metrics")
        self.assertEqual((status, headers["location"]), (303, ["/metrics"]))
        cookie_line = [c for c in headers["set-cookie"] if c.startswith(auth.SESSION_COOKIE)][0]
        self.assertIn("HttpOnly", cookie_line)
        self.assertIn("SameSite=lax", cookie_line)
        token = set_cookies(headers)[auth.SESSION_COOKIE]
        status, _, body = call("GET", "/", cookies={auth.SESSION_COOKIE: token})
        self.assertEqual(status, 200)
        self.assertIn("Signed in as", body)
        self.assertIn("Sam Senior", body)
        _, csrf = auth.get_session(token)
        status, headers, _ = call("POST", "/logout", cookies={auth.SESSION_COOKIE: token},
                                  form={"csrf_token": csrf})
        self.assertEqual((status, headers["location"]), (303, ["/login"]))
        self.assertEqual(auth.get_session(token), (None, None))  # gone on the server too

    def test_wrong_password_shows_one_message(self):
        status, _, body = self.sign_in(password="not the password")
        self.assertEqual(status, 401)
        self.assertIn("email and password don", body)
        status, _, body2 = self.sign_in(email="nobody@onebuy.test")
        self.assertEqual(status, 401)
        self.assertIn("email and password don", body2)

    def test_sign_in_form_needs_its_token(self):
        status, _, _ = call("POST", "/login", form={"email": "sam.senior@onebuy.test",
                                                     "password": self.password})
        self.assertEqual(status, 403)

    def test_next_page_must_be_on_this_site(self):
        for bad in ("//evil.example/", "https://evil.example/", "/\\evil.example"):
            status, headers, _ = self.sign_in(next_path=bad)
            self.assertEqual(headers["location"], ["/"])

    def test_sessions_expire(self):
        cookies, _ = self.session()
        with db.get_conn() as conn:
            conn.execute("UPDATE sessions SET expires_at = '2000-01-01 00:00:00'")
        status, _, _ = call("GET", "/", cookies=cookies)
        self.assertEqual(status, 303)

    def test_changing_password_signs_out_everywhere(self):
        cookies, _ = self.session()
        auth.set_password("sam.senior@onebuy.test", secrets.token_urlsafe(18))
        self.assertEqual(call("GET", "/", cookies=cookies)[0], 303)

    # ----- CSRF: forms must carry the session's token -----

    def test_forms_without_the_token_are_refused(self):
        rid = workflow.create_request(self.users["Alex Engineer"],
                                      {"title": "T", "cost_centre": "X", "justification": "Y"},
                                      [{"line_type": "Hardware", "item_name": "A",
                                        "unit_price": "10", "quantity": "1"}])
        cookies, csrf = self.session()
        url = "/requests/{}/comment".format(rid)
        self.assertEqual(call("POST", url, cookies=cookies, form={"body": "Hi"})[0], 403)
        self.assertEqual(call("POST", url, cookies=cookies,
                              form={"body": "Hi", "csrf_token": "wrong"})[0], 403)
        self.assertEqual(call("POST", url, cookies=cookies,
                              form={"body": "Hi", "csrf_token": csrf})[0], 303)
        self.assertEqual(call("POST", url, cookies=cookies, form={"body": "Hi again"},
                              headers={"X-CSRF-Token": csrf})[0], 303)  # htmx sends a header
        comments = [e for e in workflow.get_request(rid)[2] if e["action"] == workflow.COMMENT]
        self.assertEqual(len(comments), 2)
        self.assertEqual(comments[0]["user_id"], self.users["Sam Senior"])  # who's signed in

    # ----- demo mode -----

    def test_demo_features_off_by_default(self):
        cookies, csrf = self.session()
        self.assertEqual(call("POST", "/setup/reset", cookies=cookies,
                              form={"csrf_token": csrf})[0], 404)
        status, headers, body = call("GET", "/login")
        self.assertNotIn("Demo mode: sign in as", body)
        login_csrf = set_cookies(headers)[auth.LOGIN_CSRF_COOKIE]
        self.assertEqual(call("POST", "/login/demo", cookies={auth.LOGIN_CSRF_COOKIE: login_csrf},
                              form={"user_id": "1", "csrf_token": login_csrf})[0], 404)

    def test_demo_mode_quick_sign_in(self):
        config.DEMO_MODE = True
        status, headers, body = call("GET", "/login")
        self.assertIn("Demo mode: sign in as", body)
        login_csrf = set_cookies(headers)[auth.LOGIN_CSRF_COOKIE]
        status, headers, _ = call("POST", "/login/demo",
                                  cookies={auth.LOGIN_CSRF_COOKIE: login_csrf},
                                  form={"user_id": str(self.users["Dana Deputy"]),
                                        "csrf_token": login_csrf})
        self.assertEqual(status, 303)
        user, _ = auth.get_session(set_cookies(headers)[auth.SESSION_COOKIE])
        self.assertEqual(user["name"], "Dana Deputy")


if __name__ == "__main__":
    unittest.main()
