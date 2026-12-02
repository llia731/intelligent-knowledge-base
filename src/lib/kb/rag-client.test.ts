import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { createRagClient, RagClientError, ragClientConfig } from "./rag-client.server.ts";

const CONFIG = { baseUrl: "http://ragcore.test:8901", token: "tok-test" };

function fakeFetch(status: number, body: unknown, headers?: Record<string, string>) {
  const calls: { url: string; init: RequestInit }[] = [];
  const impl = (async (url: string | URL | Request, init?: RequestInit) => {
    calls.push({ url: String(url), init: init ?? {} });
    return new Response(typeof body === "string" ? body : JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json", ...headers },
    });
  }) as typeof fetch;
  return { impl, calls };
}

const VALID_SCOPE_ENV = () => {
  process.env.RAG_CORE_HMAC_SECRET = "ikb-scope-test-secret";
  process.env.IKB_RAG_SCOPE_KB_IDS = "kb_seed";
};

describe("rag client (server-side seam)", () => {
  it("ragClientConfig is null when base url or token is missing (fail-closed)", () => {
    const saved = { ...process.env };
    try {
      delete process.env.RAG_CORE_BASE_URL;
      delete process.env.RAG_CORE_INTERNAL_TOKEN;
      assert.equal(ragClientConfig(), null);
    } finally {
      process.env = saved;
    }
  });

  it("injects internal token + server-signed scope and never trusts client-supplied scope", async () => {
    VALID_SCOPE_ENV();
    const { impl, calls } = fakeFetch(200, { index_revision: "rev_x_i1", hits: [] });
    const client = createRagClient({ config: CONFIG, fetchImpl: impl });
    const out = await client.post<{ index_revision: string; hits: unknown[]; authorized_scope: Record<string, unknown> }>(
      "/v1/retrieval/search",
      // 即使载荷里混入浏览器声明的 authorized_scope，也必须被服务端签名覆盖
      { query: "保证金", top_k: 10, authorized_scope: { kb_ids: ["*"], signature: "forged" } } as Record<string, unknown>,
    );
    assert.equal(out.index_revision, "rev_x_i1");
    assert.equal(calls.length, 1);
    assert.equal(calls[0].url, "http://ragcore.test:8901/v1/retrieval/search");
    assert.equal((calls[0].init.headers as Record<string, string>)["X-Internal-Auth"], "tok-test");
    const sent = JSON.parse(String(calls[0].init.body));
    assert.equal(sent.authorized_scope.kb_ids.join(","), "kb_seed"); // 收窄为服务端配置
    assert.match(sent.authorized_scope.signature, /^[0-9a-f]{64}$/);
  });

  it("real-RBAC: scopeKbIds narrows the signed scope (owner-approved 2026-12-01)", async () => {
    VALID_SCOPE_ENV();
    const { impl, calls } = fakeFetch(200, { index_revision: "rev_x_i1", hits: [] });
    const client = createRagClient({ config: CONFIG, fetchImpl: impl, scopeKbIds: ["kb_seed", "kb_foreign"] });
    await client.post("/v1/retrieval/search", { query: "保证金" });
    const sent = JSON.parse(String(calls[0].init.body));
    // granted ∩ deployment allowlist (kb_foreign dropped), then signed
    assert.deepEqual(sent.authorized_scope.kb_ids, ["kb_seed"]);
    assert.match(sent.authorized_scope.signature, /^[0-9a-f]{64}$/);
  });

  it("real-RBAC: zero grants must DENY loudly, never fall back to the full deployment scope", () => {
    VALID_SCOPE_ENV();
    assert.throws(
      () => createRagClient({ config: CONFIG, scopeKbIds: [] }),
      (e: { code?: string }) => e?.code === "RAG_SCOPE_DENIED",
    );
  });

  it("maps 401/403/409/503 to stable error codes with upstream messages", async () => {
    VALID_SCOPE_ENV();
    const cases: [number, { error_code: string; message: string; retriable?: boolean }, string][] = [
      [401, { error_code: "UNAUTHORIZED_SCOPE", message: "scope 已过期" }, "RAG_UNAUTHORIZED"],
      [403, { error_code: "SCOPE_KB_MISMATCH", message: "kb 不在 scope" }, "RAG_SCOPE_DENIED"],
      [409, { error_code: "REVISION_CONFLICT", message: "修订冲突" }, "RAG_CONFLICT"],
      [503, { error_code: "INGEST_COMMIT_DISABLED", message: "commit 未启用", retriable: true }, "RAG_UNAVAILABLE"],
      // 排队 UX：预算满额快速拒绝必须与持续型不可用分立（as-is 如实可重试语义）
      [503, { error_code: "GENERATOR_BUSY", message: "生成并发已达预算上限（2）；可稍后重试", retriable: true }, "RAG_GENERATOR_BUSY"],
    ];
    for (const [status, body, expected] of cases) {
      const { impl } = fakeFetch(status, body);
      const client = createRagClient({ config: CONFIG, fetchImpl: impl });
      await assert.rejects(
        () => client.post("/v1/ingestion/jobs", { title: "t", text: "x" }),
        (err: unknown) => err instanceof RagClientError && err.code === expected && err.message === body.message,
      );
    }
  });

  it("maps connection failure and non-json responses to honest errors", async () => {
    VALID_SCOPE_ENV();
    const netFail = (async () => {
      throw new Error("connect refused");
    }) as typeof fetch;
    const c1 = createRagClient({ config: CONFIG, fetchImpl: netFail });
    await assert.rejects(() => c1.get("/v1/health"), (err: unknown) => err instanceof RagClientError && err.code === "RAG_TIMEOUT");

    const badJson = (async () => new Response("<html>bad</html>", { status: 200 })) as typeof fetch;
    const c2 = createRagClient({ config: CONFIG, fetchImpl: badJson });
    await assert.rejects(() => c2.get("/v1/health"), (err: unknown) => err instanceof RagClientError && err.code === "RAG_BAD_RESPONSE");
  });

  it("refuses to send anything when the client itself is unconfigured", async () => {
    const { impl, calls } = fakeFetch(200, {});
    const client = createRagClient({ config: null, fetchImpl: impl });
    await assert.rejects(() => client.get("/v1/health"), (err: unknown) =>
      err instanceof RagClientError && err.code === "RAG_UNCONFIGURED");
    assert.equal(calls.length, 0); // 没有网络流量、没有伪造结果
  });
});
