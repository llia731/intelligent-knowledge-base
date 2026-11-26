# 阶段交付记录：M3 / M4 / M5（RAG 管线推进）

> 交付日期：2026-11-26。受测源码：分支 `feat/rag-pipeline-m1` @ `e95472e`。
> 延续 [M2 完成补记](rag-pipeline-m1-stage.md) 与 [M0-M2 审阅](rag-pipeline-review-m0-m2.md)。
> 用户授权范围：①PR 暂不推送（维持）；②152 sudo 可用（已用于 v2 装载与环境补齐）。
> 测试基线：pytest **59 passed**（M0 27 + M1 6 + M3 chunker-v2 7 + M4/M5 19）。

## 1. M3：结构感知分块 + 双索引对照评测（commit `03820c8` + 本轮）

### 交付物与证据

| # | 内容 | 证据 |
|---|---|---|
| 1 | chunker v2（`para-280-40-v2-struct`）：标题识别（章/节/条/数字层级/附件）→ 切节 → 节内沿用 v1 聚簇/切窗 → **标题路径注入 chunk 文本前缀**；`heading_path` 血统字段 | 7 项新单测；v1 `para-280-40-v1` parity 锚定不动（39/39 原测试全过） |
| 2 | *migrations/0003_m3_chunk_v2.sql*：`ikb_chunk_v2` + `ikb_index_revision`（IndexRevision 表，M4 融合开通前置，契约 §3） | 152 Apply 成功；`ikb_chunk_v2` 7470 行；revision `idx_0fcbd91421a1`（embedding_model=`none-lexical-only` 如实登记） |
| 3 | 152 v2 装载器 `load-corpus-v2.py`：快照 sha256 前置校验 → chunker v2 重算 → PG+ES 双写 → 计数对账 → 报告落盘 | RUN-LOAD-V2-20261126T073951Z：**7470 chunks**（v1=4071），PG/ES 计数一致；v1 装载链未动 |
| 4 | 同语料同口径评测：ES+IK v1 vs v2 | RUN-M3-ESVS-20261126T154117Z.json（见下表）；421 条 machine-draft，如实标注不用于选型 |
| 5 | RRF 多通道融合评测：ES-IK × inproc-BM25（同 chunker 配对） | RUN-M3-RRF-20261126T154327Z.json + RANKINGS（已拉回 `artifacts/eval/`） |

### 评测结果（421 条 machine-draft，BIMGIS 真实制度语料，非生产）

| 通道 | doc_hit@1 | doc_hit@5 | doc_hit@10 | mrr@10 | p95 ms |
|---|---|---|---|---|---|
| ES-IK v1（段落窗） | 0.7648 | 0.9240 | 0.9359 | 0.8335 | 1.70 |
| ES-IK v2（结构感知） | 0.7577 | 0.9192 | 0.9287 | 0.8248 | 1.51 |
| **RRF(v2-ES + v2-BM25)** | 0.7539 | **0.9660** | **1.0000** | **0.8542** | in-proc |
| RRF(v1-ES + v1-BM25) | 0.7261 | 0.9742 | 1.0000 | 0.8403 | in-proc |

**结论（如实）**：
- 多词法通道 RRF 融合把 doc_hit@10 推到 **1.0**、hit@5显著优于任一单腿——多词法通道融合有效，为 M4 融合 API 提供了同语料证据。
- chunker v2 在 machine-draft 口径下与 v1 **基本持平（略低）**：golden 未人工复核前不下"v2 更优"结论；标题路径注入的收益需在人工复核后的 golden 上重测（列入待决）。
- 过程诚实记录：首轮 v1-vs-v2 报告因评测脚本共享可变状态缺陷（两通道 rr/lat 列表交叉污染，mrr=1.66>1 暴露）**已废弃删除，修复后重跑**，上表为有效重跑结果。
- 152 的无效报告文件已删除；重跑报告 RUN-M3-ESVS-20261126T154117Z.json / RUN-M3-RRF-20261126T154327Z.json 已拉回 `artifacts/eval/`。

### 环境事实修正

- 152 pylib 缺 `pydantic` → 补装旁路目录 `/data/ikb/app/pylib-rag`（不动 pylib，零系统改动，PYTHONPATH 追加）。
- **pg_jieba 扩展从未建成**（pg_extension 仅 plpgsql/vector；ikb_chunk 仅有 btree 索引）——0003 迁移如实记录，PG 全文对照腿缺位不伪造。

## 2. M4：RRF 融合检索层（commit e95472e）

| 组件 | 状态 | 诚实边界 |
|---|---|---|
| `adapters/search/rrf_fusion.py`（RRF k=60、fail-safe 缺腿降级、降级登记） | ✅ 7 项单测 | dense 腿未注册 → `describe()` 如实标注"纯词法多通道融合，不得表述为 dense hybrid" |
| strategy=dense/hybrid API | 仍 **503 EMBEDDING_UNAVAILABLE（retriable）** | embedding 后端未部署（无 BGE 权重/torch；152 GPU 有 RTX 5090 可用但缺依赖），不因融合适配器存在而放宽语义 |
| 152 实测融合证据 | RUN-M3-RRF（hit@10=1.0） | 词法+词法多通道；dense hybrid 待 embedding 后端开通后重评 |

## 3. M5：单遍 QA（commit e95472e）

| 组件 | 状态 | 诚实边界 |
|---|---|---|
| `generative/gateway_client.py`（ADR-0002 语义：允许列表∩网关在线列表、生成前服务端复验、transport 注入、任意异常统一 fail-closed） | ✅ 12 项单测 | API Key 只经 env（`INTERNAL_LLM_API_KEY`，无 VITE_ 前缀）；不入 Git/日志 |
| `/v1/qa/answer`（受权检索→证据拼装→生成；拒答红线；503 fail-closed） | ✅ 端点测试 7 项（transport 注入不触网） | 引用语义=evidence_listed：**列出示给模型的证据，不声称模型逐句归属**（答复正文【eN】提示除外，如实标 notes） |
| 无证据拒答 | ✅ 确定性用例（报销仅 internal 文档 + public 天花板 → 0 命中） | `answer=null`、`refused_no_evidence`、**不得调用网关**（测试用 transport 抛错验证） |
| **正例（真实网关调用）** | ⏳ **被阻塞** | 内网网关 172.16.12.3:4000 需 `INTERNAL_LLM_API_KEY`（未授权给本会话）——代码与负例路径全通过，正例待密钥注入后补测 |

> **网关现状核实（2026-11-26，152 探测）**：服务在线（TCP 4000 开放；网关为内网 Sub2API 型 AI API Gateway），
> `/v1/models`、`/v1/chat/completions`、`/v1/messages`、`/v1/responses` 均存在且统一鉴权（401 `API_KEY_REQUIRED`，
> 支持 Bearer / x-api-key / x-goog-api-key）——**401 = 有服务、缺密钥（"未授权"），非"不可用"**。
> 注：裸路径 `/chat/completions`（无 `/v1`）的 200 是网关 SPA 前端页（catch-all），非 API 响应；rag-core 的
> GatewayClient 走 `{BASE}/v1` + `chat/completions` 语义与网关真实 API 面一致，无需改码。

## 4. M5+ 已就位的部件（Agent 编排前置，按契约 §六"设计已定、实现未动"仍成立）

- 只读检索工具（/v1/retrieval/search）、单遍 QA（/v1/qa/answer）均已 fail-closed 实装；
- 融合 fail-safe 缺腿降级语义（rrf_fusion）可作为 agent 多轮检索的回退锚点；
- audit 链表（0002 ikb_audit_log）与血缘表在 152 就位，e2e 单文档已写入（§7，pending_review）；正式批量采集登记仍待接入范围确认。

## 5. 本轮尚未完成 / 需用户决断的事项

1. ~~**ikb_document_version / ikb_parse_job 仍为空表**~~ **已部分解决（§7 端到端补记）**：e2e 单文档已真实写入血缘三表（pending_review）；**批量接入仍待用户确认**（document_id 命名与 manifest 字段映射已由 e2e 验证可行，正式接入范围需确认）。
2. **M5 正例被阻塞**：需要 `INTERNAL_LLM_API_KEY`（服务端注入，不落 Git/日志， 不经会话）。
3. **golden 人工复核**：421+17 条 machine-draft；M3 的 v2 "持平不下结论"、M4 的融合增益均以此为选型前置。
4. **dense 腿**：152 需装 torch/transformers/BGE-M3（或调用内网 embedding 网关）——需磁盘/GPU 授权；开通前 hybrid 保持 503 如实。
5. ES 遥测腿接入 API：RRF 双词法通道在 152 评测验证，但 rag-core 服务内 ES adapter（网络直连 ikb-es）未注册运行时——待部署形态定稿。

## 6. 测试与验证记录

- 本地 pytest **59 passed**（M0-M5 全套；`feat/rag-pipeline-m1` @ 03820c8 / e95472e）。
- 本轮评测产物指纹（gitignored `artifacts/eval/`，同文件亦存于 152 ikb-transfer；修改即失效）：
  `f93282add8a84613` RUN-M3-ESVS-20261126T154117Z.json（ES v1 vs v2 汇总）；
  `918fa6be0b25c2ee` RUN-M3-RANKINGS-…json（逐查询 top10 排名供 RRF）；
  `6beaba6aeef9c5f1` RUN-M3-RRF-20261126T154327Z.json（融合汇总）；
  `6a700bce6accc4b1` RUN-M3-RRF-RANKINGS-…json（融合排名）。
  （首轮污染报告 RUN-M3-ESVS-20261126T154057Z.* 已废止并从 152 删除。）
- 152 侧 verifiable 产物：迁移 0003 Apply 成功、`ikb_chunk_v2` 7470 行（revision `idx_0fcbd91421a1` 注册）、
  ES `ikb_chunks_v2`=7470；ikb_chunks_v1/ikb_std_chunks_v1 **未动**（计数复核 4071/3869）；`ikb_document_version` 零行复核（红线：无 lineage 即无通过态）。
- chunker v2 与 v1 共存：v1 parity 测试全部通过（fixtures 锚定）；v2 新增 7 项单测。
- 本轮全部文档与代码均提交到 `feat/rag-pipeline-m1`（未推送远程/未开 PR，按指示）。

## 7. 端到端实机跑通（2026-11-26 补记，用户指令：先全部跑通、再优化）

> 目标：单文档全链路真实运行（采集产物 → 实时解析 → 血缘登记 → 分块 → PG/ES → 服务检索 → QA）。
> 本节为 Section 1-6 之后的新增实测，代码增量见 commit（evidence_only 降级模式 + chunker v2 version_id 注入）。

### 7.1 单文档链路（真实执行，pg/psql 复核）

| 环节 | 实测 |
|---|---|
| 采集产物 | PIG 快照 PDF（GB 18580-2017 人造板甲醛释放限量，223KB，src_md5 `5c795a27…` 管理端一致） |
| 解析 | **实时重调 MinerU v3.0.5** `/file_parse` → md 1984 字 → `md_strip_markers_v1` 后处理（仅去行首#/强调，不改文字，明记 audit_log）→ plain 1885 字 |
| 血缘登记 | `ikb_document_version`：version `ver_09e7e2bcf8`，**audit_status=pending_review**（§五红线：采集≠审核通过）；`ikb_parse_job`：mineru/3.0.5/done/artifact sha `2f8a5adb…`；`ikb_audit_log`：version_collected + parse_done 两条 |
| 分块 | chunker v2（`version_id=ver_09e7e2bcf8` 注入血缘）→ **12 chunks**：PG `ikb_chunk_v2`(kb_e2e) 12 行 + ES `ikb_chunks_e2e` 12 docs + revision `idx_a534931d11c4` |
| 服务快照 | seed 6 docs + e2e 文档 = 7 docs，manifest sha256 `e5fc37e1…`（/data/ikb/app/ragcore-e2e/） |

### 7.2 服务上线（双模式实例，127.0.0.1 only）

- `8900` llm 模式（默认）、`8901` evidence_only 模式（诚实降级：`answer_status=evidence_compiled`、`citation_semantics=none_evidence_compiled`，明示"未调用生成模型，answer 为证据原文汇编，不是 LLM 生成内容"）。
- 服务密钥 `/data/ikb/secrets/ikb_core.env`（600，服务端生成，值从不打印；token/HMAC 仅服务端 env）。
- **实机检查 7/7 通过**（E2E-CHECKS-20261126T081355Z，sha256 `b038bf8f…`）：
  health 200 ok；**search 真实命中 e2e 文档 top1**（正文为解析产物：气体分析法/检验规则/前言）；evidence_compiled 200（含证据编号+原文+诚实注记）；**llm answer 无密钥 → 503 GENERATOR_UNAVAILABLE（retriable）**；无 token/错 token/篡改 HMAC scope 全部 401。

### 7.3 过程中如实记录的问题（列入优化清单，不阻塞链路）

1. **chunker v2 标题启发式误判**：GB 标准落款行"2017-04-22发布／2018-05-01实施"被数字标题正则误判为标题路径——标题规则需按文类收紧。
2. **服务内存腿与 PG/ES 腿未统一**：rag-core 服务当前以快照 in-proc 装载（演示腿），PG/ES 的 v2 血缘分块独立存在（存储腿）；运行态统一（ES 适配器注册 + IndexRevision 校验）待部署形态定稿。本轮两腿并存，如实标注。
3. **网关密钥仍缺**：llm 模式生成正例依旧 503（fail-closed），等 `INTERNAL_LLM_API_KEY` 注入后补测真实生成正例。
4. 进程常驻：当前 nohup 双实例（pid 575243/575244，127.0.0.1:8900/8901），生产化转 systemd（列入 M6）。

### 7.4 产物指纹（gitignored `artifacts/eval/`，已从 152 拉回）

- `cdfec4ff36661895` E2E-REPORT-20261126T162500Z.json（血缘/解析/分块/revision 汇总）
- `b038bf8f5348dd4d` E2E-CHECKS-20261126T081355Z.json（7/7 实机检查明细）
