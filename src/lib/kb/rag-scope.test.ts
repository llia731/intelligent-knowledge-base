import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  buildSignedScope,
  canonicalScopeJson,
  ragScopeConfig,
  signScope,
  type RagScopeConfig,
} from "./rag-scope.server.ts";

/**
 * known-answer 向量由 Python 侧 ragcore.security.scope.sign_scope 生成
 * （跨语言锚：JS canonical 序列与 fail-closed 验签端必须逐字节一致）：
 *   secret = "ikb-scope-test-secret"
 *   scope  = {expires_at:1900000000, issued_at:1899999000, issued_by:"ikb-app",
 *             kb_ids:["kb_seed"], max_sensitivity:"internal", document_ids_excluded:[]}
 *   canon  = {"document_ids_excluded":[],"expires_at":1900000000,"issued_at":1899999000,
 *             "issued_by":"ikb-app","kb_ids":["kb_seed"],"max_sensitivity":"internal"}
 */
const VECTOR_SECRET = "ikb-scope-test-secret";
const VECTOR_CANON =
  '{"document_ids_excluded":[],"expires_at":1900000000,"issued_at":1899999000,"issued_by":"ikb-app","kb_ids":["kb_seed"],"max_sensitivity":"internal"}';
const VECTOR_SIG = "a68dd26089df1124c2cdea3445eafce3d128858a9cc757ebb96909a0b03c7ac4";

const TEST_CONFIG: RagScopeConfig = {
  hmacSecret: VECTOR_SECRET,
  kbIds: ["kb_seed"],
  maxSensitivity: "internal",
  ttlSeconds: 900,
  issuedBy: "ikb-app",
};

describe("rag scope signer", () => {
  it("matches the python-side known-answer vector", () => {
    assert.equal(canonicalScopeJson({
      issued_at: 1899999000,
      kb_ids: ["kb_seed"],
      expires_at: 1900000000,
      max_sensitivity: "internal",
      issued_by: "ikb-app",
      document_ids_excluded: [],
    }), VECTOR_CANON);
    assert.equal(signScope({
      issued_at: 1899999000,
      kb_ids: ["kb_seed"],
      expires_at: 1900000000,
      max_sensitivity: "internal",
      issued_by: "ikb-app",
      document_ids_excluded: [],
    }, VECTOR_SECRET), VECTOR_SIG);
  });

  it("keeps non-ascii unescaped like ensure_ascii=False", () => {
    assert.equal(canonicalScopeJson({ kb_ids: ["管线知识库"] }), '{"kb_ids":["管线知识库"]}');
  });

  it("buildSignedScope signs a narrow scope inside the configured allow-list", () => {
    const scope = buildSignedScope({ now: 1899999000 }, TEST_CONFIG);
    assert.equal(scope.kb_ids.join(","), "kb_seed");
    assert.equal(scope.max_sensitivity, "internal");
    assert.equal(scope.expires_at, 1899999000 + 900);
    assert.match(scope.signature, /^[0-9a-f]{64}$/);
    // 签名可由 canon 逐字节复现（即与 rag-core verify_scope 兼容）
    assert.equal(signScope(scope, VECTOR_SECRET), scope.signature);
  });

  it("rejects requests fully outside the configured allow-list (fail-closed)", () => {
    assert.throws(
      () => buildSignedScope({ kbIds: ["kb_foreign"] }, TEST_CONFIG),
      /超出部署允许列表/,
    );
  });

  it("rejects unconfigured signer instead of signing a broad scope", () => {
    assert.throws(() => buildSignedScope({}, null), /拒绝签发/);
  });

  it("caps ttl at 15 minutes per the decision memo", () => {
    const scope = buildSignedScope({ ttlSeconds: 86_400, now: 1899999000 }, TEST_CONFIG);
    assert.equal(scope.expires_at, 1899999000 + 900);
  });

  it("ragScopeConfig returns null when the secret or the kb allow-list is missing", () => {
    // 环境未设置时的确定性行为：null（不抛、不伪造默认范围）
    const saved = { ...process.env };
    try {
      delete process.env.RAG_CORE_HMAC_SECRET;
      delete process.env.IKB_RAG_SCOPE_KB_IDS;
      assert.equal(ragScopeConfig(), null);
    } finally {
      process.env = saved;
    }
  });
});
