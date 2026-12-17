"""Creates (or resets the password of) the administrator account.
   python create_admin.py                    interactive
   python create_admin.py --if-missing       only asks when no admin exists yet (used by start.bat)
   python create_admin.py --username NAME --password PASS   non-interactive"""
import getpass
import re
import sys
from contextlib import closing

from werkzeug.security import generate_password_hash

import database


def _arg(name):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv and sys.argv.index(name) + 1 < len(sys.argv) else None


def main():
    with closing(database.connect()) as c:
        database.init_db(c)
        count = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if "--if-missing" in sys.argv and count:
            return
        print("\n=== Create the administrator account ===")
        username, password = _arg("--username"), _arg("--password")
        while True:
            username = (username or input("Admin username (3-32 letters/digits/_ . -): ")).strip()
            if re.fullmatch(r"[A-Za-z0-9_.\-]{3,32}", username):
                break
            print("  Invalid username.")
            username = None
            if _arg("--username"):
                sys.exit(1)
        while True:
            if password is None:
                password = getpass.getpass("Password (min 8 characters): ")
                if password != getpass.getpass("Repeat password: "):
                    print("  Passwords do not match.")
                    password = None
                    continue
            if len(password) >= 8:
                break
            print("  Password too short.")
            password = None
            if _arg("--password"):
                sys.exit(1)
        h = generate_password_hash(password)
        if c.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            c.execute("UPDATE users SET password_hash = ? WHERE username = ?", (h, username))
            print(f"Password updated for '{username}'.")
        else:
            c.execute("INSERT INTO users(username, password_hash) VALUES (?, ?)", (username, h))
            print(f"Administrator '{username}' created.")
        c.commit()


if __name__ == "__main__":
    main()
