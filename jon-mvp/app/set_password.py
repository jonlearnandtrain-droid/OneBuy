"""Set a user's password from the command line (the password is typed, not shown).

    .venv/bin/python -m app.set_password sam.senior@onebuy.test
"""
import getpass
import sys

from app import audit, auth, db


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    db.init_db()
    email = sys.argv[1]
    first = getpass.getpass("New password for {}: ".format(email))
    if first != getpass.getpass("Type it again: "):
        print("The passwords don't match. Nothing changed.")
        sys.exit(1)
    try:
        auth.set_password(email, first)
    except auth.AuthError as e:
        print(e)
        sys.exit(1)
    audit.log(audit.PASSWORD_SET, email=email.strip().lower(), by="command line")
    print("Password set for {}. Any sessions they had are signed out.".format(email))


if __name__ == "__main__":
    main()
