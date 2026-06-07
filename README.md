# AttendIQ - Smart Attendance Management System

AttendIQ is a web-based company attendance system with separate manager and employee portals, badge QR scanning, and automatic date/time stamping for every check-in and check-out.

## Features

- Manager portal: dashboard, live attendance, scanner kiosk, employee badges with QR codes
- Employee portal: personal dashboard, scan/check-in, attendance history
- Badge scanning: webcam QR scanner plus manual badge code entry
- Real-time timestamps: records use the server's current date and time
- SQLite by default, with optional MySQL/MariaDB support

## Tech Stack

- Backend: Python 3 + Flask
- Database: SQLite or MySQL/MariaDB
- Frontend: HTML, CSS, JavaScript
- QR: html5-qrcode, qrcodejs, Python qrcode

## Quick Start

```bash
cd AttendIQ
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

If this is a fresh database, visit `/manager/setup` first to create the first manager account.

## Demo Data

Set `SEED_DEMO=true` in `.env` before the first run to create demo accounts:

| Role | Email | Password |
|------|-------|----------|
| Manager | manager@company.com | manager123 |
| Employee | priya@company.com | employee123 |

Additional demo employees: `james@company.com`, `sam@company.com` with password `employee123`.

## Badge Codes

Badge QR values use this format:

```text
BADGE-EMP001-A7F2
```

The QR code must contain the exact badge code string, not only the employee ID.

## Project Structure

```text
AttendIQ/
|-- app.py
|-- database.py
|-- attendiq.db
|-- requirements.txt
|-- database/
|   `-- schema.sql
|-- scripts/
|-- static/
|   |-- css/style.css
|   `-- js/
`-- templates/
    |-- manager/
    `-- employee/
```

## MySQL / MariaDB Setup

SQLite is the easiest local default. For MySQL or MariaDB, set `.env`:

```env
DB_ENGINE=mysql
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_password
MYSQL_DATABASE=attendiq
```

On startup, the app creates the MySQL database and tables if they do not exist. On Windows, if local MySQL is stopped, AttendIQ will try common service names like `MySQL80`, `MySQL`, `mysql`, `MariaDB`, and `mariadb`, then try XAMPP at `C:\xampp\mysql\bin\mysqld.exe`. If your service uses a custom name, add it:

```env
MYSQL_SERVICE=MySQL80
```

If you use a portable or custom MySQL install, point the app at `mysqld.exe`:

```env
MYSQLD_PATH=C:\xampp\mysql\bin\mysqld.exe
MYSQLD_DEFAULTS_FILE=C:\xampp\mysql\bin\my.ini
```

You can still create the schema manually with `python scripts/setup_mysql.py` or `mysql -u root -p < database/schema.sql`.

Use `scripts/mysql_fresh_install.sql` only when you intentionally want to delete and recreate the whole MySQL database.

## API

Manager session required:

```http
POST /api/employees
Content-Type: application/json

{
  "name": "Priya Sharma",
  "email": "priya@company.com",
  "emp_code": "EMP006",
  "password": "employee123",
  "department": "Engineering",
  "job_title": "Developer"
}
```

Scan endpoint:

```http
POST /api/scan
Content-Type: application/json

{
  "badge_code": "BADGE-EMP006-B4E2",
  "action": "check_in"
}
```
