import os
import sys

os.environ["DB_ENGINE"] = "sqlite"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import app
from database import init_schema, table_count
from werkzeug.security import generate_password_hash

TEST_EMAIL = "test.manager@attendiq.local"
TEST_PASSWORD = "manager123"

with app.app_context():
    from app import get_db

    db = get_db()
    init_schema(db)
    if not db.execute("SELECT id FROM managers WHERE email = ?", (TEST_EMAIL,)).fetchone():
        db.execute(
            "INSERT INTO managers (name, email, password_hash, company_name) VALUES (?, ?, ?, ?)",
            (
                "Test Manager",
                TEST_EMAIL,
                generate_password_hash(TEST_PASSWORD),
                "AttendIQ Test",
            ),
        )
        db.commit()
    assert table_count(db, "managers") > 0

client = app.test_client()
page = client.get("/manager/login")
assert b'name="email"' in page.data, "Login form missing"
r = client.post(
    "/manager/login",
    data={"email": TEST_EMAIL, "password": TEST_PASSWORD},
    follow_redirects=True,
)
assert r.status_code == 200
assert b"Dashboard" in r.data or b"Welcome" in r.data
print("Manager login OK")
