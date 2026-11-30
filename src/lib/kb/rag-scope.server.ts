import { createHmac } from "node:crypto";
import { env } from "../env.server.ts";

/**
 * 会话→scope 签发器（M11 决策单 §二·方案 A：ikb-app 是唯一信任根）。
 *
 * rag-core 契约（docs/architecture/rag-service-contract-v0.2.md §2）：
 * - `authorized_scope` 由服务端用 `RAG_CORE_HMAC_SECRET` 做 HMAC-SHA256 签名；
 * - canonical = JSON：键按 Unicode 码点排序、紧凑分隔符、ensure_ascii=False
 *   （非 ASCII 保留原样）、排除 `signature` 字段本身；UTF-8 字节；
 * - `expires_at` 为整型 unix 秒，过期即 401（rag-core fail-closed）。
 *
 * 信任边界：密钥只存在于 ikb-app 服务端；浏览器只传业务参数，任何由浏览器
 * 声明的 kb/敏感级/排除表都不可信——scope 范围唯一来源是部署环境配置：
 *   IKB_RAG_SCOPE_KB_IDS            允许的知识库 id 列表（逗号分隔；未配置=拒绝签发）
 *   IKB_RAG_SCOPE_MAX_SENSITIVITY   敏感级上限 public|internal|restricted（缺省 internal）
 *   IKB_RAG_SCOPE_TTL_SECONDS       scope 有效期（缺省 900，决策单上限 15 分钟）
 *   IKB_RAG_SCOPE_ISSUED_BY         签发方标识（缺省 ikb-app）
 * 诚实边界：正式角色→知识库映射需要持久化权限数据源（migrations/0002_*，另立
 * 工作包）；当前从环境配置取"部署允许范围"，不做从会话推断权限的假装。
 */

export const SENSITIVITIES = ["public", "internal", "restricted"] as const;
export type Sensitivity = (typeof SENSITIVITIES)[number];

const DEFAULT_TTL_SECONDS = 900;
const MAX_TTL_SECONDS = 900; // 决策单：expiration ≤ 15 分钟，配置再大也截断

export type RagScopeConfig = {
  hmacSecret: string;
  kbIds: string[];
  maxSensitivity: Sensitivity;
  ttlSeconds: number;
  issuedBy: string;
};

/** fail-closed：密钥或 kb 范围未配置时返回 null（调用方不得签发）。 */
export function ragScopeConfig(): RagScopeConfig | null {
  const hmacSecret = env("RAG_CORE_HMAC_SECRET");
  const kbIds = (env("IKB_RAG_SCOPE_KB_IDS") ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  if (!hmacSecret || kbIds.length === 0) return null;
  const rawSensitivity = env("IKB_RAG_SCOPE_MAX_SENSITIVITY");
  const maxSensitivity: Sensitivity =
    rawSensitivity && (SENSITIVITIES as readonly string[]).includes(rawSensitivity)
      ? (rawSensitivity as Sensitivity)
      : "internal";
  const ttlRaw = Number(env("IKB_RAG_SCOPE_TTL_SECONDS"));
  const ttlSeconds = Number.isFinite(ttlRaw) && ttlRaw > 0
    ? Math.min(Math.floor(ttlRaw), MAX_TTL_SECONDS)
    : DEFAULT_TTL_SECONDS;
  return {
    hmacSecret,
    kbIds,
    maxSensitivity,
    ttlSeconds,
    issuedBy: env("IKB_RAG_SCOPE_ISSUED_BY") ?? "ikb-app",
  };
}

export type ScopePolicyInput = {
  kbIds?: string[];
  maxSensitivity?: Sensitivity;
  documentIdsExcluded?: string[];
  ttlSeconds?: number;
  now?: number; // unix 秒；测试注入用
};

export type SignedScope = {
  kb_ids: string[];
  max_sensitivity: Sensitivity;
  document_ids_excluded: string[];
  issued_by: string;
  issued_at: number;
  expires_at: number;
  signature: string;
};

/** 与 ragcore.security.scope._canonical_scope_bytes 逐字节一致的 canon 序列。 */
export function canonicalScopeJson(scope: Record<string, unknown>): string {
  const body: Record<string, unknown> = {};
  for (const key of Object.keys(scope)
    .filter((k) => k !== "signature")
    .sort())
    body[key] = scope[key];
  return JSON.stringify(body); // JSON.stringify 不转义非 ASCII，与 ensure_ascii=False 一致
}

export function signScope(scope: Record<string, unknown>, secret: string): string {
  return createHmac("sha256", secret)
    .update(canonicalScopeJson(scope), "utf8")
    .digest("hex");
}

/**
 * 每次请求实时构建并签名窄 scope。任何缺失配置抛错（绝不签发宽 scope）。
 * 申请的 kbIds 必须 ∩ 配置允许列表非空，且只签发交集（越权申请被静默收窄到
 * 允许范围；若申请完全超出允许列表则拒绝——fail-closed，不退化为空 scope）。
 */
export function buildSignedScope(
  policy: ScopePolicyInput = {},
  config: RagScopeConfig | null = ragScopeConfig(),
): SignedScope {
  if (!config) {
    throw new Error("scope 签发未配置（RAG_CORE_HMAC_SECRET / IKB_RAG_SCOPE_KB_IDS），拒绝签发");
  }
  const requested = policy.kbIds?.length ? policy.kbIds : config.kbIds;
  const kbIds = [...new Set(requested)].filter((k) => config.kbIds.includes(k));
  if (kbIds.length === 0) {
    throw new Error("申请的知识库范围完全超出部署允许列表，拒绝签发");
  }
  const maxSensitivity =
    policy.maxSensitivity &&
    (SENSITIVITIES as readonly string[]).includes(policy.maxSensitivity)
      ? policy.maxSensitivity
      : config.maxSensitivity;
  const now = Math.floor(policy.now ?? Date.now() / 1000);
  const ttl = Math.min(
    Math.max(1, Math.floor(policy.ttlSeconds ?? config.ttlSeconds)),
    MAX_TTL_SECONDS,
  );
  const scope = {
    kb_ids: kbIds,
    max_sensitivity: maxSensitivity,
    document_ids_excluded: policy.documentIdsExcluded ?? [],
    issued_by: config.issuedBy,
    issued_at: now,
    expires_at: now + ttl,
  };
  return { ...scope, signature: signScope(scope, config.hmacSecret) };
}
