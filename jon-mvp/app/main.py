"""OneBuy web app: the pages and buttons live here."""
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app import config, db, workflow

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="OneBuy")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


# ---------- display helpers ----------

def money(pounds):
    """Format a limit in pounds, e.g. £20,000 or 'No limit'."""
    return "No limit" if pounds is None else "£{:,}".format(pounds)


def pence(amount):
    """Format pence as pounds, e.g. 75000000 -> £750,000.00."""
    return "£{:,.2f}".format(amount / 100)


STATUS_COLOURS = {
    workflow.REJECTED: "bg-rose-100 text-rose-800",
    workflow.DELIVERED: "bg-emerald-100 text-emerald-800",
    workflow.BOUGHT: "bg-emerald-100 text-emerald-800",
    workflow.APPROVED_SELF_PURCHASE: "bg-sky-100 text-sky-800",
    workflow.AWAITING_ORDER: "bg-sky-100 text-sky-800",
    workflow.ORDERED: "bg-sky-100 text-sky-800",
    workflow.RECEIVED_AT_OFFICE: "bg-sky-100 text-sky-800",
}


def status_colour(status):
    return STATUS_COLOURS.get(status, "bg-amber-100 text-amber-800")


templates.env.filters["money"] = money
templates.env.filters["pence"] = pence
templates.env.filters["status_colour"] = status_colour


def current_user_id():
    """Temporary: everyone is Alex Engineer until the 'who am I' dropdown (step 5)."""
    with db.get_conn() as conn:
        return conn.execute(
            "SELECT id FROM users WHERE name = 'Alex Engineer'"
        ).fetchone()["id"]


# ---------- pages ----------

@app.on_event("startup")
def startup():
    db.init_db()


@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(
        "home.html", {"request": request, "requests": workflow.list_requests()}
    )


@app.get("/requests/new")
def new_request_form(request: Request):
    return templates.TemplateResponse(
        "new.html", {"request": request, "form": {}, "error": None}
    )


@app.post("/requests")
async def create_request(request: Request):
    form = dict(await request.form())
    try:
        request_id = workflow.create_request(current_user_id(), form)
    except workflow.ValidationError as e:
        return templates.TemplateResponse(
            "new.html",
            {"request": request, "form": form, "error": str(e)},
            status_code=400,
        )
    return RedirectResponse("/requests/{}".format(request_id), status_code=303)


@app.get("/requests/{request_id}")
def request_detail(request: Request, request_id: int):
    req, approvals, events = workflow.get_request(request_id)
    if req is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return templates.TemplateResponse(
        "request.html",
        {
            "request": request,
            "req": req,
            "approvals": approvals,
            "events": events,
            "step_labels": workflow.STEP_LABELS,
        },
    )


@app.get("/setup")
def setup_page(request: Request):
    return templates.TemplateResponse(
        "setup.html",
        {
            "request": request,
            "users": db.list_users(),
            "business_limits": config.BUSINESS_LIMITS,
            "finance_limits": config.FINANCE_LIMITS,
            "threshold": config.SELF_PURCHASE_THRESHOLD,
        },
    )


@app.get("/health")
def health():
    """Quick check that the app is running."""
    return {"status": "ok"}
