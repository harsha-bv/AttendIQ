"""Database layer — SQLite (default) or MySQL via environment variables."""
import os
import sqlite3
import subprocess
import time
from datetime import datetime

from dotenv import load_dotenv

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

DATABASE = os.path.join(PROJECT_ROOT, "attendiq.db")


def mysql_config():
    return {
        "host": os.environ.get("MYSQL_HOST", "127.0.0.1"),
        "port": int(os.environ.get("MYSQL_PORT", "3306")),
        "user": os.environ.get("MYSQL_USER", "root"),
        "password": os.environ.get("MYSQL_PASSWORD", ""),
        "database": os.environ.get("MYSQL_DATABASE", "attendiq"),
        "service": os.environ.get("MYSQL_SERVICE", "").strip(),
        "mysqld_path": os.environ.get("MYSQLD_PATH", "").strip(),
        "mysqld_defaults_file": os.environ.get("MYSQLD_DEFAULTS_FILE", "").strip(),
        "charset": "utf8mb4",
    }


def use_mysql():
    return os.environ.get("DB_ENGINE", "").strip().lower() == "mysql"


def database_label():
    if use_mysql():
        cfg = mysql_config()
        return f"MySQL ({cfg['user']}@{cfg['host']}/{cfg['database']})"
    return f"SQLite ({DATABASE})"


def _is_local_mysql(cfg):
    return cfg["host"] in ("127.0.0.1", "localhost", "::1")


def _mysql_server_is_unavailable(exc):
    code = exc.args[0] if getattr(exc, "args", None) else None
    return code in (2002, 2003)


def _start_mysql_service_if_possible(cfg):
    """Best-effort local MySQL start for Windows development."""
    if not _is_local_mysql(cfg):
        return False

    service_names = []
    if cfg["service"]:
        service_names.append(cfg["service"])
    service_names.extend(("MySQL80", "MySQL", "mysql", "MariaDB", "mariadb"))

    seen = set()
    for service_name in service_names:
        if not service_name or service_name.lower() in seen:
            continue
        seen.add(service_name.lower())
        try:
            result = subprocess.run(
                ["sc", "start", service_name],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue

        output = f"{result.stdout}\n{result.stderr}".lower()
        if result.returncode == 0 or "already been started" in output:
            time.sleep(2)
            return True

    candidate_paths = []
    if cfg["mysqld_path"]:
        candidate_paths.append(cfg["mysqld_path"])
    candidate_paths.extend(
        (
            r"C:\xampp\mysql\bin\mysqld.exe",
            r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe",
            r"C:\Program Files\MariaDB 11.4\bin\mysqld.exe",
        )
    )

    for mysqld_path in candidate_paths:
        if not mysqld_path or not os.path.exists(mysqld_path):
            continue

        defaults_file = cfg["mysqld_defaults_file"]
        xampp_defaults = os.path.join(os.path.dirname(mysqld_path), "my.ini")
        if not defaults_file and "xampp" in mysqld_path.lower() and os.path.exists(xampp_defaults):
            defaults_file = xampp_defaults

        args = [mysqld_path]
        if defaults_file:
            args.append(f"--defaults-file={defaults_file}")

        try:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.Popen(
                args,
                cwd=os.path.dirname(mysqld_path),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
        except OSError:
            continue

        time.sleep(5)
        return True

    return False


def _mysql_connect_with_startup_retry(*, database=None):
    import pymysql

    cfg = mysql_config()
    kwargs = {
        "host": cfg["host"],
        "port": cfg["port"],
        "user": cfg["user"],
        "password": cfg["password"],
        "charset": cfg["charset"],
    }
    if database:
        kwargs["database"] = database

    try:
        return pymysql.connect(**kwargs)
    except pymysql.OperationalError as exc:
        if not _mysql_server_is_unavailable(exc):
            raise
        if not _start_mysql_service_if_possible(cfg):
            raise
        return pymysql.connect(**kwargs)


def _adapt_sql(sql):
    if use_mysql():
        return sql.replace("?", "%s")
    return sql


class DBRow(dict):
    pass


class DBCursor:
    def __init__(self, cursor, engine):
        self._cursor = cursor
        self._engine = engine

    def _wrap_row(self, row):
        if row is None:
            return None
        if isinstance(row, DBRow):
            return row
        if isinstance(row, dict):
            return DBRow(row)
        if hasattr(row, "keys"):
            return DBRow(dict(row))
        cols = [d[0] for d in self._cursor.description]
        return DBRow(dict(zip(cols, row)))

    def fetchone(self):
        return self._wrap_row(self._cursor.fetchone())

    def fetchall(self):
        return [self._wrap_row(row) for row in self._cursor.fetchall()]


class DBConnection:
    def __init__(self, conn, engine):
        self._conn = conn
        self._engine = engine
        self._last_cursor = None

    def execute(self, sql, params=()):
        if self._last_cursor is not None:
            try:
                self._last_cursor._cursor.close()
            except Exception:
                pass
            self._last_cursor = None

        sql = _adapt_sql(sql)
        if self._engine == "mysql":
            import pymysql

            cur = self._conn.cursor(pymysql.cursors.DictCursor)
        else:
            cur = self._conn.cursor()
        cur.execute(sql, params)
        self._last_cursor = DBCursor(cur, self._engine)
        return self._last_cursor

    def commit(self):
        self._conn.commit()

    def last_insert_id(self):
        if self._engine == "mysql":
            return self._conn.insert_id()
        row = self.execute("SELECT last_insert_rowid() AS id").fetchone()
        return row["id"]

    def close(self):
        if self._last_cursor is not None:
            try:
                self._last_cursor._cursor.close()
            except Exception:
                pass
            self._last_cursor = None
        self._conn.close()


def table_count(db, table):
    """Return row count; works with MySQL and SQLite."""
    row = db.execute(f"SELECT COUNT(*) AS cnt FROM {table}").fetchone()
    if not row:
        return 0
    return int(row.get("cnt") or row.get("c") or list(row.values())[0])


def connect():
    if use_mysql():
        cfg = mysql_config()
        ensure_mysql_database()
        conn = _mysql_connect_with_startup_retry(database=cfg["database"])
        conn.autocommit(False)
        return DBConnection(conn, "mysql")

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return DBConnection(conn, "sqlite")


SCHEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS managers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    company_name TEXT DEFAULT 'My Company'
);

CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    emp_code TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    badge_code TEXT UNIQUE NOT NULL,
    department TEXT DEFAULT 'General',
    job_title TEXT DEFAULT '',
    photo_initials TEXT DEFAULT 'EM',
    photo_filename TEXT,
    created_at TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL,
    attendance_date TEXT NOT NULL,
    check_in_time TEXT,
    check_out_time TEXT,
    status TEXT DEFAULT 'present',
    marked_by TEXT DEFAULT 'scan',
    FOREIGN KEY (employee_id) REFERENCES employees(id),
    UNIQUE(employee_id, attendance_date)
);
"""

MYSQL_TABLE_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS managers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    email VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    company_name VARCHAR(255) DEFAULT 'My Company',
    UNIQUE KEY uq_manager_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS employees (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    email VARCHAR(255) NOT NULL,
    emp_code VARCHAR(64) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    badge_code VARCHAR(64) NOT NULL,
    department VARCHAR(128) DEFAULT 'General',
    job_title VARCHAR(128) DEFAULT '',
    photo_initials VARCHAR(8) DEFAULT 'EM',
    photo_filename VARCHAR(255) NULL,
    created_at DATETIME NULL,
    updated_at DATETIME NULL,
    UNIQUE KEY uq_employee_email (email),
    UNIQUE KEY uq_employee_code (emp_code),
    UNIQUE KEY uq_badge_code (badge_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS attendance (
    id INT AUTO_INCREMENT PRIMARY KEY,
    employee_id INT NOT NULL,
    attendance_date VARCHAR(10) NOT NULL,
    check_in_time VARCHAR(8) NULL,
    check_out_time VARCHAR(8) NULL,
    status VARCHAR(32) DEFAULT 'present',
    marked_by VARCHAR(32) DEFAULT 'scan',
    UNIQUE KEY uq_employee_date (employee_id, attendance_date),
    CONSTRAINT fk_attendance_employee
        FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]


def _table_columns(db, table):
    if db._engine == "mysql":
        return {row["Field"] for row in db.execute(f"DESCRIBE {table}").fetchall()}
    return {row["name"] for row in db.execute(f"PRAGMA table_info({table})").fetchall()}


def ensure_schema_updates(db):
    """Add newer columns to existing databases without dropping data."""
    current_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    employee_columns = _table_columns(db, "employees")
    if "created_at" not in employee_columns:
        if db._engine == "mysql":
            db.execute("ALTER TABLE employees ADD COLUMN created_at DATETIME NULL")
        else:
            db.execute("ALTER TABLE employees ADD COLUMN created_at TEXT")
    if "updated_at" not in employee_columns:
        if db._engine == "mysql":
            db.execute("ALTER TABLE employees ADD COLUMN updated_at DATETIME NULL")
        else:
            db.execute("ALTER TABLE employees ADD COLUMN updated_at TEXT")
    db.execute(
        "UPDATE employees SET created_at = COALESCE(created_at, ?), updated_at = COALESCE(updated_at, ?)",
        (current_ts, current_ts),
    )


def ensure_mysql_database():
    """Create the database if missing (connect without default schema)."""
    cfg = mysql_config()
    conn = _mysql_connect_with_startup_retry()
    try:
        with conn.cursor() as cur:
            db_name = cfg["database"].replace("`", "``")
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        conn.commit()
    finally:
        conn.close()


def init_schema(db):
    if use_mysql():
        for statement in MYSQL_TABLE_STATEMENTS:
            db.execute(statement)
    else:
        db._conn.executescript(SCHEMA_SQLITE)
    ensure_schema_updates(db)
    db.commit()


def clear_all_data(db):
    """Remove all employees, manager, and attendance records."""
    db.execute("DELETE FROM attendance")
    db.execute("DELETE FROM employees")
    db.execute("DELETE FROM managers")
    db.commit()
