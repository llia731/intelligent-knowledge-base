#!/usr/bin/env node
/** Isolated localhost-only UI acceptance. Historical 77 scripts are never modified. */
import { chromium } from "playwright";
import { waitForAppReady } from "./modao-browser-ready.mjs";
import fs from "node:fs/promises";
import path from "node:path";
import assert from "node:assert/strict";
const base = process.env.IKB_VISUAL_BASE_URL || "http://127.0.0.1:8080";
if (!["localhost", "127.0.0.1", "[::1]"].includes(new URL(base).hostname))
  throw Error("localhost only");
const out = path.resolve(
  process.env.IKB_AUTONOMOUS_OUTPUT || "artifacts/modao-v1/autonomous-20261109",
);
const chosen = process.env.IKB_AUTONOMOUS_PAGE || "all";
await fs.mkdir(out, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.IKB_CHROMIUM_PATH || "/usr/bin/chromium",
});
const results = [];
const state = (p) => p.evaluate(() => JSON.parse(localStorage.getItem("zhishi-kb-v1")).state);
async function run(page, id, fn) {
  if (chosen !== "all" && chosen !== page) return;
  const c = await browser.newContext({
    viewport: { width: 1920, height: 1080 },
    deviceScaleFactor: 1,
    locale: "zh-CN",
    timezoneId: "Asia/Tokyo",
  });
  await c.tracing.start({ screenshots: true, snapshots: true });
  const p = await c.newPage();
  p.setDefaultTimeout(5000);
  const r = {
    id: page + "-" + id,
    page,
    status: "running",
    observations: {},
    pageErrors: [],
    consoleErrors: [],
    failedRequests: [],
  };
  p.on("pageerror", (e) => r.pageErrors.push(String(e)));
  p.on("console", (m) => {
    if (m.type() === "error") r.consoleErrors.push(m.text());
  });
  p.on("requestfailed", (q) =>
    r.failedRequests.push({ url: q.url(), error: q.failure()?.errorText }),
  );
  const go = async (url) => {
    await p.goto(new URL(url, base).href, { waitUntil: "networkidle", timeout: 30000 });
    await waitForAppReady(p);
  };
  const shot = async (name) => {
    await p.screenshot({ path: path.join(out, r.id + "-" + name + ".png") });
    const style = await p.addStyleTag({
      content:
        '*,*::before,*::after{font-family:"Noto Sans CJK SC",sans-serif!important;animation:none!important;transition:none!important}',
    });
    await p.evaluate(() => document.fonts.ready);
    await p.screenshot({ path: path.join(out, r.id + "-" + name + "-normalized.png") });
    await style.evaluate((e) => e.remove());
  };
  try {
    await fn({ p, c, r, go, shot });
    assert.deepEqual(r.pageErrors, []);
    r.status = "pass";
  } catch (e) {
    r.status = "fail";
    r.error = String(e);
    process.exitCode = 1;
    await shot("failure").catch(() => {});
  } finally {
    await c.tracing.stop({ path: path.join(out, r.id + "-trace.zip") });
    await c.close();
    results.push(r);
    await fs.writeFile(path.join(out, "results.json"), JSON.stringify(results, null, 2));
    console.log(r.status + " " + r.id + " " + (r.error || ""));
  }
}
try {
  await run("permissions", "source-layout", async ({ p, go, r, shot }) => {
    await go("/permissions");
    for (const [cls, x, y, w, h] of [
      [".permissions-roles", 445, 168, 1280, 184],
      [".permissions-members", 445, 376, 1280, null],
    ]) {
      const b = await p.locator(cls).boundingBox();
      r.observations[cls] = b;
      assert.equal(b.x, x);
      assert.equal(b.y, y);
      assert.equal(b.width, w);
      if (h) assert.equal(b.height, h);
    }
    assert.equal(await p.locator(".permissions-role-card").count(), 5);
    assert.equal(await p.locator(".permissions-policies").count(), 2);
    await shot("layout");
  });
  await run("permissions", "members-filter", async ({ p, go, shot }) => {
    await go("/permissions");
    const s = await state(p);
    assert.equal(await p.locator(".permissions-members tbody tr").count(), s.users.length);
    await p.getByLabel("搜索用户或部门").fill(s.users[0].email);
    assert.equal(await p.locator(".permissions-members tbody tr").count(), 1);
    await p.getByLabel("搜索用户或部门").fill("不存在的合成部门");
    await p.getByText("没有匹配的用户或部门", { exact: true }).waitFor();
    await p.getByLabel("搜索用户或部门").fill("");
    assert.equal(await p.locator(".permissions-members tbody tr").count(), s.users.length);
    await shot("reset");
  });
  await run("permissions", "acl-persistence", async ({ p, go, shot }) => {
    await go("/permissions");
    const before = await state(p);
    const check = p.locator(".permissions-matrix input[type=checkbox]").first();
    const label = await check.getAttribute("aria-label");
    await check.check();
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal(await p.getByLabel(label, { exact: true }).isChecked(), true);
    assert.deepEqual((await state(p)).grants, before.grants);
    await p.getByLabel(label, { exact: true }).uncheck();
    await shot("acl");
    assert.deepEqual((await state(p)).grants, before.grants);
  });
  await run("permissions", "unsupported-boundaries", async ({ p, go, shot }) => {
    await go("/permissions");
    assert.equal(
      await p.getByRole("button", { name: "＋ 添加用户", exact: true }).isDisabled(),
      true,
    );
    for (const button of await p.locator(".permissions-members .icon-btn").all())
      assert.equal(await button.isDisabled(), true);
    await p.getByText("设计说明，以下防护未接入服务，不代表已启用", { exact: true }).waitFor();
    const before = await state(p);
    await p.getByRole("button", { name: "＋ 新增角色", exact: true }).click();
    await p.getByRole("dialog").waitFor();
    await p.getByRole("button", { name: "知道了", exact: true }).click();
    await p.getByRole("dialog").waitFor({ state: "hidden" });
    assert.deepEqual((await state(p)).grants, before.grants);
    assert.deepEqual((await state(p)).users, before.users);
    await shot("no-fake-role");
  });
  await run("permissions", "dialog-keyboard", async ({ p, go, shot }) => {
    await go("/permissions");
    await p.getByRole("button", { name: "＋ 新增角色", exact: true }).click();
    const d = p.getByRole("dialog");
    await d.waitFor();
    for (let i = 0; i < 8; i++) {
      await p.keyboard.press("Tab");
      assert.equal(await d.evaluate((e) => e.contains(document.activeElement)), true);
    }
    await shot("focus");
    await p.keyboard.press("Escape");
    await d.waitFor({ state: "hidden" });
    await p.waitForFunction(
      () => document.activeElement === document.querySelector(".permissions-roles .btn"),
    );
    await p.getByRole("button", { name: "＋ 新增角色", exact: true }).click();
    await p.mouse.click(100, 100);
    await d.waitFor({ state: "hidden" });
  });
  await run("permissions", "denial-and-narrow", async ({ p, go, shot }) => {
    await go("/permissions");
    for (const width of [1280, 800, 375]) {
      await p.setViewportSize({ width, height: 1080 });
      assert.equal(
        await p.evaluate(() => document.documentElement.scrollWidth > innerWidth),
        false,
      );
      await shot("width-" + width);
    }
    await p.evaluate(() => {
      const d = JSON.parse(localStorage.getItem("zhishi-kb-v1"));
      d.state.accessRole = "普通用户";
      localStorage.setItem("zhishi-kb-v1", JSON.stringify(d));
    });
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal(await p.locator(".permissions-page").count(), 0);
    await shot("denied");
  });
  await run("roles", "source-layout", async ({ p, go, r, shot }) => {
    await go("/admin/roles");
    for (const [cls, x, y, w, h] of [
      [".roles-list", 448, 168, 410, 448],
      [".roles-matrix", 882, 168, 846, 448],
      [".roles-scope", 448, 640, 1280, 138],
    ]) {
      const b = await p.locator(cls).boundingBox();
      r.observations[cls] = b;
      assert.deepEqual(b, { x, y, width: w, height: h });
    }
    assert.equal(await p.locator(".roles-item").count(), 5);
    await shot("layout");
  });
  await run("roles", "selection-keyboard", async ({ p, go, shot }) => {
    await go("/admin/roles");
    const b = p.getByRole("button", { name: /普通用户.*2,430/ });
    await b.focus();
    await p.keyboard.press("Space");
    assert.equal(await b.getAttribute("aria-pressed"), "true");
    await p.getByRole("heading", { name: "权限矩阵：普通用户", exact: true }).waitFor();
    assert.equal(await p.locator(".roles-item[aria-pressed=true]").count(), 1);
    await shot("selected");
  });
  await run("roles", "view-persistence", async ({ p, go, shot }) => {
    await go("/admin/roles");
    await p.getByRole("button", { name: /普通用户.*2,430/ }).click();
    const label = "普通用户 用户管理 查看";
    await p.getByLabel(label, { exact: true }).check();
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    await p.getByRole("button", { name: /普通用户.*2,430/ }).click();
    assert.equal(await p.getByLabel(label, { exact: true }).isChecked(), true);
    await p.getByLabel(label, { exact: true }).uncheck();
    await shot("view");
  });
  await run("roles", "draft-truth-and-stale-status", async ({ p, go, shot }) => {
    await go("/admin/roles");
    const label = "系统管理员 用户管理 新增";
    const before = await state(p);
    await p.getByLabel(label, { exact: true }).check();
    assert.deepEqual((await state(p)).grants, before.grants);
    await p.getByRole("button", { name: "保存权限", exact: true }).click();
    await p.getByRole("status").waitFor();
    assert.match(await p.getByRole("status").innerText(), /其余列只留在当前页面/);
    await p.getByLabel(label, { exact: true }).uncheck();
    assert.equal(await p.getByRole("status").count(), 0);
    await p.getByLabel(label, { exact: true }).check();
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal(await p.getByLabel(label, { exact: true }).isChecked(), false);
    await shot("truthful-draft");
  });
  await run("roles", "role-draft-isolation", async ({ p, go, shot }) => {
    await go("/admin/roles");
    await p.getByLabel("系统管理员 用户管理 新增", { exact: true }).check();
    await p.getByRole("button", { name: /普通用户.*2,430/ }).click();
    assert.equal(await p.getByLabel("普通用户 用户管理 新增", { exact: true }).isChecked(), false);
    await p.getByRole("button", { name: /系统管理员.*3 人/ }).click();
    assert.equal(await p.getByLabel("系统管理员 用户管理 新增", { exact: true }).isChecked(), true);
    assert.equal(await p.getByRole("button", { name: "＋ 新增", exact: true }).isDisabled(), true);
    await shot("isolated");
  });
  await run("roles", "denial-and-narrow", async ({ p, go, shot }) => {
    await go("/admin/roles");
    for (const width of [1280, 800, 375]) {
      await p.setViewportSize({ width, height: 1080 });
      assert.equal(
        await p.evaluate(() => document.documentElement.scrollWidth > innerWidth),
        false,
      );
      await shot("width-" + width);
    }
    await p.evaluate(() => {
      const d = JSON.parse(localStorage.getItem("zhishi-kb-v1"));
      d.state.accessRole = "普通用户";
      localStorage.setItem("zhishi-kb-v1", JSON.stringify(d));
    });
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal(await p.locator(".roles-page").count(), 0);
    await shot("denied");
  });
} finally {
  await browser.close();
}
