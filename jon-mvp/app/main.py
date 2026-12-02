"""OneBuy web app: the pages and buttons live here."""
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates

from app import config, db

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="OneBuy")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def money(pounds):
    """Format a limit in pounds for display, e.g. £20,000 or 'No limit'."""
    return "No limit" if pounds is None else "£{:,}".format(pounds)


templates.env.filters["money"] = money


@app.on_event("startup")
def startup():
    db.init_db()


@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(
        "home.html",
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
