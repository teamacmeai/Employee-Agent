import { SERVER_URL } from "./config.js";
import { extractHost } from "./lib/host.js";
import {
  IDLE_LIMIT_SECONDS,
  addElapsed,
  localDayString,
  pruneOldDays,
  shouldCount,
} from "./lib/timer.js";

const TICK_ALARM = "tick";
const UPLOAD_ALARM = "upload";

async function ensureSetup() {
  const stored = await chrome.storage.local.get(["install_id"]);
  if (!stored.install_id) {
    await chrome.storage.local.set({ install_id: crypto.randomUUID() });
  }
  chrome.idle.setDetectionInterval(IDLE_LIMIT_SECONDS);

  const tickAlarm = await chrome.alarms.get(TICK_ALARM);
  if (!tickAlarm) {
    chrome.alarms.create(TICK_ALARM, { periodInMinutes: 1 });
  }
  const uploadAlarm = await chrome.alarms.get(UPLOAD_ALARM);
  if (!uploadAlarm) {
    chrome.alarms.create(UPLOAD_ALARM, { periodInMinutes: 5 });
  }
}

async function getActiveContext() {
  let win = null;
  try {
    win = await chrome.windows.getLastFocused({ populate: true });
  } catch {
    win = null;
  }
  const windowFocused = Boolean(win && win.focused);
  const activeTab = win && Array.isArray(win.tabs) ? win.tabs.find((t) => t.active) : null;
  const host = activeTab ? extractHost(activeTab.url, activeTab.incognito) : null;
  const audible = Boolean(activeTab && activeTab.audible);
  const idleState = await chrome.idle.queryState(IDLE_LIMIT_SECONDS);
  const isIdle = idleState !== "active";
  return { windowFocused, tabActive: Boolean(activeTab), isIdle, audible, host };
}

async function tick() {
  const nowMs = Date.now();
  const day = localDayString(nowMs);
  const stored = await chrome.storage.local.get(["current_host", "last_tick_ms", "totals"]);
  const ctx = await getActiveContext();

  const counting = shouldCount({
    windowFocused: ctx.windowFocused,
    tabActive: ctx.tabActive,
    isIdle: ctx.isIdle,
    audible: ctx.audible,
    host: stored.current_host || null,
  });

  const { totals, lastTickMs } = addElapsed({
    totals: stored.totals || {},
    day,
    host: stored.current_host || null,
    lastTickMs: stored.last_tick_ms ?? nowMs,
    nowMs,
    counting,
  });

  await chrome.storage.local.set({
    current_host: ctx.host,
    last_tick_ms: lastTickMs,
    totals,
  });
}

async function uploadUsage() {
  await ensureSetup();
  const stored = await chrome.storage.local.get([
    "employee_code",
    "auth_invalid",
    "install_id",
    "totals",
  ]);
  if (!stored.employee_code || stored.auth_invalid || !stored.install_id) {
    return;
  }

  const nowMs = Date.now();
  const today = localDayString(nowMs);
  const yesterday = localDayString(nowMs - 24 * 60 * 60 * 1000);
  const totals = stored.totals || {};

  const days = [];
  for (const day of [yesterday, today]) {
    const dayHosts = totals[day];
    if (!dayHosts) continue;
    const sites = {};
    for (const [host, seconds] of Object.entries(dayHosts)) {
      if (seconds > 0) {
        sites[host] = seconds;
      }
    }
    if (Object.keys(sites).length > 0) {
      days.push({ day, sites });
    }
  }

  if (days.length === 0) {
    return;
  }

  try {
    const res = await fetch(`${SERVER_URL}/api/usage`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Employee-Code": stored.employee_code,
      },
      body: JSON.stringify({
        install_id: stored.install_id,
        days,
      }),
    });

    if (res.status === 200) {
      const pruned = pruneOldDays(totals, today);
      await chrome.storage.local.set({
        last_upload_at: new Date().toISOString(),
        totals: pruned,
      });
      await chrome.action.setBadgeText({ text: "" });
    } else if (res.status === 401) {
      await chrome.storage.local.set({ auth_invalid: true });
      await chrome.action.setBadgeText({ text: "!" });
    }
  } catch {
    // Keep data and retry at the next alarm.
  }
}

chrome.runtime.onInstalled.addListener(() => {
  ensureSetup().then(tick);
});

chrome.runtime.onStartup.addListener(() => {
  ensureSetup().then(tick);
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === TICK_ALARM) {
    tick();
  } else if (alarm.name === UPLOAD_ALARM) {
    tick().then(uploadUsage);
  }
});

chrome.tabs.onActivated.addListener(() => {
  tick();
});

chrome.tabs.onUpdated.addListener((_tabId, changeInfo, tab) => {
  if (tab.active && (changeInfo.url || changeInfo.audible !== undefined || changeInfo.status === "complete")) {
    tick();
  }
});

chrome.windows.onFocusChanged.addListener(() => {
  tick();
});

chrome.idle.onStateChanged.addListener(() => {
  tick();
});
