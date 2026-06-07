const AttendIQScanner = (function () {
  let currentAction = "check_in";
  let html5QrCode = null;
  let scanning = false;
  let scanActive = false;
  let selectedCameraId = null;
  const recent = [];

  const BADGE_CODE_RE = /BADGE-[A-Z0-9]+-[A-F0-9]+/i;
  const LOCAL_HOST_RE = /^(localhost|127\.0\.0\.1|\[::1\])$/i;

  function getResultEl() {
    return document.getElementById("scanResult");
  }

  function setTabs() {
    document.querySelectorAll(".scan-mode-tabs .tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        document
          .querySelectorAll(".scan-mode-tabs .tab")
          .forEach((t) => t.classList.remove("active"));
        tab.classList.add("active");
        currentAction = tab.dataset.action;
      });
    });
  }

  function showResult(success, title, message, extra) {
    const el = getResultEl();
    if (!el) return;
    el.className = "scan-result " + (success ? "success" : "error");
    const icon = success ? "\u2705" : "\u26a0\ufe0f";
    el.innerHTML =
      '<div class="scan-result-icon">' +
      icon +
      "</div><h3>" +
      title +
      "</h3><p>" +
      message +
      "</p>" +
      (extra || "");
  }

  function addRecent(text) {
    const container = document.getElementById("recentScans");
    if (!container) return;
    recent.unshift(text);
    if (recent.length > 5) recent.pop();
    container.innerHTML =
      "<h3>Recent scans</h3>" +
      recent.map((t) => '<div class="recent-item">' + t + "</div>").join("");
  }

  function extractCardCode(raw) {
    const text = (raw || "").trim();
    if (!text) return "";
    const match = text.match(BADGE_CODE_RE);
    if (match) return match[0].toUpperCase();
    return text.toUpperCase();
  }

  async function processScan(cardCode) {
    const code = extractCardCode(cardCode);
    if (!code) return;

    showResult(true, "Processing\u2026", "Verifying employee badge\u2026");

    try {
      const res = await fetch("/api/scan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ card_code: code, action: currentAction }),
      });
      const data = await res.json();

      if (data.success) {
        const extra =
          '<div class="time-badge">' +
          data.date +
          " \u00b7 " +
          data.time +
          "</div><p><strong>" +
          (data.employee || {}).name +
          "</strong> \u00b7 " +
          ((data.employee || {}).emp_code || "") +
          "</p>";
        showResult(
          true,
          data.action === "check_in" ? "Checked In" : "Checked Out",
          data.message,
          extra
        );
        addRecent(
          data.time +
            " \u2014 " +
            (data.employee || {}).name +
            " (" +
            data.action.replace("_", " ") +
            ")"
        );
      } else {
        showResult(false, "Scan Failed", data.message || "Unknown error");
      }
    } catch (err) {
      showResult(false, "Network Error", "Could not reach the server.");
    }
  }

  function onScanSuccess(decodedText) {
    if (scanning) return;
    scanning = true;
    processScan(decodedText).finally(() => {
      setTimeout(() => {
        scanning = false;
      }, 2500);
    });
  }

  function updateCameraButton(isRunning) {
    const btn = document.getElementById("cameraToggle");
    if (!btn) return;
    btn.textContent = isRunning ? "Stop Camera" : "Start Camera";
    btn.disabled = false;
  }

  function setCameraSelectMessage(message) {
    const select = document.getElementById("cameraSelect");
    if (!select) return;
    select.innerHTML = "";
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = message;
    select.appendChild(opt);
  }

  function isSecureCameraContext() {
    return (
      window.isSecureContext ||
      window.location.protocol === "https:" ||
      LOCAL_HOST_RE.test(window.location.hostname)
    );
  }

  function getLocalhostUrl() {
    return (
      window.location.protocol +
      "//localhost" +
      (window.location.port ? ":" + window.location.port : "") +
      window.location.pathname
    );
  }

  function cameraUnavailableMessage(err) {
    if (!isSecureCameraContext()) {
      return (
        "Browser camera access requires HTTPS or localhost. Open this page at " +
        getLocalhostUrl() +
        " on this computer, then allow camera permission."
      );
    }

    const name = (err && err.name) || "";
    if (name === "NotAllowedError" || name === "PermissionDeniedError") {
      return "Camera permission was blocked. Allow camera access from the browser address bar, then press Start Camera again.";
    }
    if (name === "NotFoundError" || name === "DevicesNotFoundError") {
      return "No camera was found. Connect or enable a webcam, then reload this page.";
    }
    if (name === "NotReadableError" || name === "TrackStartError") {
      return "The camera is already in use by another app. Close that app, then try again.";
    }
    if (name === "OverconstrainedError" || name === "ConstraintNotSatisfiedError") {
      return "This camera did not accept the selected settings. Try another camera from the list.";
    }
    return "Allow camera access in the browser, pick a camera from the list, or enter the code manually.";
  }

  function getScanConfig() {
    return {
      fps: 12,
      qrbox: function (viewfinderWidth, viewfinderHeight) {
        const minEdge = Math.min(viewfinderWidth, viewfinderHeight);
        const size = Math.max(200, Math.floor(minEdge * 0.75));
        return { width: size, height: size };
      },
      aspectRatio: 1.333,
      disableFlip: false,
      rememberLastUsedCamera: true,
    };
  }

  async function requestCameraPermission() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      return false;
    }
    if (!isSecureCameraContext()) {
      setCameraSelectMessage("Use localhost or HTTPS");
      return false;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: true,
        audio: false,
      });
      stream.getTracks().forEach((track) => track.stop());
      return true;
    } catch (err) {
      return false;
    }
  }

  async function populateCameraList() {
    const select = document.getElementById("cameraSelect");
    if (!select || typeof Html5Qrcode === "undefined") return;

    let cameras = [];
    try {
      cameras = await Html5Qrcode.getCameras();
    } catch (err) {
      setCameraSelectMessage("Camera list unavailable");
      selectedCameraId = null;
      return;
    }
    select.innerHTML = "";
    if (!cameras || !cameras.length) {
      setCameraSelectMessage("No camera found");
      selectedCameraId = null;
      return;
    }

    cameras.forEach((cam, index) => {
      const opt = document.createElement("option");
      opt.value = cam.id;
      opt.textContent = cam.label || "Camera " + (index + 1);
      select.appendChild(opt);
    });

    const preferred =
      cameras.find((c) => /webcam|integrated|user|front|laptop|built.?in/i.test(c.label || "")) ||
      cameras[0] ||
      cameras.find((c) => /back|rear|environment/i.test(c.label || ""));
    selectedCameraId = preferred.id;
    select.value = selectedCameraId;
  }

  function getCameraStartCandidates() {
    const candidates = [];
    if (selectedCameraId) {
      candidates.push(selectedCameraId);
      candidates.push({ deviceId: { exact: selectedCameraId } });
    }
    candidates.push({ facingMode: "user" });
    candidates.push({ facingMode: { ideal: "user" } });
    candidates.push({ facingMode: "environment" });
    return candidates;
  }

  async function startCamera() {
    const readerEl = document.getElementById("qr-reader");
    if (!readerEl) return;

    if (typeof Html5Qrcode === "undefined") {
      showResult(
        false,
        "Scanner library missing",
        "Reload the page or check your internet connection. The QR scanner library did not load."
      );
      updateCameraButton(false);
      return;
    }

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      showResult(false, "Camera unsupported", "This browser does not support webcam scanning.");
      updateCameraButton(false);
      return;
    }

    if (!isSecureCameraContext()) {
      showResult(false, "Camera blocked by browser", cameraUnavailableMessage());
      updateCameraButton(false);
      return;
    }

    if (!html5QrCode) {
      html5QrCode = new Html5Qrcode("qr-reader", { verbose: false });
    }

    const select = document.getElementById("cameraSelect");
    if (select && select.value) {
      selectedCameraId = select.value;
    }

    const config = getScanConfig();
    const camerasWereLoaded = !!selectedCameraId;

    let lastErr = null;
    try {
      if (scanActive) {
        await html5QrCode.stop();
        scanActive = false;
      }

      if (!camerasWereLoaded) {
        await populateCameraList();
      }

      const candidates = getCameraStartCandidates();
      for (const cameraConfig of candidates) {
        try {
          await html5QrCode.start(cameraConfig, config, onScanSuccess, () => {});
          scanActive = true;
          updateCameraButton(true);
          showResult(
            true,
            "Camera ready",
            "Hold the ID card QR code inside the box. Use good lighting and keep it steady."
          );
          return;
        } catch (err) {
          lastErr = err;
        }
      }

      throw lastErr;
    } catch (err) {
      if (html5QrCode) {
        try {
          await html5QrCode.stop();
        } catch (stopErr) {
          /* ignore */
        }
      }
      scanActive = false;
      updateCameraButton(false);
      showResult(false, "Camera unavailable", cameraUnavailableMessage(err));
    }
  }

  async function stopCamera() {
    if (!html5QrCode || !scanActive) return;
    try {
      await html5QrCode.stop();
      html5QrCode.clear();
    } catch (err) {
      /* ignore */
    }
    scanActive = false;
    updateCameraButton(false);
  }

  function bindManual() {
    const btn = document.getElementById("manualSubmit");
    const input = document.getElementById("manualCode");
    if (btn && input) {
      btn.addEventListener("click", () => processScan(input.value));
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") processScan(input.value);
      });
    }
  }

  function bindCameraToggle() {
    const btn = document.getElementById("cameraToggle");
    if (!btn) return;
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      if (scanActive) {
        await stopCamera();
        btn.disabled = false;
      } else {
        await startCamera();
      }
    });
  }

  function bindCameraSelect() {
    const select = document.getElementById("cameraSelect");
    if (!select) return;
    select.addEventListener("change", async () => {
      selectedCameraId = select.value;
      if (scanActive) {
        await stopCamera();
        await startCamera();
      }
    });
  }

  document.addEventListener("DOMContentLoaded", async () => {
    setTabs();
    bindManual();
    bindCameraToggle();
    bindCameraSelect();

    if (!isSecureCameraContext()) {
      setCameraSelectMessage("Use localhost or HTTPS");
      showResult(false, "Camera blocked by browser", cameraUnavailableMessage());
      return;
    }

    showResult(
      true,
      "Starting camera",
      "Allow camera access if your browser asks for permission."
    );

    await startCamera();
  });

  return { processScan, startCamera, stopCamera };
})();

window.AttendIQScanner = AttendIQScanner;
