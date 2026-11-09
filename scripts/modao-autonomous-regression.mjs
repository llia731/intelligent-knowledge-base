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
    assert.deepEqual(
      r.consoleErrors.filter((message) =>
        /Each child in a list|same key|unique.*key/i.test(message),
      ),
      [],
      "React key warnings must fail acceptance",
    );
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
    assert.deepEqual(await p.locator(".roles-item > span:first-child").allTextContents(), [
      "系统管理员",
      "知识库管理员",
      "内容审核员",
      "API 开发者",
      "普通用户",
    ]);
    assert.equal(await p.locator(".roles-item").first().getAttribute("aria-pressed"), "true");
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
  async function chatFixture(p) {
    await p.evaluate(() => {
      const s = JSON.parse(localStorage.getItem("zhishi-kb-v1"));
      s.state.chats = [
        {
          id: "synthetic-chat",
          title: "合成验收会话",
          favorite: false,
          createdAt: "2026-11-09T00:00:00Z",
          messages: [
            { id: "synthetic-u", role: "user", content: "合成验收问题", citations: [] },
            {
              id: "synthetic-a",
              role: "assistant",
              content: "Synthetic answer for clipboard regression.",
              citations: [],
            },
          ],
        },
      ];
      s.state.activeChatId = "synthetic-chat";
      localStorage.setItem("zhishi-kb-v1", JSON.stringify(s));
    });
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
  }
  await run("ask", "source-layout", async ({ p, go, r, shot }) => {
    await go("/ask");
    for (const [cls, x, y, w, h] of [
      [".ask-history", 450, 164, 256, 844],
      [".ask-main", 726, 164, 1004, 844],
    ]) {
      const b = await p.locator(cls).boundingBox();
      r.observations[cls] = b;
      assert.deepEqual(b, { x, y, width: w, height: h });
    }
    assert.equal((await p.locator(".ask-header").boundingBox()).height, 56);
    assert.deepEqual(await p.locator(".ask-composer").boundingBox(), {
      x: 727,
      y: 900,
      width: 1002,
      height: 107,
    });
    assert.deepEqual(await p.locator(".ask-sample-question > span").boundingBox(), {
      x: 1555,
      y: 499,
      width: 144,
      height: 46.75,
    });
    assert.deepEqual(await p.locator(".ask-sample-answer-body").boundingBox(), {
      x: 795,
      y: 569.75,
      width: 904,
      height: 231.75,
    });
    assert.deepEqual(
      await p
        .locator(".ask-history")
        .getByRole("button", { name: /如何申请报销/ })
        .boundingBox(),
      { x: 463, y: 270, width: 230, height: 36 },
    );
    assert.deepEqual(await p.getByRole("button", { name: "收藏会话", exact: true }).boundingBox(), {
      x: 463,
      y: 446,
      width: 230,
      height: 16,
    });
    await shot("layout");
  });
  await run("ask", "empty-model-boundary", async ({ p, go, shot }) => {
    await go("/ask");
    const model = p.getByLabel("选择内网生成模型", { exact: true });
    await p.getByText("暂无可用模型", { exact: true }).waitFor({ state: "attached" });
    assert.equal(await model.isDisabled(), true);
    assert.doesNotMatch(await model.innerText(), /GPT|Claude|文心|通义/);
    assert.equal(await p.getByRole("button", { name: "发送", exact: true }).isDisabled(), true);
    const before = await state(p);
    await p.getByRole("button", { name: "公司年假多少天", exact: true }).click();
    assert.deepEqual((await state(p)).chats, before.chats);
    assert.deepEqual((await state(p)).traces, before.traces);
    await shot("unconfigured");
  });
  await run("ask", "source-citation-keyboard", async ({ p, go, shot }) => {
    await go("/ask");
    const opener = p.getByRole("button", { name: /员工手册 2024.pdf/ });
    await opener.click();
    const d = p.getByRole("dialog");
    await d.waitFor();
    await p.getByText("原型示例引用，不是知识库切片。", { exact: true }).waitFor();
    for (let i = 0; i < 6; i++) {
      await p.keyboard.press("Tab");
      assert.equal(await d.evaluate((e) => e.contains(document.activeElement)), true);
    }
    await shot("reference");
    await p.keyboard.press("Escape");
    await d.waitFor({ state: "hidden" });
    await p.waitForFunction(() =>
      document.activeElement?.textContent.includes("员工手册 2024.pdf"),
    );
  });
  await run("ask", "local-new-chat", async ({ p, go, shot }) => {
    await go("/ask");
    const before = await state(p);
    await p.getByRole("button", { name: "新对话", exact: true }).click();
    const after = await state(p);
    assert.equal(after.chats.length, before.chats.length + 1);
    const id = after.activeChatId;
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal((await state(p)).activeChatId, id);
    await shot("new-local");
  });
  await run("ask", "favorites-keyboard-persist", async ({ p, go, shot }) => {
    await go("/ask");
    await chatFixture(p);
    const favorite = p.getByRole("button", { name: "收藏会话 合成验收会话", exact: true });
    await favorite.focus();
    await p.keyboard.press("Space");
    assert.equal(await favorite.getAttribute("aria-pressed"), "true");
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal((await state(p)).chats[0].favorite, true);
    await p.getByRole("button", { name: "收藏会话", exact: true }).click();
    await p.getByRole("button", { name: "查看全部会话", exact: true }).waitFor();
    await shot("favorite");
  });
  await run("ask", "clipboard-real-and-rejected", async ({ p, c, go, shot }) => {
    await c.grantPermissions(["clipboard-read", "clipboard-write"]);
    await go("/ask");
    await chatFixture(p);
    await p.getByRole("button", { name: "复制", exact: true }).click();
    assert.equal(
      await p.evaluate(() => navigator.clipboard.readText()),
      "Synthetic answer for clipboard regression.",
    );
    await p.getByRole("status").filter({ hasText: "已复制当前回答" }).waitFor();
    await p.evaluate(() =>
      Object.defineProperty(navigator.clipboard, "writeText", {
        configurable: true,
        value: async () => {
          throw new DOMException("Synthetic clipboard rejection", "NotAllowedError");
        },
      }),
    );
    await p.getByRole("button", { name: "复制", exact: true }).click();
    await p.getByRole("status").filter({ hasText: "复制失败" }).waitFor();
    assert.equal(await p.getByRole("status").filter({ hasText: "已复制当前回答" }).count(), 0);
    await shot("rejected");
  });
  await run("ask", "unavailable-tools", async ({ p, go, shot }) => {
    await go("/ask");
    for (const name of ["附件", "语音输入", "示例有用", "示例不满意", "示例帮助"])
      assert.equal(await p.getByRole("button", { name, exact: true }).isDisabled(), true);
    await p.getByText("以上为原型示例排版，不是本次模型调用。", { exact: true }).waitFor();
    await shot("no-fake-service");
  });
  await run("ask", "narrow-layout", async ({ p, go, shot }) => {
    await go("/ask");
    for (const width of [1280, 800, 375]) {
      await p.setViewportSize({ width, height: 1080 });
      assert.equal(
        await p.evaluate(() => document.documentElement.scrollWidth > innerWidth),
        false,
      );
      await shot("width-" + width);
    }
  });
  async function uploadDraft(
    p,
    title = "合成文本入库验收",
    body = "合成公开材料，仅用于本地浏览器验收。".repeat(8),
  ) {
    await p.getByPlaceholder("文档标题", { exact: true }).fill(title);
    await p.getByPlaceholder(/粘贴正文/).fill(body);
  }
  await run("upload", "source-layout", async ({ p, go, r, shot }) => {
    await go("/upload");
    for (const [cls, x, y, w, h] of [
      [".upload-drop-card", 445, 168, 845.328125, 392],
      [".upload-network", 1314.328125, 168, 410.65625, 392],
      [".upload-progress", 445, 584, 845.328125, 283],
      [".upload-track", 1314.328125, 584, 410.65625, 490],
      [".upload-multimodal", 445, 891, 845.328125, 220],
    ]) {
      const b = await p.locator(cls).boundingBox();
      r.observations[cls] = b;
      for (const [key, value] of Object.entries({ x, y, width: w, height: h }))
        assert.ok(Math.abs(b[key] - value) < 0.04, cls + " " + key + " " + b[key] + " vs " + value);
    }
    await shot("layout");
  });
  await run("upload", "reject-binary-format", async ({ p, go, r, shot }) => {
    await go("/upload");
    const before = await state(p);
    await p.locator("input[type=file]").setInputFiles({
      name: "UnsupportedPayload.pdf",
      mimeType: "application/pdf",
      buffer: Buffer.from("UnsupportedPayload ".repeat(8)),
    });
    await p.getByText(/^该格式/).waitFor();
    await p.getByRole("button", { name: "开始入库", exact: true }).click();
    await p.waitForTimeout(1500);
    const after = await state(p);
    r.observations.created = after.docs.length - before.docs.length;
    assert.equal(after.docs.length, before.docs.length);
    assert.equal(await p.getByPlaceholder(/粘贴正文/).inputValue(), "");
    await shot("rejected");
  });
  await run("upload", "reject-oversize-text", async ({ p, go, r, shot }) => {
    await go("/upload");
    await p.locator("input[type=file]").setInputFiles({
      name: "oversize.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("a".repeat(20001)),
    });
    await p.waitForFunction(
      () =>
        document.querySelector("textarea").value.length > 0 ||
        document.body.innerText.includes("超过 20000"),
    );
    r.observations.draftLength = (await p.getByPlaceholder(/粘贴正文/).inputValue()).length;
    assert.equal(r.observations.draftLength, 0);
    await shot("no-silent-truncation");
  });
  await run("upload", "single-text-file", async ({ p, go, shot }) => {
    await go("/upload");
    const body = "合成文件正文，只测试 UTF-8 文本读取与本地保存。".repeat(5);
    await p
      .locator("input[type=file]")
      .setInputFiles({ name: "合成文件.txt", mimeType: "text/plain", buffer: Buffer.from(body) });
    await p.waitForFunction(
      (expected) => document.querySelector("textarea").value === expected,
      body,
    );
    assert.equal(await p.getByPlaceholder("文档标题", { exact: true }).inputValue(), "合成文件");
    const before = await state(p);
    await p.getByRole("button", { name: "开始入库", exact: true }).click();
    await p.waitForFunction(
      (n) => JSON.parse(localStorage.getItem("zhishi-kb-v1")).state.docs.length === n + 1,
      before.docs.length,
    );
    const doc = (await state(p)).docs.find((d) => d.title === "合成文件");
    assert.equal(doc.content, body);
    assert.equal(doc.status, "indexed");
    assert.ok(doc.chunks.length);
    await shot("indexed");
  });
  await run("upload", "pause-really-stops", async ({ p, go, r, shot }) => {
    await go("/upload");
    const before = await state(p);
    await uploadDraft(p, "合成暂停验收");
    await p.getByRole("button", { name: "开始入库", exact: true }).click();
    await p.getByRole("button", { name: "全部暂停", exact: true }).click();
    await p.waitForTimeout(1500);
    r.observations.createdWhilePaused = (await state(p)).docs.length - before.docs.length;
    assert.equal(r.observations.createdWhilePaused, 0);
    await p.getByRole("button", { name: "继续", exact: true }).click();
    await p.waitForFunction(
      (n) => JSON.parse(localStorage.getItem("zhishi-kb-v1")).state.docs.length === n + 1,
      before.docs.length,
    );
    const trace = (await state(p)).traces.find((t) => t.query === "合成暂停验收");
    assert.ok(
      trace.ms > 1800,
      "Trace uses actual elapsed local time including pause, not fixed 1120ms",
    );
    await shot("resumed");
  });
  await run("upload", "cancel-task-really-stops", async ({ p, go, r, shot }) => {
    await go("/upload");
    const before = await state(p);
    await uploadDraft(p, "合成单项取消验收");
    await p.getByRole("button", { name: "开始入库", exact: true }).click();
    await p
      .locator("li")
      .filter({ hasText: "合成单项取消验收" })
      .getByRole("button", { name: "移除", exact: true })
      .click();
    await p.waitForTimeout(1500);
    const after = await state(p);
    r.observations.createdAfterCancel = after.docs.length - before.docs.length;
    assert.equal(after.docs.length, before.docs.length);
    assert.deepEqual(after.traces, before.traces);
    await shot("cancelled");
  });
  await run("upload", "cancel-all-really-stops", async ({ p, go, r, shot }) => {
    await go("/upload");
    const before = await state(p);
    await uploadDraft(p, "合成全部取消验收");
    await p.getByRole("button", { name: "开始入库", exact: true }).click();
    await p.getByRole("button", { name: "全部取消", exact: true }).click();
    await p.waitForTimeout(1500);
    r.observations.createdAfterCancel = (await state(p)).docs.length - before.docs.length;
    assert.equal(r.observations.createdAfterCancel, 0);
    await shot("cancelled");
  });
  await run("upload", "unmount-cleans-pipeline", async ({ p, go, r, shot }) => {
    await go("/upload");
    const before = await state(p);
    await uploadDraft(p, "合成路由离开验收");
    await p.getByRole("button", { name: "开始入库", exact: true }).click();
    await p.getByRole("link", { name: "智能检索", exact: true }).click();
    await p.waitForURL((url) => url.pathname === "/search");
    await p.waitForTimeout(1500);
    r.observations.createdAfterLeaving = (await state(p)).docs.length - before.docs.length;
    assert.equal(r.observations.createdAfterLeaving, 0);
    await shot("no-late-write");
  });
  await run("upload", "sensitive-stays-pending", async ({ p, go, shot }) => {
    await go("/upload");
    await uploadDraft(p, "合成审核验收", "合成机密材料，必须人工复核。".repeat(8));
    await p.getByRole("button", { name: "开始入库", exact: true }).click();
    await p.waitForFunction(() =>
      JSON.parse(localStorage.getItem("zhishi-kb-v1")).state.docs.some(
        (d) => d.title === "合成审核验收",
      ),
    );
    const doc = (await state(p)).docs.find((d) => d.title === "合成审核验收");
    assert.equal(doc.status, "pending");
    assert.equal(doc.chunks.length, 0);
    await shot("pending");
  });
  await run("upload", "unavailable-services", async ({ p, go, shot }) => {
    await go("/upload");
    for (const name of ["选择文件夹", "抓取", "订阅", "采集", "语雀", "飞书"])
      assert.equal(await p.getByRole("button", { name, exact: true }).isDisabled(), true);
    await p.getByText(/原型示例，不是解析集群的实时队列/).waitFor();
    await shot("not-connected");
  });
  await run("upload", "narrow-layout", async ({ p, go, shot }) => {
    await go("/upload");
    for (const width of [1280, 800, 375]) {
      await p.setViewportSize({ width, height: 1080 });
      assert.equal(
        await p.evaluate(() => document.documentElement.scrollWidth > innerWidth),
        false,
      );
      await shot("width-" + width);
    }
  });
  await run("upload", "utf8-read-integrity", async ({ p, go, shot }) => {
    await go("/upload");
    await p.locator("input[type=file]").setInputFiles({
      name: "broken.txt",
      mimeType: "text/plain",
      buffer: Buffer.from([255, 254, 253]),
    });
    await p.getByRole("status").filter({ hasText: "文件读取失败" }).waitFor();
    assert.equal(await p.getByPlaceholder(/粘贴正文/).inputValue(), "");
    const valid = "有效 UTF-8 中的替代字符 � 应原样保留。".repeat(3);
    await p
      .locator("input[type=file]")
      .setInputFiles({ name: "valid.txt", mimeType: "text/plain", buffer: Buffer.from(valid) });
    await p.waitForFunction((text) => document.querySelector("textarea").value === text, valid);
    await p.evaluate(() => {
      const d = new DataTransfer();
      d.items.add(new File(["first synthetic text"], "first.txt", { type: "text/plain" }));
      d.items.add(new File(["second synthetic text"], "second.txt", { type: "text/plain" }));
      document
        .querySelector(".drop")
        .dispatchEvent(new DragEvent("drop", { bubbles: true, cancelable: true, dataTransfer: d }));
    });
    await p.getByRole("status").filter({ hasText: "当前仅支持单文件" }).waitFor();
    assert.equal(await p.getByPlaceholder(/粘贴正文/).inputValue(), valid);
    await shot("utf8");
  });
  async function logsFixture(p, n = 9, custom) {
    await p.evaluate(
      ({ n, custom }) => {
        const d = JSON.parse(localStorage.getItem("zhishi-kb-v1"));
        d.state.logs = Array.from({ length: n }, (_, i) => ({
          id: "log-fixture-" + i,
          actor: i === n - 1 ? "UniqueLogActor" : "SyntheticLogActor",
          action: "LogBoundary",
          target: custom?.target || "record " + String(i).padStart(2, "0"),
          result: "Synthetic local event",
          createdAt: "2026-11-09T10:" + String(i).padStart(2, "0") + ":00Z",
          ...(custom?.actor ? { actor: custom.actor } : {}),
        }));
        localStorage.setItem("zhishi-kb-v1", JSON.stringify(d));
      },
      { n, custom },
    );
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    await p.getByLabel("日志搜索", { exact: true }).fill("LogBoundary");
  }
  await run("logs", "source-layout", async ({ p, go, r, shot }) => {
    await go("/admin/logs");
    for (const [cls, x, y, w, h] of [
      [".logs-filters", 448, 168, 1280, 78],
      [".logs-table-card", 448, 270, 1280, 462],
    ]) {
      const b = await p.locator(cls).boundingBox();
      r.observations[cls] = b;
      assert.deepEqual(b, { x, y, width: w, height: h });
    }
    const caret = await p
      .getByLabel("日志搜索", { exact: true })
      .evaluate((e) => e.getBoundingClientRect().x + parseFloat(getComputedStyle(e).paddingLeft));
    const glyph = await p.locator(".logs-icon-search").boundingBox();
    assert.ok(caret >= glyph.x + glyph.width + 4, "Typed query must clear the search icon");
    await shot("layout");
  });
  await run("logs", "real-pages-and-reset", async ({ p, go, r, shot }) => {
    await go("/admin/logs");
    await logsFixture(p);
    assert.equal(await p.locator("tbody tr").count(), 8);
    assert.equal(await p.getByRole("button", { name: "上一页", exact: true }).isDisabled(), true);
    await p.getByRole("button", { name: "下一页", exact: true }).click();
    assert.equal(await p.locator("tbody tr").count(), 1);
    assert.match(await p.locator("tbody").innerText(), /record 08/);
    assert.equal(await p.getByRole("button", { name: "下一页", exact: true }).isDisabled(), true);
    await p.getByLabel("日志搜索", { exact: true }).fill("UniqueLogActor");
    assert.equal(await p.getByRole("button", { name: "上一页", exact: true }).isDisabled(), true);
    assert.equal(await p.locator("tbody tr").count(), 1);
    await p.getByLabel("日志搜索", { exact: true }).fill("NoSuchSyntheticEvent");
    await p.getByText("没有匹配的本地或示例日志", { exact: true }).waitFor();
    assert.equal(
      await p.getByRole("button", { name: "导出当前页", exact: true }).isDisabled(),
      true,
    );
    r.observations.pages = [8, 1];
    await shot("empty");
  });
  await run("logs", "level-module-filter", async ({ p, go, shot }) => {
    await go("/admin/logs");
    await p.getByLabel("级别", { exact: true }).selectOption("WARN");
    await p.getByLabel("模块", { exact: true }).selectOption("api-gateway");
    assert.equal(await p.locator("tbody tr").count(), 1);
    assert.match(await p.locator("tbody").innerText(), /速率限制/);
    await p.getByLabel("模块", { exact: true }).selectOption("auth");
    await p.getByText("没有匹配的本地或示例日志", { exact: true }).waitFor();
    await p.getByLabel("级别", { exact: true }).selectOption("INFO");
    assert.equal(await p.locator("tbody tr").count(), 2);
    await shot("filters");
  });
  await run("logs", "date-boundaries", async ({ p, go, shot }) => {
    await go("/admin/logs");
    await p.getByLabel("开始时间", { exact: true }).fill("2026-09-15T10:20");
    await p.getByLabel("结束时间", { exact: true }).fill("2026-09-15T10:22");
    assert.equal(await p.locator("tbody tr").count(), 1);
    assert.match(await p.locator("tbody").innerText(), /10:21:05/);
    await p.getByLabel("结束时间", { exact: true }).fill("2026-09-15T10:19");
    await p.getByRole("alert").filter({ hasText: "开始时间不能晚于结束时间" }).waitFor();
    assert.equal(
      await p.getByRole("button", { name: "导出当前页", exact: true }).isDisabled(),
      true,
    );
    await p.getByLabel("开始时间", { exact: true }).fill("");
    await p.getByLabel("结束时间", { exact: true }).fill("");
    assert.equal(
      await p.getByRole("button", { name: "导出当前页", exact: true }).isDisabled(),
      false,
    );
    await shot("dates");
  });
  await run("logs", "native-tsv-download", async ({ p, go, r, shot }) => {
    await go("/admin/logs");
    await logsFixture(p);
    await p.getByRole("button", { name: "下一页", exact: true }).click();
    await p.evaluate(() =>
      Object.defineProperty(navigator.clipboard, "writeText", {
        configurable: true,
        value: async () => {
          throw new Error("Clipboard must not masquerade as export");
        },
      }),
    );
    const waiting = p.waitForEvent("download");
    await p.getByRole("button", { name: "导出当前页", exact: true }).click();
    const download = await waiting;
    await download.saveAs(path.join(out, "current-page.tsv"));
    const text = await fs.readFile(path.join(out, "current-page.tsv"), "utf8");
    assert.equal(text.charCodeAt(0), 0xfeff);
    assert.match(text, /record 08/);
    assert.doesNotMatch(text, /record 00/);
    assert.match(text, /本地演示记录/);
    assert.equal(text.trim().split(/\r?\n/).length, 2);
    assert.match(download.suggestedFilename(), /第2页\.tsv$/);
    r.observations.file = download.suggestedFilename();
    await shot("download");
  });
  await run("logs", "tsv-cell-escaping", async ({ p, go, shot }) => {
    await go("/admin/logs");
    await logsFixture(p, 1, { actor: "=SUM(1,1)", target: 'part\twith "quote"\nnext' });
    const waiting = p.waitForEvent("download");
    await p.getByRole("button", { name: "导出当前页", exact: true }).click();
    const d = await waiting;
    await d.saveAs(path.join(out, "escaped-cells.tsv"));
    const text = await fs.readFile(path.join(out, "escaped-cells.tsv"), "utf8");
    assert.ok(text.includes("'=SUM(1,1)"));
    assert.ok(text.includes('"LogBoundary：part\twith ""quote""\nnext"'));
    await shot("escaped");
  });
  await run("logs", "download-error-no-success", async ({ p, go, shot }) => {
    await go("/admin/logs");
    let downloads = 0;
    p.on("download", () => downloads++);
    await p.evaluate(() => {
      URL.createObjectURL = () => {
        throw Error("Synthetic Blob failure");
      };
    });
    await p.getByRole("button", { name: "导出当前页", exact: true }).click();
    await p.getByRole("alert").filter({ hasText: "导出失败" }).waitFor();
    assert.equal(downloads, 0);
    assert.equal(await p.getByRole("status").filter({ hasText: "已请求浏览器下载" }).count(), 0);
    await shot("failed");
  });
  await run("logs", "provenance-and-narrow-denial", async ({ p, go, shot }) => {
    await go("/admin/logs");
    await p.getByLabel("模块", { exact: true }).selectOption("auth");
    assert.equal(await p.locator('tr[data-source="原型示例"]').count(), 2);
    await p.getByText(/不是采集到的服务器日志/).waitFor();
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
      d.state.grants["普通用户"] = d.state.grants["普通用户"].filter((x) => x !== "系统日志");
      localStorage.setItem("zhishi-kb-v1", JSON.stringify(d));
    });
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal(await p.locator(".logs-page").count(), 0);
  });
  async function auditFixture(p, n = 9, dupes = false) {
    await p.evaluate(
      ({ n, dupes }) => {
        const d = JSON.parse(localStorage.getItem("zhishi-kb-v1"));
        d.state.traces = Array.from({ length: n }, (_, i) => ({
          id: "audit-fixture-" + i,
          at: new Date(Date.now() - (n - i) * 1000).toISOString(),
          actor: i === n - 1 ? "UniqueAuditActor" : "SyntheticAuditActor",
          kind: "检索查询",
          collection: i % 2 ? "SyntheticScopeB" : "SyntheticScopeA",
          query: "AuditBoundary " + String(i).padStart(2, "0"),
          hits: i % 3 === 0 ? [] : [{ title: "SyntheticDoc " + i, score: 8 + i }],
          answer: "Synthetic local output " + i,
          ms: 100 + i,
        }));
        if (dupes && n)
          d.state.traces[0].hits = [
            { title: "RepeatedSyntheticDoc", score: 8 },
            { title: "RepeatedSyntheticDoc", score: 9 },
          ];
        localStorage.setItem("zhishi-kb-v1", JSON.stringify(d));
      },
      { n, dupes },
    );
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
  }
  await run("audit", "source-layout", async ({ p, go, r, shot }) => {
    await go("/audit");
    for (const [cls, x, y, w, h] of [
      [".audit-filters", 444.984375, 168, 1280, 92],
      [".audit-operations", 444.984375, 284, 1280, 342],
      [".audit-timeline", 444.984375, 650, 1280, 394],
      [".audit-performance", 444.984375, 1068, 845.328125, 512],
      [".audit-badcases", 1314.3125, 1068, 410.65625, 512],
      [".audit-evolution", 444.984375, 1604, 628, 280],
      [".audit-gaps", 1096.984375, 1604, 628, 280],
    ]) {
      const b = await p.locator(cls).boundingBox();
      r.observations[cls] = b;
      for (const [key, value] of Object.entries({ x, y, width: w, height: h }))
        assert.ok(Math.abs(b[key] - value) < 0.04, cls + " " + key + " " + b[key] + " vs " + value);
    }
    await shot("layout");
  });
  await run("audit", "boundary-0-1-4-5-9", async ({ p, go, r, shot }) => {
    await go("/audit");
    r.observations.boundaries = [];
    for (const n of [0, 1, 4, 5, 9]) {
      await auditFixture(p, n);
      const titles = [];
      if (!n) {
        await p.getByText(/没有匹配的本地操作轨迹/).waitFor();
      } else
        while (true) {
          titles.push(
            ...(await p.locator(".audit-operations tbody tr td:nth-child(4)").allTextContents()),
          );
          if (await p.getByRole("button", { name: "下一页", exact: true }).isDisabled()) break;
          await p.getByRole("button", { name: "下一页", exact: true }).click();
        }
      assert.equal(new Set(titles).size, n);
      assert.equal(titles.length, n);
      assert.equal(await p.getByRole("button", { name: "下一页", exact: true }).isDisabled(), true);
      r.observations.boundaries.push({ count: n, distinct: titles.length });
      await shot("count-" + n);
    }
  });
  await run("audit", "filters-reset-third-page", async ({ p, go, shot }) => {
    await go("/audit");
    await auditFixture(p);
    const before = await state(p);
    await p.getByRole("button", { name: "下一页", exact: true }).click();
    await p.getByRole("button", { name: "下一页", exact: true }).click();
    await p.getByLabel("用户", { exact: true }).fill("UniqueAuditActor");
    assert.equal(await p.locator(".audit-operations tbody tr").count(), 1);
    assert.equal(await p.getByRole("button", { name: "上一页", exact: true }).isDisabled(), true);
    await p
      .getByLabel("起始日期", { exact: true })
      .fill(new Date(Date.now() + 86400000).toISOString().slice(0, 10));
    await p.getByText(/没有匹配的本地操作轨迹/).waitFor();
    await p.getByRole("button", { name: "重置", exact: true }).click();
    await p.getByLabel("轨迹知识库", { exact: true }).selectOption("SyntheticScopeB");
    assert.match(await p.locator(".audit-operations-header").innerText(), /共 4 条/);
    await p.getByLabel("操作类型", { exact: true }).selectOption("AI 问答");
    await p.getByText(/没有匹配的本地操作轨迹/).waitFor();
    await p.getByRole("button", { name: "重置", exact: true }).click();
    assert.match(await p.locator(".audit-operations-header").innerText(), /共 9 条/);
    assert.deepEqual((await state(p)).traces, before.traces);
    assert.deepEqual((await state(p)).logs, before.logs);
    await shot("reset");
  });
  await run("audit", "details-expand-keyboard", async ({ p, go, r, shot }) => {
    await go("/audit");
    await auditFixture(p, 9, true);
    await p.getByRole("button", { name: "查看全部", exact: true }).click();
    assert.equal(await p.locator(".audit-trace").count(), 9);
    await p.getByRole("button", { name: "收起", exact: true }).click();
    assert.equal(await p.locator(".audit-trace").count(), 2);
    const opener = p.getByRole("button", { name: "展开", exact: true }).first();
    await opener.click();
    const d = p.getByRole("dialog");
    await d.waitFor();
    await p.getByText("本地词频匹配分（非语义相关度）", { exact: true }).waitFor();
    assert.equal(await d.locator("li").count(), 2);
    for (let i = 0; i < 8; i++) {
      await p.keyboard.press("Tab");
      assert.equal(await d.evaluate((e) => e.contains(document.activeElement)), true);
    }
    await shot("detail");
    await p.keyboard.press("Escape");
    await d.waitFor({ state: "hidden" });
    await p.waitForFunction(() => document.activeElement?.textContent === "展开");
    assert.deepEqual(
      r.consoleErrors.filter((x) => /same key|unique.*key/i.test(x)),
      [],
    );
  });
  await run("audit", "metrics-and-capability-truth", async ({ p, go, shot }) => {
    await go("/audit");
    assert.equal(await p.locator('[data-audit-metric="平均响应时间"]').innerText(), "—");
    await auditFixture(p);
    assert.equal(await p.locator('[data-audit-metric="平均响应时间"]').innerText(), "104ms");
    assert.equal(await p.locator('[data-audit-metric="零结果率"]').innerText(), "33.3%");
    for (const key of ["平均召回率", "答案点击率"])
      assert.equal(await p.locator(`[data-audit-metric="${key}"]`).innerText(), "未采集");
    assert.equal(
      (
        await p
          .getByRole("img", { name: "实际本地耗时折线", exact: true })
          .locator("polyline")
          .getAttribute("points")
      ).split(" ").length,
      7,
    );
    for (const name of ["导出", "配置规则", "复核", "生成 FAQ", "导出报告", "查看全部 Bad Case"])
      assert.equal(await p.getByRole("button", { name, exact: true }).isDisabled(), true);
    assert.equal(
      await p.locator(".audit-operations tbody td:nth-child(5)").first().innerText(),
      "—",
    );
    assert.equal(
      await p.locator(".audit-operations tbody td:nth-child(6)").first().innerText(),
      "未记录",
    );
    await shot("no-fake-metrics");
  });
  await run("audit", "narrow-and-denial", async ({ p, go, shot }) => {
    await go("/audit");
    await auditFixture(p);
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
      d.state.grants["普通用户"] = d.state.grants["普通用户"].filter((x) => x !== "审计日志");
      localStorage.setItem("zhishi-kb-v1", JSON.stringify(d));
    });
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal(await p.locator(".audit-page").count(), 0);
  });
  await run("config", "source-layout", async ({ p, go, r, shot }) => {
    await go("/admin/config");
    for (const [cls, x, y, w, h] of [
      [".config-sources", 448, 168, 845.328125, 356],
      [".config-index", 1317.328125, 168, 410.671875, 356],
      [".config-schedule", 448, 548, 628, 344],
      [".config-models", 1100, 548, 628, 344],
    ]) {
      const b = await p.locator(cls).boundingBox();
      r.observations[cls] = b;
      for (const [key, v] of Object.entries({ x, y, width: w, height: h }))
        assert.ok(Math.abs(b[key] - v) < 0.03, `${cls}.${key} ${b[key]} != ${v}`);
    }
    assert.equal(await p.locator(".config-sources tbody tr").count(), 4);
    assert.equal(await p.locator(".config-icon").count(), 7);
    const table = await p.locator(".config-sources table").boundingBox();
    r.observations.table = table;
    assert.equal(table.y, 237);
    assert.equal(table.height, 219);
    for (const [i, h] of [45.5, 46, 46, 45.5].entries())
      assert.equal((await p.locator(".config-sources tbody tr").nth(i).boundingBox()).height, h);
    for (const [i, y] of [287.5, 333.5, 379.5, 425.5].entries())
      assert.ok(
        Math.abs((await p.locator(".config-sources .config-icon").nth(i).boundingBox()).y - y) <
          0.03,
      );
    for (const [i, y] of [628, 702, 776].entries())
      assert.equal((await p.locator(".config-schedule .config-icon").nth(i).boundingBox()).y, y);
    for (const icon of await p.locator(".config-schedule .config-icon").all())
      assert.equal((await icon.boundingBox()).x, 490);
    await shot("source-layout");
  });
  await run("config", "local-name-refresh", async ({ p, go, shot }) => {
    await go("/admin/config");
    await p.getByRole("button", { name: "+ 新增来源", exact: true }).click();
    assert.equal(
      await p.getByLabel("来源名称", { exact: true }).evaluate((e) => e === document.activeElement),
      true,
    );
    await p.getByLabel("来源名称", { exact: true }).fill("独立验收本地名称");
    await p.getByRole("button", { name: "登记本地名称" }).click();
    assert.ok((await state(p)).collections.includes("独立验收本地名称"));
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal(
      await p
        .getByRole("list", { name: "本地知识库名称" })
        .getByText("独立验收本地名称", { exact: true })
        .count(),
      1,
    );
    const count = (await state(p)).collections.length;
    await p.getByLabel("来源名称", { exact: true }).fill("独立验收本地名称");
    await p.getByRole("button", { name: "登记本地名称" }).click();
    assert.equal((await state(p)).collections.length, count);
    await p.getByRole("status").filter({ hasText: "本地名称已存在" }).waitFor();
    await shot("refresh-and-duplicate");
  });
  await run("config", "real-settings", async ({ p, go, shot }) => {
    await go("/admin/config");
    const slider = p.getByLabel("最大块长度");
    const rect = await slider.boundingBox();
    await slider.click({ position: { x: rect.width * 0.8, y: rect.height / 2 } });
    assert.notEqual(await slider.inputValue(), "280");
    await p.keyboard.press("Home");
    assert.equal(await slider.inputValue(), "160");
    await p.keyboard.press("End");
    assert.equal(await slider.inputValue(), "520");
    await p.keyboard.press("ArrowLeft");
    assert.equal(await slider.inputValue(), "500");
    await shot("range-pointer-and-keyboard");
    await p.getByLabel("最大块长度").fill("320");
    await p.getByLabel("重叠长度").fill("60");
    await p.locator(".config-index").getByRole("button", { name: "配置", exact: true }).click();
    assert.equal((await state(p)).settings.chunkSize, 320);
    assert.equal((await state(p)).settings.overlap, 60);
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal(await p.getByLabel("最大块长度").inputValue(), "320");
    assert.equal(await p.getByLabel("重叠长度").inputValue(), "60");
    await shot("saved");
  });
  await run("config", "unconnected-capabilities", async ({ p, go, shot }) => {
    await go("/admin/config");
    assert.equal(await p.getByLabel("分块策略").isDisabled(), true);
    assert.equal(await p.getByLabel("启用语义去重（未接入）").isDisabled(), true);
    assert.equal(await p.getByLabel("启用语义去重（未接入）").isChecked(), false);
    for (const b of await p.locator(".config-sources button").all()) {
      if ((await b.innerText()) !== "+ 新增来源") assert.equal(await b.isDisabled(), true);
    }
    assert.equal(await p.locator(".config-models input:disabled").count(), 3);
    const before = await state(p);
    await p.getByRole("button", { name: "保存本地端点" }).click();
    const after = await state(p);
    assert.deepEqual(after.settings, before.settings);
    assert.equal(after.logs[0].result, "未发起连接");
    await shot("truthful-boundaries");
  });
  await run("config", "narrow-and-denial", async ({ p, go, shot }) => {
    await go("/admin/config");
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
      d.state.grants["普通用户"] = d.state.grants["普通用户"].filter((x) => x !== "知识库配置");
      localStorage.setItem("zhishi-kb-v1", JSON.stringify(d));
    });
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal(await p.locator(".config-page").count(), 0);
  });
  await run("users", "source-layout", async ({ p, go, shot, r }) => {
    await go("/admin/users");
    for (const [cls, x, y, w, h] of [
      [".users-filters", 448, 168, 1280, 78],
      [".users-table", 448, 270, 1280, 407],
    ]) {
      const b = await p.locator(cls).boundingBox();
      r.observations[cls] = b;
      assert.equal(b.x, x);
      assert.equal(b.y, y);
      assert.equal(b.width, w);
      if (h) assert.equal(b.height, h);
    }
    assert.equal(await p.locator(".users-table tbody tr").count(), 5);
    assert.equal((await p.locator(".users-table th").first().boundingBox()).height, 44);
    for (const [i, h] of [60.5, 61, 61, 61, 60.5].entries())
      assert.equal((await p.locator(".users-table tbody tr").nth(i).boundingBox()).height, h);
    await shot("layout");
  });
  await run("users", "filters", async ({ p, go, shot }) => {
    await go("/admin/users");
    const s = await state(p);
    await p.getByRole("textbox", { name: "搜索用户", exact: true }).fill(s.users[0].email);
    assert.equal(await p.locator(".users-table tbody tr").count(), 1);
    await p.getByRole("textbox", { name: "搜索用户", exact: true }).fill("不存在的合成用户");
    await p.getByText("没有匹配的本地用户").waitFor();
    assert.equal(await p.getByRole("button", { name: "下一页", exact: true }).isDisabled(), true);
    await p.getByRole("textbox", { name: "搜索用户", exact: true }).fill("");
    await p.getByLabel("全部角色").selectOption(s.users[0].roleLabel);
    assert.equal(
      await p.locator(".users-table tbody tr").count(),
      s.users.filter((x) => x.roleLabel === s.users[0].roleLabel).length,
    );
    await shot("filtered");
  });
  await run("users", "create-persist-and-no-auth", async ({ p, go, shot }) => {
    await go("/admin/users");
    const before = await state(p);
    await p.getByRole("button", { name: "新增用户", exact: true }).click();
    const d = p.getByRole("dialog");
    await d.getByLabel("姓名", { exact: true }).fill("本地独立验收");
    await d.getByLabel("邮箱", { exact: true }).fill("local-audit@example.test");
    await d.getByLabel("部门", { exact: true }).fill("验收部门");
    await d.getByRole("button", { name: "创建", exact: true }).click();
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    const after = await state(p);
    assert.equal(after.users.length, before.users.length + 1);
    assert.equal(after.users[0].email, "local-audit@example.test");
    assert.deepEqual(after.grants, before.grants);
    assert.equal(after.accessRole, before.accessRole);
    await shot("persisted");
  });
  await run("users", "dialog-keyboard-cancel", async ({ p, go, shot }) => {
    await go("/admin/users");
    const before = (await state(p)).users;
    await p.getByRole("button", { name: "新增用户", exact: true }).click();
    const d = p.getByRole("dialog");
    for (let i = 0; i < 10; i++) {
      await p.keyboard.press("Tab");
      assert.equal(await d.evaluate((e) => e.contains(document.activeElement)), true);
    }
    await d.getByLabel("姓名", { exact: true }).fill("不能保存的草稿");
    await p.keyboard.press("Escape");
    await d.waitFor({ state: "hidden" });
    await p.waitForFunction(() => document.activeElement?.textContent?.includes("新增用户"));
    assert.deepEqual((await state(p)).users, before);
    await p.getByRole("button", { name: "新增用户", exact: true }).click();
    await p.mouse.click(300, 90);
    await d.waitFor({ state: "hidden" });
    assert.deepEqual((await state(p)).users, before);
    await shot("cancelled");
  });
  await run("users", "local-toggle", async ({ p, go, shot }) => {
    await go("/admin/users");
    const before = await state(p);
    const row = p.locator(".users-table tbody tr").first();
    const enabled = before.users[0].enabled;
    await row.getByRole("button", { name: enabled ? "禁用" : "启用", exact: true }).click();
    assert.equal((await state(p)).users[0].enabled, !enabled);
    assert.deepEqual((await state(p)).grants, before.grants);
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal((await state(p)).users[0].enabled, !enabled);
    await p
      .locator(".users-table tbody tr")
      .first()
      .getByRole("button", { name: "编辑", exact: true })
      .click();
    await p.getByRole("dialog").getByRole("button", { name: "关闭", exact: true }).click();
    await p.waitForFunction(() => document.activeElement?.textContent === "编辑");
    await shot("toggled");
  });
  await run("users", "pagination-boundaries", async ({ p, go, shot }) => {
    await go("/admin/users");
    const templateUser = (await state(p)).users[0];
    assert.ok(templateUser && typeof templateUser.roleLabel === "string");
    for (const n of [0, 1, 5, 6, 11]) {
      await p.evaluate(
        ({ n, user: u }) => {
          const d = JSON.parse(localStorage.getItem("zhishi-kb-v1"));
          d.state.users = Array.from({ length: n }, (_, i) => ({
            ...u,
            id: "user-fixture-" + i,
            name: "边界用户" + i,
            email: `fixture-${i}@example.test`,
          }));
          localStorage.setItem("zhishi-kb-v1", JSON.stringify(d));
        },
        { n, user: templateUser },
      );
      await p.reload({ waitUntil: "networkidle" });
      await waitForAppReady(p);
      const records = (await state(p)).users;
      assert.equal(records.length, n);
      assert.ok(
        records.every(
          (item) =>
            typeof item.roleLabel === "string" &&
            typeof item.email === "string" &&
            typeof item.enabled === "boolean",
        ),
      );
      assert.equal(new Set(records.map((item) => item.id)).size, n);
      const next = p.getByRole("button", { name: "下一页", exact: true });
      assert.equal(await next.isDisabled(), n <= 5);
      assert.equal(await p.getByRole("button", { name: "上一页", exact: true }).isDisabled(), true);
      if (n > 5) {
        await next.click();
        assert.equal(await p.locator(".users-table tbody tr").count(), Math.min(n - 5, 5));
        await p.getByRole("textbox", { name: "搜索用户", exact: true }).fill("边界用户0");
        assert.equal(
          await p.getByRole("button", { name: "上一页", exact: true }).isDisabled(),
          true,
        );
      }
      await shot("count-" + n);
    }
  });
  await run("users", "narrow-and-denial", async ({ p, go, shot }) => {
    await go("/admin/users");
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
      d.state.grants["普通用户"] = d.state.grants["普通用户"].filter((x) => x !== "用户管理");
      localStorage.setItem("zhishi-kb-v1", JSON.stringify(d));
    });
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal(await p.locator(".users-page").count(), 0);
  });
  await run("keys", "source-layout", async ({ p, go, r, shot }) => {
    await go("/admin/keys");
    for (const [cls, x, y, w, h] of [
      [".keys-heading-card", 448, 168, 1280, 82],
      [".keys-table", 448, 274, 1280, 411],
    ]) {
      const b = await p.locator(cls).boundingBox();
      r.observations[cls] = b;
      assert.equal(b.x, x);
      assert.equal(b.y, y);
      assert.equal(b.width, w);
      if (h) assert.equal(b.height, h);
    }
    assert.equal(await p.locator(".keys-usage").count(), 4);
    const table = await p.locator(".keys-table").boundingBox(),
      bottom = await p.locator(".keys-bottom").boundingBox();
    assert.equal(bottom.y, table.y + table.height + 24);
    assert.equal((await p.locator(".keys-table th").first().boundingBox()).height, 44);
    await shot("layout");
    // Isolated source-only four-row fixture; default captures retain both real local rows.
    r.observations.defaultLocalKeyCount = (await state(p)).keys.length;
    assert.equal(r.observations.defaultLocalKeyCount, 2);
    await p.evaluate(() => {
      const d = JSON.parse(localStorage.getItem("zhishi-kb-v1"));
      d.state.keys = [];
      localStorage.setItem("zhishi-kb-v1", JSON.stringify(d));
    });
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal((await p.locator(".keys-table").boundingBox()).height, 289);
    assert.equal((await p.locator(".keys-bottom").boundingBox()).y, 587);
    await shot("explicit-four-example-row-fixture");
  });
  await run("keys", "keyboard-and-cancel", async ({ p, go, shot }) => {
    await go("/admin/keys");
    const before = (await state(p)).keys;
    await p.getByRole("button", { name: "创建密钥", exact: true }).click();
    const d = p.getByRole("dialog");
    assert.equal(await d.getByRole("button", { name: "创建", exact: true }).isDisabled(), true);
    for (let i = 0; i < 10; i++) {
      await p.keyboard.press("Tab");
      assert.equal(await d.evaluate((e) => e.contains(document.activeElement)), true);
    }
    await d.getByLabel("名称", { exact: true }).fill("取消演示密钥");
    await p.keyboard.press("Escape");
    await d.waitFor({ state: "hidden" });
    await p.waitForFunction(() => document.activeElement?.textContent === "创建密钥");
    assert.deepEqual((await state(p)).keys, before);
    await p.getByRole("button", { name: "创建密钥", exact: true }).click();
    await p.mouse.click(300, 90);
    await d.waitFor({ state: "hidden" });
    assert.deepEqual((await state(p)).keys, before);
    await shot("cancelled");
  });
  await run("keys", "scope-metadata-and-no-secret-leak", async ({ p, go, shot }) => {
    await go("/admin/keys");
    await p.getByRole("button", { name: "创建密钥", exact: true }).click();
    const d = p.getByRole("dialog");
    await d.getByLabel("名称", { exact: true }).fill("独立演示密钥");
    await d.getByLabel("写入", { exact: true }).check();
    await d.getByRole("button", { name: "创建", exact: true }).click();
    const secret = await p.getByText(/^zsk_live_[A-Za-z0-9]+$/, { exact: true }).innerText();
    const s = await state(p);
    assert.deepEqual(s.keys[0].scopes, ["读取", "写入"]);
    assert.equal(JSON.stringify(s).includes(secret), false);
    assert.equal(
      await p.evaluate(
        (secret) => Object.values(sessionStorage).some((x) => x.includes(secret)),
        secret,
      ),
      false,
    );
    await p.getByRole("button", { name: "我已保存" }).click();
    assert.equal((await p.locator("body").innerText()).includes(secret), false);
    await p
      .getByRole("row")
      .filter({ hasText: "独立演示密钥" })
      .getByRole("button", { name: "查看", exact: true })
      .click();
    await p.getByRole("dialog").waitFor();
    assert.equal((await p.getByRole("dialog").innerText()).includes(secret), false);
    await p.keyboard.press("Escape");
    await p.getByRole("dialog").waitFor({ state: "hidden" });
    await p.waitForFunction(() => document.activeElement?.textContent === "查看");
    await shot("masked");
  });
  await run("keys", "narrow-and-denial", async ({ p, go, shot }) => {
    await go("/admin/keys");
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
      d.state.grants["普通用户"] = d.state.grants["普通用户"].filter((x) => x !== "API密钥");
      localStorage.setItem("zhishi-kb-v1", JSON.stringify(d));
    });
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal(await p.locator(".keys-page").count(), 0);
  });
  await run("review", "source-layout-and-truth", async ({ p, go, shot, r }) => {
    await go("/admin/review");
    const b = await p.locator(".review-main").boundingBox();
    r.observations.main = b;
    assert.equal(b.x, 448);
    assert.equal(b.y, 168);
    assert.equal(b.width, 1280);
    assert.equal(await p.locator(".review-example").count(), 4);
    assert.equal(await p.locator(".review-example button:disabled").count(), 8);
    assert.equal(await p.locator(".review-rules article").count(), 4);
    assert.equal(
      await p.locator(".review-real").count(),
      (await state(p)).reviews.filter((x) => x.status === "open").length,
    );
    await shot("layout");
  });
  await run("review", "query-and-example-risk", async ({ p, go, shot }) => {
    await go("/admin/review");
    await p.getByRole("textbox", { name: "搜索审核内容", exact: true }).fill("陈志强");
    assert.equal(await p.locator(".review-example").count(), 1);
    assert.equal(await p.locator(".review-real").count(), 0);
    await p.getByRole("textbox", { name: "搜索审核内容", exact: true }).fill("");
    await p.getByLabel("原型示例风险").selectOption("政治敏感");
    assert.equal(await p.locator(".review-example").count(), 1);
    assert.equal(await p.locator(".review-real").count(), 1);
    await shot("separate-risk-boundary");
  });
  await run("review", "selection-isolation", async ({ p, go, shot }) => {
    await go("/admin/review");
    const initial = await state(p);
    await p.locator(".review-real").first().getByRole("checkbox").check();
    assert.equal(
      await p.getByRole("button", { name: "批量通过", exact: true }).isDisabled(),
      false,
    );
    await p.getByRole("button", { name: /^已通过/ }).click();
    assert.equal(await p.getByRole("button", { name: "批量通过", exact: true }).isDisabled(), true);
    assert.equal(await p.getByRole("button", { name: "批量拒绝", exact: true }).isDisabled(), true);
    await p.getByRole("button", { name: /^待审核/ }).click();
    assert.equal(await p.locator(".review-real").first().getByRole("checkbox").isChecked(), false);
    assert.deepEqual((await state(p)).reviews, initial.reviews);
    await p.locator(".review-real").first().getByRole("checkbox").check();
    await p.getByRole("textbox", { name: "搜索审核内容", exact: true }).fill("不会匹配");
    assert.equal(await p.getByRole("button", { name: "批量通过", exact: true }).isDisabled(), true);
    assert.deepEqual((await state(p)).reviews, initial.reviews);
    await shot("selection-cleared");
  });
  await run("review", "batch-status-refresh", async ({ p, go, shot }) => {
    await go("/admin/review");
    await p.locator(".review-real").first().getByRole("checkbox").check();
    await p.getByRole("button", { name: "批量拒绝", exact: true }).click();
    assert.equal((await state(p)).reviews[0].status, "rejected");
    assert.equal(await p.getByRole("button", { name: "批量拒绝", exact: true }).isDisabled(), true);
    await p.getByRole("button", { name: /^已拒绝/ }).click();
    assert.equal(await p.locator(".review-real").getByRole("checkbox").count(), 0);
    assert.equal(await p.locator(".review-real").getByText("待处理", { exact: true }).count(), 0);
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal((await state(p)).reviews[0].status, "rejected");
    await shot("persisted");
  });
  await run("review", "narrow-and-denial", async ({ p, go, shot }) => {
    await go("/admin/review");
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
      d.state.grants["普通用户"] = d.state.grants["普通用户"].filter((x) => x !== "内容审核");
      localStorage.setItem("zhishi-kb-v1", JSON.stringify(d));
    });
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal(await p.locator(".review-page").count(), 0);
  });
  await run("dashboard", "source-layout", async ({ p, go, r, shot }) => {
    await go("/admin");
    for (const [cls, x, y, w, h] of [
      [".dashboard-stats", 445, 168, 1280, 122],
      [".dashboard-middle", 445, 314, 1280, 350],
      [".dashboard-feed", 445, 688, 1280, 342],
    ]) {
      const b = await p.locator(cls).boundingBox();
      r.observations[cls] = b;
      for (const [key, v] of Object.entries({ x, y, width: w, height: h }))
        assert.ok(Math.abs(b[key] - v) < 0.03, `${cls}.${key} ${b[key]} != ${v}`);
    }
    assert.equal(await p.locator(".dashboard-feed li").count(), 4);
    assert.equal((await p.locator(".dashboard-empty-trend span").first().boundingBox()).y, 624);
    await shot("layout");
  });
  await run("dashboard", "local-zero-and-refresh", async ({ p, go, shot }) => {
    await go("/admin");
    await p.evaluate(() => {
      const d = JSON.parse(localStorage.getItem("zhishi-kb-v1"));
      d.state.reviews = d.state.reviews.map((x) => ({ ...x, status: "passed" }));
      localStorage.setItem("zhishi-kb-v1", JSON.stringify(d));
    });
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal(await p.locator(".dashboard-stats article").last().locator(".v").innerText(), "0");
    assert.equal(
      await p
        .locator(".dashboard-stats article")
        .last()
        .locator(".dashboard-data-label")
        .innerText(),
      "本地",
    );
    await shot("zero");
  });
  await run("dashboard", "real-navigation-and-boundaries", async ({ p, go, shot }) => {
    await go("/admin");
    assert.equal(await p.getByLabel("趋势时间范围").isDisabled(), true);
    assert.equal(
      await p
        .locator(
          ".dashboard-empty-trend polyline,.dashboard-empty-trend canvas,.dashboard-empty-trend svg",
        )
        .count(),
      0,
    );
    assert.equal(await p.locator(".dashboard-data-label").filter({ hasText: "示例" }).count(), 3);
    for (const [to, label] of [
      ["/admin/users", "新增用户"],
      ["/admin/config", "新增知识源"],
      ["/admin/review", "内容审核"],
      ["/admin/keys", "创建 API 密钥"],
    ]) {
      await p
        .locator(".dashboard-quick")
        .getByRole("link", { name: new RegExp(label) })
        .click();
      await waitForAppReady(p);
      assert.equal(new URL(p.url()).pathname, to);
      await go("/admin");
    }
    await shot("honest-empty-trend");
  });
  await run("dashboard", "narrow-and-denial", async ({ p, go, shot }) => {
    await go("/admin");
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
      d.state.grants["普通用户"] = d.state.grants["普通用户"].filter((x) => x !== "总览仪表盘");
      localStorage.setItem("zhishi-kb-v1", JSON.stringify(d));
    });
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal(await p.locator(".dashboard-page").count(), 0);
  });
  await run("home", "source-layout", async ({ p, go, r, shot }) => {
    await go("/");
    for (const [cls, x, y, w, h] of [
      [".home-stats", 445, 168, 1280, 122],
      [".home-quick", 445, 314, 1280, 301],
      [".home-two", 445, 640, 1280, 406],
      [".home-gaps", 445, 1070, 1280, null],
    ]) {
      const b = await p.locator(cls).boundingBox();
      r.observations[cls] = b;
      for (const [key, v] of Object.entries({ x, y, width: w, ...(h ? { height: h } : {}) }))
        assert.ok(Math.abs(b[key] - v) < 0.03, `${cls}.${key} ${b[key]} != ${v}`);
    }
    assert.equal(await p.locator(".home-quick button").count(), 8);
    assert.equal(await p.locator(".home-data-label").count(), 5);
    for (const [i, y] of [707, 777, 847, 917].entries())
      assert.equal((await p.locator(".home-feed .home-icon").nth(i).boundingBox()).y, y);
    await shot("layout");
  });
  await run("home", "real-shortcuts-and-rank", async ({ p, go, shot }) => {
    await go("/");
    for (const [label, to] of [
      ["上传文档", "/upload"],
      ["智能检索", "/search"],
      ["AI 问答", "/ask"],
      ["知识管理", "/library"],
      ["权限设置", "/permissions"],
      ["审计日志", "/audit"],
    ]) {
      await p.locator(".home-quick").getByRole("button", { name: label, exact: true }).click();
      await waitForAppReady(p);
      assert.equal(new URL(p.url()).pathname, to);
      await go("/");
    }
    const title = await p.locator(".home-rank button").first().locator(".font-medium").innerText();
    await p.locator(".home-rank button").first().click();
    await waitForAppReady(p);
    assert.equal(new URL(p.url()).searchParams.get("q"), title);
    await shot("rank-search");
  });
  await run("home", "assistant-dialog-and-local-save", async ({ p, go, shot }) => {
    await go("/");
    const before = await state(p);
    await p.getByRole("button", { name: "创建助手", exact: true }).click();
    const d = p.getByRole("dialog");
    for (let i = 0; i < 10; i++) {
      await p.keyboard.press("Tab");
      assert.equal(await d.evaluate((e) => e.contains(document.activeElement)), true);
    }
    await d.getByLabel("名称", { exact: true }).fill("本地助手验收");
    await p.keyboard.press("Escape");
    await d.waitFor({ state: "hidden" });
    await p.waitForFunction(() => document.activeElement?.textContent?.includes("创建助手"));
    assert.deepEqual((await state(p)).assistants, before.assistants);
    await p.getByRole("button", { name: "创建助手", exact: true }).click();
    await p.getByRole("dialog").getByRole("button", { name: "创建并去问答", exact: true }).click();
    await waitForAppReady(p);
    assert.equal(new URL(p.url()).pathname, "/ask");
    assert.equal((await state(p)).assistants[0].name, "本地助手验收");
    await p.reload({ waitUntil: "networkidle" });
    await waitForAppReady(p);
    assert.equal((await state(p)).assistants[0].name, "本地助手验收");
    await shot("local-preset");
  });
  await run("home", "shared-shell-geometry-and-dialogs", async ({ p, go, r, shot }) => {
    await go("/");
    const nav = p.locator(".side nav>.nav-link");
    for (let i = 0; i < 7; i++) {
      const b = await nav.nth(i).locator(".shell-icon").boundingBox();
      assert.equal(b.x, 24);
      assert.equal(b.y, 91 + 55 * i);
      assert.equal(b.width, 18);
    }
    assert.equal((await p.locator(".search-form").boundingBox()).x, 280);
    for (const [cls, x, y, w, h] of [
      [".side-foot .who", 16, 1012, 223, 52],
      [".side-foot .avatar", 28, 1022, 32, 32],
    ]) {
      const b = await p.locator(cls).boundingBox();
      assert.equal(b.x, x);
      assert.equal(b.y, y);
      assert.equal(b.width, w);
      assert.equal(b.height, h);
    }

    await p.getByRole("button", { name: "帮助", exact: true }).click();
    const d = p.getByRole("dialog");
    await d.getByRole("heading", { name: "使用说明" }).waitFor();
    for (let i = 0; i < 8; i++) {
      await p.keyboard.press("Tab");
      assert.equal(await d.evaluate((e) => e.contains(document.activeElement)), true);
    }
    await p.keyboard.press("Escape");
    await d.waitFor({ state: "hidden" });
    await p.waitForFunction(() => document.activeElement?.getAttribute("aria-label") === "帮助");
    await p.getByRole("button", { name: "通知", exact: true }).click();
    await p.getByText("最近动态（本地记录，不是推送服务）", { exact: true }).waitFor();
    await p.keyboard.press("Escape");
    await p
      .getByText("最近动态（本地记录，不是推送服务）", { exact: true })
      .waitFor({ state: "hidden" });
    await go("/admin/config");
    assert.equal(await p.locator(".side nav>.nav-link.active").count(), 1);
    assert.equal(await p.locator(".side nav>.nav-link.active").innerText(), "知识库配置");
    await shot("exact-admin-active");
  });
  await run("home", "narrow-layout", async ({ p, go, shot }) => {
    await go("/");
    for (const width of [1280, 800, 375]) {
      await p.setViewportSize({ width, height: 1080 });
      assert.equal(
        await p.evaluate(() => document.documentElement.scrollWidth > innerWidth),
        false,
      );
      await shot("width-" + width);
    }
  });
} finally {
  await browser.close();
}
