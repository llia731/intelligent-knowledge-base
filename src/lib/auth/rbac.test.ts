import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  createRbacLoader,
  narrowKbIds,
  type RbacQuery,
} from "./rbac.server.ts";

describe("narrowKbIds (granted ∩ deployment allowlist)", () => {
  it("narrows grants by the deployment allowlist", () => {
    assert.deepEqual(narrowKbIds(["kb_a", "kb_b"], ["kb_b", "kb_x"]), ["kb_b"]);
  });
  it("dedupes grants, keeping grant order", () => {
    assert.deepEqual(narrowKbIds(["kb_a", "kb_b"], ["kb_b", "kb_b", "kb_a"]), ["kb_b", "kb_a"]);
  });
  it("fail-closed: grants outside the allowlist do not re-open anything", () => {
    assert.deepEqual(narrowKbIds([], ["kb_a"]), []);
  });
});

describe("createRbacLoader", () => {
  it("no granted roles -> defaults to civilian_user and its kb grants", async () => {
    const queries: string[] = [];
    const query: RbacQuery = async (sql, params) => {
      queries.push(sql + "::" + JSON.stringify(params));
      if (sql.startsWith("select ur.")) return { rows: [] };
      if (sql.startsWith('select "code"')) {
        return { rows: [{ label: "普通用户" }] };
      }
      assert.ok(sql.includes("ikb_role_kb"), sql);
      return {
        rows: [
          { id: "kb_seed", title: "种子知识库" },
          { id: "kb_ops", title: "运维知识库" },
        ],
      };
    };
    const rbac = await createRbacLoader(query)("user-1");
    assert.deepEqual(rbac.roles, [{ code: "civilian_user", label: "普通用户" }]);
    assert.deepEqual(rbac.kbIds, ["kb_seed", "kb_ops"]);
    assert.deepEqual(rbac.kbs, [
      { id: "kb_seed", title: "种子知识库" },
      { id: "kb_ops", title: "运维知识库" },
    ]);
  });

  it("granted roles -> union of role kb grants, only enabled registry rows", async () => {
    const query: RbacQuery = async (sql) => {
      if (sql.startsWith("select ur.")) {
        return {
          rows: [
            { code: "content_reviewer", label: "内容审核员" },
            { code: "civilian_user", label: "普通用户" },
          ],
        };
      }
      return { rows: [{ id: "kb_seed", title: "种子知识库" }] };
    };
    const rbac = await createRbacLoader(query)("user-2");
    // loader preserves the SQL order (ORDER BY roleCode in prod; stub order here)
    assert.deepEqual(rbac.roles, [
      { code: "content_reviewer", label: "内容审核员" },
      { code: "civilian_user", label: "普通用户" },
    ]);
    assert.deepEqual(rbac.kbIds, ["kb_seed"]);
  });

  it("zero kb grants -> empty kbIds (caller must deny, fail-closed)", async () => {
    const query: RbacQuery = async (sql) => {
      if (sql.startsWith("select ur.")) {
        return { rows: [{ code: "civilian_user", label: "普通用户" }] };
      }
      return { rows: [] };
    };
    const rbac = await createRbacLoader(query)("user-3");
    assert.deepEqual(rbac.roles, [{ code: "civilian_user", label: "普通用户" }]);
    assert.deepEqual(rbac.kbIds, []);
    assert.deepEqual(rbac.kbs, []);
  });

  it("caches per user within TTL (one query round per user)", async () => {
    let calls = 0;
    const query: RbacQuery = async (sql) => {
      calls += 1;
      if (sql.startsWith("select ur.")) {
        return { rows: [{ code: "civilian_user", label: "普通用户" }] };
      }
      return { rows: [] };
    };
    const load = createRbacLoader(query);
    await load("user-4");
    await load("user-4");
    assert.ok(calls >= 2, "role+kb queries happen per load (uncached inner)");
    assert.ok(calls < 4, "cached second call issues no extra queries");
  });
});
