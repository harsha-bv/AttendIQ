"""AttendIQ - Company Attendance Management (Manager + Employees)"""
import io
import os
import re
import secrets
import uuid
from datetime import datetime
from functools import wraps

import qrcode
from flask import (
    Flask,
    Response,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from database import (
    clear_all_data,
    connect,
    database_label,
    init_schema,
    table_count,
    use_mysql,
)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "attendiq-dev-secret-change-in-production")
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "static", "uploads", "employees")
ALLOWED_PHOTO_EXT = {"png", "jpg", "jpeg", "webp", "gif"}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

BADGE_CODE_RE = re.compile(r"BADGE-[A-Z0-9]+-[A-F0-9]+", re.I)


def get_db():
    if "db" not in g:
        g.db = connect()
    return g.db


@app.teardown_appcontext
def close_db(_exception):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    init_schema(db)
    if os.environ.get("SEED_DEMO", "").lower() in ("1", "true", "yes"):
        if table_count(db, "managers") == 0:
            seed_demo_data(db)


def seed_demo_data(db):
    db.execute(
        "INSERT INTO managers (name, email, password_hash, company_name) VALUES (?, ?, ?, ?)",
        (
            "Alex Manager",
            "manager@company.com",
            generate_password_hash("manager123"),
            "Acme Corp",
        ),
    )
    demo = [
        ("Priya Sharma", "priya@company.com", "EMP001", "BADGE-EMP001-A7F2", "Engineering", "Developer", "PS"),
        ("James Wilson", "james@company.com", "EMP002", "BADGE-EMP002-B3E9", "Engineering", "Designer", "JW"),
        ("Sam Lee", "sam@company.com", "EMP003", "BADGE-EMP003-C8D1", "HR", "Coordinator", "SL"),
    ]
    emp_hash = generate_password_hash("employee123")
    for name, email, code, badge, dept, title, initials in demo:
        created_at = now_timestamp()
        db.execute(
            """INSERT INTO employees
               (name, email, emp_code, password_hash, badge_code, department, job_title, photo_initials, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, email, code, emp_hash, badge, dept, title, initials, created_at, created_at),
        )
    db.commit()


def manager_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get("role") != "manager":
            return redirect(url_for("manager_login"))
        return f(*args, **kwargs)

    return decorated


def manager_api_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get("role") != "manager":
            return jsonify({"success": False, "message": "Manager login required."}), 401
        return f(*args, **kwargs)

    return decorated


def employee_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get("role") != "employee":
            return redirect(url_for("employee_login"))
        return f(*args, **kwargs)

    return decorated


def save_employee_photo(file_storage, emp_code):
    if not file_storage or not file_storage.filename:
        return None
    ext = file_storage.filename.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_PHOTO_EXT:
        return None
    safe = re.sub(r"[^A-Za-z0-9_-]", "", emp_code.upper()) or "EMP"
    filename = secure_filename(f"{safe}_{uuid.uuid4().hex[:8]}.{ext}")
    file_storage.save(os.path.join(UPLOAD_FOLDER, filename))
    return filename


def employee_photo_url(employee):
    filename = (
        employee.get("photo_filename")
        if isinstance(employee, dict)
        else employee["photo_filename"]
    )
    if filename:
        return url_for("static", filename=f"uploads/employees/{filename}")
    return None


def make_initials(name):
    parts = name.strip().split()
    if len(parts) >= 2:
        return (parts[0][0] + parts[-1][0]).upper()
    return (name[:2] if name else "EM").upper()


def generate_badge_code(emp_code):
    code_part = re.sub(r"[^A-Z0-9]", "", emp_code.upper()) or "EMP"
    return f"BADGE-{code_part}-{secrets.token_hex(2).upper()}"


def suggest_next_emp_code(db):
    row = db.execute(
        "SELECT emp_code FROM employees ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if not row:
        return "EMP001"
    match = re.search(r"(\d+)$", row["emp_code"])
    if match:
        num = int(match.group(1)) + 1
        prefix = row["emp_code"][: match.start()]
        return f"{prefix}{num:03d}"
    count = db.execute("SELECT COUNT(*) AS c FROM employees").fetchone()["c"]
    return f"EMP{count + 1:03d}"


def parse_badge_code(raw):
    raw = (raw or "").strip()
    match = BADGE_CODE_RE.search(raw)
    return (match.group(0) if match else raw).strip().upper()


def employee_to_dict(employee):
    return {
        "id": employee["id"],
        "name": employee["name"],
        "emp_code": employee["emp_code"],
        "department": employee["department"],
        "job_title": employee.get("job_title") or "",
        "initials": employee["photo_initials"],
        "badge_code": employee["badge_code"],
        "photo_url": employee_photo_url(employee),
    }


def now_strings():
    now = datetime.now()
    return now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S")


def now_timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@app.before_request
def before_request():
    init_db()


# Legacy redirects for old school URLs.

@app.route("/teacher/<path:subpath>")
@app.route("/teacher")
def redirect_teacher(subpath=""):
    target = f"/manager/{subpath}" if subpath else "/manager/login"
    return redirect(target)


@app.route("/student/<path:subpath>")
@app.route("/student")
def redirect_student(subpath=""):
    target = f"/employee/{subpath}" if subpath else "/employee/login"
    return redirect(target)


# Public routes.

@app.route("/")
def index():
    return render_template("index.html")


# Manager portal.

@app.route("/manager/setup", methods=["GET", "POST"])
def manager_setup():
    db = get_db()
    if table_count(db, "managers") > 0:
        return redirect(url_for("manager_login"))

    error = None
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        company_name = request.form.get("company_name", "My Company").strip() or "My Company"
        if not name or not email or not password:
            error = "Name, email, and password are required."
        elif len(password) < 6:
            error = "Password must be at least 6 characters."
        else:
            db.execute(
                "INSERT INTO managers (name, email, password_hash, company_name) VALUES (?, ?, ?, ?)",
                (name, email, generate_password_hash(password), company_name),
            )
            manager_id = db.last_insert_id()
            db.commit()
            session.clear()
            session.update(
                {
                    "role": "manager",
                    "user_id": manager_id,
                    "user_name": name,
                    "user_email": email,
                    "company_name": company_name,
                }
            )
            return redirect(url_for("manager_dashboard"))
    return render_template("manager/setup.html", error=error)


@app.route("/manager/login", methods=["GET", "POST"])
def manager_login():
    db = get_db()
    if table_count(db, "managers") == 0:
        return redirect(url_for("manager_setup"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        manager = db.execute(
            "SELECT * FROM managers WHERE email = ?", (email,)
        ).fetchone()
        if manager and check_password_hash(manager["password_hash"], password):
            session.clear()
            session.update(
                {
                    "role": "manager",
                    "user_id": manager["id"],
                    "user_name": manager["name"],
                    "user_email": manager["email"],
                    "company_name": manager["company_name"],
                }
            )
            return redirect(url_for("manager_dashboard"))
        return render_template("manager/login.html", error="Invalid email or password.")
    if session.get("role") == "manager":
        return redirect(url_for("manager_dashboard"))
    return render_template("manager/login.html")


@app.route("/manager/logout")
def manager_logout():
    session.clear()
    return redirect(url_for("manager_login"))


@app.route("/manager/dashboard")
@manager_required
def manager_dashboard():
    db = get_db()
    today, _ = now_strings()
    total = db.execute("SELECT COUNT(*) AS c FROM employees").fetchone()["c"]
    present = db.execute(
        "SELECT COUNT(*) AS c FROM attendance WHERE attendance_date = ? AND check_in_time IS NOT NULL",
        (today,),
    ).fetchone()["c"]
    checked_out = db.execute(
        "SELECT COUNT(*) AS c FROM attendance WHERE attendance_date = ? AND check_out_time IS NOT NULL",
        (today,),
    ).fetchone()["c"]
    stats = {
        "total_employees": total,
        "present_today": present,
        "checked_out": checked_out,
        "absent_today": total - present,
    }
    return render_template(
        "manager/dashboard.html",
        stats=stats,
        today=today,
        company_name=session.get("company_name", "Company"),
    )


@app.route("/manager/attendance")
@manager_required
def manager_attendance():
    return render_template("manager/attendance.html")


@app.route("/manager/employees")
@manager_required
def manager_employees():
    return render_template("manager/employees.html")


@app.route("/manager/scanner")
@manager_required
def manager_scanner():
    return render_template("manager/scanner.html")


@app.route("/manager/add-employee", methods=["GET", "POST"])
@manager_required
def manager_add_employee():
    db = get_db()
    suggested_code = suggest_next_emp_code(db)
    created = None
    error = None

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        emp_code = request.form.get("emp_code", "").strip().upper()
        password = request.form.get("password", "") or "employee123"
        department = request.form.get("department", "General").strip() or "General"
        job_title = request.form.get("job_title", "").strip()
        photo_filename = save_employee_photo(request.files.get("photo"), emp_code)

        if not name or not email or not emp_code:
            error = "Name, email, and employee ID are required."
        elif db.execute("SELECT id FROM employees WHERE email = ?", (email,)).fetchone():
            error = "An employee with this email already exists."
        elif db.execute(
            "SELECT id FROM employees WHERE emp_code = ?", (emp_code,)
        ).fetchone():
            error = "This employee ID is already taken."
        else:
            badge_code = generate_badge_code(emp_code)
            while db.execute(
                "SELECT id FROM employees WHERE badge_code = ?", (badge_code,)
            ).fetchone():
                badge_code = generate_badge_code(emp_code)
            created_at = now_timestamp()

            db.execute(
                """INSERT INTO employees
                   (name, email, emp_code, password_hash, badge_code, department, job_title, photo_initials, photo_filename, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    name,
                    email,
                    emp_code,
                    generate_password_hash(password),
                    badge_code,
                    department,
                    job_title,
                    make_initials(name),
                    photo_filename,
                    created_at,
                    created_at,
                ),
            )
            db.commit()
            created = {
                "id": db.last_insert_id(),
                "name": name,
                "email": email,
                "emp_code": emp_code,
                "badge_code": badge_code,
                "department": department,
                "job_title": job_title,
                "password": password,
                "initials": make_initials(name),
                "photo_url": employee_photo_url({"photo_filename": photo_filename}),
            }

    return render_template(
        "manager/add_employee.html",
        suggested_code=suggested_code,
        created=created,
        error=error,
    )


@app.route("/qr/<path:badge_code>.png")
def qr_image(badge_code):
    badge_code = parse_badge_code(badge_code)
    img = qrcode.make(badge_code, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return Response(buf.getvalue(), mimetype="image/png")


# Employee portal.

@app.route("/employee/login", methods=["GET", "POST"])
def employee_login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        db = get_db()
        employee = db.execute(
            "SELECT * FROM employees WHERE email = ?", (email,)
        ).fetchone()
        if employee and check_password_hash(employee["password_hash"], password):
            session.clear()
            session.update(
                {
                    "role": "employee",
                    "user_id": employee["id"],
                    "user_name": employee["name"],
                    "user_email": employee["email"],
                    "emp_code": employee["emp_code"],
                    "badge_code": employee["badge_code"],
                }
            )
            return redirect(url_for("employee_dashboard"))
        return render_template("employee/login.html", error="Invalid email or password.")
    if session.get("role") == "employee":
        return redirect(url_for("employee_dashboard"))
    return render_template("employee/login.html")


@app.route("/employee/logout")
def employee_logout():
    session.clear()
    return redirect(url_for("employee_login"))


@app.route("/employee/dashboard")
@employee_required
def employee_dashboard():
    db = get_db()
    today, _ = now_strings()
    record = db.execute(
        "SELECT * FROM attendance WHERE employee_id = ? AND attendance_date = ?",
        (session["user_id"], today),
    ).fetchone()
    employee = db.execute(
        "SELECT * FROM employees WHERE id = ?", (session["user_id"],)
    ).fetchone()
    return render_template(
        "employee/dashboard.html",
        today=today,
        record=dict(record) if record else None,
        badge_code=session.get("badge_code"),
        photo_url=employee_photo_url(employee) if employee else None,
        employee_initials=employee["photo_initials"] if employee else "EM",
        department=employee["department"] if employee else "",
        job_title=employee["job_title"] if employee else "",
    )


@app.route("/employee/scan")
@employee_required
def employee_scan():
    return render_template("employee/scan.html")


@app.route("/employee/history")
@employee_required
def employee_history():
    return render_template("employee/history.html")


# API routes.

@app.route("/api/scan", methods=["POST"])
def api_scan():
    data = request.get_json(silent=True) or {}
    badge_code = parse_badge_code(data.get("card_code") or data.get("badge_code"))
    action = data.get("action", "check_in")

    if not badge_code:
        return jsonify({"success": False, "message": "No badge code detected."}), 400

    db = get_db()
    employee = db.execute(
        "SELECT * FROM employees WHERE UPPER(badge_code) = ?", (badge_code,)
    ).fetchone()

    if not employee:
        return jsonify({"success": False, "message": "Invalid badge. Employee not found."}), 404

    today, current_time = now_strings()
    existing = db.execute(
        "SELECT * FROM attendance WHERE employee_id = ? AND attendance_date = ?",
        (employee["id"], today),
    ).fetchone()

    if action == "check_out":
        if not existing or not existing["check_in_time"]:
            return jsonify(
                {"success": False, "message": f"{employee['name']} has not checked in today."}
            ), 400
        if existing["check_out_time"]:
            return jsonify(
                {
                    "success": False,
                    "message": f"{employee['name']} already checked out at {existing['check_out_time']}.",
                }
            ), 400
        db.execute(
            "UPDATE attendance SET check_out_time = ? WHERE id = ?",
            (current_time, existing["id"]),
        )
        db.commit()
        return jsonify(
            {
                "success": True,
                "action": "check_out",
                "employee": employee_to_dict(employee),
                "date": today,
                "time": current_time,
                "message": f"Check-out recorded for {employee['name']} at {current_time}.",
            }
        )

    if existing and existing["check_in_time"]:
        return jsonify(
            {
                "success": False,
                "message": f"{employee['name']} already checked in at {existing['check_in_time']}.",
                "employee": employee_to_dict(employee),
                "check_in_time": existing["check_in_time"],
            }
        ), 400

    if existing:
        db.execute(
            "UPDATE attendance SET check_in_time = ?, status = 'present', marked_by = 'scan' WHERE id = ?",
            (current_time, existing["id"]),
        )
    else:
        db.execute(
            """INSERT INTO attendance
               (employee_id, attendance_date, check_in_time, status, marked_by)
               VALUES (?, ?, ?, 'present', 'scan')""",
            (employee["id"], today, current_time),
        )
    db.commit()

    return jsonify(
        {
            "success": True,
            "action": "check_in",
            "employee": employee_to_dict(employee),
            "date": today,
            "time": current_time,
            "message": f"Welcome, {employee['name']}! Checked in at {current_time}.",
        }
    )


@app.route("/api/attendance/today")
@manager_api_required
def api_attendance_today():
    db = get_db()
    today, _ = now_strings()
    rows = db.execute(
        """SELECT a.*, e.name, e.emp_code, e.department, e.job_title, e.photo_initials, e.badge_code, e.photo_filename
           FROM attendance a
           JOIN employees e ON e.id = a.employee_id
           WHERE a.attendance_date = ?
           ORDER BY a.check_in_time DESC""",
        (today,),
    ).fetchall()
    records = []
    for r in rows:
        row = dict(r)
        row["photo_url"] = employee_photo_url(row)
        records.append(row)
    return jsonify({"date": today, "records": records})


@app.route("/api/attendance/employee/<int:employee_id>")
def api_employee_attendance(employee_id):
    if session.get("role") == "employee" and session.get("user_id") != employee_id:
        return jsonify({"error": "Forbidden"}), 403
    if session.get("role") not in ("employee", "manager"):
        return jsonify({"error": "Forbidden"}), 403
    db = get_db()
    rows = db.execute(
        """SELECT * FROM attendance WHERE employee_id = ?
           ORDER BY attendance_date DESC LIMIT 30""",
        (employee_id,),
    ).fetchall()
    return jsonify({"records": [dict(r) for r in rows]})


@app.route("/api/employees", methods=["POST"])
@manager_api_required
def api_create_employee():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    emp_code = (data.get("emp_code") or "").strip().upper()
    password = data.get("password") or "employee123"
    department = (data.get("department") or "General").strip() or "General"
    job_title = (data.get("job_title") or "").strip()

    if not name or not email or not emp_code:
        return jsonify({"success": False, "message": "name, email, emp_code required."}), 400

    db = get_db()
    if db.execute("SELECT id FROM employees WHERE email = ?", (email,)).fetchone():
        return jsonify({"success": False, "message": "Email already exists."}), 409
    if db.execute("SELECT id FROM employees WHERE emp_code = ?", (emp_code,)).fetchone():
        return jsonify({"success": False, "message": "Employee ID already exists."}), 409

    badge_code = generate_badge_code(emp_code)
    created_at = now_timestamp()
    db.execute(
        """INSERT INTO employees
           (name, email, emp_code, password_hash, badge_code, department, job_title, photo_initials, photo_filename, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            name,
            email,
            emp_code,
            generate_password_hash(password),
            badge_code,
            department,
            job_title,
            make_initials(name),
            data.get("photo_filename"),
            created_at,
            created_at,
        ),
    )
    db.commit()
    return jsonify(
        {
            "success": True,
            "employee": {
                "id": db.last_insert_id(),
                "name": name,
                "email": email,
                "emp_code": emp_code,
                "badge_code": badge_code,
                "department": department,
                "qr_url": url_for("qr_image", badge_code=badge_code, _external=True),
            },
        }
    ), 201


@app.route("/api/employees/<int:employee_id>", methods=["DELETE"])
@manager_api_required
def api_delete_employee(employee_id):
    db = get_db()
    employee = db.execute(
        "SELECT id, name, photo_filename FROM employees WHERE id = ?", (employee_id,)
    ).fetchone()
    if not employee:
        return jsonify({"success": False, "message": "Employee not found."}), 404

    db.execute("DELETE FROM attendance WHERE employee_id = ?", (employee_id,))
    db.execute("DELETE FROM employees WHERE id = ?", (employee_id,))
    db.commit()

    if employee["photo_filename"]:
        photo_path = os.path.join(UPLOAD_FOLDER, employee["photo_filename"])
        if os.path.isfile(photo_path):
            try:
                os.remove(photo_path)
            except OSError:
                pass

    return jsonify(
        {
            "success": True,
            "message": f"{employee['name']} was deleted.",
            "employee_id": employee_id,
        }
    )


@app.route("/api/employees")
@manager_api_required
def api_employees():
    db = get_db()
    today, _ = now_strings()
    rows = db.execute(
        """SELECT e.*,
                  a.check_in_time, a.check_out_time, a.status AS att_status
           FROM employees e
           LEFT JOIN attendance a ON a.employee_id = e.id AND a.attendance_date = ?
           ORDER BY e.name""",
        (today,),
    ).fetchall()
    employees = []
    for r in rows:
        row = dict(r)
        row["photo_url"] = employee_photo_url(row)
        employees.append(row)
    return jsonify({"employees": employees})


@app.route("/api/stats")
@manager_api_required
def api_stats():
    db = get_db()
    today, _ = now_strings()
    total = db.execute("SELECT COUNT(*) AS c FROM employees").fetchone()["c"]
    present = db.execute(
        "SELECT COUNT(*) AS c FROM attendance WHERE attendance_date = ? AND check_in_time IS NOT NULL",
        (today,),
    ).fetchone()["c"]
    checked_out = db.execute(
        "SELECT COUNT(*) AS c FROM attendance WHERE attendance_date = ? AND check_out_time IS NOT NULL",
        (today,),
    ).fetchone()["c"]
    return jsonify(
        {
            "date": today,
            "total_employees": total,
            "present": present,
            "checked_out": checked_out,
            "absent": total - present,
            "attendance_rate": round((present / total * 100) if total else 0, 1),
        }
    )


@app.cli.command("clear-data")
def cli_clear_data():
    db = connect()
    init_schema(db)
    clear_all_data(db)
    db.close()
    print("All managers, employees, and attendance records removed.")


if __name__ == "__main__":
    print(f"AttendIQ database: {database_label()}")
    if use_mysql() and not os.environ.get("MYSQL_PASSWORD"):
        print("Warning: MYSQL_PASSWORD is empty in .env - connection may fail.")
    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", "5000"))
    print(f"Open AttendIQ at http://localhost:{port}")
    app.run(debug=True, host=host, port=port)
