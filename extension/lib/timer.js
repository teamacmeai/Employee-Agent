export const MAX_TICK_SECONDS = 120;
export const IDLE_LIMIT_SECONDS = 180;
export const RETENTION_DAYS = 14;

/**
 * Format a Date (or timestamp ms) as local YYYY-MM-DD.
 */
export function localDayString(date = new Date()) {
  const d = date instanceof Date ? date : new Date(date);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

/**
 * Determine whether time should be counted right now.
 */
export function shouldCount({ windowFocused, tabActive, isIdle, audible, host }) {
  if (!host || !windowFocused || !tabActive) {
    return false;
  }
  return !isIdle || Boolean(audible);
}

/**
 * Add elapsed seconds (capped at MAX_TICK_SECONDS) to totals[day][host] if counting.
 * Returns { totals, lastTickMs }.
 */
export function addElapsed({ totals, day, host, lastTickMs, nowMs, counting }) {
  const nextTotals = { ...(totals || {}) };
  if (counting && host && typeof lastTickMs === "number" && nowMs > lastTickMs) {
    const rawSec = Math.floor((nowMs - lastTickMs) / 1000);
    const elapsed = Math.min(Math.max(rawSec, 0), MAX_TICK_SECONDS);
    if (elapsed > 0) {
      const dayTotals = { ...(nextTotals[day] || {}) };
      dayTotals[host] = (dayTotals[host] || 0) + elapsed;
      nextTotals[day] = dayTotals;
    }
  }
  return {
    totals: nextTotals,
    lastTickMs: nowMs,
  };
}

/**
 * Remove day keys older than keepDays relative to todayStr (YYYY-MM-DD).
 */
export function pruneOldDays(totals, todayStr, keepDays = RETENTION_DAYS) {
  const result = {};
  const todayMs = Date.parse(`${todayStr}T00:00:00Z`);
  const cutoffMs = todayMs - keepDays * 24 * 60 * 60 * 1000;
  for (const [day, hosts] of Object.entries(totals || {})) {
    const dayMs = Date.parse(`${day}T00:00:00Z`);
    if (!Number.isNaN(dayMs) && dayMs >= cutoffMs) {
      result[day] = hosts;
    }
  }
  return result;
}
