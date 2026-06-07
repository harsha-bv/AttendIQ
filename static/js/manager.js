const AttendIQ = (function () {
  let employeeRefreshTimer = null;
  let attendanceRefreshTimer = null;
  let dashboardRefreshTimer = null;

  function escapeHtml(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (char) {
      return {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
      }[char];
    });
  }

  function avatarHtml(person) {
    if (person.photo_url) {
      return '<img src="' + escapeHtml(person.photo_url) + '" alt="" class="id-photo">';
    }
    return escapeHtml(person.photo_initials || person.initials || "??");
  }

  async function fetchToday() {
    const res = await fetch("/api/attendance/today");
    if (res.status === 401) {
      window.location.href = "/manager/login";
      return { records: [] };
    }
    return res.json();
  }

  async function fetchEmployees() {
    const res = await fetch("/api/employees");
    if (res.status === 401) {
      window.location.href = "/manager/login";
      return { employees: [] };
    }
    return res.json();
  }

  async function fetchStats() {
    const res = await fetch("/api/stats");
    if (res.status === 401) {
      window.location.href = "/manager/login";
      return null;
    }
    return res.json();
  }

  function renderTodayList(records) {
    const el = document.getElementById("todayList");
    if (!el) return;
    if (!records.length) {
      el.innerHTML = '<p class="muted">No check-ins yet today.</p>';
      return;
    }
    el.innerHTML = records
      .map(function (r) {
        var sub = r.emp_code + " - " + r.department;
        if (r.job_title) sub += " - " + r.job_title;
        return (
          '<div class="att-row">' +
          '<div class="avatar">' +
          avatarHtml(r) +
          '</div><div class="att-row-info"><strong>' +
          escapeHtml(r.name) +
          "</strong><small>" +
          escapeHtml(sub) +
          '</small></div><div class="att-times"><span>In: ' +
          escapeHtml(r.check_in_time || "-") +
          '</span><span>Out: ' +
          escapeHtml(r.check_out_time || "-") +
          "</span></div></div>"
        );
      })
      .join("")
      .replace(/<div class="att-row">/g, '<div class="att-row">');
  }

  async function loadDashboard() {
    const data = await fetchToday();
    renderTodayList(data.records || []);
    const dateEl = document.getElementById("attendanceDate");
    if (dateEl) dateEl.textContent = data.date;
    await loadStats();
  }

  async function loadStats() {
    const stats = await fetchStats();
    if (!stats) return;
    const totalEl = document.getElementById("statTotalEmployees");
    const presentEl = document.getElementById("statPresentToday");
    const checkedOutEl = document.getElementById("statCheckedOut");
    const absentEl = document.getElementById("statAbsentToday");
    if (totalEl) totalEl.textContent = stats.total_employees;
    if (presentEl) presentEl.textContent = stats.present;
    if (checkedOutEl) checkedOutEl.textContent = stats.checked_out;
    if (absentEl) absentEl.textContent = stats.absent;
  }

  async function loadAttendanceTable() {
    const data = await fetchToday();
    const tbody = document.getElementById("attendanceBody");
    const dateEl = document.getElementById("attendanceDate");
    if (dateEl) dateEl.textContent = data.date;
    if (!tbody) return;
    if (!data.records.length) {
      tbody.innerHTML =
        '<tr><td colspan="7" class="muted">No attendance recorded today.</td></tr>';
      return;
    }
    tbody.innerHTML = data.records
      .map(function (r) {
        return (
          "<tr><td><strong>" +
          escapeHtml(r.name) +
          '</strong></td><td class="mono">' +
          escapeHtml(r.emp_code) +
          "</td><td>" +
          escapeHtml(r.department) +
          '</td><td class="mono">' +
          escapeHtml(r.attendance_date) +
          '</td><td class="mono">' +
          escapeHtml(r.check_in_time || "-") +
          '</td><td class="mono">' +
          escapeHtml(r.check_out_time || "-") +
          '</td><td><span class="pill pill-present">' +
          escapeHtml(r.status || "present") +
          "</span></td></tr>"
        );
      })
      .join("");
  }

  function printAllEmployeeCards() {
    document.body.classList.remove("print-single-card");
    document.querySelectorAll(".physical-id-card").forEach(function (card) {
      card.classList.remove("print-target");
    });
    window.print();
  }

  function printEmployeeCard(employeeId) {
    document.body.classList.add("print-single-card");
    document.querySelectorAll(".physical-id-card").forEach(function (card) {
      card.classList.toggle("print-target", card.dataset.employeeId === String(employeeId));
    });
    window.print();
  }

  async function deleteEmployee(employeeId, employeeName) {
    const ok = window.confirm(
      "Delete " + employeeName + "? This removes the employee and their attendance records."
    );
    if (!ok) return;

    const res = await fetch("/api/employees/" + encodeURIComponent(employeeId), {
      method: "DELETE",
    });
    const data = await res.json().catch(function () {
      return {};
    });
    if (!res.ok || !data.success) {
      window.alert(data.message || "Unable to delete employee.");
      return;
    }
    await loadEmployeeCards();
  }

  function bindEmployeeActions() {
    const printAllBtn = document.getElementById("printAllCardsBtn");
    if (printAllBtn) printAllBtn.onclick = printAllEmployeeCards;

    document.querySelectorAll("[data-print-employee]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        printEmployeeCard(btn.dataset.printEmployee);
      });
    });

    document.querySelectorAll("[data-delete-employee]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        deleteEmployee(btn.dataset.deleteEmployee, btn.dataset.employeeName || "this employee");
      });
    });
  }

  async function loadEmployeeCards() {
    const grid = document.getElementById("employeeCards");
    if (!grid) return;
    const data = await fetchEmployees();
    if (!data.employees || !data.employees.length) {
      grid.innerHTML = '<p class="muted">No employees found. Add your team first.</p>';
      return;
    }
    grid.innerHTML = data.employees
      .map(function (e) {
        var status = e.check_in_time ? "In: " + e.check_in_time : "Not checked in today";
        if (e.check_out_time) status += " - Out: " + e.check_out_time;
        return (
          '<article class="physical-id-card" data-employee-id="' +
          e.id +
          '">' +
          '<div class="id-card-top"><span class="id-card-brand">ATTENDIQ</span>' +
          '<div class="id-card-qr" id="qr-' +
          e.id +
          '"></div></div>' +
          '<div class="id-card-employee"><div class="avatar">' +
          avatarHtml(e) +
          "</div><div><strong>" +
          escapeHtml(e.name) +
          "</strong><span>" +
          escapeHtml(e.emp_code) +
          " - " +
          escapeHtml(e.department) +
          '</span></div></div><code class="id-card-code">' +
          escapeHtml(e.badge_code) +
          '</code><p class="muted id-card-status">' +
          escapeHtml(status) +
          '</p><div class="id-card-actions"><a href="/qr/' +
          encodeURIComponent(e.badge_code) +
          '.png" download="badge-' +
          escapeHtml(e.emp_code) +
          '.png" class="btn btn-ghost btn-sm">Download QR</a>' +
          '<button type="button" class="btn btn-ghost btn-sm" data-print-employee="' +
          e.id +
          '">Print ID</button>' +
          '<button type="button" class="btn btn-danger btn-sm" data-delete-employee="' +
          e.id +
          '" data-employee-name="' +
          escapeHtml(e.name) +
          '">Delete</button></div></article>'
        );
      })
      .join("")
      .replace(/<\/div><code/g, "</div><code")
      .replace(/<div><strong>/g, "<div><strong>")
      .replace(/<\/div><code/g, "</div><code")
      .replace(/<div class="att-row">/g, "<div class=\"att-row\">");
    data.employees.forEach(function (e) {
      const el = document.getElementById("qr-" + e.id);
      if (el && typeof QRCode !== "undefined") {
        new QRCode(el, {
          text: e.badge_code,
          width: 72,
          height: 72,
          colorDark: "#0f172a",
          colorLight: "#ffffff",
        });
      }
    });
    bindEmployeeActions();
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (document.getElementById("todayList")) {
      loadDashboard();
      clearInterval(dashboardRefreshTimer);
      dashboardRefreshTimer = setInterval(loadDashboard, 30000);
    }
    if (document.getElementById("attendanceBody")) {
      loadAttendanceTable();
      clearInterval(attendanceRefreshTimer);
      attendanceRefreshTimer = setInterval(loadAttendanceTable, 30000);
    }
    if (document.getElementById("employeeCards")) {
      loadEmployeeCards();
      clearInterval(employeeRefreshTimer);
      employeeRefreshTimer = setInterval(loadEmployeeCards, 60000);
    }
  });

  window.addEventListener("afterprint", function () {
    document.body.classList.remove("print-single-card");
    document.querySelectorAll(".physical-id-card").forEach(function (card) {
      card.classList.remove("print-target");
    });
  });

  return { loadAttendanceTable, loadEmployeeCards, loadDashboard };
})();

window.AttendIQ = AttendIQ;
