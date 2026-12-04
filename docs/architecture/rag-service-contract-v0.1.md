# RAG 核心接口和数据模型草案 v0.1

> 此文档是研发契约草案，不是已经实现或经产品方确认的 API。产品界面和业务流程以墨刀 V1.0 为准。设计不依赖具体搜索引擎、解析框架和语言实现。

## 〇、实现状态注记（2026-11-27 增补，受测 `feat/rag-pipeline-m1`）

草案不等于现状；已实现部分如实注记，避免契约与现实漂移（对照实现与测试
见 [rag-core 阶段成果索引](../acceptance/rag-core-stage-index.md) 与
[贴合度评估](backend-fit-assessment-2026-11-27.md)）：

| 接口 | 状态 | 与草案差异（如实） |
|---|---|---|
| `POST /v1/retrieval/search` | **已实机交付**（152 运行态） | bm25/dense/hybrid 三策略；`index_revision` 以 corpus 快照版本派生，M10 起 commit 增量推进 `_i<n>` 后缀；scope HMAC 验签 fail-closed，受权过滤先于重排 |
| `POST /v1/qa/answer` | **已实机交付** | 证据链路单遍生成 + `evidence_only` 诚实降级模式；rerank 腿 opt-in（`IKB_RERANK_ENABLED`）；无证据拒答 |
| `GET /v1/health` | **已实机交付** | 组件级健康（lexical/dense/reranker/generator/ingestion）+ 遥测/增量腿注记；live 未实测不标称 up |
| `POST /v1/ingestion/jobs` | **已实现（M10 检索可见闭环，M7 计划级为真子集）** | 文本直提（UTF-8）而非文件保存——文件/MinerU/原文件存储仍归上游；`mode=plan` 只产出 parse_gate 判定 + 分块计划（不写索引/存储）；`mode=commit` 需服务端显式启用（`IKB_INGEST_COMMIT`），结果**如实二分**：ES 词法腿已配置 → 事务性写入索引 + IndexRevision 推进（`committed_indexed`，词法可见；dense 腿锁定快照、增量仅词法可见）；未配置 → 仅内存台账（`committed_unindexed`，检索不可见）；ES 写失败 → 503 `INGEST_INDEX_WRITE_FAILED` 事务性回滚 |
| `GET /v1/ingestion/jobs/{job_id}` | **已实现（内存态）** | 任务记录进程内存态（重启即失，非持久化；ES 索引写入本身持久化，重启后内存血缘登记需离线装载对账）；404 message 如实标注；`events[]` 记录真实状态迁移（planned / committed_unindexed / committed_indexed），不返回进度百分比 |
| `POST /v1/retrieval/debug` | **未实现** | 阶段调试走评测脚手架（golden + 红蓝口径），未暴露 HTTP debug 面 |

实施顺序遵循草案 §六：安全负例先行（fail-closed 正/负例测试齐全，当前 **140 passed**），
后授权环境实测。追加约定（M10）：遥测事件面（`IKB_EVAL_TELEMETRY` opt-in）为 JSONL
按日滚动、query/scope 只落哈希；**在线遥测数据不作质量声称**——质量结论只能出自
离线 golden 评测（固定语料快照 + run_sweep 固定口径）。追加约定（M10.1）：
增量持久化二开关（缺省 off，保持 M7 内存语义）——`RAG_CORE_DYN_LEDGER`（台账：
commit 恰好一行，启动重放恢复内存血缘与修订序，行数=序号；M10.2 起重放后对 ES
**幂等覆盖重写对账**——修复索引漂移/误删后增量缺口，失败 boot 不死如实注记）与
`IKB_DENSE_AUTO_REBUILD`（commit 时现算增量向量扩展 dense 腿并原子续写缓存，
重复 commit 幂等；多实例共享缓存文件仅允许单实例开启；失败回退词法可见如实注记）。
台账文本为调用方主动提交正文的持久副本（等价文档本体存储），不含 scope/密钥/网络侧信息。


## 一、基本数据对象

| 对象 | 必需字段 | 特别说明 |
|---|---|---|
| Document | id、kb_id、title、owner_id、sensitivity、status、created_at | 管理实体，不与索引分片混为一谈 |
| DocumentVersion | id、document_id、version_no、sha256、storage_key、parse_status、index_status | 绑定原始文件与解析结果；版本变化不覆盖历史 |
| ParseJob | id、document_version_id、remote_task_id、state、attempt、last_error、created_at | MinerU 返回的 task_id 需要另存，不能直接作为本地业务任务 ID |
| StructureBlock | id、document_version_id、block_type、content、heading_path、page_start、page_end、source_locator | 版面结构和页码如无法从接口获得，应允许 null 而不是编造 |
| Chunk | id、document_version_id、block_ids、text、parent_chunk_id、ordinal、chunk_strategy、chunk_version | 片段可回溯至来源结构块，便于实验与索引重建 |
| IndexRevision | id、kb_id、search_backend、embedding_model、embedding_dim、chunk_version、created_at、state | 防止不同模型维度和分块策略污染同一个索引 |
| RetrievalHit | chunk_id、document_id、document_version_id、stage、rank、score、source_locator | BM25 分数、向量相似度和重排分数不可混用 |
| Evidence | evidence_id、chunk_id、document_version_id、quote、source_locator、authorized_scope_id | 由服务端构建，必须能指向实际已授权的来源 |
| IngestionEvent | job_id、state、occurred_at、details | 支撑上传进度和失败原因显示（M10：以 `events[]` 随任务响应返回，内存态） |

## 二、文档状态建议

文档业务审核状态与技术索引状态**分别管理**：

- 审核：`pending_review`、`approved`、`rejected`。
- 解析：`queued`、`submitted`、`running`、`completed`、`failed`。
- 索引：`not_indexed`、`indexing`、`ready`、`failed`、`stale`。
- 业务生命周期：`active`、`trashed`。

**可检索的必要条件**：当前文档版本被审核允许、业务生命周期正常、索引版本已激活、调用者具有相应访问权限。技术状态完成不能跳过人工审核。具体审核先后顺序尚待墨刀逐屏核对。

## 三、接口草案

### POST /v1/ingestion/jobs

入参（示例）：
```json
{"document_id":"doc_001","document_version_id":"ver_002","source_type":"uploaded_file"}
```
输出：`{"job_id":"job_001","state":"queued"}`。上传文件保存和业务鉴权由上游业务服务负责，内部 API 之间使用独立服务身份。

### GET /v1/ingestion/jobs/{job_id}

输出：`job_id`、`state`、`stage`、`error_code`、`updated_at`；进度百分比仅在真实可测时返回，不模拟固定定时进度。

### POST /v1/retrieval/search

内部请求包括 `query`、`authorized_scope`、`filters`、`top_k`、`strategy`；`authorized_scope` 必须由可信业务后端构建，不接受浏览器自行声明权限。

输出包含 `hits`、`index_revision`、`strategy`、`latency_ms`，每条命中包含文档版本和真实来源字段。

### POST /v1/qa/answer

业务侧传入已验证的用户请求上下文、查询及会话 ID；算法服务自行获取已授权证据并返回 `answer`、`evidences`、`citation_map`、`model`。**不得把任意浏览器 contexts 当成可信证据**。

### POST /v1/retrieval/debug

仅研发授权角色可调用。每阶段分别保留 `bm25_hits`、`dense_hits`、`fused_hits`、`reranked_hits`、`latency_ms`、`configuration_hash`，用于复现与错误定位。

## 四、MinerU 协议与边界

现有已提供远程服务基础地址 `http://172.16.14.246:40040`：
- 同步：`POST /file_parse`，multipart `files` 和解析参数。
- 异步：`POST /tasks`，`GET /tasks/{task_id}`，完成后 `GET /tasks/{task_id}/result`。
- 参数建议从显式配置读取，如 `backend=hybrid-auto-engine`、`lang_list=["ch"]`、`formula_enable=true`、`table_enable=true`。
- **本轮未实际调用上述 API；其响应结构、重试机制、分页和页面定位字段均待验证**。客户端提交失败不应盲目重复提交任务。

## 五、搜索后端策略

统一实现 `index_chunks`、`delete_document_version`、`lexical_search`、`vector_search`、`health`。

- BM25 和 Dense 分别返回候选与对应排名，RRF 独立进行排名融合；引擎已有混合查询时允许在后端实现优化。
- 优先以相同语料、相同分块、相同 BGE-M3 embedding 测试 Elasticsearch、OpenSearch 或 Qdrant；先记录检索效果，再决定后端。
- Reranker 使用内网服务；长片段截断与分片必须记录策略，不能悄悄丢失证据。
- 搜索过滤应按权限与文档版本下推；对于搜索引擎不支持的过滤表达，应拒绝或采取明确的安全回退，不能默默省略。

## 六、部署与安全

- 部署前检查目标机器磁盘空间和 containerd 快照位置，再拉取镜像；旧环境的磁盘状态不代表当前机器。
- 仅保留必要非敏感配置样例；用户密码、MinerU 任务包含的企业文档、模型 API Key、数据库凭据不得提交 GitHub。
- 服务端接口先实现 mock 合约及安全负例测试，随后在授权环境联通实测。
- 用户端页面保持墨刀需求；技术后端演进不要求用户重新学习产品交互。

## 七、待产品方确认

1. 墨刀对文档上传、审核、索引的实际顺序和失败状态交互。
2. 正式身份来源（院内单点登录、独立账号或已有统一身份平台）以及知识库授权粒度。
3. 原始文档及解析结果的存储、保存期限、下载和可见性要求。
4. 检索调试功能是内部研发接口，还是 V1.0 需要展示的正式页面。
