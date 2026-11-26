# RAG 核心接口契约 v0.2（增量草案）

> 在[v0.1](rag-service-contract-v0.1.md)基础上的增量修订（2026-11-26）。v0.1 未覆盖的部分以 v0.2 为准。
> 执行规划见[可执行设计 v1.0](rag-service-design-v1.0-executable.md)。

## 一、相对 v0.1 的既定决策

| 决策 | 内容 |
|---|---|
| 自建管线 | 不部署/依赖任何开源 RAG 成品；解析（MinerU）、分块、索引、融合自主建设。开源仅以锁定版本依赖形式引入 |
| M0 基线 | 进程内 BM25（`inproc-okapi-v1`）已上线，`POST /v1/retrieval/search(strategy=bm25)` 与 fail-closed 鉴权可用；dense/hybrid 503 如实 |
| 语料来源 | 文档源管理端只作采集入口；采集后语料快照化（manifest + sha256），运行时不读管理端 |
| 环境 | 本机=开发/回归；10.150.150.152=长期服务、向量/关系存储、MinerU 联调 |

## 二、新增接口：内部语料管理（服务间，M1/M2）

### POST /internal/corpus/regenerate-manifest

由采集工具生成/更新 `artifacts/corpus/<snapshot>/manifest.json`。请求 `{ since?: iso_datetime, subtree?: string }`；
响应列出新增/变更/删除计数与 manifest sha256。**该接口不对外网开放**，仅采集器与研发调试调用。

## 三、检索契约细化（M4 验收口径）

- `search(strategy=bm25)`：仅词法，已实现。
- `search(strategy=dense|hybrid)`：启用前必须提交 IndexRevision（含 `search_backend`、`embedding_model`、
  `embedding_dim`、`chunk_version`、`created_at`）；缺失如实 503。
- RRF：`score = Σ 1/(k+rank_i)`，k=60，各通道排名独立；融合分数不得回传原始 BM25/向量分混合值。
- 权限过滤下推到各后端；后端不支持的表达**拒绝检索**（安全回退），不允许静默降级为无过滤。
- 长片段截断/分片策略必须记录在 `configuration_hash` 中。

## 四、评测与验收

- golden 查询集先机器草稿后人工复核；报告随语料快照 hash 与 config hash 归档（`artifacts/eval/`）。
- fuzz/负例：无效 token、过期 token、scope 越界、filters 不交集、语料快照被篡改——必须 fail-closed。
- 评测产物不得描述为生产数据；迁移至生产前应有独立 SAL/审计记录。

## 五、审核状态映射（权限红线）

管理端解析状态（`state=DONE`）**不等同本产品"审核通过"**：

- 采集入库的文档一律标为 `pending_review`；仅本产品审核流程产出 `approved` 的版本进入
  `authorized_scope` 可检索范围。管理端字段不得直接抬高审核状态。
- `sourceFileMd5` 变化 → 产生新 DocumentVersion，审核状态重置 `pending_review`；管理端删除仅标记
  `source_unavailable`，不级联删除本地已授权版本。
- 检索负例必须覆盖：`pending_review`/`rejected`/`source_unavailable` 版本在 scope 验签后仍不可返回。

## 六、Agent 编排层（M5+ 增量）

- agent 只作为 rag-core 服务端 QA 能力增量；对外契约与前端交互不变（问答=单次 `POST /v1/qa/answer`）。
- 工具白名单全部只读（`search_scoped` / `get_document_version` / `rerank`），同一 `authorized_scope`
  会话；agent 不拥有任何写操作与额外权限。
- 每轮工具调用构成可审计事件流（进 citation_map 与审计日志）；answer 必须绑定 evidences，
  无真实检索结果时如实报错/禁用，绝不编造。
- fail-safe：最大迭代数、token 预算、超时 → 回退单遍模式并如实标注。
- 过程对用户不可见（保持原型等待态）；轨迹仅进研发 `/v1/retrieval/debug`。
