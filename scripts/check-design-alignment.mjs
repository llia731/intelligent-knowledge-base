/** Run against npm run dev. Uses an isolated browser context; no external services. */
import { chromium } from "playwright";
import { existsSync, mkdirSync } from "node:fs";
import assert from "node:assert/strict";
const origin = process.env.UI_BASE_URL || "http://127.0.0.1:8080";
const executablePath =
  process.env.CHROMIUM_PATH || (existsSync("/usr/bin/chromium") ? "/usr/bin/chromium" : undefined);
const browser = await chromium.launch({ executablePath, headless: true });
try {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  async function visit(path) {
    await page.goto(origin + path);
    // SSR displays controls before their React handlers attach.
    await page.waitForTimeout(1000);
  }
  async function role(name) {
    await page.getByRole("button", { name: "个人设置", exact: true }).click();
    await page.getByLabel("当前角色（本地演示）").selectOption(name);
    await page.getByRole("button", { name: "保存", exact: true }).click();
  }
  await visit("/");
  assert(
    !(await page.locator("main").innerText()).includes("薪酬带宽说明草稿"),
    "Restricted log title must not appear on home",
  );
  await role("系统管理员");
  const routes = [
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
  ];
  if (process.env.UI_SCREENSHOTS) mkdirSync(process.env.UI_SCREENSHOTS, { recursive: true });
  for (const [i, route] of routes.entries()) {
    await visit(route);
    await page.locator("h1").waitFor();
    if (process.env.UI_SCREENSHOTS)
      await page.screenshot({ path: `${process.env.UI_SCREENSHOTS}/${i + 1}.png`, fullPage: true });
  }
  await visit("/permissions");
  await page.getByLabel("入职指引合集 系统管理员", { exact: true }).check();
  await page.getByRole("button", { name: "保存矩阵" }).click();
  await role("普通用户");
  await visit("/library");
  assert(
    !(await page.locator("main").innerText()).includes("年假政策说明"),
    "ACL-restricted docs must not enter library or export selection",
  );
  await visit("/");
  assert(
    !(await page.locator("main").innerText()).includes("年假政策说明"),
    "ACL-restricted docs must not leak through home logs",
  );
  await role("内容审核员");
  await visit("/library");
  await page.getByText("当前角色没有「知识管理」权限。", { exact: false }).waitFor();
  assert.equal(await page.getByRole("button", { name: "删除", exact: true }).count(), 0);
  await role("系统管理员");
  await visit("/admin/roles");
  await page
    .getByRole("button")
    .filter({ hasText: /^普通用户/ })
    .click();
  await page.getByLabel("普通用户 智能检索", { exact: true }).uncheck();
  await page.getByRole("button", { name: "保存权限" }).click();
  await role("普通用户");
  await visit("/search");
  await page.getByText("当前角色没有「智能检索」权限。", { exact: false }).waitFor();
  await visit("/");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "打开菜单" }).click();
  await page.getByRole("navigation").getByRole("link", { name: "知识上传" }).click();
  await page.locator("h1").filter({ hasText: "知识上传" }).waitFor();
  assert(
    await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
    "Mobile page must not overflow horizontally",
  );
  if (process.env.UI_SCREENSHOTS)
    await page.screenshot({ path: `${process.env.UI_SCREENSHOTS}/mobile.png`, fullPage: true });
  assert.deepEqual(errors, []);
  console.log(
    "PASS: 14 pages; restricted home logs; collection ACL; direct URL guards; mobile navigation; no page errors.",
  );
} finally {
  await browser.close();
}
