import { SERVER_URL } from "./config.js";
import { localDayString } from "./lib/timer.js";

const setupView = document.getElementById("setup-view");
const connectedView = document.getElementById("connected-view");
const connectedText = document.getElementById("connected-text");
const lastUploadEl = document.getElementById("last-upload");
const todayListEl = document.getElementById("today-list");
const codeForm = document.getElementById("code-form");
const codeInput = document.getElementById("code-input");
const saveBtn = document.getElementById("save-btn");
const clearBtn = document.getElementById("clear-btn");
const statusMsg = document.getElementById("status-msg");

function setStatus(text, isError = false) {
  statusMsg.textContent = text;
  statusMsg.className = isError ? "status error" : "status";
}

function showSetup() {
  setupView.classList.remove("hidden");
  connectedView.classList.add("hidden");
  connectedText.textContent = "";
}

function showConnected(name, role) {
  setupView.classList.add("hidden");
  connectedView.classList.remove("hidden");
  connectedText.textContent = `Connected as ${name} (${role})`;
}

async function verifyCode(code) {
  const res = await fetch(`${SERVER_URL}/api/me`, {
    method: "GET",
    headers: { "X-Employee-Code": code },
  });
  if (res.status === 200) {
    const data = await res.json();
    return { ok: true, name: data.name, role: data.role };
  }
  if (res.status === 401) {
    return { ok: false, message: "Invalid code. Check with your admin." };
  }
  if (res.status === 429) {
    return { ok: false, message: "Too many attempts. Please wait and try again." };
  }
  return { ok: false, message: `Server error (${res.status}).` };
}

function formatSeconds(sec) {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return m > 0 ? `${m}m ${s}s` : `${s}s`;
}

function renderTodayTotals(totals, lastUploadAt) {
  lastUploadEl.textContent = lastUploadAt
    ? `Last upload: ${new Date(lastUploadAt).toLocaleTimeString()}`
    : "Last upload: pending (uploads every 5 min)";

  while (todayListEl.firstChild) {
    todayListEl.removeChild(todayListEl.firstChild);
  }
  const today = localDayString(new Date());
  const dayHosts = (totals && totals[today]) || {};
  const sorted = Object.entries(dayHosts)
    .filter(([, sec]) => sec > 0)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 10);

  if (sorted.length === 0) {
    const li = document.createElement("li");
    li.textContent = "No sites recorded today yet.";
    todayListEl.appendChild(li);
    return;
  }
  for (const [host, sec] of sorted) {
    const li = document.createElement("li");
    li.textContent = `${host} — ${formatSeconds(sec)}`;
    todayListEl.appendChild(li);
  }
}

async function init() {
  const stored = await chrome.storage.local.get([
    "employee_code",
    "employee_name",
    "employee_role",
    "auth_invalid",
    "totals",
    "last_upload_at",
  ]);
  if (stored.auth_invalid) {
    showSetup();
    setStatus("Code not valid. Ask your admin for a new one.", true);
    return;
  }
  if (stored.employee_code) {
    if (stored.employee_name && stored.employee_role) {
      showConnected(stored.employee_name, stored.employee_role);
    } else {
      showConnected("Employee", "verified");
    }
    renderTodayTotals(stored.totals, stored.last_upload_at);
    try {
      const result = await verifyCode(stored.employee_code);
      if (result.ok) {
        await chrome.storage.local.set({
          employee_name: result.name,
          employee_role: result.role,
        });
        showConnected(result.name, result.role);
        setStatus("");
      } else {
        setStatus(result.message, true);
      }
    } catch {
      setStatus("Could not reach server.", true);
    }
  } else {
    showSetup();
  }
}

codeForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const code = codeInput.value.trim();
  if (!/^\d{6}$/.test(code)) {
    setStatus("Enter a 6-digit code.", true);
    return;
  }
  saveBtn.disabled = true;
  setStatus("Checking code...");
  try {
    const result = await verifyCode(code);
    if (result.ok) {
      await chrome.storage.local.set({
        employee_code: code,
        employee_name: result.name,
        employee_role: result.role,
        auth_invalid: false,
      });
      await chrome.action.setBadgeText({ text: "" });
      const latest = await chrome.storage.local.get(["totals", "last_upload_at"]);
      codeInput.value = "";
      showConnected(result.name, result.role);
      renderTodayTotals(latest.totals, latest.last_upload_at);
      setStatus("");
    } else {
      setStatus(result.message, true);
    }
  } catch {
    setStatus("Could not reach server. Check your network.", true);
  } finally {
    saveBtn.disabled = false;
  }
});

clearBtn.addEventListener("click", async () => {
  await chrome.storage.local.remove(["employee_code", "employee_name", "employee_role", "auth_invalid"]);
  await chrome.action.setBadgeText({ text: "" });
  setStatus("");
  showSetup();
});

init();
