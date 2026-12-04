import { env } from "../env.server.ts";
import { buildSignedScope, type SignedScope } from "./rag-scope.server.ts";

/**
 * rag-core 服务端 HTTP 客户端（M11 决策单 §二·方案 A：ikb-app 后端中介）。
 *
 * - 服务身份：每次请求注入 `X-Internal-Auth: RAG_CORE_INTERNAL_TOKEN`（仅服务端）；
 * - scope：每次请求由 rag-scope.server 实时签发（窄范围、短有效期、服务端签名）；
 * - 错误翻译：rag-core 的 fail-closed 语义（契约 §2）映射为页面可展示的稳定错误码，
 *   不向上游泄漏原始错误细节，也绝不伪造成功。
 *   upstream 错误体为扁平结构 {error_code, message, retriable, detail}（main._error）。
 */

export type RagErrorCode =
  | "RAG_UNCONFIGURED" // ikb-app 侧环境未配置服务地址/令牌
  | "RAG_SCOPE_SIGNER_UNCONFIGURED" // HMAC/kb 范围未配置，无法签发 scope
  | "RAG_UNAUTHORIZED" // 401：令牌或 scope 验签失败
  | "RAG_SCOPE_DENIED" // 403：kb/敏感级越出 scope
  | "RAG_CONFLICT" // 409：修订冲突
  | "RAG_INVALID" // 422：请求体不满足 rag-core 校验
  | "RAG_UNAVAILABLE" // 503：依赖不可用（commit 未启用/生成器不可用/索引写失败）
  | "RAG_GENERATOR_BUSY" // 503 error_code=GENERATOR_BUSY：预算满额快速拒绝（可重试；与持续型不可用分立，C-排队 UX 2026-12-02）
  | "RAG_TIMEOUT"
  | "RAG_BAD_RESPONSE"; // 非 JSON/结构异常

export class RagClientError extends Error {
  readonly code: RagErrorCode;
  readonly status?: number;
  readonly retriable?: boolean;
  constructor(code: RagErrorCode, message: string, opts: { status?: number; retriable?: boolean } = {}) {
    super(message);
    this.code = code;
    this.status = opts.status;
    this.retriable = opts.retriable;
  }
}

export type RagClientConfig = {
  baseUrl: string;
  token: string;
};

/** fail-closed：地址或令牌任一缺失 → null（页面如实显示"未配置"，不降级伪造）。 */
export function ragClientConfig(): RagClientConfig | null {
  const baseUrl = env("RAG_CORE_BASE_URL");
  const token = env("RAG_CORE_INTERNAL_TOKEN");
  if (!baseUrl || !token) return null;
  return { baseUrl: baseUrl.replace(/\/+$/, ""), token };
}

export type RagClient = {
  configured: boolean;
  /** POST 一个业务载荷；authorized_scope 由本函数注入（调用方不可传入 scope）。 */
  post<T>(path: string, payload: Record<string, unknown>): Promise<T>;
  get<T>(path: string): Promise<T>;
  healthProbe<T>(): Promise<T>;
};

const DEFAULT_TIMEOUT_MS = 30_000;

export function createRagClient(opts: {
  config?: RagClientConfig | null;
  fetchImpl?: typeof fetch;
  timeoutMs?: number;
  /**
   * Real-RBAC narrowing (owner-approved 2026-12-01): KB ids granted to the
   * CALLING USER by the role grant rows. The signed scope then intersects
   * against the deployment allowlist (fail-closed) inside buildSignedScope.
   * The caller MUST deny the request itself when the user has zero grants —
   * passing an empty array here is rejected defensively (no silent fall-back
   * to the full deployment scope).
   */
  scopeKbIds?: string[];
} = {}): RagClient {
  const config = opts.config !== undefined ? opts.config : ragClientConfig();
  const fetchImpl = opts.fetchImpl ?? fetch;
  const timeoutMs = opts.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const scopeKbIds = opts.scopeKbIds;
  const scopePolicy =
    scopeKbIds !== undefined
      ? (scopeKbIds.length > 0
          ? { kbIds: scopeKbIds }
          : (() => {
              throw new RagClientError(
                "RAG_SCOPE_DENIED",
                "当前账号未被授予任何知识库访问权限（真权限系统按角色授权）",
              );
            })())
      : {};

  async function request<T>(
    method: "GET" | "POST",
    path: string,
    payload?: Record<string, unknown>,
  ): Promise<T> {
    if (!config) {
      throw new RagClientError(
        "RAG_UNCONFIGURED",
        "检索服务未配置（RAG_CORE_BASE_URL / RAG_CORE_INTERNAL_TOKEN），当前仅本地演示可用",
      );
    }
    let scope: SignedScope;
    try {
      scope = buildSignedScope(scopePolicy);
    } catch {
      throw new RagClientError(
        "RAG_SCOPE_SIGNER_UNCONFIGURED",
        "scope 签发未配置（RAG_CORE_HMAC_SECRET / IKB_RAG_SCOPE_KB_IDS），拒绝发起已授权检索",
      );
    }
    let res: Awaited<ReturnType<typeof fetch>>;
    try {
      res = await fetchImpl(`${config.baseUrl}${path}`, {
        method,
        headers: {
          "Content-Type": "application/json",
          "X-Internal-Auth": config.token,
        },
        body: method === "POST" ? JSON.stringify({ ...payload, authorized_scope: scope }) : undefined,
        signal: AbortSignal.timeout(timeoutMs),
      });
    } catch {
      throw new RagClientError("RAG_TIMEOUT", "检索服务连接失败或请求超时", { retriable: true });
    }
    let body: unknown = null;
    try {
      body = await res.json();
    } catch {
      if (res.ok) throw new RagClientError("RAG_BAD_RESPONSE", "检索服务返回格式异常（非 JSON）");
    }
    if (!res.ok) {
      const err = (body ?? {}) as { error_code?: string; message?: string; retriable?: boolean };
      const message = typeof err.message === "string" && err.message ? err.message : `检索服务错误（${res.status}）`;
      const map: Record<number, RagErrorCode> = {
        401: "RAG_UNAUTHORIZED",
        403: "RAG_SCOPE_DENIED",
        409: "RAG_CONFLICT",
        422: "RAG_INVALID",
        503: "RAG_UNAVAILABLE",
      };
      // 排队 UX（2026-12-02）：GENERATOR_BUSY=预算满额快速拒绝（retriable=true），
      // 与持续型 503"依赖不可用"分立——如实给前端"模型忙可重试"，不假装排队。
      const code: RagErrorCode =
        res.status === 503 && err.error_code === "GENERATOR_BUSY"
          ? "RAG_GENERATOR_BUSY"
          : map[res.status] ?? "RAG_BAD_RESPONSE";
      throw new RagClientError(code, message, {
        status: res.status,
        retriable: err.retriable,
      });
    }
    return body as T;
  }

  return {
    configured: config !== null,
    post: (path, payload) => request("POST", path, payload),
    get: (path) => request("GET", path),
    healthProbe: () => request("GET", "/v1/health"),
  };
}
