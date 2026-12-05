"use strict";

const POLL_INTERVAL_MS = 5000;
const API_KEY_STORAGE_KEY = "rmm_api_key";

const state = {
  apiKey: localStorage.getItem(API_KEY_STORAGE_KEY) || "",
  devices: [],
  logs: [],
  selectedDeviceId: null,
  selectedLogId: null,
  followLatestLog: true,
  filterLogsByDevice: false,
  aiAnalyses: {},
  analyzingLogId: null,
  pollTimer: null,
  isFetching: false,
};

const els = {
  statTotal: document.getElementById("stat-total"),
  statOnline: document.getElementById("stat-online"),
  statOffline: document.getElementById("stat-offline"),
  lastSync: document.getElementById("last-sync"),
  devicesBadge: document.getElementById("devices-badge"),
  devicesContainer: document.getElementById("devices-container"),
  selectedDeviceInfo: document.getElementById("selected-device-info"),
  actionFeedback: document.getElementById("action-feedback"),
  quickActionButtons: document.querySelectorAll(".quick-action-btn"),
  terminalOutput: document.getElementById("terminal-output"),
  terminalMeta: document.getElementById("terminal-meta"),
  terminalStatusBadge: document.getElementById("terminal-status-badge"),
  btnAnalyzeAi: document.getElementById("btn-analyze-ai"),
  btnAnalyzeAiLabel: document.getElementById("btn-analyze-ai-label"),
  aiAnalysisPanel: document.getElementById("ai-analysis-panel"),
  aiAnalysisMeta: document.getElementById("ai-analysis-meta"),
  aiAnalysisContent: document.getElementById("ai-analysis-content"),
  btnCopyTerminal: document.getElementById("btn-copy-terminal"),
  auditLogsTbody: document.getElementById("audit-logs-tbody"),
  toggleFilterDevice: document.getElementById("toggle-filter-device"),
  alertBanner: document.getElementById("alert-banner"),
  btnRefreshNow: document.getElementById("btn-refresh-now"),
  btnOpenAuth: document.getElementById("btn-open-auth"),
  authBtnLabel: document.getElementById("auth-btn-label"),
  authModal: document.getElementById("auth-modal"),
  btnCloseAuth: document.getElementById("btn-close-auth"),
  btnClearAuth: document.getElementById("btn-clear-auth"),
  authForm: document.getElementById("auth-form"),
  apiKeyInput: document.getElementById("api-key-input"),
};

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatTimestamp(isoString) {
  if (!isoString) return "-";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return date.toLocaleString("id-ID", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function formatRelativeTime(isoString) {
  if (!isoString) return "-";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  const diffSec = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
  if (diffSec < 60) return `${diffSec} detik lalu`;
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin} menit lalu`;
  const diffHour = Math.floor(diffMin / 60);
  return `${diffHour} jam lalu`;
}

function getUsageBarColor(percent) {
  if (percent >= 90) return "bg-rose-500";
  if (percent >= 70) return "bg-amber-400";
  return "bg-emerald-400";
}

function getDiskStatus(freeGb) {
  // Visual capacity bar scaled to 256 GB reference so low free space is clearly visible
  const referenceGb = 256;
  const widthPct = Math.max(4, Math.min(100, Math.round((freeGb / referenceGb) * 100)));
  let barColor = "bg-cyan-400";
  if (freeGb < 10) barColor = "bg-rose-500";
  else if (freeGb < 30) barColor = "bg-amber-400";
  return { widthPct, barColor };
}

function showAlert(message, type = "warning") {
  const styles = {
    warning: "border-amber-500/40 bg-amber-500/10 text-amber-200",
    error: "border-rose-500/40 bg-rose-500/10 text-rose-200",
    info: "border-cyan-500/40 bg-cyan-500/10 text-cyan-200",
  };
  els.alertBanner.className = `rounded-xl border px-4 py-3 text-sm ${styles[type] || styles.warning}`;
  els.alertBanner.textContent = message;
  els.alertBanner.classList.remove("hidden");
}

function hideAlert() {
  els.alertBanner.classList.add("hidden");
}

function updateAuthButtonState() {
  if (state.apiKey) {
    els.authBtnLabel.textContent = "API Key Aktif";
    els.btnOpenAuth.className =
      "inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-300 transition hover:bg-emerald-500/20";
  } else {
    els.authBtnLabel.textContent = "Set API Key";
    els.btnOpenAuth.className =
      "inline-flex items-center gap-1.5 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs font-medium text-amber-300 transition hover:bg-amber-500/20";
  }
}

function openAuthModal() {
  els.apiKeyInput.value = state.apiKey;
  els.authModal.classList.remove("hidden");
  els.authModal.classList.add("flex");
  els.apiKeyInput.focus();
}

function closeAuthModal() {
  els.authModal.classList.add("hidden");
  els.authModal.classList.remove("flex");
}

async function apiFetch(path, options = {}) {
  if (!state.apiKey) {
    throw new Error("API_KEY_MISSING");
  }

  const headers = {
    "X-API-Key": state.apiKey,
    ...(options.headers || {}),
  };

  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(path, { ...options, headers });
  if (response.status === 401) {
    throw new Error("UNAUTHORIZED");
  }
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const errJson = await response.json();
      if (errJson.detail) detail = errJson.detail;
    } catch (_) {
      // ignore non-JSON error body
    }
    throw new Error(detail);
  }
  return response.json();
}

function renderStats() {
  const total = state.devices.length;
  const online = state.devices.filter((d) => d.status.toLowerCase() === "online").length;
  const offline = total - online;

  els.statTotal.textContent = String(total);
  els.statOnline.textContent = String(online);
  els.statOffline.textContent = String(offline);
  els.devicesBadge.textContent = `${total} Perangkat`;
}

function renderDevices() {
  if (state.devices.length === 0) {
    els.devicesContainer.innerHTML = `
      <div class="col-span-full rounded-2xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center">
        <p class="text-sm font-medium text-slate-300">Belum ada perangkat agen yang terdaftar.</p>
        <p class="mt-1 text-xs text-slate-500">
          Jalankan <code class="font-mono text-cyan-400">python agent/agent.py</code> pada perangkat klien untuk mengirim heartbeat.
        </p>
      </div>
    `;
    renderSelectedDevicePanel();
    return;
  }

  // Keep selected device valid, or auto-select the first device if none selected yet
  const stillExists = state.devices.some((d) => d.id === state.selectedDeviceId);
  if (!stillExists) {
    state.selectedDeviceId = state.devices[0].id;
  }

  els.devicesContainer.innerHTML = state.devices
    .map((device) => {
      const isOnline = device.status.toLowerCase() === "online";
      const isSelected = device.id === state.selectedDeviceId;
      const cpuPct = Math.min(100, Math.max(0, Number(device.cpu_percent || 0)));
      const ramPct = Math.min(100, Math.max(0, Number(device.ram_percent || 0)));
      const diskFree = Math.max(0, Number(device.disk_free_gb || 0));
      const diskInfo = getDiskStatus(diskFree);

      const cardRing = isSelected
        ? "border-cyan-500/70 ring-2 ring-cyan-500/20 bg-slate-900"
        : "border-slate-800 bg-slate-900/60 hover:border-slate-700";

      const statusBadge = isOnline
        ? `<span class="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-400">
             <span class="h-2 w-2 rounded-full bg-emerald-400 animate-pulse"></span>
             Online
           </span>`
        : `<span class="inline-flex items-center gap-1.5 rounded-full border border-rose-500/30 bg-rose-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-rose-400">
             <span class="h-2 w-2 rounded-full bg-rose-500"></span>
             Offline
           </span>`;

      return `
        <article
          data-device-id="${escapeHtml(device.id)}"
          class="device-card cursor-pointer rounded-2xl border p-4 transition ${cardRing}"
        >
          <div class="flex items-start justify-between gap-2">
            <div class="min-w-0">
              <div class="flex items-center gap-2">
                <h3 class="truncate text-sm font-semibold text-white">${escapeHtml(device.hostname)}</h3>
                ${isSelected ? '<span class="rounded bg-cyan-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-300">Target</span>' : ""}
              </div>
              <p class="truncate font-mono text-[11px] text-slate-400">${escapeHtml(device.id)}</p>
            </div>
            ${statusBadge}
          </div>

          <div class="mt-3 grid grid-cols-2 gap-2 rounded-xl border border-slate-800/80 bg-slate-950/60 p-2.5 text-xs">
            <div class="min-w-0">
              <span class="block text-[10px] uppercase tracking-wider text-slate-500">Sistem Operasi</span>
              <span class="block truncate text-slate-200" title="${escapeHtml(device.os_info)}">${escapeHtml(device.os_info)}</span>
            </div>
            <div class="min-w-0">
              <span class="block text-[10px] uppercase tracking-wider text-slate-500">IP Lokal</span>
              <span class="block truncate font-mono text-cyan-300">${escapeHtml(device.ip_address)}</span>
            </div>
          </div>

          <!-- Resource Progress Bars -->
          <div class="mt-3.5 space-y-2.5">
            <div>
              <div class="mb-1 flex justify-between text-xs">
                <span class="text-slate-400">CPU</span>
                <span class="font-mono font-medium text-slate-200">${cpuPct.toFixed(1)}%</span>
              </div>
              <div class="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                <div class="h-full rounded-full transition-all duration-300 ${getUsageBarColor(cpuPct)}" style="width: ${cpuPct}%"></div>
              </div>
            </div>

            <div>
              <div class="mb-1 flex justify-between text-xs">
                <span class="text-slate-400">RAM</span>
                <span class="font-mono font-medium text-slate-200">${ramPct.toFixed(1)}%</span>
              </div>
              <div class="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                <div class="h-full rounded-full transition-all duration-300 ${getUsageBarColor(ramPct)}" style="width: ${ramPct}%"></div>
              </div>
            </div>

            <div>
              <div class="mb-1 flex justify-between text-xs">
                <span class="text-slate-400">Sisa Penyimpanan</span>
                <span class="font-mono font-medium text-slate-200">${diskFree.toFixed(2)} GB bebas</span>
              </div>
              <div class="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                <div class="h-full rounded-full transition-all duration-300 ${diskInfo.barColor}" style="width: ${diskInfo.widthPct}%"></div>
              </div>
            </div>
          </div>

          <div class="mt-3 flex items-center justify-between border-t border-slate-800/70 pt-2.5 text-[11px] text-slate-400">
            <span>Terakhir aktif</span>
            <span title="${escapeHtml(formatTimestamp(device.last_seen))}">${escapeHtml(formatRelativeTime(device.last_seen))}</span>
          </div>
        </article>
      `;
    })
    .join("");

  document.querySelectorAll(".device-card").forEach((card) => {
    card.addEventListener("click", () => {
      state.selectedDeviceId = card.getAttribute("data-device-id");
      renderDevices();
      if (state.filterLogsByDevice) {
        fetchAndRender();
      }
    });
  });

  renderSelectedDevicePanel();
}

function renderSelectedDevicePanel() {
  const device = state.devices.find((d) => d.id === state.selectedDeviceId);
  const hasDevice = Boolean(device);

  els.quickActionButtons.forEach((btn) => {
    btn.disabled = !hasDevice;
  });

  if (!device) {
    els.selectedDeviceInfo.innerHTML =
      '<span class="text-slate-400">Belum ada perangkat terpilih.</span>';
    return;
  }

  const isOnline = device.status.toLowerCase() === "online";
  const statusDot = isOnline ? "bg-emerald-400" : "bg-rose-500";
  const statusText = isOnline ? "text-emerald-400" : "text-rose-400";

  els.selectedDeviceInfo.innerHTML = `
    <div class="flex items-center justify-between gap-2">
      <span class="font-semibold text-white">${escapeHtml(device.hostname)}</span>
      <span class="inline-flex items-center gap-1.5 text-xs font-medium ${statusText}">
        <span class="h-2 w-2 rounded-full ${statusDot}"></span>
        ${escapeHtml(device.status)}
      </span>
    </div>
    <div class="mt-1 font-mono text-xs text-slate-400">
      ${escapeHtml(device.ip_address)} • ${escapeHtml(device.id)}
    </div>
  `;
}

function formatAiAnalysisHtml(rawText) {
  const escaped = escapeHtml(rawText || "");
  return escaped
    .split(/\r?\n/)
    .map((line) => {
      const formatted = line
        .replace(/\*\*(.+?)\*\*/g, '<strong class="font-semibold text-white">$1</strong>')
        .replace(/`([^`]+)`/g, '<code class="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-xs text-violet-200">$1</code>');
      if (!formatted.trim()) {
        return '<div class="h-1.5"></div>';
      }
      return `<p>${formatted}</p>`;
    })
    .join("");
}

function renderAiAnalysisPanel(activeLog) {
  if (!activeLog || !activeLog.is_error) {
    els.btnAnalyzeAi.classList.add("hidden");
    els.aiAnalysisPanel.classList.add("hidden");
    return;
  }

  els.btnAnalyzeAi.classList.remove("hidden");
  const isAnalyzing = state.analyzingLogId === activeLog.id;
  els.btnAnalyzeAi.disabled = isAnalyzing;
  els.btnAnalyzeAiLabel.textContent = isAnalyzing
    ? "Menganalisis..."
    : "Analisis Galat dengan AI";

  const cached = state.aiAnalyses[activeLog.id];
  if (!cached) {
    els.aiAnalysisPanel.classList.add("hidden");
    return;
  }

  els.aiAnalysisPanel.classList.remove("hidden");
  if (cached.error) {
    els.aiAnalysisMeta.textContent = `Audit #${activeLog.id} • Gagal`;
    els.aiAnalysisContent.innerHTML = `<p class="text-rose-300">${escapeHtml(cached.error)}</p>`;
    return;
  }

  els.aiAnalysisMeta.textContent = `Audit #${activeLog.id} • ${cached.command_key} • Model: ${cached.model}`;
  els.aiAnalysisContent.innerHTML = formatAiAnalysisHtml(cached.analysis);
}

function renderTerminalAndLogs() {
  if (state.logs.length === 0) {
    els.terminalMeta.textContent = "Menunggu hasil eksekusi...";
    els.terminalStatusBadge.classList.add("hidden");
    renderAiAnalysisPanel(null);
    els.terminalOutput.className =
      "max-h-80 min-h-[11rem] overflow-auto p-4 font-mono text-xs leading-relaxed text-slate-400 whitespace-pre-wrap break-words";
    els.terminalOutput.textContent =
      "Belum ada keluaran perintah yang tercatat. Kirim perintah melalui panel Aksi Cepat Helpdesk untuk melihat hasil eksekusi agen.";

    els.auditLogsTbody.innerHTML = `
      <tr>
        <td colspan="6" class="px-4 py-8 text-center text-slate-500">
          Belum ada riwayat eksekusi perintah pada tabel audit_logs.
        </td>
      </tr>
    `;
    return;
  }

  let activeLog = state.logs.find((l) => l.id === state.selectedLogId);
  if (!activeLog) {
    activeLog = state.logs[0];
    state.selectedLogId = activeLog.id;
  }

  els.terminalMeta.textContent = `#${activeLog.id} | ${activeLog.device_id} | ${activeLog.command_key} | ${formatTimestamp(activeLog.executed_at)}`;
  els.terminalStatusBadge.classList.remove("hidden");
  if (activeLog.is_error) {
    els.terminalStatusBadge.textContent = "ERROR";
    els.terminalStatusBadge.className =
      "rounded-full border border-rose-500/40 bg-rose-500/15 px-2 py-0.5 font-mono text-[11px] font-semibold text-rose-300";
    els.terminalOutput.className =
      "max-h-80 min-h-[11rem] overflow-auto p-4 font-mono text-xs leading-relaxed text-rose-300 whitespace-pre-wrap break-words";
  } else {
    els.terminalStatusBadge.textContent = "SUCCESS";
    els.terminalStatusBadge.className =
      "rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2 py-0.5 font-mono text-[11px] font-semibold text-emerald-300";
    els.terminalOutput.className =
      "max-h-80 min-h-[11rem] overflow-auto p-4 font-mono text-xs leading-relaxed text-emerald-300 whitespace-pre-wrap break-words";
  }
  els.terminalOutput.textContent = activeLog.output || "(Tidak ada output)";
  renderAiAnalysisPanel(activeLog);

  els.auditLogsTbody.innerHTML = state.logs
    .map((log) => {
      const isSelected = log.id === activeLog.id;
      const rowHighlight = isSelected
        ? "bg-cyan-500/10"
        : "hover:bg-slate-800/50";
      const badge = log.is_error
        ? '<span class="inline-flex rounded-full border border-rose-500/30 bg-rose-500/15 px-2 py-0.5 text-[10px] font-semibold text-rose-300">GAGAL</span>'
        : '<span class="inline-flex rounded-full border border-emerald-500/30 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">BERHASIL</span>';
      const preview = (log.output || "").replace(/\s+/g, " ").trim().slice(0, 90);

      return `
        <tr data-log-id="${log.id}" class="audit-log-row cursor-pointer transition ${rowHighlight}">
          <td class="whitespace-nowrap px-4 py-3 font-mono text-slate-300">#${log.id}</td>
          <td class="whitespace-nowrap px-4 py-3 text-slate-400">${escapeHtml(formatTimestamp(log.executed_at))}</td>
          <td class="whitespace-nowrap px-4 py-3 font-mono text-slate-200">${escapeHtml(log.device_id)}</td>
          <td class="whitespace-nowrap px-4 py-3 font-mono text-cyan-300">${escapeHtml(log.command_key)}</td>
          <td class="whitespace-nowrap px-4 py-3">${badge}</td>
          <td class="max-w-md truncate px-4 py-3 font-mono text-slate-400">${escapeHtml(preview || "-")}</td>
        </tr>
      `;
    })
    .join("");

  document.querySelectorAll(".audit-log-row").forEach((row) => {
    row.addEventListener("click", () => {
      const clickedId = Number(row.getAttribute("data-log-id"));
      state.selectedLogId = clickedId;
      state.followLatestLog = state.logs.length > 0 && clickedId === state.logs[0].id;
      renderTerminalAndLogs();
    });
  });
}

async function fetchAndRender() {
  if (state.isFetching) return;
  if (!state.apiKey) {
    showAlert(
      "API Key belum diatur. Klik tombol 'Set API Key' di pojok kanan atas dan masukkan RMM_API_KEY.",
      "warning"
    );
    renderDevices();
    renderTerminalAndLogs();
    return;
  }

  state.isFetching = true;
  try {
    const logsPath =
      state.filterLogsByDevice && state.selectedDeviceId
        ? `/api/logs?limit=50&device_id=${encodeURIComponent(state.selectedDeviceId)}`
        : "/api/logs?limit=50";

    const [devices, logs] = await Promise.all([
      apiFetch("/api/devices"),
      apiFetch(logsPath),
    ]);

    state.devices = Array.isArray(devices) ? devices : [];
    state.logs = Array.isArray(logs) ? logs : [];

    // Follow newest execution output unless operator clicked an older log row
    if (state.logs.length > 0) {
      if (state.followLatestLog || !state.logs.some((l) => l.id === state.selectedLogId)) {
        state.selectedLogId = state.logs[0].id;
      }
    } else {
      state.selectedLogId = null;
    }

    hideAlert();
    renderStats();
    renderDevices();
    renderTerminalAndLogs();
    els.lastSync.textContent = `Sync: ${new Date().toLocaleTimeString("id-ID")}`;
  } catch (err) {
    if (err.message === "UNAUTHORIZED") {
      showAlert(
        "Autentikasi gagal (401 Unauthorized). Periksa kembali nilai RMM_API_KEY melalui tombol 'API Key'.",
        "error"
      );
    } else if (err.message === "API_KEY_MISSING") {
      showAlert("Masukkan RMM_API_KEY untuk memulai pemantauan perangkat.", "warning");
    } else {
      showAlert(`Gagal terhubung ke server RMM: ${err.message}`, "error");
    }
  } finally {
    state.isFetching = false;
  }
}

async function sendQuickCommand(commandKey) {
  if (!state.selectedDeviceId) {
    els.actionFeedback.textContent = "Pilih perangkat terlebih dahulu.";
    els.actionFeedback.className = "mt-3 min-h-[1.25rem] text-xs text-amber-400";
    return;
  }

  els.actionFeedback.textContent = `Mengirim perintah '${commandKey}'...`;
  els.actionFeedback.className = "mt-3 min-h-[1.25rem] text-xs text-cyan-300";

  try {
    const created = await apiFetch("/api/commands", {
      method: "POST",
      body: JSON.stringify({
        device_id: state.selectedDeviceId,
        command_key: commandKey,
      }),
    });

    state.followLatestLog = true;
    els.actionFeedback.textContent = `Perintah #${created.id} (${created.command_key}) masuk antrean (${created.status}). Hasil akan muncul setelah heartbeat agen berikutnya.`;
    els.actionFeedback.className = "mt-3 min-h-[1.25rem] text-xs text-emerald-400";
  } catch (err) {
    els.actionFeedback.textContent = `Gagal mengirim perintah: ${err.message}`;
    els.actionFeedback.className = "mt-3 min-h-[1.25rem] text-xs text-rose-400";
  }
}

async function analyzeSelectedErrorLog() {
  const activeLog = state.logs.find((l) => l.id === state.selectedLogId);
  if (!activeLog || !activeLog.is_error) return;

  state.analyzingLogId = activeLog.id;
  renderAiAnalysisPanel(activeLog);

  try {
    const result = await apiFetch("/api/analyze-log", {
      method: "POST",
      body: JSON.stringify({
        command_key: activeLog.command_key,
        error_output: activeLog.output || "(Output galat kosong)",
      }),
    });
    state.aiAnalyses[activeLog.id] = {
      command_key: result.command_key,
      model: result.model,
      analysis: result.analysis,
    };
  } catch (err) {
    state.aiAnalyses[activeLog.id] = {
      error: `Gagal menganalisis log: ${err.message}`,
    };
  } finally {
    state.analyzingLogId = null;
    const currentLog = state.logs.find((l) => l.id === state.selectedLogId);
    renderAiAnalysisPanel(currentLog || null);
  }
}

function bindEvents() {
  els.quickActionButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const commandKey = btn.getAttribute("data-command");
      if (commandKey) sendQuickCommand(commandKey);
    });
  });

  els.btnAnalyzeAi.addEventListener("click", () => {
    analyzeSelectedErrorLog();
  });

  els.toggleFilterDevice.addEventListener("change", (e) => {
    state.filterLogsByDevice = e.target.checked;
    state.selectedLogId = null;
    fetchAndRender();
  });

  els.btnRefreshNow.addEventListener("click", () => {
    fetchAndRender();
  });

  els.btnCopyTerminal.addEventListener("click", async () => {
    const text = els.terminalOutput.textContent || "";
    try {
      await navigator.clipboard.writeText(text);
      const prev = els.btnCopyTerminal.textContent;
      els.btnCopyTerminal.textContent = "Tersalin!";
      setTimeout(() => {
        els.btnCopyTerminal.textContent = prev;
      }, 1500);
    } catch (_) {
      // Clipboard fallback ignored if blocked by browser context
    }
  });

  els.btnOpenAuth.addEventListener("click", openAuthModal);
  els.btnCloseAuth.addEventListener("click", closeAuthModal);

  els.authModal.addEventListener("click", (e) => {
    if (e.target === els.authModal) closeAuthModal();
  });

  els.btnClearAuth.addEventListener("click", () => {
    state.apiKey = "";
    localStorage.removeItem(API_KEY_STORAGE_KEY);
    updateAuthButtonState();
    closeAuthModal();
    fetchAndRender();
  });

  els.authForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const key = els.apiKeyInput.value.trim();
    if (!key) return;
    state.apiKey = key;
    localStorage.setItem(API_KEY_STORAGE_KEY, key);
    updateAuthButtonState();
    closeAuthModal();
    fetchAndRender();
  });
}

function init() {
  updateAuthButtonState();
  bindEvents();
  fetchAndRender();

  if (!state.apiKey) {
    openAuthModal();
  }

  state.pollTimer = setInterval(fetchAndRender, POLL_INTERVAL_MS);
}

document.addEventListener("DOMContentLoaded", init);
