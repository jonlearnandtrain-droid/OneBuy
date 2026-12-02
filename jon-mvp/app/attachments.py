"""R7/R8: files attached to a request (supplier quotes, receipts, delivery notes).

How files are kept safe:
- Only some file types are allowed, and the start of each file is checked to
  make sure it really is that type (renaming virus.exe to quote.pdf won't work).
- Each file has a size limit, and a request has a maximum number of files.
- Files are saved under a random name in the uploads folder, so a file name
  can never overwrite another file or escape the folder. The database keeps
  the original name to show people.
- Downloads are always sent as downloads, never opened as web pages.

Not done yet (note for the secure-by-design pass): virus scanning.
"""
import re
import uuid
from pathlib import Path

from app import config, db

# Allowed extensions: (content type to send back, how the file must start)
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"   # old Word/Excel files
_ZIP = b"PK\x03\x04"                          # new Word/Excel files are zips
ALLOWED = {
    ".pdf": ("application/pdf", b"%PDF"),
    ".png": ("image/png", b"\x89PNG"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
    ".doc": ("application/msword", _OLE),
    ".docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", _ZIP),
    ".xls": ("application/vnd.ms-excel", _OLE),
    ".xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", _ZIP),
}
ALLOWED_TEXT = "PDF, PNG, JPG, Word or Excel"

KIND_LABELS = {
    "quote": "Supplier quote",        # R7: added by the requester when raising
    "receipt": "Receipt",             # R8: required when buying it yourself
    "delivery_note": "Delivery note", # R8: optional when confirming delivery
}


class AttachmentError(Exception):
    """A file that can't be accepted (wrong type, too big, too many)."""


def max_bytes():
    return config.MAX_ATTACHMENT_MB * 1024 * 1024


def safe_name(filename):
    """The file name to show people: no folders, no odd characters, not too long."""
    name = re.split(r"[\\/]", filename or "")[-1]
    name = re.sub(r"[\x00-\x1f\x7f\"]", "", name).strip() or "file"
    if len(name) > 100:
        stem, ext = Path(name).stem, Path(name).suffix[:10]
        name = stem[:100 - len(ext)] + ext
    return name


def check_files(files, existing_count=0):
    """Check uploads before anything is saved.

    files: list of (filename, bytes). Empty file inputs are skipped.
    Returns a list of (safe name, extension, bytes). Raises AttachmentError.
    """
    checked = []
    for filename, data in files:
        if not filename and not data:
            continue  # the file box was left empty
        name = safe_name(filename)
        ext = Path(name).suffix.lower()
        if ext not in ALLOWED:
            raise AttachmentError(
                "'{}' can't be attached. Please use a {} file.".format(name, ALLOWED_TEXT))
        if not data:
            raise AttachmentError("'{}' is empty.".format(name))
        if len(data) > max_bytes():
            raise AttachmentError("'{}' is too big. The limit is {} MB per file.".format(
                name, config.MAX_ATTACHMENT_MB))
        if not data.startswith(ALLOWED[ext][1]):
            raise AttachmentError(
                "'{}' doesn't look like a real {} file.".format(name, ext[1:].upper()))
        checked.append((name, ext, data))
    if existing_count + len(checked) > config.MAX_ATTACHMENTS:
        raise AttachmentError("You can attach up to {} files of each kind.".format(
            config.MAX_ATTACHMENTS))
    return checked


def save(conn, request_id, user_id, kind, checked):
    """Write checked files to the uploads folder and record them."""
    db.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    for name, ext, data in checked:
        stored = uuid.uuid4().hex + ext
        (db.UPLOAD_DIR / stored).write_bytes(data)
        conn.execute(
            """INSERT INTO attachments (request_id, kind, original_name,
                   stored_name, size_bytes, uploaded_by) VALUES (?, ?, ?, ?, ?, ?)""",
            (request_id, kind, name, stored, len(data), user_id))
        conn.execute(
            """INSERT INTO events (request_id, user_id, action, note)
               VALUES (?, ?, ?, ?)""",
            (request_id, user_id, KIND_LABELS[kind] + " attached", name))


def remove(conn, request_id, user_id, attachment_ids):
    """Remove some of a request's files (only ones that belong to it)."""
    for att_id in attachment_ids:
        row = conn.execute("SELECT * FROM attachments WHERE id = ? AND request_id = ?",
                           (att_id, request_id)).fetchone()
        if row is None:
            continue
        conn.execute("DELETE FROM attachments WHERE id = ?", (att_id,))
        conn.execute(
            """INSERT INTO events (request_id, user_id, action, note)
               VALUES (?, ?, ?, ?)""",
            (request_id, user_id, KIND_LABELS[row["kind"]] + " removed",
             row["original_name"]))
        try:
            (db.UPLOAD_DIR / row["stored_name"]).unlink()
        except FileNotFoundError:
            pass


def count_for(conn, request_id, kind):
    return conn.execute("SELECT COUNT(*) FROM attachments WHERE request_id = ? AND kind = ?",
                        (request_id, kind)).fetchone()[0]


def list_for(request_id):
    with db.get_conn() as conn:
        return conn.execute(
            """SELECT a.*, u.name AS uploaded_by_name FROM attachments a
               JOIN users u ON u.id = a.uploaded_by
               WHERE a.request_id = ? ORDER BY a.id""", (request_id,)).fetchall()


def list_quotes(request_id):
    return [a for a in list_for(request_id) if a["kind"] == "quote"]


def get(attachment_id):
    """(row, file path, content type), or (None, None, None) if not found."""
    with db.get_conn() as conn:
        row = conn.execute("SELECT * FROM attachments WHERE id = ?",
                           (attachment_id,)).fetchone()
    if row is None:
        return None, None, None
    path = db.UPLOAD_DIR / row["stored_name"]
    if not path.is_file():
        return None, None, None
    return row, path, ALLOWED[Path(row["stored_name"]).suffix][0]


def size_text(size_bytes):
    if size_bytes < 1024 * 1024:
        return "{} KB".format(max(1, round(size_bytes / 1024)))
    return "{:.1f} MB".format(size_bytes / 1024 / 1024)
