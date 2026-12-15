import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { extractHost } from "../lib/host.js";
import {
  MAX_TICK_SECONDS,
  addElapsed,
  localDayString,
  pruneOldDays,
  shouldCount,
} from "../lib/timer.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const extDir = path.resolve(__dirname, "..");

test("extractHost handles http/https, www, case, trailing dot, and skips incognito/other schemes", () => {
  assert.equal(extractHost("https://www.Google.COM./search?q=1"), "google.com");
  assert.equal(extractHost("http://app.superannotate.com/projects/123"), "app.superannotate.com");
  assert.equal(extractHost("https://localhost:8000/admin"), "localhost");
  assert.equal(extractHost("https://google.com", true), null);
  assert.equal(extractHost("chrome://extensions"), null);
  assert.equal(extractHost("file:///C:/test.html"), null);
  assert.equal(extractHost("about:blank"), null);
  assert.equal(extractHost("not-a-url"), null);
  assert.equal(extractHost(""), null);
});

test("shouldCount enforces focused, active, idle, and audible rules", () => {
  assert.equal(
    shouldCount({ windowFocused: true, tabActive: true, isIdle: false, audible: false, host: "google.com" }),
    true
  );
  assert.equal(
    shouldCount({ windowFocused: false, tabActive: true, isIdle: false, audible: false, host: "google.com" }),
    false
  );
  assert.equal(
    shouldCount({ windowFocused: true, tabActive: false, isIdle: false, audible: false, host: "google.com" }),
    false
  );
  assert.equal(
    shouldCount({ windowFocused: true, tabActive: true, isIdle: true, audible: false, host: "google.com" }),
    false
  );
  assert.equal(
    shouldCount({ windowFocused: true, tabActive: true, isIdle: true, audible: true, host: "youtube.com" }),
    true
  );
  assert.equal(
    shouldCount({ windowFocused: true, tabActive: true, isIdle: false, audible: false, host: null }),
    false
  );
});

test("addElapsed caps single tick at 120s and handles midnight day rollover", () => {
  const t0 = 1_700_000_000_000;
  const res1 = addElapsed({
    totals: {},
    day: "2026-12-14",
    host: "google.com",
    lastTickMs: t0,
    nowMs: t0 + 45_000,
    counting: true,
  });
  assert.equal(res1.totals["2026-12-14"]["google.com"], 45);
  assert.equal(res1.lastTickMs, t0 + 45_000);

  // Sleep/hibernate gap of 600s is capped at MAX_TICK_SECONDS (120s)
  const res2 = addElapsed({
    totals: res1.totals,
    day: "2026-12-14",
    host: "google.com",
    lastTickMs: res1.lastTickMs,
    nowMs: res1.lastTickMs + 600_000,
    counting: true,
  });
  assert.equal(res2.totals["2026-12-14"]["google.com"], 45 + MAX_TICK_SECONDS);

  // Day rollover at midnight
  const beforeMidnight = new Date(2026, 11, 14, 23, 59, 50);
  const afterMidnight = new Date(2026, 11, 15, 0, 0, 10);
  assert.equal(localDayString(beforeMidnight), "2026-12-14");
  assert.equal(localDayString(afterMidnight), "2026-12-15");
});

test("pruneOldDays removes entries older than 14 days", () => {
  const totals = {
    "2026-11-29": { "old.com": 100 },
    "2026-11-30": { "edge.com": 200 },
    "2026-12-14": { "today.com": 300 },
  };
  const pruned = pruneOldDays(totals, "2026-12-14", 14);
  assert.equal(pruned["2026-11-29"], undefined);
  assert.equal(pruned["2026-11-30"]["edge.com"], 200);
  assert.equal(pruned["2026-12-14"]["today.com"], 300);
});

test("manifest.json has only required permissions, single host_permission, and no remote scripts", () => {
  const manifest = JSON.parse(fs.readFileSync(path.join(extDir, "manifest.json"), "utf8"));
  assert.equal(manifest.manifest_version, 3);
  assert.deepEqual(manifest.permissions, ["tabs", "idle", "alarms", "storage"]);
  assert.equal(Array.isArray(manifest.host_permissions), true);
  assert.equal(manifest.host_permissions.length, 1);
  assert.equal(manifest.content_scripts, undefined);

  const popupHtml = fs.readFileSync(path.join(extDir, "popup.html"), "utf8");
  assert.equal(/https?:\/\//i.test(popupHtml), false);
});
