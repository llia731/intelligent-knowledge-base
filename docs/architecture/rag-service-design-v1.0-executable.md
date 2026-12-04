# RAG 服务可执行设计 v1.0（自建管线）

> 状态：研发契约文件（2026-11-26 起）。上游接口草案见
> [rag-service-contract-v0.2](rag-service-contract-v0.2.md)；总体契约 v0.1 仍然有效。
> **2026-12-02 时效注记**：本文里程碑规划为当时口径（规划至 M5/M6）；**进度与验收状态
> 以 [阶段成果索引](../acceptance/rag-core-stage-index.md) 及其后各阶段/部署实录为准**
>（实测已推进至 M12 与 152 在役部署，见 `gateway-concurrency-budget.md`、
> `ikb-app-b-container-152.md`）。
> 本文回答"系统由哪些模块组成、按什么里程碑交付、每个模块验收标准是什么"。

## 0. 定位与边界

- **自建管线**：解析、分块、索引、融合、重排全部自主可控；不部署、不依赖任何开源 RAG 成品（RAGFlow、Dify 等），
  保证不受上游项目演进影响。标准基础组件（jieba、pydantic、FastAPI、Qdrant/ES 容器镜像、BGE 系模型权重）按
  版本锁定引入，属依赖而非产品。
- **语料来源**：文档源管理端（PIG/RAGFlow 上层平台）仅作为**存量语料采集入口**。其解析结果、索引、
  QA 链路一律不进入我们的运行时；只采集原文件与最小元数据。
- 本机（Windows 工作区）承担开发与回归；**长期服务与重计算部署在 10.150.150.152**
  （32C/249G/RTX 5090/1.9T 盘/Ubuntu 24.04/Docker 29.6）。
- 能力真实性原则贯穿：评测语料、检索分数、任务状态均不可伪造；不可用即 503/401 如实返回。

## 1. 系统组成

```text
services/rag-core/                 # 检索核心（FastAPI）
  src/ragcore/
    adapters/search/               # 检索后端适配器：inproc_bm25(M0) / es / os / qdrant / pgmeta
    pipeline/                      # 解析客户端、结构感知分块、索引调度
    security/                      # 服务令牌 + authorized_scope HMAC（M0 已有）
    eval/                          # 语料快照、golden 集、run_sweep 评测驱动（M0 已有）
  tools/
    pig_client.py                  # 管理端客户端：登录/树/文档列表/下载（采集专用）
    sync_public_standards.py       # 公共-技术规范子树同步：dry-run 列清单；--apply 下载+登记
  eval/fixtures/                   # golden 查询集、chunk-parity、语料快照
artifacts/corpus/                  # 语料采集产物（.gitignore；manifest 内含 sha256）
services/rag-core/data/            # 152 上的长期存储（原文件+解析产物），不进 Git
```

### 数据契约（继承 v0.1，此处只列实施要点）

| 对象 | 落地位置 | 里程碑 |
|---|---|---|
| Document / DocumentVersion | PostgreSQL（152）| M2 |
| ParseJob / StructureBlock | MinerU 回调 → PG；解析产物 JSON 在对象存储 | M2/M3 |
| Chunk + chunk_version | PG 元数据 + ES/Qdrant 索引 | M3 |
| IndexRevision | PG；防维度/分块策略污染 | M3 |
| RetrievalHit / Evidence | rag-core 运行时构建 | M4/M5 |

## 2. 语料采集协议（M1）

数据源只能是**公共知识库子树**（`getKnowledgeBaseTree`），叶子为 RAGFlow dataset。采集流程：

1. 只取叶子 `datasetId`；对每个 dataset 调 `local/document/page` 过滤 `state=DONE`
   （RAGFlow 解析完成是"该文件值得采集"的代理信号；业务审核状态以本仓库产品规则自评，不信任管理端展示）。
2. 按 `sourceFileMd5` / `sourceFileUrl` 增量；拉取 `local/document/download` 原文件字节流。
3. 产物：原文件 + `manifest.json`（路径、大小、md5、采集时间、源 dataset/知识库名、**PII 字段剔除**）。
4. 断续安全：幂等写（tmp+rename）、失败重试登记、不重复请求；采集器不得调用 upload/parse/enabled/delete。
5. 隐私：`records` 内的姓名/手机/邮箱/username 一律不落盘；日志不含 token/密码。

### 采集 ≠ 审核通过（权限红线，禁止混同）

`state=DONE` 只是管理端解析状态，**不是本产品语义上的"审核通过"**。两者映射规则：

- 采集入库的文档在本仓库状态机中标为 `pending_review`，只有走本产品审核流程（v1 规则）到 `approved`
  的版本才允许进入 `authorized_scope` 可检索范围；管理端任何字段都不得直接抬高审核状态。
- 增量触发：已采集文档以 `sourceFileMd5` 跟踪——md5 变化 = 产生新 DocumentVersion（旧版本保留、
  审核状态重置为 `pending_review`）；管理端删除不触发本地删除，只标记 `source_unavailable` 并保留已授权版本。
- 其余子树（个人知识库约 80 个）默认不采集；采集范围变更需产品负责人确认留痕。

## 3. 里程碑

| 里程碑 | 内容 | 完成判据 |
|---|---|---|
| M0 ✅ | BM25 基线 + 评测脚手架 + fail-closed 鉴权 | pytest 27/27（已提交 cea2c91） |
| M1 ✅ | 语料采集器 + 公共-技术规范子树索引清单 | 全子树 182 dataset / 33,321 文档清单（INVENTORY sha256 登记）+ `--apply` 受控采样下载 md5 复核一致 + 纯函数单测（pytest 33/33，commit 63df1cf） |
| M2 ✅ | 存储与元数据：152 ikb 库（ikb-pg pgvector/pg18 容器，前期会话已装载 89 制度文档/4071 chunks 并双索引）+ **本次追加 0002 血缘/审核迁移**（Version/ParseJob/AuditLog；事务冒烟+非法状态负例，ROLLBACK 零残留）+ **MinerU 正负例实测** | 真实 MinerU 正例 1（completed v3.0.5）+ 负例 1（unavailable 语义）均已验证 |
| M3 ✅* | 结构感知分块 v2（标题路径注入，`para-280-40-v2-struct`，v1 parity 锚定共存）+ 152 PG/ES v2 双写（7470 chunks，IndexRevision `idx_0fcbd91421a1`）+ 同语料同口径检索评测（ES v1 vs v2 vs RRF 双词法通道，config_hash 登记。*解析"MinerU vs 轻量抽取"路由对照未做：MinerU 正/负例已验（M2），正式管线解析路由留待接入采集数据时补全） | run 报告含 config_hash 与通道排名（421 machine-draft 口径：融合 hit@10=1.0；chunker v2 与 v1 持平不下结论，需人工复核 golden 后重测） |
| M4 ✅* | 融合层就位：RRF(k=60) 融合适配器 + fail-safe 缺腿降级；`dense/hybrid` API 保持 **503 如实**（dense 后端未部署）；152 已实测词法+词法多通道 RRF（*dense 腿开通后重评 hybrid） | RRF 融合单测 7 项全绿；152 通道评测报告（词法×2 多通道，明确标注非 dense hybrid） |
| M5 ✅* | 单遍 QA `/v1/qa/answer`：受权检索→证据拼接→内网网关生成；无证据拒答红线；引用语义 evidence_listed 如实标注；negative 全过（*真实网关正例待 INTERNAL_LLM_API_KEY 授权后补测） | 端点测试 7 项（transport 注入不触网）+ gateway 纯单测 12 项，pytest 59 passed |
| M5+ | Agent 编排层（见 §5）：查询分解/改写 → 多轮只读工具调用 → 迭代合并证据 | 每步工具调用进审计日志；answer 级评测（faithfulness/citation 准确率） |
| M6 | 增量同步与运维：定时同步、阶段监控、磁盘水位告警 | 运维手册上线 |

### 评测项扩充（M3/M4 必备）

- **Query 侧**：查询改写 / 多查询扩展 / HyDE 作为检索前评测项（同 golden 集对比开关效果），非硬编码启用。
- **Terminology layer（术语组件）**：交通规范强术语体系（材料名/试验方法号/限值）以受控术语表 + 同义词映射
  作为检索层正式组件：登记进 IndexRevision（`term_table_version`）与 `configuration_hash`，评测含术语改写查
  询的召回对照；不作为检索后调参。
- **Late interaction 对照**：ColBERT 型实现视条件纳入 M4 评测矩阵（同预算、同语料），与 cross-encoder rerank
  对比延迟/质量曲线后定标，评测前不预设结论。

### 外部依赖边界（MinerU）

MinerU（远程 172.16.14.246）是解析阶段的**外部依赖**，与"自建"的边界约定：

- MinerU 不可达 → 解析队列**暂停并如实标注** `parser_unavailable`；禁止用简易文本抽取伪造解析结果冒充。
- 简易抽取（pymupdf 等）仅作为"简单页轻量路由"的独立候选，产物必须带真实 `parser` 与 `parse_version`，
  两种解析产物绝不可互换身份。
- 解析/分块变更 → 新 ChunkVersion 与 IndexRevision，保证索引可重放、可重建。

✔ M2 实测（2026-11-26，152 → 172.16.14.246:40040）：
- 正例 1：`POST /file_parse`（multipart `files` + `lang_list=ch` + `backend=pipeline`）→ HTTP 200、
  `status=completed`、MinerU `version=3.0.5`、解析 1.5s、md_content 1984 字（223KB 真实 PDF，sha256 `09e7e2bc…`）。
- 负例 1：不可达端点（40041）→ 连接失败，对应 `parser_unavailable` 状态语义（迁移 CHECK 覆盖）。

## 4. 部署与安全基线

- 152：服务与容器（PG、Qdrant/ES、MinerU 客户端、rag-core）+ systemd 托管；磁盘水位 ≥30% 告警。
- 凭据全部走环境变量/152 本地 secret 文件；任何源文件、日志、采集产物不得含 PII/密钥。
- 检索 API 对外仅暴露 `authorized_scope` 验签后的视图；scope 变更即时生效（撤权即不可检索，负例测试覆盖）。
- 真实联调顺序：先 mock 契约与负例测试（本机），再在 152 联通实测（契约 v0.1 第七条的既定顺序）。

## 5. Agent 编排层（M5+，作为 QA 能力增量而非前端形态）

- **定位**：agent 是 rag-core 服务端实现细节；前端交互（问答/检索/上传/审计各页）零改动——
  用户仍是"提问 → 带引用的回答"，符合契约 v0.1 "技术应用演进不要求用户重新学习产品交互"。
- **工具白名单（全部只读）**：`search_scoped(strategy, filters, top_k)`（必须经同一 HMAC `authorized_scope`
  会话）、`get_document_version(metadata)`、`rerank(候选片段)`；LLM 走动态模型目录（内网允许列表），
  无可用模型时如实 503/禁用回答，不降级伪造。
- **三条红线**：授权不出圈（agent 的"智能"不扩大权限面，撤权即时生效）；只读工具（无 upload/parse/delete）；
  证据不可伪造（每轮工具调用是真实服务端事件，进 citation_map 与审计日志；无真实检索结果则如实报错）。
- **fail-safe 预算**：最大迭代数 / token 上限 / 超时 → 回退单遍模式（M5 基线）如实标注。
- **过程可见度**（产品决策已定）：用户端零新增过程展示（保持原型等待态）；轨迹仅进研发 `/v1/retrieval/debug`。
  任何原型未定义的 agent 过程可视化（思考链/分步进度条）不自行添加，需产品方确认。
- **验收顺序**：先 M5 单遍 QA（answer = LLM(已授权检索结果) + citation_map），再 M5+ agent 编排；
  无可信检索工具链不做 agent（幻觉放大器风险）。生成侧模型链路验收与 `internal-chat-model-catalog.md` 交叉引用，
  不得以"检索达标"替代问答验收。
