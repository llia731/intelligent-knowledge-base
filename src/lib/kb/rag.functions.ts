import { createServerFn } from "@tanstack/react-start";
import { authMiddleware } from "@/lib/auth/middleware";

/**
 * M11 接缝：14 页 → ikb-app 服务端 → rag-core（8900/8901）。
 *
 * 信任模型（M11 决策单 §二·方案 A，已定稿）：
 * - 浏览器只传业务参数 + 会话（authMiddleware 验证调用者身份）；
 * - 服务身份令牌与 scope HMAC 签名只存在服务端（rag-client/rag-scope *.server.ts，
 *   handler 内动态 import，杜绝密钥进客户端 bundle）；
 * - 每次请求实时签发窄 scope（kb 范围/敏感级上限来自部署环境配置，≤15 分钟）。
 * 错误面：rag-core 401/403/409/422/503 翻译为稳定错误码如实返回，一律不降级到
 * 本地假结果。
 */

export type RagErrorCode =
  | "RAG_UNCONFIGURED"
  | "RAG_SCOPE_SIGNER_UNCONFIGURED"
  | "RAG_UNAUTHORIZED"
  | "RAG_SCOPE_DENIED"
  | "RAG_CONFLICT"
  | "RAG_INVALID"
  | "RAG_UNAVAILABLE"
  | "RAG_GENERATOR_BUSY" // 503 GENERATOR_BUSY：预算满额快速拒绝（可重试；排队 UX 2026-12-02 分立）
  | "RAG_TIMEOUT"
  | "RAG_BAD_RESPONSE";

export type RagFailure = { ok: false; code: RagErrorCode | "RAG_NOT_FOUND"; message: string };

export type RagHit = {
  chunkId: string;
  documentId: string;
  documentVersionId: string;
  kbId: string;
  stage: string;
  rank: number;
  score: number;
  text: string;
};

export type RagSearchOk = {
  ok: true;
  indexRevision: string;
  strategy: string;
  latencyMs: number;
  hits: RagHit[];
};

export type RagSearchResult = RagSearchOk | RagFailure;

export type RagAnswerOk = {
  ok: true;
  indexRevision: string;
  answerStatus: string;
  answer: string | null; // refused_no_evidence 时为 null（不编造，如实透传）
  modelId: string | null;
  evidence: { evidenceNo: number; chunkId: string; documentId: string; headingPath: string }[];
  retrievalLatencyMs: number;
  generationLatencyMs: number | null;
  notes: string[];
};

export type RagAnswerResult = RagAnswerOk | RagFailure;

export type RagCommitOk = {
  ok: true;
  jobId: string;
  status: string;
  documentId: string;
  versionId: string;
  chunkCount: number;
  indexRevision: string | null;
  notes: string[];
};

export type RagCommitResult = RagCommitOk | RagFailure;

export type RagJobOk = {
  ok: true;
  jobId: string;
  status: string;
  indexRevision: string | null;
  notes: string[];
};

export type RagJobResult = RagJobOk | RagFailure;

export type RagStatusOk = {
  ok: true;
  configured: true;
  serviceStatus: string;
  strategies: string[];
  indexRevision: string | null;
  notes: string[];
};

export type RagStatus = RagStatusOk | {
  ok: false;
  configured: boolean;
  reason: string;
};

function ragHttpStatus(error: { code: string; status?: number; message: string }): RagFailure {
  if (error.code === "RAG_TIMEOUT") return { ok: false, code: "RAG_TIMEOUT", message: "检索服务连接失败或请求超时" };
  return { ok: false, code: error.code as RagFailure["code"], message: error.message };
}

/** 主知识库 id：来自服务端允许列表配置（IKB_RAG_SCOPE_KB_IDS 首项），不硬编码——
 *  在役部署（152）与本地演示（kb_seed）的知识库 id 不同。未配置即 fail-closed。 */
async function primaryKbId(): Promise<string | null> {
  const { env } = await import("../env.server.ts");
  const list = env("IKB_RAG_SCOPE_KB_IDS")
    ?.split(",")
    .map((s) => s.trim())
    .filter(Boolean) ?? [];
  return list[0] ?? null;
}

/** 检索服务状态探测（供页面/配置页展示"已接通/未配置"的如实开关层）。 */
export const getRagStatus = createServerFn({ method: "GET" })
  .middleware([authMiddleware])
  .handler(async (): Promise<RagStatus> => {
    const { ragClientConfig } = await import("./rag-client.server");
    if (!ragClientConfig()) {
      return {
        ok: false,
        configured: false,
        reason: "检索服务未配置（RAG_CORE_BASE_URL / RAG_CORE_INTERNAL_TOKEN）",
      };
    }
    const { createRagClient } = await import("./rag-client.server");
    try {
      const health = await createRagClient().healthProbe<{
        status?: string;
        strategy_available?: string[];
        index_revision?: string;
        notes?: string[];
      }>();
      return {
        ok: true,
        configured: true,
        serviceStatus: String(health.status ?? "unknown"),
        strategies: Array.isArray(health.strategy_available) ? health.strategy_available : [],
        indexRevision: typeof health.index_revision === "string" ? health.index_revision : null,
        notes: Array.isArray(health.notes) ? health.notes.map(String) : [],
      };
    } catch (error) {
      return {
        ok: false,
        configured: true,
        reason: error instanceof Error ? error.message : "检索服务健康检查失败",
      } as RagStatus;
    }
  });

export const searchKnowledge = createServerFn({ method: "POST" })
  .middleware([authMiddleware])
  .validator((input: { query: string; topK?: number; strategy?: string }) => {
    const query = String(input?.query ?? "").trim();
    if (query.length < 1 || query.length > 2000) {
      throw new Error("请输入 1–2000 字的检索词");
    }
    const topK = Number(input?.topK ?? 10);
    if (!Number.isInteger(topK) || topK < 1 || topK > 20) {
      throw new Error("返回条数须为 1–20");
    }
    const strategy = String(input?.strategy ?? "bm25");
    if (!["bm25", "dense", "hybrid"].includes(strategy)) {
      throw new Error("检索策略必须是 bm25 / dense / hybrid");
    }
    return { query, topK, strategy };
  })
  .handler(async ({ data, context }): Promise<RagSearchResult> => {
    const { createRagClient, RagClientError } = await import("./rag-client.server");
    const { userRbac } = await import("../auth/rbac.server.ts");
    const rbac = await userRbac(context.userId);
    if (rbac.kbIds.length === 0) {
      return {
        ok: false,
        code: "RAG_SCOPE_DENIED",
        message: "当前账号尚未被授予知识库访问权限（按角色授权，请联系管理员）",
      };
    }
    const kbId = await primaryKbId();
    if (!kbId) {
      return { ok: false, code: "RAG_SCOPE_DENIED", message: "服务端未配置可检索知识库（IKB_RAG_SCOPE_KB_IDS）" };
    }
    const client = createRagClient({ scopeKbIds: rbac.kbIds });
    try {
      const resp = await client.post<{
        index_revision: string;
        strategy: string;
        latency_ms: number;
        hits: {
          chunk_id: string;
          document_id: string;
          document_version_id: string;
          kb_id: string;
          stage: string;
          rank: number;
          score: number;
          text: string;
        }[];
      }>("/v1/retrieval/search", {
        query: data.query,
        kb_id: kbId, // 主知识库取允许列表首项（多 kb 收窄由 scope 签发器按配置执行）
        top_k: data.topK,
        strategy: data.strategy,
      });
      return {
        ok: true,
        indexRevision: resp.index_revision,
        strategy: resp.strategy,
        latencyMs: resp.latency_ms,
        hits: (resp.hits ?? []).map((h) => ({
          chunkId: h.chunk_id,
          documentId: h.document_id,
          documentVersionId: h.document_version_id,
          kbId: h.kb_id,
          stage: h.stage,
          rank: h.rank,
          score: h.score,
          text: h.text,
        })),
      };
    } catch (error) {
      if (error instanceof RagClientError) return ragHttpStatus(error);
      return { ok: false, code: "RAG_BAD_RESPONSE", message: "检索服务返回结构异常" };
    }
  });

export const askRagQuestion = createServerFn({ method: "POST" })
  .middleware([authMiddleware])
  .validator((input: { query: string; topK?: number }) => {
    const query = String(input?.query ?? "").trim();
    if (query.length < 1 || query.length > 2000) {
      throw new Error("请输入 1–2000 字的问题");
    }
    const topK = Number(input?.topK ?? 5);
    if (!Number.isInteger(topK) || topK < 1 || topK > 20) {
      throw new Error("证据条数须为 1–20");
    }
    return { query, topK };
  })
  .handler(async ({ data, context }): Promise<RagAnswerResult> => {
    const { createRagClient, RagClientError } = await import("./rag-client.server");
    const { userRbac } = await import("../auth/rbac.server.ts");
    const rbac = await userRbac(context.userId);
    if (rbac.kbIds.length === 0) {
      return {
        ok: false,
        code: "RAG_SCOPE_DENIED",
        message: "当前账号尚未被授予知识库访问权限（按角色授权，请联系管理员）",
      };
    }
    const kbId = await primaryKbId();
    if (!kbId) {
      return { ok: false, code: "RAG_SCOPE_DENIED", message: "服务端未配置可检索知识库（IKB_RAG_SCOPE_KB_IDS）" };
    }
    const client = createRagClient({ scopeKbIds: rbac.kbIds });
    try {
      const resp = await client.post<{
        index_revision: string;
        answer_status: string;
        answer: string | null;
        model_id: string | null;
        evidence_map: { evidence_no: number; chunk_id: string; document_id: string; heading_path: string }[];
        retrieval_latency_ms: number;
        generation_latency_ms: number | null;
        notes: string[];
      }>("/v1/qa/answer", { query: data.query, kb_id: kbId, top_k: data.topK });
      return {
        ok: true,
        indexRevision: resp.index_revision,
        answerStatus: resp.answer_status,
        answer: resp.answer,
        modelId: resp.model_id,
        evidence: (resp.evidence_map ?? []).map((e) => ({
          evidenceNo: e.evidence_no,
          chunkId: e.chunk_id,
          documentId: e.document_id,
          headingPath: e.heading_path ?? "",
        })),
        retrievalLatencyMs: resp.retrieval_latency_ms,
        generationLatencyMs: resp.generation_latency_ms ?? null,
        notes: (resp.notes ?? []).map(String),
      };
    } catch (error) {
      if (error instanceof RagClientError) return ragHttpStatus(error);
      return { ok: false, code: "RAG_BAD_RESPONSE", message: "问答服务返回结构异常" };
    }
  });

export const commitKnowledgeDoc = createServerFn({ method: "POST" })
  .middleware([authMiddleware])
  .validator((input: { title: string; text: string; mime?: string; sensitivity?: string }) => {
    const title = String(input?.title ?? "").trim();
    if (title.length < 1 || title.length > 200) {
      throw new Error("标题须为 1–200 字");
    }
    const text = String(input?.text ?? "");
    if (text.length < 1 || text.length > 200_000) {
      throw new Error("正文须为 1–200000 字");
    }
    const mime = String(input?.mime ?? "text/plain");
    if (!["text/plain", "text/markdown", "text/csv"].includes(mime)) {
      throw new Error("仅支持 UTF-8 TXT / Markdown / CSV 文本直提");
    }
    const sensitivity = String(input?.sensitivity ?? "internal");
    if (!["public", "internal", "restricted"].includes(sensitivity)) {
      throw new Error("敏感级必须是 public / internal / restricted");
    }
    return { title, text, mime, sensitivity };
  })
  .handler(async ({ data, context }): Promise<RagCommitResult> => {
    // commit 走写试点实例（RAG_CORE_COMMIT_BASE_URL，缺省与检索同址）：
    // 单写者纪律（§20.8 竞态定论）——台账/dense 重建只配在一个实例上。
    const { env } = await import("../env.server.ts");
    const { ragClientConfig, createRagClient, RagClientError } = await import("./rag-client.server");
    // 真权限系统的写语义收紧（业主 2026-12-01 授权实施）：知识写入只授予
    // content_reviewer / system_admin 两角色（普通用户=检索/浏览）。
    const { userRbac } = await import("../auth/rbac.server.ts");
    const rbac = await userRbac(context.userId);
    if (rbac.kbIds.length === 0) {
      return {
        ok: false,
        code: "RAG_SCOPE_DENIED",
        message: "当前账号尚未被授予知识库访问权限（按角色授权，请联系管理员）",
      };
    }
    const canCommit = rbac.roles.some((r) =>
      r.code === "content_reviewer" || r.code === "system_admin",
    );
    if (!canCommit) {
      return {
        ok: false,
        code: "RAG_SCOPE_DENIED",
        message: "当前角色（普通用户）无知识写入权限，需内容审核员或系统管理员",
      };
    }
    const base = ragClientConfig();
    const commitBase = env("RAG_CORE_COMMIT_BASE_URL");
    const client = createRagClient({
      scopeKbIds: rbac.kbIds,
      config:
        commitBase && base
          ? { baseUrl: commitBase.replace(/\/+$/, ""), token: base.token }
          : base,
    });
    const kbId = await primaryKbId();
    if (!kbId) {
      return { ok: false, code: "RAG_SCOPE_DENIED", message: "服务端未配置可写入知识库（IKB_RAG_SCOPE_KB_IDS）" };
    }
    try {
      const resp = await client.post<{
        job_id: string;
        status: string;
        document_id: string;
        version_id: string;
        chunk_count: number;
        index_revision: string | null;
        notes: string[];
      }>("/v1/ingestion/jobs", {
        kb_id: kbId,
        title: data.title,
        text: data.text,
        mime: data.mime,
        sensitivity: data.sensitivity,
        mode: "commit", // 无写试点时上游如实 503 INGEST_COMMIT_DISABLED，不静默降级 plan
      });
      return {
        ok: true,
        jobId: resp.job_id,
        status: resp.status,
        documentId: resp.document_id,
        versionId: resp.version_id,
        chunkCount: resp.chunk_count,
        indexRevision: resp.index_revision,
        notes: (resp.notes ?? []).map(String),
      };
    } catch (error) {
      if (error instanceof RagClientError) return ragHttpStatus(error);
      return { ok: false, code: "RAG_BAD_RESPONSE", message: "提交服务返回结构异常" };
    }
  });

export const getKnowledgeJob = createServerFn({ method: "GET" })
  .middleware([authMiddleware])
  .validator((input: { jobId: string }) => {
    const jobId = String(input?.jobId ?? "").trim();
    if (!jobId || jobId.length > 128) throw new Error("任务 id 非法");
    return { jobId };
  })
  .handler(async ({ data }): Promise<RagJobResult> => {
    const { createRagClient, RagClientError } = await import("./rag-client.server");
    const client = createRagClient();
    try {
      const resp = await client.get<{
        job_id: string;
        status: string;
        index_revision: string | null;
        notes?: string[];
      }>(`/v1/ingestion/jobs/${encodeURIComponent(data.jobId)}`);
      return {
        ok: true,
        jobId: resp.job_id,
        status: resp.status,
        indexRevision: resp.index_revision,
        notes: (resp.notes ?? []).map(String),
      };
    } catch (error) {
      if (error instanceof RagClientError) {
        if (error.status === 404) return { ok: false, code: "RAG_NOT_FOUND", message: error.message };
        return ragHttpStatus(error);
      }
      return { ok: false, code: "RAG_BAD_RESPONSE", message: "任务查询返回结构异常" };
    }
  });
