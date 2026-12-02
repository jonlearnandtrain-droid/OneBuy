"""OneBuy web app: the pages and buttons live here."""
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

import secrets

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import attachments, audit, auth, config, db, fraud, metrics, notifier, sample_data, workflow

BASE_DIR = Path(__file__).resolve().parent


# ---------- sign-in guard: runs before every page and form ----------

class SignInNeeded(Exception):
    def __init__(self, next_path, idle=False):
        self.next_path = next_path
        self.idle = idle  # signed out after IDLE_MINUTES with no activity


# Pages you can open without signing in
PUBLIC_PATHS = {"/login", "/login/demo"}


async def guard(request: Request):
    """Every page needs a signed-in user, and every form (POST) must carry
    the session's CSRF token, so another website can't submit it for you."""
    user, csrf, reason = auth.check_session(request.cookies.get(auth.SESSION_COOKIE))
    if reason == auth.IDLE:
        audit.log(audit.SIGNED_OUT_IDLE, request, user, minutes=config.IDLE_MINUTES)
        user = None
    request.state.user, request.state.csrf = user, csrf
    if request.url.path in PUBLIC_PATHS:
        return
    if request.state.user is None:
        raise SignInNeeded(request.url.path if request.method == "GET" else "/",
                           idle=reason == auth.IDLE)
    if request.method == "POST":
        given = request.headers.get("x-csrf-token")
        if not given:
            given = (await request.form()).get("csrf_token")
        if not auth.tokens_match(request.state.csrf, given):
            audit.log(audit.CSRF_FAILED, request, request.state.user)
            raise HTTPException(status_code=403, detail="This form has expired. "
                                "Please go back, refresh the page and try again.")


# The built-in API pages (/docs, /redoc, /openapi.json) are switched off:
# they listed every route to anyone, signed in or not (NCSC 2.2).
app = FastAPI(title="OneBuy", dependencies=[Depends(guard)],
              docs_url=None, redoc_url=None, openapi_url=None)
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
# Tailwind, htmx and the Inter font are served from here, not public CDNs
# (NCSC 3.4). Versions and checksums are in static/VENDORED.md.
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

# Only load scripts, styles, fonts and images from this app; never be shown
# inside another site. 'unsafe-inline' is still needed for the small scripts
# and styles in the templates and for Tailwind (see SECURITY.md).
CONTENT_SECURITY_POLICY = "; ".join([
    "default-src 'self'", "script-src 'self' 'unsafe-inline'",
    "style-src 'self' 'unsafe-inline'", "img-src 'self' data:", "font-src 'self'",
    "connect-src 'self'", "object-src 'none'", "base-uri 'self'",
    "form-action 'self'", "frame-ancestors 'none'",
])


class SecurityHeaders:
    """Security headers on every response (NCSC 2.2). A plain ASGI
    middleware, so it never touches the page itself."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        # Read the path now: routing into /static changes scope["path"] later
        is_static = scope["path"].startswith("/static/")

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", [])
                           if k.lower() != b"cache-control" or is_static]
                extra = {
                    "content-security-policy": CONTENT_SECURITY_POLICY,
                    "x-frame-options": "DENY",                 # no clickjacking
                    "x-content-type-options": "nosniff",
                    "referrer-policy": "same-origin",          # don't leak addresses to other sites
                    "permissions-policy": "camera=(), microphone=(), geolocation=()",
                    "cross-origin-opener-policy": "same-origin",
                }
                if scope.get("scheme") == "https":
                    extra["strict-transport-security"] = "max-age=31536000"
                if not is_static:
                    extra["cache-control"] = "no-store"        # don't keep copies of pages (NCSC 5.8)
                headers += [(k.encode(), v.encode()) for k, v in extra.items()]
                message = dict(message, headers=headers)
            await send(message)

        await self.app(scope, receive, send_with_headers)


app.add_middleware(SecurityHeaders)


@app.exception_handler(SignInNeeded)
async def sign_in_needed(request: Request, exc: SignInNeeded):
    query = {}
    next_path = exc.next_path
    if request.headers.get("hx-request") and request.headers.get("hx-current-url"):
        # A live update: come back to the page it was on (only pages on this app)
        current = urlsplit(request.headers["hx-current-url"])
        next_path = auth.safe_next(current.path + ("?" + current.query if current.query else ""))
    if next_path != "/":
        query["next"] = next_path
    if exc.idle:
        query["idle"] = "1"
    target = "/login" + ("?" + urlencode(query) if query else "")
    if request.headers.get("hx-request"):
        # A live update (htmx): load the whole sign-in page, not just a panel
        return Response(status_code=200, headers={"HX-Redirect": target})
    response = RedirectResponse(target, status_code=303)
    response.delete_cookie(auth.SESSION_COOKIE)
    return response

THEME_COOKIE = "onebuy_theme"  # R12: which look to use (demo setting)
THEMES = {"modern": "Modern (navy and blue)", "minimal": "Minimal (light, Apple-inspired)"}
MODE_COOKIE = "onebuy_mode"  # dark mode: follow the computer, or always light/dark
MODES = {"auto": "Automatic", "light": "Light", "dark": "Dark"}


# ---------- display helpers ----------

def money(pounds):
    """Format a limit in pounds, e.g. £20,000 or 'No limit'."""
    return "No limit" if pounds is None else "£{:,}".format(pounds)


def pence(amount):
    """Format pence as pounds, e.g. 75000000 -> £750,000.00."""
    return "£{:,.2f}".format(amount / 100)


STATUS_COLOURS = {
    workflow.REJECTED: "bg-rose-100 text-rose-800",
    workflow.WITHDRAWN: "bg-slate-200 text-slate-700",
    workflow.RETURNED: "bg-orange-100 text-orange-800",
    workflow.DELIVERED: "bg-emerald-100 text-emerald-800",
    workflow.BOUGHT: "bg-emerald-100 text-emerald-800",
    workflow.APPROVED_SELF_PURCHASE: "bg-sky-100 text-sky-800",
    workflow.AWAITING_ORDER: "bg-sky-100 text-sky-800",
    workflow.ORDERED: "bg-sky-100 text-sky-800",
    workflow.RECEIVED_AT_OFFICE: "bg-sky-100 text-sky-800",
}


def status_colour(status):
    return STATUS_COLOURS.get(status, "bg-amber-100 text-amber-800")


def when(text):
    """Friendly date and time (Apple principle: craft).

    '2026-11-27 17:00:00' -> 'Today, 5:00pm', 'Yesterday, 5:00pm',
    '27 Nov, 5:00pm', or '27 Nov 2025' for other years. Times are stored in
    UTC, which matches UK time in winter (an hour out in summer for now).
    """
    if not text:
        return ""
    try:
        dt = datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return text
    now = datetime.utcnow()
    clock = dt.strftime("%I:%M%p").lstrip("0").lower()
    if dt.date() == now.date():
        return "Today, " + clock
    if dt.date() == (now - timedelta(days=1)).date():
        return "Yesterday, " + clock
    if dt.year == now.year:
        return "{} {}, {}".format(dt.day, dt.strftime("%b"), clock)
    return "{} {} {}".format(dt.day, dt.strftime("%b"), dt.year)


def day(text):
    """'2026-12-10' -> 'Thu 10 Dec 2026'."""
    try:
        dt = datetime.strptime(text, "%Y-%m-%d")
    except (TypeError, ValueError):
        return text or ""
    return "{} {} {}".format(dt.strftime("%a"), dt.day, dt.strftime("%b %Y"))


templates.env.filters["when"] = when
templates.env.filters["day"] = day
templates.env.filters["money"] = money
templates.env.filters["pence"] = pence
templates.env.filters["status_colour"] = status_colour
templates.env.globals["vat_rate"] = config.VAT_RATE  # R10: shown on every page that needs it
templates.env.globals["upload"] = {  # R7: shown next to the file box
    "accept": ",".join(attachments.ALLOWED), "types": attachments.ALLOWED_TEXT,
    "max_mb": config.MAX_ATTACHMENT_MB, "max_files": config.MAX_ATTACHMENTS}
templates.env.filters["filesize"] = attachments.size_text


# ---------- who am I ----------

def current_user(request: Request):
    """The signed-in user (the guard has already made sure there is one)."""
    return request.state.user


def render(request: Request, template, context=None, status_code=200):
    """Render a page, adding the signed-in user and counts for the top bar."""
    me = getattr(request.state, "user", None)
    unread, flag_count = 0, None
    if me is not None:
        with db.get_conn() as conn:
            unread = conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE to_user_id = ? AND read = 0",
                (me["id"],)).fetchone()[0]
            flag_count = (fraud.flag_count(conn, me["id"])
                          if fraud.can_see_flags(me) else None)  # R14: only for the alert roles
    theme = request.cookies.get(THEME_COOKIE)
    mode = request.cookies.get(MODE_COOKIE)
    ctx = {"request": request, "users": db.list_users(), "me": me, "unread": unread,
           "csrf_token": getattr(request.state, "csrf", None), "demo_mode": config.DEMO_MODE,
           "can_see_metrics": workflow.sees_everything(me),
           "theme": theme if theme in THEMES else "modern",
           "mode": mode if mode in MODES else "auto",
           "flag_count": flag_count}
    ctx.update(context or {})
    return templates.TemplateResponse(template, ctx, status_code=status_code)


def back_to(request: Request, default="/"):
    """Where to send the user after a form post: the page they came from."""
    referer = request.headers.get("referer", "")
    base = str(request.base_url)
    return referer if referer.startswith(base) else default


# ---------- pages ----------

@app.on_event("startup")
def startup():
    db.init_db()


# ---------- sign in and out ----------

def _signed_in(request: Request, user_id, next_path):
    """Start a session and set its cookie (a fresh token every sign-in)."""
    auth.end_session(request.cookies.get(auth.SESSION_COOKIE))  # drop any old one
    response = RedirectResponse(auth.safe_next(next_path), status_code=303)
    response.set_cookie(auth.SESSION_COOKIE, auth.start_session(user_id),
                        max_age=config.SESSION_HOURS * 3600, httponly=True,
                        samesite="lax", secure=request.url.scheme == "https")
    response.delete_cookie(auth.LOGIN_CSRF_COOKIE)
    return response


def login_page(request: Request, error="", email="", next_path="/", status_code=200,
               idle=False):
    token = request.cookies.get(auth.LOGIN_CSRF_COOKIE) or secrets.token_urlsafe(32)
    response = render(request, "login.html", {
        "error": error, "email": email, "next": auth.safe_next(next_path),
        "login_csrf": token,
        "demo_users": db.list_users() if config.DEMO_MODE else [],
        "password_min": config.PASSWORD_MIN_LENGTH,
        "idle_minutes": config.IDLE_MINUTES if idle and not error else None,
        "idle_setting": config.IDLE_MINUTES,
    }, status_code=status_code)
    response.set_cookie(auth.LOGIN_CSRF_COOKIE, token, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https")
    return response


@app.get("/login")
def login_form(request: Request, next: str = "/", switch: str = "", idle: str = ""):
    if request.state.user is not None and not switch:
        return RedirectResponse(auth.safe_next(next), status_code=303)
    return login_page(request, next_path=next, idle=bool(idle))


def _check_login_csrf(request: Request, given):
    if not auth.tokens_match(request.cookies.get(auth.LOGIN_CSRF_COOKIE), given):
        audit.log(audit.CSRF_FAILED, request, form="sign in")
        raise HTTPException(status_code=403, detail="This sign-in form has expired. "
                            "Please go back, refresh the page and try again.")


@app.post("/login")
def login(request: Request, email: str = Form(""), password: str = Form(""),
          next: str = Form("/"), csrf_token: str = Form("")):
    _check_login_csrf(request, csrf_token)
    attempted = (email or "").strip().lower()
    if auth.is_locked(email):
        audit.log(audit.SIGN_IN_LOCKED, request, email=attempted)
        return login_page(request, "Too many attempts. For your security, signing in with "
                          "this email is paused for {} minutes.".format(config.LOCKOUT_MINUTES),
                          email, next, status_code=429)
    user_id = auth.authenticate(email, password)
    if user_id is None:
        auth.record_failure(email)
        audit.log(audit.SIGN_IN_FAILED, request, email=attempted)
        return login_page(request, "That email and password don't match. Please try again.",
                          email, next, status_code=401)
    auth.clear_failures(email)
    audit.log(audit.SIGN_IN, request, email=attempted, user_id=user_id)
    return _signed_in(request, user_id, next)


@app.post("/login/demo")
def demo_login(request: Request, user_id: int = Form(...), next: str = Form("/"),
               csrf_token: str = Form("")):
    """Demo mode only: one-click sign in as any demo user (for the playback)."""
    if not config.DEMO_MODE:
        raise HTTPException(status_code=404)
    _check_login_csrf(request, csrf_token)
    if user_id not in {u["id"] for u in db.list_users()}:
        raise HTTPException(status_code=404)
    audit.log(audit.SIGN_IN_DEMO, request, user_id=user_id)
    return _signed_in(request, user_id, next)


@app.post("/logout")
def logout(request: Request):
    audit.log(audit.SIGN_OUT, request, current_user(request))
    auth.end_session(request.cookies.get(auth.SESSION_COOKIE))
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(auth.SESSION_COOKIE)
    return response


@app.get("/")
def home(request: Request):
    me = current_user(request)
    filters = workflow.clean_filters(request.query_params)
    sees_all = workflow.sees_everything(me)

    def others(rows):
        """The second list: everything for oversight roles; otherwise the
        requests shared with this person (not their own, which are above)."""
        return list(rows) if sees_all else [r for r in rows if r["requester_id"] != me["id"]]

    return render(request, "home.html", {
        "waiting": workflow.waiting_for(me["id"]),
        "mine": workflow.list_requests(requester_id=me["id"], filters=filters),
        "all_requests": others(workflow.list_requests(filters=filters, viewer=me)),
        "sees_all": sees_all,
        # Search and filters (apply to My requests and the second list)
        "filters": filters,
        "filter_query": urlencode(filters),
        "mine_total": len(workflow.list_requests(requester_id=me["id"])) if filters else None,
        "all_total": len(others(workflow.list_requests(viewer=me))) if filters else None,
        "cost_centres": workflow.cost_centres(viewer=me),
        "statuses": workflow.ALL_STATUSES,
    })


LINE_FIELDS = ["line_type", "item_name", "sku", "description", "unit_price", "quantity"]
BLANK_LINE = {"line_type": "Hardware", "quantity": "1"}


def new_form(request: Request, header=None, lines=None, error=None, status_code=200,
             edit_req=None):
    """The request form: blank for a new request, or filled in to edit (R3)."""
    return render(request, "new.html", {
        "form": header or {},
        "lines": lines or [dict(BLANK_LINE)],
        "line_types": config.LINE_TYPES,
        "error": error,
        "edit_req": edit_req,
    }, status_code=status_code)


def _pounds_text(pence_amount):
    return "{:.2f}".format(pence_amount / 100)


def _edit_context(req, approvals):
    """What the edit form needs: the request, why it came back, and its files."""
    return {"req": req,
            "returned": next((a for a in approvals if a["decision"] == "returned"), None),
            "attachments": attachments.list_quotes(req["id"])}


async def files_from_form(form, field="quotes"):
    """R7: the uploaded files as (filename, bytes). Reads one byte over the
    limit at most, so a huge file is rejected without loading all of it."""
    files = []
    for f in form.getlist(field):
        if hasattr(f, "read"):
            files.append((f.filename or "", await f.read(attachments.max_bytes() + 1)))
    return files


def check_can_view(request: Request, request_id: int):
    """Need to know: a request you can't see is 'Not found', so you can't even
    tell whether it exists (e.g. by changing the number in the address)."""
    if not workflow.can_view(request_id, current_user(request)):
        audit.log(audit.ACCESS_DENIED, request, current_user(request), request_id=request_id)
        raise HTTPException(status_code=404, detail="Request not found")


@app.get("/requests/{request_id}/edit")
def edit_request_form(request: Request, request_id: int):
    check_can_view(request, request_id)
    req, approvals, _events = workflow.get_request(request_id)
    if req is None:
        raise HTTPException(status_code=404, detail="Request not found")
    if req["requester_id"] != current_user(request)["id"] or req["status"] != workflow.RETURNED:
        return RedirectResponse("/requests/{}?error={}".format(
            request_id, quote("Only the requester can edit a request that's been sent back")),
            status_code=303)
    header = {k: req[k] for k in ("title", "cost_centre", "justification")}
    lines = [{"line_type": l["line_type"], "item_name": l["item_name"], "sku": l["sku"],
              "description": l["description"],
              "unit_price": _pounds_text(l["unit_price_pence"]),
              "quantity": str(l["quantity"])}
             for l in workflow.get_lines(request_id)]
    return new_form(request, header, lines, edit_req=_edit_context(req, approvals))


@app.post("/requests/{request_id}/resubmit")
async def resubmit_request(request: Request, request_id: int):
    check_can_view(request, request_id)
    form = await request.form()
    header = {k: form.get(k, "") for k in ("title", "cost_centre", "justification")}
    lines = lines_from_form(form)
    remove_ids = [int(i) for i in form.getlist("remove_attachment") if str(i).isdigit()]
    try:
        workflow.resubmit(request_id, current_user(request)["id"], header, lines,
                          await files_from_form(form), remove_ids)
    except (workflow.ValidationError, workflow.WorkflowError) as e:
        req, approvals, _ = workflow.get_request(request_id)
        return new_form(request, header, lines, str(e), status_code=400,
                        edit_req=_edit_context(req, approvals))
    return RedirectResponse("/requests/{}?done=resubmitted".format(request_id), status_code=303)


@app.get("/requests/new")
def new_request_form(request: Request):
    return new_form(request)


def lines_from_form(form):
    """Each line's fields arrive as lists in the same order, e.g. item_name=[a, b]."""
    columns = {f: form.getlist(f) for f in LINE_FIELDS}
    count = max(len(v) for v in columns.values())
    return [{f: (columns[f][i] if i < len(columns[f]) else "") for f in LINE_FIELDS}
            for i in range(count)]


@app.post("/requests/preview")
async def preview_route(request: Request):
    """R4: the approval route panel, refreshed by htmx as the form is typed."""
    form = await request.form()
    preview = workflow.preview_route(current_user(request)["id"], lines_from_form(form))
    return templates.TemplateResponse(
        "partials/route_preview.html",
        {"request": request, "p": preview,
         "threshold": config.SELF_PURCHASE_THRESHOLD})


@app.post("/requests")
async def create_request(request: Request):
    form = await request.form()
    header = {k: form.get(k, "") for k in ("title", "cost_centre", "justification")}
    lines = lines_from_form(form)
    try:
        request_id = workflow.create_request(current_user(request)["id"], header, lines,
                                             await files_from_form(form))
    except (workflow.ValidationError, workflow.WorkflowError) as e:
        return new_form(request, header, lines, str(e), status_code=400)
    return RedirectResponse("/requests/{}?done=raised".format(request_id), status_code=303)


def done_message(done, req, current_step, action):
    """What just happened and who's next (Apple principle: clear feedback).
    Only known keys are used, so nothing from the URL is shown as-is."""
    nxt = ("{} ({}) has been asked to approve it.".format(
        current_step["approver_name"], workflow.STEP_LABELS[current_step["step_type"]].lower())
        if current_step else "")
    if done == "raised":
        return "{} raised. {}".format(req["reference"], nxt)
    if done == "resubmitted":
        return "Changes sent. {}".format(nxt)
    if done == "approved":
        if current_step:
            return "Approved. Next: {} ({}).".format(
                current_step["approver_name"], workflow.STEP_LABELS[current_step["step_type"]].lower())
        if req["status"] == workflow.AWAITING_ORDER:
            return "Approved. That was the last approval, so procurement has been asked to order it."
        return "Approved. That was the last approval, so {} can now buy it.".format(req["requester_name"])
    if done == "rejected":
        return "Rejected. {} has been told why.".format(req["requester_name"])
    if done == "commented":
        return "Comment posted. Everyone involved has been notified."
    if done == "withdrawn":
        return "Withdrawn. Anyone who had approved it, or was about to, has been told."
    if done == "returned":
        return "Sent back to {} for changes.".format(req["requester_name"])
    if done == "updated":
        text = "Done. This request is now \u201c{}\u201d.".format(req["status"])
        if action:
            who = req["requester_name"] if action["actor"] == workflow.REQUESTER else action["actor"]
            text += " Next: {} ({}).".format(action["label"].lower(), who)
        return text
    return ""


@app.get("/requests/{request_id}")
def request_detail(request: Request, request_id: int, error: str = "", done: str = ""):
    check_can_view(request, request_id)
    req, approvals, events = workflow.get_request(request_id)
    if req is None:
        raise HTTPException(status_code=404, detail="Request not found")
    action = workflow.next_action(req)
    me = current_user(request)
    with db.get_conn() as conn:  # R14: never shown to the requester
        flags = fraud.flags_for(conn, request_id) if fraud.can_see_flags(me, req) else []
    if not workflow.sees_everything(me):  # need to know: no references to other requests
        flags = [dict(f, reason=fraud.without_references(f["reason"])) for f in flags]
    return render(request, "request.html", {
        "flags": flags,
        "rule_labels": fraud.RULE_LABELS,
        "lines": workflow.get_lines(request_id),
        "attachments": attachments.list_for(request_id),
        "kind_labels": attachments.KIND_LABELS,
        "action": action,
        "can_act": workflow.can_do(action, req, current_user(request)),
        "own_blocked": workflow.own_request_blocked(action, req, me),
        "can_withdraw": workflow.can_withdraw(req, me),
        "req": req,
        "approvals": approvals,
        "events": [e for e in events if e["action"] != workflow.COMMENT],
        "comments": [e for e in events if e["action"] == workflow.COMMENT],
        "max_comment": workflow.MAX_COMMENT,
        "step_labels": workflow.STEP_LABELS,
        "current_step": workflow.current_approval(approvals),
        "error": error,
        "done_message": done_message(done, req, workflow.current_approval(approvals), action),
    })


@app.post("/requests/{request_id}/decide")
def decide(request: Request, request_id: int,
           decision: str = Form(...), comment: str = Form("")):
    check_can_view(request, request_id)
    url = "/requests/{}".format(request_id)
    try:
        workflow.decide(request_id, current_user(request)["id"], decision, comment)
    except workflow.WorkflowError as e:
        return RedirectResponse(url + "?error=" + quote(str(e)), status_code=303)
    return RedirectResponse(url + "?done=" + decision, status_code=303)


@app.post("/requests/{request_id}/comment")
def comment(request: Request, request_id: int, body: str = Form("")):
    check_can_view(request, request_id)
    url = "/requests/{}".format(request_id)
    try:
        workflow.add_comment(request_id, current_user(request)["id"], body)
    except workflow.WorkflowError as e:
        return RedirectResponse(url + "?error=" + quote(str(e)) + "#comments", status_code=303)
    return RedirectResponse(url + "?done=commented#comments", status_code=303)


@app.post("/requests/{request_id}/withdraw")
def withdraw(request: Request, request_id: int, reason: str = Form("")):
    check_can_view(request, request_id)
    url = "/requests/{}".format(request_id)
    try:
        workflow.withdraw(request_id, current_user(request)["id"], reason)
    except workflow.WorkflowError as e:
        return RedirectResponse(url + "?error=" + quote(str(e)), status_code=303)
    return RedirectResponse(url + "?done=withdrawn", status_code=303)


@app.post("/requests/{request_id}/advance")
async def advance(request: Request, request_id: int):
    check_can_view(request, request_id)
    form = await request.form()
    url = "/requests/{}".format(request_id)
    try:
        workflow.advance(request_id, current_user(request)["id"], form.get("note", ""),
                         form.get("po_number", ""), form.get("supplier_name", ""),
                         form.get("expected_delivery", ""),
                         await files_from_form(form, "files"))
    except workflow.WorkflowError as e:
        return RedirectResponse(url + "?error=" + quote(str(e)), status_code=303)
    return RedirectResponse(url + "?done=updated", status_code=303)


@app.get("/attachments/{attachment_id}")
def download_attachment(request: Request, attachment_id: int):
    """R7: download an attached file. Always sent as a download (never shown
    as a web page), with its original name. Only for people who can see
    the request it belongs to."""
    row, path, content_type = attachments.get(attachment_id)
    if row is None:
        raise HTTPException(status_code=404, detail="File not found")
    if not workflow.can_view(row["request_id"], current_user(request)):
        audit.log(audit.ACCESS_DENIED, request, current_user(request),
                  attachment_id=attachment_id)
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path, media_type=content_type, filename=row["original_name"],
                        headers={"X-Content-Type-Options": "nosniff"})


@app.get("/export.csv")
def export_csv(request: Request, scope: str = "mine"):
    """Download requests as CSV: scope=mine (default) or scope=all, with the
    same search and filters as the home page."""
    me = current_user(request)
    if scope == "all" and not workflow.sees_everything(me):
        audit.log(audit.ACCESS_DENIED, request, me, what="all requests CSV")
        raise HTTPException(status_code=404)  # need to know
    requester_id = None if scope == "all" else me["id"]
    # The BOM (﻿) makes Excel show £ signs correctly
    body = "﻿" + workflow.export_csv(requester_id, workflow.clean_filters(request.query_params),
                                          viewer=me)
    filename = "onebuy-{}-requests.csv".format("all" if requester_id is None else "my")
    return Response(
        content=body.encode("utf-8"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="{}"'.format(filename)},
    )


@app.get("/metrics")
def metrics_page(request: Request):
    """R13: what's being bought. Oversight roles only (need to know)."""
    if not workflow.sees_everything(current_user(request)):
        audit.log(audit.ACCESS_DENIED, request, current_user(request), what="metrics")
        raise HTTPException(status_code=404)
    return render(request, "metrics.html", {"m": metrics.summary(),
                                            "days_text": metrics.days_text})


@app.get("/flags")
def flags_page(request: Request):
    """R14: every flagged request, for the Deputy Directors."""
    me = current_user(request)
    if not fraud.can_see_flags(me):
        raise HTTPException(status_code=403, detail="Only Deputy Directors can see this page")
    with db.get_conn() as conn:
        flagged = fraud.flagged_requests(conn, me["id"])
    return render(request, "flags.html", {"flagged": flagged, "rule_labels": fraud.RULE_LABELS,
                                          "alert_roles": config.FRAUD_ALERT_ROLES})


@app.get("/notifications")
def notifications_page(request: Request):
    me = current_user(request)
    with db.get_conn() as conn:
        rows = conn.execute(
            """SELECT * FROM notifications WHERE to_user_id = ?
               ORDER BY id DESC""", (me["id"],)).fetchall()
    response = render(request, "notifications.html", {"notifications": rows})
    with db.get_conn() as conn:  # mark as read after showing them
        conn.execute("UPDATE notifications SET read = 1 WHERE to_user_id = ?",
                     (me["id"],))
    return response


@app.get("/setup")
def setup_page(request: Request):
    return render(request, "setup.html", {
        "business_limits": config.BUSINESS_LIMITS,
        "finance_limits": config.FINANCE_LIMITS,
        "threshold": config.SELF_PURCHASE_THRESHOLD,
        "themes": THEMES,
        "modes": MODES,
    })


@app.post("/setup/theme")
def set_theme(request: Request, theme: str = Form(...)):
    """R12: switch between the looks (saved in a cookie for this browser)."""
    response = RedirectResponse(back_to(request, "/setup"), status_code=303)
    if theme in THEMES:
        response.set_cookie(THEME_COOKIE, theme, samesite="lax", max_age=60 * 60 * 24 * 365)
    return response


@app.post("/setup/mode")
def set_mode(request: Request, mode: str = Form(...)):
    """Dark mode: Automatic (follow the computer), Light or Dark, for this browser."""
    response = RedirectResponse(back_to(request, "/setup"), status_code=303)
    if mode in MODES:
        response.set_cookie(MODE_COOKIE, mode, samesite="lax", max_age=60 * 60 * 24 * 365)
    return response


@app.post("/setup/reset")
def reset_demo(request: Request):
    """Demo only: wipe all requests so the demo starts from a clean slate."""
    if not config.DEMO_MODE:
        raise HTTPException(status_code=404)
    db.reset_demo_data()
    notifier.LOG_PATH.write_text("", encoding="utf-8")
    response = RedirectResponse("/", status_code=303)
    return response


@app.post("/setup/sample")
def load_sample(request: Request):
    """Demo only: replace all requests with a realistic sample set."""
    if not config.DEMO_MODE:
        raise HTTPException(status_code=404)
    sample_data.load_sample_data()
    response = RedirectResponse("/", status_code=303)
    return response


@app.get("/health")
def health():
    """Quick check that the app is running."""
    return {"status": "ok"}
