"""Notifications: the ONE place that decides how people are told about things.

MVP: notifications are "simulated". Each one is
  1. saved in the database, so it shows on the user's Notifications page, and
  2. written to notifications.log as if it were an email.

To send real email later, change only send_email() below (e.g. use smtplib with
settings from environment variables). Nothing else in the app needs to change.
"""
from datetime import datetime
from pathlib import Path

LOG_PATH = Path(__file__).resolve().parent.parent / "notifications.log"


def send_email(to_name, subject, body):
    """Simulated email: append it to the log file. Swap this for real email later."""
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(str(LOG_PATH), "a", encoding="utf-8") as f:
        f.write("[{}] To: {} | Subject: {}\n    {}\n".format(stamp, to_name, subject, body))


def notify(conn, request_id, user_ids, subject, body):
    """Tell each user: save an in-app notification and 'send' an email.

    Uses the caller's database connection so it's part of the same save.
    """
    for user_id in dict.fromkeys(user_ids):  # remove duplicates, keep order
        user = conn.execute("SELECT name FROM users WHERE id = ?",
                            (user_id,)).fetchone()
        if user is None:
            continue
        conn.execute(
            "INSERT INTO notifications (request_id, to_user_id, message) VALUES (?, ?, ?)",
            (request_id, user_id, "{}: {}".format(subject, body)),
        )
        send_email(user["name"], subject, body)
