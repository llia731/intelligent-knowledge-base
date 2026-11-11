#!/usr/bin/env node
/** Read-only cold-dev-server preflight, never a replacement for acceptance assertions. */
import { chromium } from "playwright";
import fs from "node:fs/promises";
import path from "node:path";
import assert from "node:assert/strict";
const base = process.env.IKB_VISUAL_BASE_URL || "http://127.0.0.1:8080";
assert.ok(["localhost", "127.0.0.1", "[::1]"].includes(new URL(base).hostname));
const out = process.env.IKB_WARMUP_OUTPUT || "artifacts/modao-v1/autonomous-warmup";
await fs.mkdir(out, { recursive: true });
const b = await chromium.launch({ executablePath: "/usr/bin/chromium" });
const rows = [];
try {
  for (let round = 1; round <= 2; round++)
    for (const route of [
      "/",
      "/upload",
      "/search",
      "/ask",
      "/library",
      "/permissions",
      "/audit",
      "/admin",
      "/admin/users",
      "/admin/roles",
      "/admin/config",
      "/admin/review",
      "/admin/logs",
      "/admin/keys",
    ]) {
      const c = await b.newContext({
        viewport: { width: 1920, height: 1080 },
        deviceScaleFactor: 1,
      });
      const p = await c.newPage();
      const r = { round, route, pageErrors: [], error: null };
      p.on("pageerror", (e) => r.pageErrors.push(String(e)));
      try {
        await p.goto(new URL(route, base).href, { waitUntil: "networkidle", timeout: 30000 });
        await p.locator(".shell[data-app-ready=true]").waitFor({ timeout: 30000 });
        await p.waitForTimeout(500);
      } catch (e) {
        r.error = String(e);
      }
      rows.push(r);
      await fs.writeFile(path.join(out, "results.json"), JSON.stringify(rows, null, 2));
      await c.close();
      console.log("warmup", round, route, r.pageErrors.length, r.error || "");
    }
} finally {
  await b.close();
}
assert.ok(
  rows.filter((r) => r.round === 2).every((r) => !r.error && !r.pageErrors.length),
  "Second preflight must be stable; all real acceptance suites still run separately.",
);
