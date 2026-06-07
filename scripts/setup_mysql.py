"""
Create MySQL database and AttendIQ tables (Windows-friendly).

Usage (from project folder, venv activated):
  set DB_ENGINE=mysql
  set MYSQL_PASSWORD=your_password
  python scripts/setup_mysql.py

Or pass password as argument:
  python scripts/setup_mysql.py your_password
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))

import pymysql

HOST = os.environ.get("MYSQL_HOST", "127.0.0.1")
PORT = int(os.environ.get("MYSQL_PORT", "3306"))
USER = os.environ.get("MYSQL_USER", "root")
PASSWORD = os.environ.get("MYSQL_PASSWORD", "")
if len(sys.argv) > 1:
    PASSWORD = sys.argv[1]
DATABASE = os.environ.get("MYSQL_DATABASE", "attendiq")

STATEMENTS = [
    f"CREATE DATABASE IF NOT EXISTS `{DATABASE}` "
    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci",
    f"USE `{DATABASE}`",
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


def main():
    print(f"Connecting to MySQL at {HOST}:{PORT} as {USER}...")
    conn = pymysql.connect(
        host=HOST,
        port=PORT,
        user=USER,
        password=PASSWORD,
        charset="utf8mb4",
    )
    try:
        with conn.cursor() as cur:
            for sql in STATEMENTS:
                print(f"Running: {sql[:60].strip()}...")
                cur.execute(sql)
        conn.commit()
        print(f"\nSuccess. Database `{DATABASE}` is ready with tables:")
        print("  - managers")
        print("  - employees")
        print("  - attendance")
        print("\nSet these in your .env file, then run: python app.py")
        print(f"  DB_ENGINE=mysql")
        print(f"  MYSQL_HOST={HOST}")
        print(f"  MYSQL_USER={USER}")
        print(f"  MYSQL_PASSWORD=***")
        print(f"  MYSQL_DATABASE={DATABASE}")
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        main()
    except pymysql.Error as e:
        print(f"\nMySQL error: {e}", file=sys.stderr)
        print(
            "\nTips:\n"
            "  1. Start MySQL (XAMPP/WAMP/MySQL service).\n"
            "  2. Check user/password in .env or run:\n"
            "     python scripts/setup_mysql.py YOUR_PASSWORD\n"
            "  3. If old school tables exist, run scripts/mysql_fresh_install.sql first.\n",
            file=sys.stderr,
        )
        sys.exit(1)
