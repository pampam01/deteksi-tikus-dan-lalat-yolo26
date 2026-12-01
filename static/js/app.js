const state = {
  sourceType: "webcam",
  settingsInitialized: false,
  devicesLoaded: false,
};

const $ = (id) => document.getElementById(id);

function showToast(msg) {
  const toast = $("toast");
  toast.textContent = msg;
  toast.classList.remove("hidden");
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => toast.classList.add("hidden"), 2500);
}

async function postJson(url, body = {}) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return res.json();
}

function setSourceUI(sourceType) {
  state.sourceType = sourceType;
  document.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.source === sourceType);
  });
  $("webcam-input-wrap").classList.toggle("hidden", sourceType !== "webcam");
  $("esp32-input-wrap").classList.toggle("hidden", sourceType !== "esp32");
}

function setPill(el, text, level) {
  el.textContent = text;
  el.className = `pill pill-${level}`;
}

function populatePorts(ports, selectedPort) {
  const sel = $("serial-port");
  const current = sel.value || selectedPort;
  sel.innerHTML = "";

  const autoOpt = document.createElement("option");
  autoOpt.value = "AUTO";
  autoOpt.textContent = "Otomatis (USB Arduino / CH340)";
  sel.appendChild(autoOpt);

  if (!ports || ports.length === 0) {
    const emptyOpt = document.createElement("option");
    emptyOpt.value = "";
    emptyOpt.disabled = true;
    emptyOpt.textContent = "Belum ada port USB terdeteksi";
    sel.appendChild(emptyOpt);
  } else {
    ports.forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p.device;
      const tag = p.is_arduino_hint ? " [Arduino]" : "";
      opt.textContent = `${p.device}${tag} - ${p.description}`.slice(0, 44);
      sel.appendChild(opt);
    });
  }

  if (current && [...sel.options].some((o) => o.value === current)) {
    sel.value = current;
  }
}

async function refreshCameraDevices(selectedIndex = null) {
  try {
    const res = await fetch("/api/camera/devices");
    if (!res.ok) return;
    const data = await res.json();
    const sel = $("webcam-select");
    const keep = selectedIndex !== null ? String(selectedIndex) : sel.value;
    sel.innerHTML = "";

    (data.devices || []).forEach((dev) => {
      const opt = document.createElement("option");
      opt.value = String(dev.index);
      opt.textContent = dev.label;
      sel.appendChild(opt);
    });

    if (keep && [...sel.options].some((o) => o.value === keep)) {
      sel.value = keep;
    }
    state.devicesLoaded = true;
  } catch (e) {
    // ignore transient error
  }
}

function initSettingsOnce(data) {
  if (state.settingsInitialized) return;
  state.settingsInitialized = true;

  setSourceUI(data.camera.source_type || "webcam");
  $("esp32-url").value = data.camera.stream_url || "";
  if (!state.devicesLoaded) {
    refreshCameraDevices(data.camera.webcam_index ?? 0);
  }

  const modelSel = $("model-path");
  modelSel.innerHTML = "";
  (data.model.available || []).forEach((m) => {
    const opt = document.createElement("option");
    opt.value = m;
    opt.textContent = m;
    modelSel.appendChild(opt);
  });
  modelSel.value = data.model.path;
  $("img-size").value = String(data.model.image_size || 640);

  const active = new Set(data.model.active_classes || [0, 1]);
  $("cls-fly").checked = active.has(0);
  $("cls-rat").checked = active.has(1);
  $("chk-tracking").checked = Boolean(data.model.tracking);
  $("chk-mirror").checked = Boolean(data.camera.mirror);

  $("conf-slider").value = data.model.confidence;
  $("conf-val").textContent = Number(data.model.confidence).toFixed(2);
  $("iou-slider").value = data.model.iou;
  $("iou-val").textContent = Number(data.model.iou).toFixed(2);
  $("confirm-frames").value = data.model.confirm_frames;

  $("pump-duration").value = data.actuator.duration_ms;
  $("cooldown-sec").value = data.actuator.cooldown_seconds;
  $("chk-auto-trigger").checked = Boolean(data.actuator.auto_trigger);

  $("chk-roi").checked = Boolean(data.model.roi_enabled);
  $("roi-fields").classList.toggle("hidden", !data.model.roi_enabled);
  if (Array.isArray(data.model.roi) && data.model.roi.length === 4) {
    $("roi-x1").value = data.model.roi[0];
    $("roi-y1").value = data.model.roi[1];
    $("roi-x2").value = data.model.roi[2];
    $("roi-y2").value = data.model.roi[3];
  }

  populatePorts(data.serial.ports || [], data.serial.port);
  $("serial-baud").value = String(data.serial.baudrate || 115200);
}

function updateLiveUI(data) {
  initSettingsOnce(data);

  setPill($("pill-model"), data.model.ready ? "Model: Siap" : "Model: Gagal", data.model.ready ? "ok" : "danger");

  if (data.camera.connected) {
    const camLabel = data.camera.source_type === "webcam" ? `Kamera ${data.camera.webcam_index}` : "ESP32-CAM";
    setPill($("pill-camera"), camLabel, "ok");
  } else if (data.camera.running) {
    setPill($("pill-camera"), "Kamera: Menghubungkan", "warn");
  } else {
    setPill($("pill-camera"), "Kamera: Standby", "neutral");
  }

  if (data.serial.connected) {
    setPill($("pill-serial"), `Arduino: ${data.serial.port}`, "ok");
  } else {
    setPill($("pill-serial"), "Arduino: Terputus", "neutral");
  }

  const actState = data.actuator.state || "IDLE";
  const actLevel = actState === "ACTIVE" ? "danger" : actState === "COOLDOWN" ? "warn" : "ok";
  setPill($("pill-actuator"), `Aktuator: ${actState}`, actLevel);

  const flyCount = data.detection.counts?.fly ?? 0;
  const ratCount = data.detection.counts?.rat ?? 0;
  const totalCount = data.detection.total || 0;

  $("hud-fly").textContent = flyCount;
  $("hud-rat").textContent = ratCount;
  $("hud-stream-fps").textContent = Number(data.detection.stream_fps || 0).toFixed(1);
  $("hud-infer-fps").textContent = Number(data.detection.infer_fps || 0).toFixed(1);

  $("video-card").classList.toggle("alert-ring", totalCount > 0);
  const banner = $("hud-status-banner");
  banner.textContent = data.detection.message || "Area aman";
  banner.classList.toggle("alert", totalCount > 0);

  $("kpi-fly").textContent = flyCount;
  $("kpi-rat").textContent = ratCount;
  $("kpi-conf").textContent = Number(data.detection.max_conf || 0).toFixed(2);

  if (actState === "ACTIVE") {
    $("kpi-timer").textContent = `${data.actuator.remaining_active}s`;
  } else if (actState === "COOLDOWN") {
    $("kpi-timer").textContent = `${data.actuator.remaining_cooldown}s`;
  } else {
    $("kpi-timer").textContent = "Siap";
  }

  const msg = data.serial.connected
    ? `${data.serial.port} (${data.serial.arduino_state}) ${data.serial.last_message ? "- " + data.serial.last_message : ""}`
    : data.serial.last_error || "Serial standby";
  $("serial-last-msg").textContent = msg;

  $("stat-events").textContent = data.stats_today?.events ?? 0;
  $("stat-triggers").textContent = data.stats_today?.triggers ?? 0;
}

async function pollState() {
  try {
    const res = await fetch("/api/state");
    if (res.ok) {
      updateLiveUI(await res.json());
    }
  } catch (e) {
    // ignore transient poll error
  }
}

async function loadLogs() {
  try {
    const res = await fetch("/api/logs");
    if (!res.ok) return;
    const data = await res.json();
    const tbody = $("logs-body");
    const rows = data.logs || [];
    if (rows.length === 0) {
      tbody.innerHTML = '<tr><td colspan="7" class="empty-row">Belum ada data deteksi.</td></tr>';
      return;
    }
    tbody.innerHTML = rows
      .map(
        (r) => `
      <tr>
        <td>${r.timestamp || ""}</td>
        <td>${r.detected_classes || "-"}</td>
        <td>${r.fly_count ?? 0}</td>
        <td>${r.rat_count ?? 0}</td>
        <td>${Number(r.confidence_max || 0).toFixed(2)}</td>
        <td>${Number(r.inference_fps || 0).toFixed(1)}</td>
        <td>${r.actuator_triggered ? "AKTIF" : "TERCATAT"}</td>
      </tr>`
      )
      .join("");
  } catch (e) {
    // ignore
  }
}

function collectModelSettings() {
  const classes = [];
  if ($("cls-fly").checked) classes.push(0);
  if ($("cls-rat").checked) classes.push(1);
  if (classes.length === 0) {
    classes.push(0, 1);
    $("cls-fly").checked = true;
    $("cls-rat").checked = true;
  }
  return {
    model_path: $("model-path").value,
    image_size: Number($("img-size").value),
    classes,
    tracking: $("chk-tracking").checked,
    mirror: $("chk-mirror").checked,
    confidence: Number($("conf-slider").value),
    iou: Number($("iou-slider").value),
    confirm_frames: Number($("confirm-frames").value),
  };
}

function collectActuatorSettings() {
  return {
    duration_ms: Number($("pump-duration").value),
    cooldown_seconds: Number($("cooldown-sec").value),
    auto_trigger: $("chk-auto-trigger").checked,
    roi_enabled: $("chk-roi").checked,
    roi_x1: Number($("roi-x1").value),
    roi_y1: Number($("roi-y1").value),
    roi_x2: Number($("roi-x2").value),
    roi_y2: Number($("roi-y2").value),
  };
}

document.addEventListener("DOMContentLoaded", () => {
  // Tabs
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      $("tab-" + btn.dataset.tab).classList.add("active");
    });
  });

  // Camera source switch
  document.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => setSourceUI(btn.dataset.source));
  });

  // Auto-switch when changing camera device in dropdown
  $("webcam-select").addEventListener("change", async () => {
    if (state.sourceType === "webcam") {
      await postJson("/api/camera/start", {
        source_type: "webcam",
        webcam_index: Number($("webcam-select").value || 0),
      });
      showToast("Beralih ke Kamera " + $("webcam-select").value);
      pollState();
    }
  });

  $("btn-scan-cams").addEventListener("click", async () => {
    await refreshCameraDevices();
    showToast("Daftar kamera diperbarui");
  });

  $("conf-slider").addEventListener("input", (e) => {
    $("conf-val").textContent = Number(e.target.value).toFixed(2);
  });
  $("iou-slider").addEventListener("input", (e) => {
    $("iou-val").textContent = Number(e.target.value).toFixed(2);
  });
  $("chk-roi").addEventListener("change", (e) => {
    $("roi-fields").classList.toggle("hidden", !e.target.checked);
  });

  $("btn-cam-start").addEventListener("click", async () => {
    await postJson("/api/camera/start", {
      source_type: state.sourceType,
      webcam_index: Number($("webcam-select").value || 0),
      stream_url: $("esp32-url").value,
    });
    showToast("Kamera dijalankan");
    pollState();
  });

  $("btn-cam-stop").addEventListener("click", async () => {
    await postJson("/api/camera/stop");
    showToast("Kamera dihentikan");
    pollState();
  });

  $("btn-cam-capture").addEventListener("click", async () => {
    const res = await postJson("/api/camera/capture");
    showToast(res.ok ? res.message : res.error || "Gagal capture");
    pollState();
    loadLogs();
  });

  $("file-upload").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    await postJson("/api/camera/stop");
    const form = new FormData();
    form.append("file", file);
    const res = await fetch("/api/infer/image", { method: "POST", body: form });
    const data = await res.json();
    showToast(data.ok ? data.message : data.error || "Gagal inferensi foto");
    pollState();
    e.target.value = "";
  });

  $("btn-save-model").addEventListener("click", async () => {
    await postJson("/api/settings", collectModelSettings());
    showToast("Konfigurasi model diperbarui");
    pollState();
  });

  $("btn-save-actuator").addEventListener("click", async () => {
    await postJson("/api/settings", collectActuatorSettings());
    showToast("Pengaturan aktuator & ROI disimpan");
    pollState();
  });

  $("chk-auto-trigger").addEventListener("change", async () => {
    await postJson("/api/settings", { auto_trigger: $("chk-auto-trigger").checked });
    showToast($("chk-auto-trigger").checked ? "Auto-trigger aktif" : "Auto-trigger nonaktif");
  });

  $("btn-refresh-ports").addEventListener("click", async () => {
    const res = await fetch("/api/serial/ports");
    const data = await res.json();
    populatePorts(data.ports || [], $("serial-port").value);
    showToast("Daftar port diperbarui");
  });

  $("btn-serial-connect").addEventListener("click", async () => {
    const res = await postJson("/api/serial/connect", {
      port: $("serial-port").value,
      baudrate: Number($("serial-baud").value),
    });
    showToast(res.ok ? `Terhubung ke ${res.serial.port}` : res.serial.last_error || "Gagal terhubung");
    pollState();
  });

  $("btn-serial-disconnect").addEventListener("click", async () => {
    await postJson("/api/serial/disconnect");
    showToast("Serial diputus");
    pollState();
  });

  $("btn-serial-ping").addEventListener("click", async () => {
    const res = await postJson("/api/serial/command", { command: "PING" });
    showToast(res.ok ? "Ping terkirim" : "Serial belum terhubung");
  });

  document.querySelectorAll(".cmd-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const cmd = btn.dataset.cmd;
      const res = await postJson("/api/serial/command", { command: cmd });
      showToast(res.ok ? `Perintah ${cmd} terkirim` : "Serial belum terhubung");
      pollState();
    });
  });

  $("btn-estop").addEventListener("click", async () => {
    await postJson("/api/actuator/emergency_stop");
    showToast("Emergency Stop diaktifkan");
    pollState();
  });

  $("btn-clear-logs").addEventListener("click", async () => {
    await postJson("/api/logs/clear");
    loadLogs();
    pollState();
    showToast("Log dihapus");
  });

  pollState();
  loadLogs();
  setInterval(pollState, 650);
  setInterval(loadLogs, 3500);
});
