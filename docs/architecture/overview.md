# 当前架构与后续接入边界

核对日期：2026-11-10。以下依据现有源码区分已实现机制和设计草案；本轮仓库整理不接入生产服务，也不重新设计权限或后端架构。

## 模块与数据流

| 路径 | 现有职责 | 不应推导出的能力 |
|---|---|---|
| `src/routes/`、`src/components/` | React/TanStack Router/Start页面、公共框架、V15/V16及本地交互 | 页面可见不等于真实业务服务可用 |
| `src/lib/kb/store.ts`、`types.ts`、`seed.ts` | Zustand持久化的本地文档、会话、审核、用户、密钥元数据、ACL和示例数据 | localStorage不是企业业务数据库或服务端授权依据 |
| `src/lib/kb/chunk.ts`、`query.ts`、`local-search.ts` | 段落/字符分块、本地词项评分、文档筛选和演示查询 | 不等于BM25、向量服务、复杂语法解析或可信相关度 |
| `src/lib/kb/ask.functions.ts`、`model-catalog.server.ts` | 经认证的模型目录和问答服务函数、受控内部模型适配 | 模型登记不证明推理健康；客户端contexts不构成可信证据链 |
| `src/lib/auth/` | Better Auth、会话、预览/部署身份校验、来源隔离和服务端中间件 | 未与本地演示角色/知识库ACL形成完整生产授权闭环 |
| `src/lib/db.ts`、`migrations/` | PostgreSQL连接及PGlite预览后备、认证schema和迁移基础 | 未提供完整知识文档、解析、索引和业务事务schema |
| `src/lib/app-data/` | 原环境连接器和预览集成 | 不是MinerU或正式知识库数据仓储适配器 |
| `server/middleware/`、Vite插件与构建脚本 | 原应用运行环境的服务端/预览/生成资源机制 | 不能仅因无直接页面import就判定为无用代码 |

当前主要知识业务路径是：页面操作 → 本地store → 本地分块/筛选/查询 → 客户端候选片段 → 经认证问答函数。上传支持有限UTF-8文本，本地计时任务可暂停/取消；这仍不是服务器解析/索引任务。正式接入时保留界面，逐项将真实业务实体、任务状态和证据移到服务端。

## 模型接入与安全边界

- `IKB_MODEL_BASE_URL` 与 `INTERNAL_LLM_API_KEY` 只由服务端读取；`IKB_CHAT_MODELS` 是管理员允许列表。
- 服务端向网关 `GET /models` 获取登记ID，与允许列表求交集；未配置、失败或无交集时返回空列表。原型示例模型名不作为可用模型。
- 提交问答时再次校验模型ID，向已配置网关 `POST /chat/completions` 转发；API Key不返回客户端。当前不再使用旧的固定x.ai `grok-4.5`调用。
- 当前候选contexts仍来自浏览器，数量、长度有输入限制，但这不提供证据真实性或正式知识权限保证。配置 `DATABASE_URL` 时该演示问答路径拒绝生成，直到完成服务端可信检索与授权改造。
- 保留 [模型目录ADR](internal-chat-model-catalog.md) 的已确认规则。不要把浏览器的端点草稿当成服务端运行配置。

## 持久化、身份与迁移

配置数据库连接后使用PostgreSQL；未配置时存在进程内PGlite预览后备。预览后备与既有认证迁移必须保留，但不能宣称知识文档已完整服务端持久化。认证身份通过现有服务端中间件获得，知识库授权仍需可信后端核验和检索前下推。

构建验证使用 `npm run build:dev`。`npm run build` 会继续执行 `db:migrate`；正式数据库和迁移责任未核验前不得把它当作无副作用检查。现有迁移工具与认证目录的实际扫描/初始化责任也须在部署时核实。

## 后续RAG服务契约（未实现草案）

[RAG服务契约 v0.1](rag-service-contract-v0.1.md) 保留Document/Version、ParseJob、StructureBlock、Chunk、IndexRevision和Evidence等对象，以及入库、任务、检索、问答、调试接口草案。它不是当前已上线API清单。

正式设计应分开审核、解析、索引和业务生命周期状态；版本、撤权、删除、恢复及索引更新保持一致。Evidence由服务端构建并包含实际版本与可获得的页码/来源定位，没有依据时标缺失而非编造。客户端不能自行声明授权集合，也不能把任意contexts直接当可信知识。

搜索后端通过统一适配器实现索引、删除、词项/向量查询和健康检查。Elasticsearch、OpenSearch、Qdrant与RRF/重排策略均须用固定语料、相同分块/Embedding和查询集比较后决定。未测得收益的策略不能默认启用。MinerU同步/异步协议和内部模型推理需要在授权环境实际验证，整理仓库不代表已获访问权限。

## 保留的上游参考

下列是历史静态研究的固定版本与参考入口，未在本轮重新运行上游，也不表示已集成、获得服务访问权限或批准复制其实现。复用具体代码前核实许可证并保留声明；不要把整套上游服务复制进产品仓库。

| 参考 | 固定版本/Commit | 可参考设计与源码入口 | 证据边界 |
|---|---|---|---|
| [RAGFlow](https://github.com/infiniflow/ragflow) | `v1.0.0-rc3` / `03c1246150febe6b204b3799dffb3afe52103fb8` | `internal/engine/engine.go`、`internal/engine/types/types.go`、`internal/engine/elasticsearch/chunk.go`、`meta_filter.go`：统一引擎、批量限制、索引一致性及过滤下推 | 原研究未完整追踪评分DSL；不能认定全部排序均为RRF，也不能据此断言Qdrant BM25配置已经验证 |
| [LightRAG](https://github.com/HKUDS/LightRAG) | `v1.5.7` / `28ff1b05f2ac3f3e6fa14dd2cd33656579bd0c9c` | `lightrag/chunker/__init__.py`、`token_size.py`、`paragraph_semantic.py`、`lightrag/rerank.py`：可扩展分块、原文跨度、长文本重排预算及片段映射 | 未运行实例、GraphRAG或性能对照；其他团队已有实例不等于获准调用其接口/数据库 |

先完成真实入库、授权检索和证据引用，再按单变量实验推进图增强；不因研究选型改变墨刀产品范围。实际产品边界见 [V1.0产品说明](../product/v1.md)，历史视觉与浏览器证据见 [最终验收报告](../acceptance/modao-v1/autonomous-final-report.md)。
