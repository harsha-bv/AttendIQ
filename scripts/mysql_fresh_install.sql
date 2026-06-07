-- WARNING: Deletes ALL AttendIQ data and old school tables, then recreates company schema.
-- Run only if CREATE TABLE fails due to an old incompatible attendance schema.

DROP DATABASE IF EXISTS attendiq;

CREATE DATABASE attendiq
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE attendiq;

CREATE TABLE managers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    email VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    company_name VARCHAR(255) DEFAULT 'My Company',
    UNIQUE KEY uq_manager_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE employees (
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
    UNIQUE KEY uq_employee_email (email),
    UNIQUE KEY uq_employee_code (emp_code),
    UNIQUE KEY uq_badge_code (badge_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE attendance (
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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
