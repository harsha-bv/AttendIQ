"""
Reset a manager or employee password.

  python scripts/set_password.py manager harshabv2003@gmail.com newpassword123
  python scripts/set_password.py employee punith123@gmail.com newpassword123
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))

from database import connect, table_count


def main():
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(1)

    role, email, password = sys.argv[1].lower(), sys.argv[2].strip().lower(), sys.argv[3]
    if role not in ("manager", "employee"):
        print("Role must be manager or employee")
        sys.exit(1)
    if len(password) < 6:
        print("Password must be at least 6 characters")
        sys.exit(1)

    table = "managers" if role == "manager" else "employees"
    db = connect()
    row = db.execute(f"SELECT id, name, email FROM {table} WHERE email = ?", (email,)).fetchone()
    if not row:
        print(f"No {role} found with email: {email}")
        print(f"Existing {role}s in database:")
        for r in db.execute(f"SELECT email, name FROM {table}").fetchall():
            print(f"  - {r['email']} ({r['name']})")
        db.close()
        sys.exit(1)

    db.execute(
        f"UPDATE {table} SET password_hash = ? WHERE email = ?",
        (generate_password_hash(password), email),
    )
    db.commit()
    db.close()
    print(f"Password updated for {role} {row['name']} <{email}>")


if __name__ == "__main__":
    main()
