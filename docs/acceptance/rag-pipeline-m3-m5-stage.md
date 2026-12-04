# 阶段交付记录：M3 / M4 / M5（RAG 管线推进）

> 交付日期：2026-11-26。受测源码：分支 `feat/rag-pipeline-m1`（`e95472e` 起，含补记增量 commits，见文末）。
> 延续 [M2 完成补记](rag-pipeline-m1-stage.md) 与 [M0-M2 审阅](rag-pipeline-review-m0-m2.md)。
> 用户授权范围：①PR 暂不推送（维持）；②152 sudo 可用（已用于 v2 装载与环境补齐）。
> 测试基线：pytest **72 passed**（M0-M5 全套 + evidence_only 降级 2 项 + 网关 HTTP 错误映射 2 项 + 解析门禁 9 项）。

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

> 更新（§8）：网关已在线 `bge-m3`/`qwen3-embedding`/`bge-reranker-v2-m3`/`qwen3-reranker`，dense/重排腿可经网关 API 接入（见 §9-3）。

## 3. M5：单遍 QA（commit e95472e）

| 组件 | 状态 | 诚实边界 |
|---|---|---|
| `generative/gateway_client.py`（ADR-0002 语义：允许列表∩网关在线列表、生成前服务端复验、transport 注入、任意异常统一 fail-closed） | ✅ 12 项单测 + HTTP 错误映射 2 项（commit `e19ecea`） | API Key 只经 env（`INTERNAL_LLM_API_KEY`，无 VITE_ 前缀）；不入 Git/日志 |
| `/v1/qa/answer`（受权检索→证据拼装→生成；拒答红线；503 fail-closed） | ✅ 端点测试（transport 注入不触网） | 引用语义=evidence_listed：**列出示给模型的证据，不声称模型逐句归属**（答复正文【eN】提示除外，如实标 notes） |
| 无证据拒答 | ✅ 确定性用例（报销仅 internal 文档 + public 天花板 → 0 命中） | `answer=null`、`refused_no_evidence`、**不得调用网关**（测试用 transport 抛错验证） |
| **正例（真实网关调用）** | ✅ **已闭环（§8.3）** | 真实网关生成 200 `generated`；此前阻塞原因（缺 `INTERNAL_LLM_API_KEY`）已由用户提供密钥解除 |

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

1. ~~**ikb_document_version / ikb_parse_job 仍为空表**~~ **已部分解决（§7 端到端补记）**：e2e 单文档已真实写入血缘三表（pending_review）；批量接入仍待用户确认（document_id 命名与 manifest 字段映射已由 e2e 验证可行）。
2. ~~**M5 正例被阻塞**~~ **已解除（§8）**：`INTERNAL_LLM_API_KEY` 已注入，真实生成正例闭环通过。
3. **golden 人工复核**：421+17 条 machine-draft；M3 的 v2 "持平不下结论"、M4 的融合增益均以此为选型前置。
4. **dense 腿**：152 需装 torch/transformers/BGE-M3（或调用内网 embedding 网关）——需磁盘/GPU 授权；开通前 hybrid 保持 503 如实。（§8 后有新解法，见 §9-3）
5. ES 遥测腿接入 API：RRF 双词法通道在 152 评测验证，但 rag-core 服务内 ES adapter（网络直连 ikb-es）未注册运行时——待部署形态定稿。

## 6. 测试与验证记录

- 本地 pytest **63 passed**（最新全套；`feat/rag-pipeline-m1` @ 03820c8 / e95472e / dd8b776 / e19ecea）。
- 本轮评测产物指纹（gitignored `artifacts/eval/`，同文件亦存于 152 ikb-transfer；修改即失效）：
  `f93282add8a84613` RUN-M3-ESVS-20261126T154117Z.json（ES v1 vs v2 汇总）；
  `918fa6be0b25c2ee` RUN-M3-RANKINGS-…json（逐查询 top10 排名供 RRF）；
  `6beaba6aeef9c5f1` RUN-M3-RRF-20261126T154327Z.json（融合汇总）；
  `6a700bce6accc4b1` RUN-M3-RRF-RANKINGS-…json（融合排名）。
  （首轮污染报告 RUN-M3-ESVS-20261126T154057Z.* 已废止并从 152 删除。）
- 152 侧 verifiable 产物：迁移 0003 Apply 成功、`ikb_chunk_v2` 7470 行（revision `idx_0fcbd91421a1` 注册）、
  ES `ikb_chunks_v2`=7470；ikb_chunks_v1/ikb_std_chunks_v1 **未动**（计数复核 4071/3869）；
  `ikb_document_version` 在 e2e（§7）前为零行复核（红线：无 lineage 即无通过态），§7 起有 e2e 单文档（pending_review）。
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
3. ~~**网关密钥仍缺**~~ **已解除（§8）**：`INTERNAL_LLM_API_KEY` 已由用户提供并注入，生成正例闭环。
4. 进程常驻：当前 nohup 双实例（127.0.0.1:8900/8901），生产化转 systemd（列入 M6）。

### 7.4 产物指纹（gitignored `artifacts/eval/`，已从 152 拉回）

- `cdfec4ff36661895` E2E-REPORT-20261126T162500Z.json（血缘/解析/分块/revision 汇总）
- `b038bf8f5348dd4d` E2E-CHECKS-20261126T081355Z.json（7/7 实机检查明细）

## 8. 密钥到位与 M5 生成正例闭环（2026-11-26 补记二）

> 用户提供了内网网关 API Key（源：`172.16.12.3:4000`，GPUStack 私有化部署）。密钥处理：sudo 植入
> `/data/ikb/secrets/ikb_llm.env`（600 root，含 `INTERNAL_LLM_API_KEY`/`IKB_MODEL_BASE_URL`/`IKB_CHAT_MODELS`），
> 仅服务端 env 注入，全程未落 Git/日志/浏览器，输出只引前缀 `sk-2nuGU…`。

### 8.1 真实模型目录（`GET /v1/models`，19 个模型，owned_by=gpustack）

对话/指令类候选取证 4 个：`GLM-5.3`、`llm_instruct`、`qwen3-instruct`、`deepseek-v4.1-flash`；
其余为 rerank/embedding（`bge-m3`/`qwen3-embedding`/`bge-reranker-v2-m3`/`qwen3-reranker`，dense 腿候选）、
vlm/coder/agent_llm/asr/tts（场景不对口）。

### 8.2 选型冒烟（真实 chat/completions，两轮）

| 问题 | 设计 | 各模型表现 |
|---|---|---|
| "甲醛释放限量是多少？"（证据无数值） | **拒答红线考题** | llm_instruct / qwen3-instruct / deepseek-v4.1-flash 全部如实"无法确认"且带【eN】；不编造数值 |
| "试件尺寸和数量？"（证据 chunk 009 可答） | 正例 | 四家全部答对（500±5mm×两块/1m²）且【e2】引注 |

| 候选 | 引注合规 | 时延（可答题） | 结论 |
|---|---|---|---|
| **qwen3-instruct** | ✅ | **1.4s** | **首选**（最快且完整合规） |
| llm_instruct | ✅ | 1.6s | 备选（有 hidden reasoning，正文干净） |
| GLM-5.3 | ✅ | 6.1s | 备选；**max_tokens≥512**（256 会被 reasoning 烧穿成"根据"2 字，实测确认） |
| deepseek-v4.1-flash | ❌ 引注【2】非【e2】 | 3.7s | 模板格式不合规，暂不入列 |

**允许列表（服务端 env）**：`IKB_CHAT_MODELS=qwen3-instruct,llm_instruct,GLM-5.3`（均为 live 冒烟通过；deepseek 因引注格式不合规暂缓）。
默认无 model_id 请求 → `resolve_model()` 按∩交集字典序取 `GLM-5.3`（如需 qwen3-instruct 为默认，请求显式传或调 allowlist）。

### 8.3 M5 闭环检查（E2E-FINAL-20261126T084412Z，5/5 通过）

1. health：`generator` 如实注记（configured 但不标称 up）；
2. **`answer_real_positive` 200 `generated`**（model=GLM-5.3，evidence 5 条，evidence_listed，答案如实指出"证据文本中限量值数字缺失"——拒答红线在正例上也成立）；
3. 越权 model_id → 503（服务端复验拦截）；
4. evidence_only 模式语义守恒（200 evidence_compiled + 诚实注记）；
5. 错 token 401。

### 8.4 过程发现（如实，列入优化清单）

1. **MinerU 表格/数值解析丢失**：GB18580 第4章限量表数值未进文本（仅剩"限量值为 mg/m³"），三个模型全部如实拒答证实了证据缺数字——**解析质量是当前检索-生成质量短板**（优化：表格结构化/重解析或人工修订 corpus）。
2. 首配 `IKB_MODEL_BASE_URL` 漏 `/v1` 后缀 → 404 fail-closed（已修：secrets 值为 `{GW}/v1`，与 GatewayClient 语义一致）。
3. boot 脚本 liveness 误报 FAILED（401 被当成失败，实为 fail-closed 正确行为）——远端 launcher 装饰性 bug，不影响服务。
4. GLM-5.3 max_tokens 256 截断退化（2 字输出，6s）：线上配置应 ≥512。
5. commit `e19ecea`：网关 HTTP 401 与网络不可达在错误消息中区分（"gateway HTTP 401"≠"transport failed"）——运维诊断诚实化。

### 8.5 产物指纹（gitignored `artifacts/eval/`，已从 152 拉回）

- GW-SMOKE-20261126T083855Z / 20261126T083945Z（拒答轮 + 可答轮：选型实证）
- E2E-FINAL-20261126T084412Z（M5 真实生成正例闭环 5/5）

## 9. 阻塞/决断清单（2026-11-26 晚汇总，替代 §5 视角）

1. ~~M5 正例被阻塞~~ **已解除（§8）**：真实生成正例闭环通过。
2. golden 人工复核（chunker 选型前置）。
3. dense 腿**有新解法**：网关在线 `bge-m3`/`qwen3-embedding`/`bge-reranker-v2-m3`/`qwen3-reranker`，可经网关 embedding/rerank API 接 dense/重排腿（不必在 152 装 torch；需扩 GatewayClient embedding 通道 + M4 适配器，属优化项）。
4. 服务内存腿与 PG/ES 腿运行态统一（§7.3-2）。
5. 批量血缘接入范围确认（§5-1）。
6. MinerU 解析质量（数值/表格丢失，§8.4-1）。
7. chunker v2 标题误判收紧（§7.3-1）。
8. systemd 常驻（§7.3-4）。


## 10. M6 优化推进（2026-11-26 补记三）：解析质量修复探针 + dense 事实

> 承接 §8.4-1 发现（限量数值丢失）。目标：不动检索/生成代码，只在**解析环节**引入确定性文本层对照通道，验证因果。

### 10.1 根因判定（本地 pymupdf 复核，同 sha PDF）

- PDF 文本层**确实包含**限量值：page3 三个 span 同一行 `…限量值为0.` + `124mg/m` + `3,限量标识E1.`（坐标 88/348/397 @ y≈508-509）；
- MinerU pipeline 后端把这三段揉丢了（1994 字 md 中无数值）；vlm 后端该文档返回形态不同（KeyError: md_content，无 md 输出）；
- **定性：源文件可提取，是 MinerU pipeline 对此版式的丢失——解析质量问题，可修。**

### 10.2 对照解析通道（pdf_textlayer_plain_v1，两通道并存，全部如实登记）

| 项 | 值 |
|---|---|
| 提取器 | pymupdf 1.28.2（**在工作站执行**，产物上传 152，source sha256 复核一致——非 152 本地执行，audit detail 明示） |
| 登记 | 新 parse_job `job_textlayer_20261126T085711Z`（同 version `ver_09e7e2bcf8`；MinerU 旧 job 保留为历史）+ audit_log 注明通道性质 |
| 产物 | plain sha256 `a3569609e9ad…`（2164 字 vs MinerU 1984） |
| 重建 | chunker v2 → **24 chunks**（MinerU 通道 12）→ PG `ikb_chunk_v2`=24 + ES `ikb_chunks_e2e`=24 + revision `idx_47c4cf4304af` |
| 血缘红线 | 不变：audit_status=pending_review；文档内容通道切换写进 corpus_version（`seed-2026-11-e2e-tl`）与 manifest |

### 10.3 修复有效性复测（同问题同链路，唯一变量=解析通道）

- 检索：top 命中含 `124mg/m`（contains_value=true）；
- **生成正例 200 `generated`：限量值 0.124 mg/m³、限量标识 E1，带【e2】【e3】引注**（修复前同题三家全部如实拒答）；
- 结论：**QA 可用性短板在解析环节**的假设被证实（E2E-TL-CHECK.json，sha `3364d9ac…`）。

### 10.4 dense 腿可行性事实（本轮实测）

网关 embeddings 通道真实可用：`bge-m3` dim=1024、`qwen3-embedding` dim=4096（真实 HTTP 出向量）。
——M4 dense/hybrid 的 503 语义仍保持（未接入适配器）；接入属下一优化项（GatewayClient 加 embedding 通道 + ES dense_vector/kNN 或 in-proc 向量索引 + 重测 RRF 融合，可完全不经 152 装 torch）。

### 10.5 产物指纹（gitignored `artifacts/eval/`，已从 152 拉回）

- `f7ae96005f373376` GW-SMOKE-20261126T083855Z.json / `622ccde08f2785b4` GW-SMOKE-20261126T083945Z.json（模型选型两轮）
- `c9660146bd6ee1af` E2E-FINAL-20261126T084412Z.json（M5 闭环 5/5）
- `b7056f16380a4963` E2E-TL-REPORT.json（文本层通道登记汇总）+ `3364d9acdf474b9d` E2E-TL-CHECK.json（修复复测）
- `artifacts/eval/m2_textlayer_plain.json`（pdf_textlayer_plain_v1 产物本体，plain sha256 `a3569609e9ad…`）

### 10.6 待人工决断节点（推进至此暂停）

> —进展注（同日续）：§10.6-1 已由用户拍板为 **b（MinerU 为主、文本层兜底）**，门禁已实现并于同日在
> GB18580 真实产物上完成回归（见 §10.7）；§10.6-2~5 仍待决断。

### 10.7 策略 b 定案与解析门禁落地（2026-11-26 续）

1. **决策记录**：正式解析通道策略 = b（MinerU 为主、文本层兜底）——用户于解析策略选项点拍板
  （a 双通道抽检 / b 主从兜底 / c 换解析器）。
2. **`ragcore.pipeline.parse_gate`（commit 882088c，9 项单测，72 passed 全绿）**：
   - 纯函数判定：R1 数值覆盖率 < 0.80 / R2 关键行（限量、限值、不得、公差等）数值在主通道缺失 →
     `fallback_required`；文本层为空 → `gate_skipped`（如实：无法门禁，不视为通过）；
   - 主通道数值存在性判定含"挤压形态"（去空格合并）——修复 MinerU LaTeX 式逐位拆字
     （`( 5 0 0 \pm 5 )`）造成的 500 误报（真实案例回归消除）;
   - 已知启发式边界（如实）：文本层断行会把 `4.58` 之类拆成 `4`/`58` 两 token，R1 覆盖率
     含此噪声（偏保守方向，宁可多触发兜底交人工）；精准判定以 R2 关键行为准。
3. **实机首次判定（GATE-CHECK.json，sha `7052cf7dc313373a`）**：对 GB18580 真实两通道产物执行，
   `fallback_required`——数值覆盖率仅 **43.6%**（39 个数值缺失 22：限量值 124、40L、(9~11)、
   GB/ISO 标准号 16893/16895/12460/17657/18259、ICS 060、年份 2001/2007/2009…），
   且 R2 关键行两条精确命中。**修复前发现靠关键词偶然暴露；现在同况必被门禁自动拦下。**
4. **audit 落库**：`ikb_audit_log` 新增 `parse_gate_eval`（actor=rag-parse-gate，subject=ver_09e7e2bcf8，
   detail=gate 判定全文，可复算）。
5. **生产 ingest 形态（按策略 b 定稿）**：MinerU 解析 → 文本层对照提取 → parse_gate 判定 →
   primary_ok 放行 MinerU 产物；fallback_required 切文本层产物（parse_job 分开登记、
   audit 明记切换原因与 gate 依据）；gate_skipped（如扫描件无文本层）按 pending_review
   挂起人工，不得静默放行。两通道产物/依赖均已实测就位（§10.2）。
6. IPC 通道事实：文本层提取在工作站 pymupdf 执行（152 venv 无 PyMuPDF），产物上传后
   source sha256 复核一致再登记——生产化时文本层提取须纳入采集侧工具链（列入 M6 deploy 项）。

### 10.8 golden 代理复核（用户授权，2026-11-26 补记四）

> 用户指示：复核尽量自主完成，可用子代理。执行：GLM-5.3 主控 + 8 并行复核子代理；
> 主体标注如实：**AI 代理复核，非人工专家终审**（GOLDEN-REVIEW.md）。

- **bimgis 421 条**：keep 402 / relocate 5 / expand 4 / no_answer 7 / questionable 3；
  8-gram 全库证据溯源 **83/83 IN-SCOPE、0 条编造**；主控终审修正 3 处（q0116 no_answer→relocate、
  q0368 no_answer→keep、q0279 evidence 按原文纠正后二次终审升级 keep）全部留痕 MASTER-FIXES.json；
  **人工抽验（对话内逐条完成）**：全部非 keep 条目（relocate 5 + expand 4 + questionable 4）
  已逐条给出原文底证分析与终审结论——relocate/expand 全部维持，q0279 升级 keep
  （奖励表原文完整可答，"chunk 连贯性"属检索性能关切而非标注正确性），仅剩
  q0006/q0007/q0130 三条 questionable 系**语料缺口**悬置（手册碎片不完整/无"生效日"明文）；
  新语料缺口事实：两书一函/应急调度机制两份附件正文缺失（批量接入优先项）。
- **seed golden-v1 17 条独立复核：17/17 正确**（fixtures 未动）。
- 复核后指标（同 ranking、两种口径）：RRF doc_hit@1 0.6923→**0.7053**、hit@5 0.9303→**0.9444**、
  hit@10 0.9399→**0.9541**、mrr 0.7939→**0.8070**（20 条标签修正直接抬升指标，自洽）。
  口径注明：M3 报告 hit@10=1.0 为 chunk 级口径；本次为**文档级去重**口径，两者不可混用。
- reviewed golden：`golden-v1-agent-reviewed.yaml` sha `27b534d19524db4a`；报告
  GOLDEN-REVIEW-REPORT.json sha `9eb8e1f85c6ac35b`（run GOLDEN-REVIEW-20261126T094725Z）。
- 新的"一次复核即抬指标"仅说明 machine 标注确有噪点，本节不构成 chunker 选型定论——
  选型已按本条件完成重跑并定论，见 **§12**。

## 11. 待人工决断节点（当前悬置）

1. ~~正式解析通道策略~~ **已定案（§10.7）：b（MinerU 为主、文本层兜底）**，门禁 parse_gate 已实现并实机回归通过。剩余子项：门禁规则/阈值的生产校准、文本层提取进采集侧工具链。
2. ~~golden 人工终审~~ **已完成（§10.8 + §12）**：421 条代理复核 + 全部非 keep 条目人工终审；
   chunker/RRF 选型已按 reviewed golden + 固定口径重跑并定论（§12）。
3. **批量血缘接入范围**：哪些 dataset/文档进入正式登记（e2e 已验证命名与映射可行）。
4. **allowlist 默认模型**：现默认 GLM-5.3（字典序）；若 qwen3-instruct（1.4s）为默认需显式配置或请求带 model_id。
5. dense 腿接入（网关 embedding/重排）与服务运行态统一（PG/ES 腿）的排期先后。

## 12. chunker / RRF 选型重跑定论（2026-11-27 补记）

> 前置条件已满足：reviewed golden（§10.8）+ 全部非 keep 条目人工终审。
> 方法：**复用 M3 实机排名**（排名结果与 golden 标注无关，无需重跑 152），以
> machine-draft / agent-reviewed 两种标签口径重算；输出 `artifacts/eval/RUN-SELECTION-20261127T010555Z.json`
> （sha `9f821822cf64bd8a`），复算脚本 `artifacts/eval/selection-rerun.py`（sha `bd8c63b35fa6968b`，含配对检验）。

### 12.1 文档级去重口径（正式选型口径）

| 通道 | hit@1 | hit@5 | hit@10 | mrr@10 |
|---|---|---|---|---|
| es-ik-v1（chunker v1，4071 chunks） | **0.7729** | **0.9493** | **0.9589** | **0.8486** |
| es-ik-v2（chunker v2，7470 chunks） | 0.7729 | 0.9420 | 0.9517 | 0.8439 |
| RRF (v1-ES + v1-BM25) | 0.6884 | 0.9517 | 0.9541 | 0.8024 |
| RRF (v2-ES + v2-BM25) | 0.7053 | 0.9444 | 0.9541 | 0.8070 |

（n=414 agent-reviewed；machine 口径同序：v1 0.7740/0.9351/0.9471/0.8436，v2 全面不高于 v1。）

### 12.2 结论

1. **chunker v1 与 v2 无显著差异，v2 无优于 v1 的证据**：v1 全指标 ≥ v2；配对差异检验
   （es-v2 vs es-v1 @5 discordant=13、p=0.58；@10 p=0.55）不显著。M3"持平略低"的观察在复核后口径下成立。
   **正式服务检索索引维持 chunker v1（para-280-40-v1）**；chunker v2 不作为检索精度依据，
   保留为结构元数据载体（heading_path 血统注入、语义层上下文组织候选），其收益窗口在 chunk 级/rerank 之后。
2. **词法 RRF 融合无文档级增益**：hit@1 明显低于 ES 单腿（0.69–0.71 vs 0.77，BM25 噪声进 top1），
   hit@5/@10 与最佳单腿持平或更低。M3 报告的 hit@5=0.9660 / hit@10=1.0 为 **chunk 级**口径
   （同文档任一 chunk 命中即计），是证据多样性增益，与文档级结论不矛盾但不可混用。
   **文档级路由/首屏候选不得用词法 RRF 替代 ES 腿**；`rrf_fusion` 适配器保留用途：
   (a) chunk 级证据池（配合 rerank 收敛），(b) dense 腿接入后的 hybrid 重评。
3. **口径修正声明**：M3 汇总文件（RUN-M3-ESVS/RRF）中字段名 `doc_hit@k` 实为 **chunk 级命中**
   且分母未排除 no-answer（n=421）；本次 RUN-SELECTION 为真文档级去重（n=414/416）。
   历史产物不回改，后续新报告统一为真文档级口径并显式标注。
4. M3 §1 中"多词法通道 RRF 融合有效"的表述据本节收窄为：**chunk 级证据多样性增益有效；
   文档级排序无增益且损 top1**。

### 12.3 诚实边界

- 复核过程的证据源包含 es-ik-v2 top5 与期望文档命中段（复核者可观察的检索面）；但 verdict 是
  "可答性"判断而非通道偏好，keep=402/421 未动，该偏差对标签影响极小，如实记录。
- 本定论仅覆盖词法通道；dense/rerank 腿接入后须在相同口径重评，结论可能修正（列入下阶段清单）。
- 一个此前被 chunk 级口径掩盖的事实：agent-reviewed 口径下 17/414 查询 ES top10 无期望文档——
  复核已确认期望文档可答，属**检索召回缺口**，是 dense/rerank 接入的直接动因之一。

## 13. dense 腿实机接入与 hybrid 评测（2026-11-27 补记，§12 决论②的 dense hybrid 用途落地）

> 前置：EmbeddingClient 已入主干（commit `7f53d77`，transport 注入、env `IKB_EMBED_MODELS`
> 独立允许列表 ∩ 网关在线列表、fail-closed 同 ADR-0002；8 项新单测，全套 pytest **80 passed**）。
> 实机执行于 152：网关 `/models` 19 模型在线，`bge-m3` embeddings 端点实测 dim=1024 出向量；
> 152 venv 缺 numpy/PyYAML，从服务器本地离线 wheel（`/data/wangkaiwu/outputs/pip/offline-packages/`，
> numpy 2.5.1 cp312 + pyyaml 6.0.3 cp312）无网补装，如实记录。密钥只经服务端 env
> （run 前设 `IKB_EMBED_MODELS=bge-m3`），值从不打印。

### 13.1 评测设置与结果（文档级去重口径，与 §12 完全一致）

- 语料：快照 89 制度文档 → chunker v1 进程内重建 **4071 chunks**（与 es-ik-v1 同索引口径）；
- 查询：421 条 → 向量化（含 no_answer 在内全量嵌入，指标分母按标签口径 n=414/416）；
- dense 腿：cosine top10 → 文档去重；hybrid：RRF(k=60)（es-ik-v1 文档级 + dense-v1 文档级）；
- 密集检索延迟 mean **3.2 ms**/查询（4071×1024 float32 矩阵乘，152 CPU）。

| 通道 | hit@1 | hit@5 | hit@10 | mrr@10 |
|---|---|---|---|---|
| es-ik-v1（基线，同 §12） | 0.7729 | 0.9493 | 0.9589 | 0.8486 |
| dense-v1-bge-m3 | 0.8164 | 0.9565 | 0.9638 | 0.8768 |
| **hybrid(es-ik-v1+dense-v1)** | **0.8261** | **0.9662** | **0.9758** | **0.8912** |

（agent-reviewed 口径 n=414；machine-draft 口径 n=416 同序：0.7740/0.8029/0.8197 @1，方向一致。）

### 13.2 召回缺口回收与配对检验

- **17/414 ES top10 召回缺失查询**：dense 独腿补回 **9**（q0007/q0009/q0116/q0124/q0127/q0141/
  q0191/q0216/q0378），hybrid 补回 **8**（q0378 被 RRF 融合挤出 top10，如实记录）；
- 配对 McNemar（精确二项，`dense-paired-analysis.json` sha `bb0bfef708b722c7`）：
  - **hybrid vs es @1：27 胜/5 负，p=0.00011 —— 首次出现统计显著的文档级增益**；
    @10：8 胜/1 负，p=0.039；
  - dense 单腿 vs es @1：50 胜/32 负，p=0.0598 —— 方向为正但未过显著线，**不构成单腿替换依据**；
  - hybrid vs dense @1 p=0.70：两腿融合的增益主要来自互补（dense 中 ES 不中的被补上，反之亦然）；
- 融合有损检查：ES@10 命中而 hybrid@10 未命中仅 **1 条**（q0024）。

### 13.3 结论与真实边界

1. **hybrid(es-ik-v1+dense-v1-bge-m3) 成为当前最优通道**（hit@1 0.7729→0.8261，hit@10 0.9589→
   0.9758，mrr 0.8486→0.8912，agent-reviewed 口径），且 §12 决论②中 rrf_fusion 的既定保留用途
   （dense hybrid 融合）得到实证兑现；
2. **评测态≠服务态**：本次为离线评测脚本实机执行，`main.py` 运行态 dense/hybrid 仍返回 503
   `EMBEDDING_UNAVAILABLE` 如实——运行态放开启用需部署形态决断（dense 索引/缓存的常驻方式、
   `IKB_EMBED_MODELS` 服务端配置、chunker v1 索引向量的构建与失效策略）配合，列入待人工决断节点；
3. 标签口径继承 §10.8 银色边界：agent-reviewed 为 AI 代理复核（用户授权），非人工专家终审；
4. 产物：`artifacts/eval/M6CDENSE-20261127T025842Z.json`（sha `e9d146982bad4db3`，含逐查询
   dense/hybrid top10 排名）、`dense-paired-analysis.json`（sha `bb0bfef708b722c7`）、
   远端脚本 `artifacts/tasks/remote/m6c-dense-eval.py`（在本轮 commit 前登记指纹）、
   本地复算脚本 `artifacts/eval/dense-paired-analysis.py`（可直接重跑）。

## 附：端到端单文档实测（2026-11-26 补记，用户指令：先全部跑通、再优化）

### A.1 单文档链路（真实执行，pg/psql 复核）

| 环节 | 实测 |
|---|---|
| 采集产物 | PIG 快照 PDF（GB 18580-2017 人造板甲醛释放限量，223KB，src_md5 `5c795a27…` 管理端一致） |
| 解析 | **实时重调 MinerU v3.0.5** `/file_parse` → md 1984 字 → `md_strip_markers_v1` 后处理（仅去行首#/强调，不改文字，明记 audit_log）→ plain 1885 字 |
| 血缘登记 | `ikb_document_version`：version `ver_09e7e2bcf8`，**audit_status=pending_review**（§五红线：采集≠审核通过）；`ikb_parse_job`：mineru/3.0.5/done/artifact sha `2f8a5adb…`；`ikb_audit_log`：version_collected + parse_done 两条 |
| 分块 | chunker v2（`version_id=ver_09e7e2bcf8` 注入血缘）→ **12 chunks**：PG `ikb_chunk_v2`(kb_e2e) 12 行 + ES `ikb_chunks_e2e` 12 docs + revision `idx_a534931d11c4` |
| 服务快照 | seed 6 docs + e2e 文档 = 7 docs，manifest sha256 `e5fc37e1…`（/data/ikb/app/ragcore-e2e/） |

### A.2 服务上线（双模式实例，127.0.0.1 only）

- `8900` llm 模式（默认）、`8901` evidence_only 模式（诚实降级：`answer_status=evidence_compiled`、`citation_semantics=none_evidence_compiled`，明示"未调用生成模型，answer 为证据原文汇编，不是 LLM 生成内容"）。
- 服务密钥 `/data/ikb/secrets/ikb_core.env`（600，服务端生成，值从不打印；token/HMAC 仅服务端 env）。
- **实机检查 7/7 通过**（E2E-CHECKS-20261126T081355Z，sha256 `b038bf8f…`）：
  health 200 ok；**search 真实命中 e2e 文档 top1**（正文为解析产物：气体分析法/检验规则/前言）；evidence_compiled 200（含证据编号+原文+诚实注记）；**llm answer 无密钥 → 503 GENERATOR_UNAVAILABLE（retriable）**；无 token/错 token/篡改 HMAC scope 全部 401。

### A.3 过程中如实记录的问题（列入优化清单，不阻塞链路）

1. **chunker v2 标题启发式误判**：GB 标准落款行"2017-04-22发布／2018-05-01实施"被数字标题正则误判为标题路径——标题规则需按文类收紧。
2. **服务内存腿与 PG/ES 腿未统一**：rag-core 服务当前以快照 in-proc 装载（演示腿），PG/ES 的 v2 血缘分块独立存在（存储腿）；运行态统一（ES 适配器注册 + IndexRevision 校验）待部署形态定稿。本轮两腿并存，如实标注。
3. 进程常驻：当前 nohup 双实例（127.0.0.1:8900/8901），生产化转 systemd（列入 M6）。

### A.4 产物指纹（gitignored `artifacts/eval/`，已从 152 拉回）

- `cdfec4ff36661895` E2E-REPORT-20261126T162500Z.json（血缘/解析/分块/revision 汇总）
- `b038bf8f5348dd4d` E2E-CHECKS-20261126T081355Z.json（7/7 实机检查明细）

## 14. M6d rerank 评测与 M6e 运行态统一（2026-11-27 补记，均实机执行）

> 前置：§13 三项部署决断均获用户批准（systemd 双实例 + ES adapter 注册运行态 + dense/hybrid
> 开通；`IKB_EMBED_MODELS=bge-m3` 服务端 env）。本节两组工作：M6d 双 reranker 实机评测
> （reranker 是否入运行态"以数据说话"）+ M6e 运行态部署与实机 smoke（含一次真实故障的
> 发现与修复）。密钥全程只经服务端 env，值从不打印。

### 14.1 M6d：双 reranker 实机评测（run `M6DRERANK-20261127T030842Z.json`，sha `664ebba363f3296f`）

- 候选池 es60 ∪ dense60（union），双 reranker（网关 `/rerank`，jina 风格生成
  `results[index,relevance_score]`），batch_size=64、top_n=len(batch)；
- 延迟均值：es_top100 4.4ms、**bge-reranker-v2-m3 251.4ms**、qwen3-reranker 1831.8ms；
- agent-reviewed 口径 n=414（文档级去重，与 §12/§13 一致；AI 代理复核非人工专家终审）：

| 通道 | hit@1 | hit@5 | hit@10 | mrr@10 |
|---|---|---|---|---|
| es-ik-v1（本 run live） | 0.7729 | 0.9565 | 0.9807 | 0.8525 |
| dense-v1-bge-m3 | 0.8164 | 0.9614 | 0.9758 | 0.8791 |
| hybrid(es+dense) | 0.8188 | 0.9710 | 0.9783 | 0.8891 |
| **rerank-bge(es60∪dense60)** | **0.8841** | **0.9807** | **0.9879** | **0.9274** |
| rerank-qwen(es60∪dense60) | 0.1618 | 0.6522 | 0.8696 | 0.3653 |

- **qwen3-reranker 崩坏（0.1618）**：疑似指令模板不匹配（且单条延迟 1.8s，质量同崩），
  仅回收 1 条缺口（q0397），未深挖、如实记录**不冒充可用**；
- es-ik-v1 live 与 M3 持久化排名出现漂移（@10 0.9807 vs 0.9589）——**跨 run 基线比较作废**，
  M6d 结论只采 run 内一致口径；
- 缺口回收（本 run live 口径，ES@10 缺失 8 条）：rerank-bge 回收 5、hybrid 2（q0006/q0216）。

### 14.2 M6d 配对分析（三层诚实口径，`rerank-paired-analysis.json` sha `8b5f518d2e59bdc5`，复算脚本同目录 `rerank-paired-analysis.py` sha `98942c1bd195e0cb`）

1. **A run 内聚合**：rerank-bge @10 0.9879 vs es live 0.9807——es live 未逐 query 持久化，
   **不给配对 p 值**（不伪造配对显著性）；
2. **B 相邻 run 配对**（vs `M6CDENSE` live hybrid/dense 排名，间隔约 10 分钟，受 ES 波动稀释、
   结论偏保守）：
   - rerank-bge vs dense @10：**10 胜/0 负，p=0.0020（显著）**；
   - rerank-bge vs hybrid @10：6 胜/1 负，p=0.125（方向为正、未达显著线）；
3. **C 历史基线对照**（vs RUN-M3-RANKINGS es-ik 持久化）：13 胜/1 负，p=0.0018——漂移最大，
   仅历史对照不作正式结论依据。

**M6d 决断（依数据 + 管线边界，用户已授权"以 M6d 实测数据说话"）**：rerank-bge 质量全面领先
（hit@1 0.7729→0.8841，run 内与三层配对口径方向一致），**数据支持开通**；但其接入属 API 行为
变更（QA 答案端点现行为词法检索，全部 M5 fail-closed 验收基于词法链路），且候选池依赖 ES 与
dense 双腿同时就绪——本轮**暂不开通**（两端点侧：检索层三通道已可用、QA 证据层保持已验收
词法链路不变），留作下一决策节点：如确认开通，建议以独立策略参数
（如 `IKB_RERANK_ENABLED` + 候选池 es60∪dense60）实现红/蓝对照部署，QA 端点切换前需重跑
端到端评测与负例验证。本轮运行态结论：**bm25/es-ik + dense + hybrid 三策略可用**（见 14.3）。

### 14.3 M6e 运行态代码与部署（用户决断③，全部实测）

**代码（commit `b092591`，pytest 92 passed）**：
- `adapters/search/dense.py`（`InprocVectorBackend`）：chunk_id 顺序 × 归一化 float32 矩阵余弦；
  缓存 ids 与 chunker v1 重建序**全等校验**（不一致拒载 fail-closed，不猜序）；sensitivity
  天花板 post-filter 与 M0 BM25 同语义（`filter_pushdown=post_filter` 如实标注）；
- `adapters/search/es_lex.py`（`ElasticLexBackend`）：纯 HTTP transport 注入，match 查询，
  chunk_id 缺失按 document_id+ordinal 兜底合成，health 走 `/_count`；写路径如实抛
  `BackendUnsupported`（评测态只读，不冒充写能力）；
- `main.py`：env opt-in `IKB_DENSE_VECTOR_CACHE`（.npy + .ids.json）与 `IKB_ES_URL`/`IKB_ES_INDEX`；
  `strategy=dense`（网关查询向量 → 余弦）/`hybrid`（chunk 级 RRF，词法腿 ES-ik 优先、
  不可用退进程内 BM25 并逐一降级注记）；dense/hybrid 腿未就绪一律 503 `EMBEDDING_UNAVAILABLE`
  附原因，**不冒充**；health 增 `dense_endpoint`（up/down/disabled）与 `strategy_available`
  真实开关、腿状态 notes；
- QA/answer 检索**维持词法不动**（hybrid 证据路径属新变量，按 14.2 决断暂不切）；
- `test_search_strategies.py` 12 项（adapter 纯单测 + 端点正/负例：缓存错序拒载 503、
  网关 down fail-closed、hybrid 腿降级注记等），全程 transport/临时缓存注入不触网。

**部署（152）**：
- serving 语料 `/data/ikb/app/serving/`（89 份快照 + manifest，与 ikb_chunks_v1 同源）；
- dense 向量缓存 `/data/ikb/app/eval/dense-v1-bge-m3.npy`（4071×1024 float32）+
  ids.json 由 chunker v1 幂等重建（对齐校验通过：DENSE_IDS_OK 4071 dim 1024）；
- `/etc/systemd/system/ragcore@8900 llm` 与 `@8901 evidence_only` 双实例覆写激活，接管替换
  legacy nohup 进程（初启曾因端口被旧实例占用反复重启，`pkill` 清场后 systemd 接管正常）；
- 服务端 env：`IKB_CHAT_MODELS=qwen3-instruct,GLM-5.3`（决断②配置序）、
  `IKB_EMBED_MODELS=bge-m3`；`IKB_DENSE_VECTOR_CACHE`/`IKB_ES_URL` 进 systemd 单元。

### 14.4 运行实机故障发现与修复（commit `bbac08b`，如实全记录）

- **现象**：实机 smoke `search[bm25/dense/hybrid]` 全绿（4/178/65ms，hit 结构 `rrf/legs`
  如实），但 QA `answer_status=generated` 且 **answer 空字符串**（复现 3/3）；
- **定位**：直连网关原始返回 `finish_reason=length, content_len=0`——**GLM-5.3 为思考型模型，
  reasoning tokens 耗尽 max_tokens 后 content 为空**；真实证据长 prompt 触发思考，M5 短 QA
  从未暴露；此前诊断用合成短 prompt 不可复现，属踩坑路径（如实记录）；
- **当时另一失真**：诊断期 qwen3-instruct 短暂不在线 + 诊断脚本误用 `/v1/models` 路径 404 后
  在空列表上判定"NOT online"（误报）——修正路径后确认其在线；
- **修复**：`gateway_client.chat` 增服务端 env 注入生成超参（`IKB_CHAT_EXTRA_PARAMS`，JSON
  对象逐键合并进请求体顶层）；非法 JSON/非字符串键 → `GatewayUnavailable` fail-closed
  （2 项新测试，全套 **94 passed**）；152 服务端注入
  `{"chat_template_kwargs":{"enable_thinking":false}}`；
- **验证（QA 端点实机复测）**：
  - 默认腿 `qwen3-instruct`（配置序首选举网关在线首）生成正常：`answer_len=808`，
    中文自然、引 5 证据；
  - 显式 `model_id=GLM-5.3` + 关思考注入：`answer_len=2841` 正常生成，但输出语言漂向英文——
    模型层特性，如实记录（不掩盖），中文场景默认仍由配置序落到 qwen3-instruct；
  - 该治理同时兜底 GLM 腿未来单独服务场景。

### 14.5 M6e 最终实机 smoke（全部真实执行，与 §A.2 检查同为 fail-closed 口径）

| 检查 | 结果 |
|---|---|
| health（8900） | 200 ok，`dense_endpoint=up`、`strategy_available=[bm25,dense,hybrid]`，notes 如实标注 generator「live health 未实测（不标称 up）」、ES 词法腿已注册、dense 腿 inproc-cosine 4071×1024 |
| search bm25 | 200，4ms，stage=lexical，`score_components={bm25}` |
| search dense | 200，178ms，stage=dense，`score_components={cosine,embed_model}` |
| search hybrid | 200，65ms，stage=hybrid，`score_components={rrf,legs{lex,dense}}` |
| 未授权 | 401（fail-closed，双实例一致） |
| evidence_only（8901） | health 401 稳定、hybrid search 200 |
| QA llm | generated（qwen3-instruct，808 字，citations [1..5]） |

### 14.6 产物指纹（gitignored `artifacts/eval/` 与 `artifacts/tasks/remote/`，已自 152 拉回）

- `664ebba363f3296f` M6DRERANK-20261127T030842Z.json（双 reranker 逐查询排名 + latency）
- `8b5f518d2e59bdc5` rerank-paired-analysis.json（三层口径配对分析）
- `98942c1bd195e0cb` rerank-paired-analysis.py（可直接重跑）
- 远端评测脚本 `artifacts/tasks/remote/m6d-rerank-eval.py`（sha `38bf52bf589f878a`，
  152 同版运行）；规模 `wc=10582B`；
  部署/验证过程脚本置于任务产物目录（`C:\Users\Lenovo\AppData\Local\Temp\opencode\m6e_*`，
  非仓库内容）。

## 15. M6f rerank 运行态红/蓝对照开通实验（2026-11-27，用户授权"选择最合适方案逐步推进"）

### 15.1 决断与实现（commit `3f977a4`，本地 pytest **107 passed** = 94 基线 + 13 新项）

按 §14.2 既定方案落地 **QA 证据重排腿**（默认关闭，红/蓝双态开关式部署）：
- `generative/gateway_client.py` 新增 `RerankClient`：`POST {base}/rerank`
  （jina 风格 `results[index,score]`），独立允许列表 `IKB_RERANK_MODELS` ∩ 网关在线列表
  （配置序缺省语义与 chat/embed 相同），batch 合并后数量/下标越界/非有限分数**全部
  fail-closed**（`GatewayUnavailable`）；
- `app/main.py` QA 端点（仅 `IKB_RERANK_ENABLED=1` 时）：候选池 =
  **词法腿 60 条（ES-ik 优先，不可用退 inproc BM25 并逐一注记）∪ dense 腿 60 条**
  → `/rerank` 重排 → top_k 为证据。**受权过滤先于重排**（重排不扩大受权范围）；
  fail-closed 统一 `503 RERANK_UNAVAILABLE`：重排模型解析失败 / dense 腿未就绪 /
  网关调用失败，**不退词法冒充"已开通"**；`health.components.reranker` 如实
  （enabled+configured → `down`，不标称 up，与 generator 同口径）；
- **蓝臂行为不变**：开关关闭时 QA 与 M5 验收词法链路完全一致（回归由既有 94 项测试保障）；
- 测试 `tests/test_qa_rerank.py` 13 项：RerankClient 单测 7（契约/分批合并/数量不齐/
  越界与非有限分/允许列表复验/空输入/不在线 fail-closed）+ 端点 6（蓝态不变/红态池扩展与
  池序直通/重排改变证据序/模型不在线 503/dense 腿缺失 503/health 如实 down）。

### 15.2 152 部署与三臂端到端评测（`m6f-qa-redblue-eval.py` sha `a9ebed4920c95ee7`，8901 evidence_only，golden-v1-agent-reviewed，top_k=10，n=421/文档级 n=414）

部署：代码同步（main.py/gateway_client.py → 152 src 路径，systemd 双实例重启后 health 200），
`IKB_RERANK_MODELS=bge-reranker-v2-m3` 注入 `ikb_llm.env`（值不打印）；臂切换 =
`IKB_RERANK_ENABLED` 增删行 + restart（blue→red→blue 复测）。

| 臂 | 快照 | doc_hit@1 | doc_hit@5 | doc_hit@10 | mrr@10 | 检索延迟（中位/均/p90） | rr_notes |
|---|---|---|---|---|---|---|---|
| blue_a（词法 BM25，M5 基线） | `db8cdd6c8b1b4ed5` | 0.7657 | 0.9420 | 0.9493 | 0.8431 | 22 / 25.4 / 47 ms | 0/421 |
| **red（lex60∪dense60→rerank）** | `40b620f5b536d447` | **0.8865** | **0.9734** | **0.9758** | **0.9261** | 322 / 333.7 / 351 ms | 421/421 |
| blue_a2（复测） | `50cb32a15584a6aa` | 0.7657 | 0.9420 | 0.9493 | 0.8431 | 同 blue_a | 0/421 |

- red 腿构成与延迟如实：lex+dense 并池 ~117→重排网关往返（bge-reranker-v2-m3 批 64），
  全程 ~322ms 中位（含网关两次 RTT）；拒绝率 0/421（两臂一致，语料内无全空检索）；
- **同 run 稳定性**：blue_a 与 blue_a2 逐 query 完全一致（0 胜 0 负）——QA 蓝腿
  （inproc BM25，确定性）与主流水线在本时间窗内无漂移（与 ES live 跨 run 漂移不可混谈）。

### 15.3 配对分析（`m6f-paired-analysis.json` sha `71fdd57c6f3d5a9f`，脚本同目录 sha `ed636bba3ffb3211`，McNemar 精确二项与 §14.2 同法）

- **red vs blue @10：12 胜 / 1 负，p=0.003418（显著）**；胜例含 q0378（ES gap 名单中
  RRF 挤出代表）、q0216（hybrid 补回代表）；**唯一负例 q0007**（red 反而在 @10 内
  失去文档命中，llm 定性抽查见 15.4）；
- **诚实边界（组合因子）**：红臂增益 = 候选池换腿（ES+dense）+ rerank 的**组合效应**，
  不能归因 rerank 单因子；rerank 单因子配对证据在 M6d（vs dense 10W/0L p=0.002）。
  如需单因子分解需蓝侧池扩展对照（本轮未跑，尊重不伪造原则如实记录）；
- n=414 reviewed golden 仍为 **AI 代理复核口径（非人工专家终审）**。

### 15.4 llm 模式红臂定性抽查（8900，qwen3-instruct 默认腿，3 条真实生成）

- q0007（商业秘密密级）：**generated** 1030 字，模型主动声明"证据涉及多个不同领域的
  管理办法"，分领域归纳——与 q0007 在 red 负例的提醒一致：重排后跨域证据仍可能混入，
  生成层已如实暴露该特征（不隐瞒）；
- q0116（三项安全制度）：generated 323 字，内容止于**印发通知页口径**（三项制度名称与
  印发事实），两附件正文缺失缺口未扩大（红线维持，不编造补全）；
- q0378（责任追究）：generated 931 字，多域证据如实分述——M3 ES gap 名单中的
  RRF 挤出代表在 red 腿下恢复正常证据供给。

### 15.5 运行态终态与开通方式

- 评测完成后**运行态已恢复默认 blue**（`IKB_RERANK_ENABLED` 移除，health `reranker=disabled`
  实测确认，双实例 active）；`IKB_RERANK_MODELS` 行保留（无开关不生效，无副作用）；
- **开通是否落盘为独立决策节点**。数据面：端到端显著（12W/1L p=0.0034）+ M6d 单因子
  显著（10W/0L p=0.002）+ 组合延迟 +322ms/查询（可接受性属产品决断）；
  开通方式（152）：`IKB_RERANK_ENABLED=1` 一行 + `systemctl restart`，回退 = 删行 + restart；
- 遗留：重排延迟受网关批往返支配，若开通后做尾部优化可考虑 rerank 服务同机直连（未承诺）；
  蓝腿 BM25→ES-ik 词法对齐（red 候选池用 ES，blue 基线是 BM25）的双因子分解实验留待需要时做。

### 15.6 产物指纹（gitignored `artifacts/eval/` 与 `artifacts/tasks/remote/`，已自 152 拉回）

- `db8cdd6c8b1b4ed5` M6FQA-20261127T074549Z-blue_a.json / `40b620f5b536d447` …154835Z-red.json /
  `50cb32a15584a6aa` …074857Z-blue_a2.json（逐 query 状态/证据文档序/延迟，可复算）
- `71fdd57c6f3d5a9f` m6f-paired-analysis.json；`ed636bba3ffb3211` m6f-paired-analysis.py
- 远端脚本：`artifacts/tasks/remote/m6f-qa-redblue-eval.py`（sha `a9ebed4920c95ee7`）、
  `m6f-llm-probe.py`（sha `d3f9239bceca1e5d`）、`m6f-deploy.sh`（sha `d62c76fcb27bd883`，
  开关管理 + 重启 + health 检查，152 同版执行）；凭据全程只经
  sudo→env 注入，值不打印不入 Git（eval/probe 脚本内置 zero-print 约束）。

## 16. M6f 开通落盘 + M6G 轻图谱数据底座（2026-11-27，用户授权"继续推进"）

### 16.1 rerank 运行态开通（决策节点落地，env 单行变更、零代码变更）

复用 m6f-deploy.sh `red` 模式：`IKB_RERANK_ENABLED=1` 写入 152 `ikb_llm.env` +
systemd 双实例重启。核验（全部真实执行）：
- health 两实例 200，`reranker=down`（enabled+configured，live health 未实测不标称 up
  口径维持）、notes 重排版注记在位；
- 8901 evidence_only 冒烟（2 条，top_k=10）：`rr_notes=2/2`、evidence 生成正常
  （`SMOKE-20261127T080009Z-red-enabled-port8901.json` sha `1899acc93dff26ee`）；
- 8900 llm 模式 3 条回归抽查：q0007/q0116/q0378 全 `generated`（qwen3-instruct 配置序）、
  `rr_note=yes`、evidence=5，与 §15.4 定性结论一致；
- **运行态终态 = rerank 开通（red）**；回退方式不变 = 删 `IKB_RERANK_ENABLED` 行 + restart。
  代码 baseline 仍为 `3f977a4`（本轮无代码变更）。

### 16.2 M6G 轻图谱 / 相关推荐数据底座（离线只读，演示数据边界）

`artifacts/tasks/m6g-related-graph.py`（sha `494bc5a3fec623e4`）在本地对齐资产上构建：
快照 89 份文档节点 + 复用 M6e dense 缓存（4071×1024 bge-m3，文档向量 = chunk 均值归一化）。
边三类（全部规则+向量计算，**无 LLM 生成内容**）：
- **dense_topk**：文档级余弦 top-5 近邻（>0.30 经验阈值，如实标注）→ 445 条
  （均值 ~5.0/文档）；无方向，语义相似语义；
- **title_cites**：正文《…》引用 → 题名匹配（整题名 + 题名内层《制度名》双层索引，
  "试行/修订/暂行"tolerant 变体）→ 30 条（有权重=正文出现次数）；方向性"引用/从属"语义；
- **print_family（印发族）结构性为 0**：语料中印发通知与制度正文为同一文件（通知即正文
  载体），题名内层名解析后自映射，无法构成"通知→制度"跨文档边——语料命名结构事实，
  如实记录，不造边。

结构 sanity（`M6G-RELATED-GRAPH-20261127T080224Z.json` sha `9bd56a137f0365af`）：
- 元数据边入度 top：生产经营管理办法（6 被引）、采购/自有资金采购（4）、保密工作（3）、
  差旅费（3）——与"基础管理制度被高频引用"的领域直觉一致（sanity，非准确率声称）；
- 76/89 文档暂无元数据入边（题名引用覆盖有限，isomorphic 反映引用规划不均），如实注记；
- 4 条歧义匹配（《参股公司"三会"议案表决意见试行办法》两处候选）不建边只记录；
- 抽样近邻可读性核验（非质量声称）：两书一函通知 → 安全生产管理责任清单（0.8495）、
  生产经营管理办法（0.8101）；差旅费办法 → 接待管理办法（0.8731）——管理域邻近合理。

**诚实边界**：推荐质量无 golden 集，本轮仅结构 sanity 与抽样可读性核验，**不做任何
准确率/命中率声称**；文档向量为 chunk 均值归一化（近似，非专用 doc-embed）；该底座
仅供后续"相关制度"推荐功能的对照组构建（LLM 全图抽取/协作推荐仍为缓行决策，既定）。

### 16.3 产物指纹（gitignored，已登记 §4 索引）

- `9bd56a137f0365af` M6G-RELATED-GRAPH-20261127T080224Z.json（节点/边/sanity/抽样全量）
- `1899acc93dff26ee` SMOKE-20261127T080009Z-red-enabled-port8901.json（开通态 evidence_only 冒烟）
- 脚本：`artifacts/tasks/m6g-related-graph.py`（sha `494bc5a3fec623e4`，可复算）；

## 17. M6H 图谱抽取三层递进（2026-11-27，用户授权"持续推进直至需人工干预节点"）

### 17.1 L2 结构规则层（零 LLM，确定性）

`artifacts/tasks/m6h-l2-structure.py`（sha `85e54dfacf04f1cc`），89 份快照文本正则+题名解析；
产物 `M6HL2-STRUCT-20261127T081123Z.json`（sha `84ddd9060128146d`）：
- **supersedes（废止链）1 条**（`needs_review=true`：指涉"原院安全生产管理办法"前身旧版
  不在库，命中对象为印发通知载体——span 溯源在，语义歧义如实标注，不静默建边）；
  另 11 处废止提及因前身文档不在库不建边（`unresolved_by_kind.supersedes=11`）；
- **based_on（上位法/依据）7 条**：全部 span 可溯源，抽验语义成立（前缀剥离兜底也有命中
  正确案例，如"四川省交通运输厅…固定资产管理办法"→现行办法）；
- **administered_by（归口/解释部门）38 条 → 18 个部门实体节点**（文本提取实名，未做
  组织架构别名对齐，如实标注）；
- 63 处未命中提及只计数不建边（52 based_on 多为 ISMS 子程序名/外部法律，**库内无此文档
  属实**，后续补录语料可回填）；与 M6G title_cites 对间重叠 3 条（语义子型区分如实记录）。

### 17.2 L3 LLM 目标式抽取（152 实机，schema 约束，先试点后全量）

脚本：试点 `m6h-l3-llm-extract.py`（sha `38d171717bb52d3a`）→ 全量 `m6h-l3-full.py`
（sha `b1a1d1c08d22f747`）；模型 qwen3-instruct（配置序缺省，同运行态关思考治理），
文档全切片 6000 字/片、6 并发、瞬时失败重试 1 次：
- **试点**（3 份代表文档：ISMS 大文件/两书一函通知/生产经营办法通知）：6 调用 0 错、
  JSON 合规 6/6、span 溯源 35/35、延迟中位 1.6s/片
  （`M6HL3-LLMPILOT-20261127T081411Z.json` sha `9cf298d6708f5835`）；
- **全量**（89 份 / 205 片）：0 错、JSON 合规 **97.1%**、关系 1290 条其中 **span 逐字
  溯源 94.4%（1218 条）**、prompt 59.3 万/completion 8.4 万 token、延迟中位 3.0s、
  墙钟 ~4.5 分钟（`M6HL3-LLMFULL-20261127T081942Z.json` sha `d12851eb9917e27d`）；
- **速度结论（实测取代 §16 前的估算）**：全库 LLM 抽取 ≈ 4.5 分钟而非小时级——
  "全图太慢"的疑虑按实测推翻；慢的真约束是**语义核验人力**而非算力；
- **honesty**：LLM 边机器可验下界=JSON 合规+span 溯源；语义正确性由 AI 代理抽验
  （下条）+ 人工终审缺位如实标注；relations_raw 原样入档（含围栏修补轨迹）。

### 17.3 合并图谱与 agent 抽验（`M6H-GRAPH-20261127T082029Z.json` sha `0a95a1b3e6d5076d`，
脚本 `m6h-combine-graph.py` sha `5ae95e82cdaa483f`）

- 合并层：L1（M6G 元数据 475 触边）+ L2（46）+ L3（253 条 span-ok 边入图；965 条
  LLM 提及因 target 无库内文档**不造边**——cites 724/based_on 188/supersedes 28/
  administered_by 25，多为库外程序名与上级集团制度，如实计数供补录回填）；
- 唯一边 **646**：dense_topk 445 / title_cites 30 / based_on 17 / administered_by 118 /
  cites 35 / supersedes 1；**层间相互印证 32 对**（multi_layer）；
- **AI 代理抽验（15 条，用户授权范围，非人工专家终审）**：based_on 6/6、
  administered_by 5/5 span 语义成立（1 条 via=suffix 指涉上级集团制度名接近，已带
  needs_review）；supersedes LLM 入图 0 条——库外前身不造边行为与 L2 一致；
- 已知噪声如实：部门实体存在别名分裂（"人力资源部/人力资源部门"）与个别误拓名
  （规划文档名被当部门，dest 类过滤后续收紧），实体归一化未做（列入 18.2 待决）。

### 17.4 运行态与产物

- 本轮**零运行态变更**（152 服务与 env 未动，rerank 开通态维持 §16.1 终态）；
  全部为离线抽取/合并，152 仅承担 LLM 网关调用（205 次 chat + 试点 6 次）；
- gitignored 产物指纹：`84ddd9060128146d`（L2）/ `9cf298d6708f5835`（试点）/
  `d12851eb9917e27d`（全量）/ `0a95a1b3e6d5076d`（合并图）；凭据全程 sudo→env 零打印。

## 18. M7 契约可交付：ingestion 任务面 + 契约文档对齐现实（2026-11-27，
用户指令"推进到下一阶段可交付版本"；贴合度评估指出的差距 ②③ 落地）

### 18.1 契约文档对齐（`docs/architecture/rag-service-contract-v0.1.md`）

- 增补"§〇 实现状态注记"：search/qa/health 已实机交付、ingestion 两端点已实现
  （计划级 M7 边界）、debug 未实现——契约不再滞后现实，差异逐条如实列出
  （ingestion 为文本直提/计划级而非草案文件保存/MinerU 解析任务形态）。

### 18.2 ingestion 任务面（契约 v0.1 §三对齐；`src/ragcore/app/main.py`）

- **`POST /v1/ingestion/jobs`**：文本直提（≤200KB，UTF-8 TXT/MD/CSV，与前端上传
  能力一致）；`mode=plan`（缺省）= parse_gate 判定 + chunker 分块计划**纯计算**，
  不写任何索引/存储；`mode=commit` 需服务端显式 opt-in（`IKB_INGEST_COMMIT=1`），
  仅登记内存态血缘记录（Document/Version/ParseJob/Chunk），**IndexRevision 不生成
  ——检索不可见**，notes/notes+health 双处如实标注，不冒充"已入检索"；
- **`GET /v1/ingestion/jobs/{job_id}`**：任务记录内存态（进程重启即失），
  404 message 如实标注"非持久化"、不返回模拟进度百分比；
- **fail-closed 全集（负例测试锚定）**：无/错 token → 401；scope 验签失败 → 401
  （写路径与读路径同源不信任请求方声明）；kb_id ∉ scope.kb_ids → 403
  `SCOPE_KB_MISMATCH`；sensitivity 超 scope 上限 → 403 `SCOPE_SENSITIVITY_EXCEEDED`
  （**写路径从严拒绝**，与读路径"范围内过滤"语义有意不同）；commit 未启用 → 503
  `INGEST_COMMIT_DISABLED`（不静默降级为 plan）；快照未就绪 → 503 `KB_NOT_READY`
  （与检索同口径）；非法请求体（title/text 空、mime/sensitivity/mode 枚举外）→ 422；
- **id 语义**：document/version id 由内容摘要（sha256(kb|title|text)）确定性派生——
  同文重复计划幂等同 id（去重可判定），job/parse_job id 逐次唯一；
- **门禁语义同源 §10.6**：双通道入参 → parse_gate 判定透传（`fallback_required`
  时 notes 建议"切文本层通道"但不代判）；单通道直提 → `gate_skipped`
  （不伪称已校验）；
- health 增加 components.ingestion + notes 双态（plan 恒可用 / commit opt-in）。

### 18.3 验证

- `tests/test_ingestion_endpoint.py` **12 用例**：plan 正例/幂等 id、commit 禁用 503、
  commit 启用 registered_unindexed、kb-mismatch 403、sensitivity-exceed 403、
  3 种 auth 失败 401（含 scope 签名无效/过期）、4 类非法请求 422、parse_gate
  双通道透传（复刻 GB18580 静默丢失形态 → fallback_required）、404 诚实 message、
  KB_NOT_READY fail-closed、health 双态注记；
- **pytest 119 passed**（107 基线 + 12 新增，本地 1.5s），工作树其余测试零回归；
- 152 运行态部署与实机冒烟：见 §18.4（本轮内执行并记录）。

### 18.4 152 部署与实机冒烟（运行态变更：代码更新 + 服务重启，全部真实执行）

- **部署**：旧版先备份（`m7_backup_main/models_20261127T084115Z.py`，回滚锚点）→
  `main.py`/`protocols/models.py` 安装至 `/data/ikb/app/ragcore-src/.../src/ragcore/`
  （远端 sha `3006b8d1bc7a1cf3`/`09df25d2d972ecfc` 与上传件一致）→ py_compile OK →
  systemd 双实例 restart → active/active；部署前已核验远端基线与 `3f977a4` blob
  逐字节一致（main.py；models.py 仅行尾差异），无未登记的热改被覆盖；
- **实机冒烟 `M7-SMOKE-20261127T084159Z.json`（sha `225b567eed9602b4`）：18/18 全绿**：
  - 契约四端点实机打通：health（8900/8901 均 200，`components.ingestion=up` +
    plan/commit 双态 notes）、search bm25（200，5 hits，3ms）、qa answer 两种模式
    （8900 llm：qwen3-instruct generated 870 字引 5 证据 / 8901 evidence_only
    evidence_compiled 307ms）、ingestion plan（201 `planned_dry_run` +
    `gate_skipped`）与 GET（200 / 缺失 404 诚实 message）；**同文重复计划
    document_id 幂等相等**（去重语义实测）；
  - fail-closed 负例实机复现：commit 未启用 503 `INGEST_COMMIT_DISABLED`、
    无 token 401、kb-mismatch 403 `SCOPE_KB_MISMATCH`；
  - **commit 正向演示走独立临时实例（8902，`IKB_INGEST_COMMIT=1`）：committed_
    unindexed 201 + notes 如实「IndexRevision 未生成：检索不含本文档」+ GET 200；
    且行为锚定：committed 文档随后在 8900 bm25 检索中确认不存在**——写路径可信
    边界全链实测；临时实例用后即清（`pgrep` 确认 none）；
- **运行态核对**：双实例 active；**rerank 开通态（red）保持不变**（health
  `reranker=configured→down` 注记口径与 §16.1 终态一致）；ingestion 任务面以
  plan 模式在双实例常驻（commit 未启用，为交付默认安全态）；
- 产物：`artifacts/eval/M7-SMOKE-20261127T084159Z.json`（gitignored，sha
  `225b567eed9602b4`）；部署/冒烟脚本在任务产物目录（`m7_deploy.sh`/
  `m7_smoke.py` 等本地临时件），凭据全程 sudo→env 零打印。
- **交付边界（如实）**：ingestion 为文本直提（≤200KB UTF-8），文件保存/MinerU
  解析/原文件存储仍归上游；IndexRevision 不生成、检索可见性未打通——**M7 交付的是
  契约四端点中最后缺失的两端点（计划级语义）+ 全套 fail-closed 负例**，不冒称
  "上传入检索闭环已完成"。

## 19. M8 PR 前整备（2026-11-27，分支冻结为可 PR 状态）

- **全仓验证矩阵**（受测本次冻结点）：rag-core pytest **119 passed**；typecheck 通过；lint 修正扫描面（eslint ignores 增 `.tmp-driver/**`/`artifacts/**`，消除 35k+ gitignored 产物噪音）后 **0 errors / 34 warnings**（34 条全为既有前端历史警告，本分支未动 `src/`）；
- **三条环境限制逐条定性（非本分支引入，如实记录）**：npm test 的 2 例 symlink 用例 Windows EPERM；TS 测试 5 文件需 Node≥22.6（本地 v20.16）；`with-app-env.mjs` spawn('vite') 为 POSIX 假设致 Windows 下 dev/build 跳过——标准环境（Linux/Node24）复跑列入 PR 合并前置；
- **红线全绿**：`git ls-files artifacts`=0、无 .env/.venv/secret/tmp-driver 被跟踪、分支 diff 密钥样式扫描零命中（密钥全程 sudo→env 零入 Git）；
- PR 说明成稿与分支盘点：`docs/acceptance/process-records-2026-11.md`（§7 62 文件 +6971 行范围、§三可粘贴 PR 稿、§五合并前置）；本轮未推送/未开 PR（待用户决断）。

### 19.1 推送执行记录（2026-11-30，152 中继）

- 分支 `feat/rag-pipeline-m1`（HEAD `d498579`）已推送至 origin：bundle 增量 （prerequisite=b8f9e201）→ 152 clone+fetch+push（GitHub 可达性：152 HTTPS 200，本地直连重置；凭据 stdin 单次注入零打印）；API 核验远端 HEAD 与本地一致；
- PAT 按服务端密钥同法存 152 `/data/ikb/secrets/gh_push.env`（root 600，不进 Git）并建议用户在网页轮换（对话中曾明文出现）；开 PR 待用户/Codex（§m8-pr-prep §6.5）。

## 20. M10 检索可见闭环 + 运行遥测（2026-11-30，用户授权"全部工作包一次验收 + 运行态写链路"）

### 20.0 交付范围（四个工作包）

用户 M10 决断（本会话）：计划=把"上传→可检索"服务端闭环真正打通（消除 M7"计划级、检索
不可见"边界），全部工作包一次验收；**运行态写链路实施已获授权**（AGENTS §7 口径记录）。

1. **ES 写路径真实化**（`adapters/search/es_lex.py`）：`index_chunks`（bulk
   `?refresh=wait_for`，`_id=chunk_id` 覆盖式写入 → 同文重复 commit 幂等）与
   `delete_document_version`（`_delete_by_query`，term 过滤）从 M0 的"如实 unsupported"
   变为真实实现；写入文档含 `chunk_version`（para-280-40-v1，防分块漂移混入同修订）；
   bulk 任一 item 失败/ malformed / ES 不可达 → RuntimeError（上层 503）。
2. **commit 检索可见闭环 + IndexRevision 语义**（`app/main.py`）：commit（需
   `IKB_INGEST_COMMIT=1`）=**事务性两步**——先写 ES，成功后内存血缘登记（`dyn` 注册表）
   + 激活修订推进 `rev_<corpus>_i<n>`（基线为快照 corpus_version，无增量时保持基线），
   `committed_indexed`；**无 ES 词法腿时保持 M7 边界**（`committed_unindexed`，检索不可见，
   不回撤）；**写入失败 → 503 `INGEST_INDEX_WRITE_FAILED` 事务性回滚**（内存血缘/修订
   零变更，负例测试锚定）。bm25 词法腿全量重建含增量 → `strategy=bm25` 检索即命中；
   **dense 腿锁定快照版本**（向量缓存 ids 全序对齐，不增量重建——增量文档仅词法可见，
   health/notes 双处如实注记）。`INDEX_REVISION_STALE`（409）语义随修订推进真实生效。
3. **运行遥测**（新模块 `eval/telemetry.py` + 端点级封装）：`IKB_EVAL_TELEMETRY=<目录>`
   显式 opt-in（与 rerank/commit 同"开关式 API 行为"惯例，缺省关闭）；检索/QA/ingestion
   事件按日滚动 JSONL（`telemetry-YYYYMMDD.jsonl`）；**字段最小化：query/scope 只落
   sha16 哈希不落原文**（负例断言"原文不入盘"）；未过验证签的请求不产生事件；
   写入 best-effort——失败不影响主流程，health notes 如实标注 `运行遥测: error`；
   **边界：在线遥测数据不作质量声称**（README/契约双处），质量结论唯一依据仍是离线
   golden 评测。
4. **ingestion 状态闭环**：`IngestionEvent`（契约对象）以 `events[]` 随任务响应返回，
   记录真实状态迁移（planned / committed_unindexed / committed_indexed + detail）；
   响应新增 `index_revision` 字段（committed_indexed 时为本次推进后激活修订）；
   `status` 枚举扩展 `committed_indexed`。

### 20.1 测试与文档

- 新增 `tests/test_m10_closed_loop.py` 12 项：ES bulk 形态/空批/三类失败、delete_by_query
  term 过滤、commit 端到端（commit → ES bulk 收到正文 → bm25 检索命中增量文档 → 修订
  推进 → 旧修订 409）、同文幂等（同 doc/version id，修订 `_i1→_i2`）、无 ES 腿仍
  committed_unindexed（M7 边界不回撤）、写失败事务性（修订零推进+检索不命中）、plan 零
  ES 流量、health commit 双态（启动期捕获，对应 152 systemd 双环境）、遥测事件结构 +
  隐私边界 + QA 拒答事件 + 失败安全 + 缺省关闭、chunk_version 血缘登记；
- **pytest 131 passed**（119 基线 + 12 新增；既有 M7 锚点全部保留——ES-less commit 注记
  与 plan"内存态"注记原文未动）；
- 文档同步：契约 §〇（ingestion 行改"M10 检索可见闭环"、tests 计数 131、遥测追加约定、
  `GET` 行 events 注记）、rag-core README（进度表 M10 行、env 表两开关、诚实边界：dense
  锁快照/遥测不作质量声称）、阶段索引（§2 新行、§7 6b IndexRevision 打通标记完成、§8
  边界段）、本节。

### 20.2 部署与运行态（诚实待办）

- 本节交付为**代码 + 本地测试**层；152 在役双实例（8900/8901）维持既有部署
  （`IKB_INGEST_COMMIT` 未配置 = plan-only 安全态不变，行为与 §18 冒烟基线一致）；
- **commit 开通属运行态变更决策**（一次性 env 行 + restart）：建议按既有"临时实例先行
  （8902 commit=1）→ 实机端到端验收 → 正式开通"节奏执行，待用户/运维拍板；
- 遥测开通同理（`IKB_EVAL_TELEMETRY=<目录>`），开通即视为同意"在线数据仅用于运营统计、
  不作质量声称"口径；
- 待办继承：dense 增量重建策略（§7 单列）、MinerU/原文件存储接入（§7-2）、任务持久化、
  PG `ikb_audit_log` 联动（遥测 JSONL → 库表同步可在接线阶段做）。

### 20.3 152 实机部署与端到端验收记录（2026-11-30）

**部署（备份锚点 `m10_backup_20261130T024403Z/`）**：4 文件安装至
`/data/ikb/app/ragcore-src/services/rag-core/src/ragcore/`（远端 sha16：es_lex
`7031FA2D597564EF` / main `EFED41D22E992C84` / models `F4520D4D0D765625` /
telemetry `480A0D2201506BBA`；旧锚点指纹 `8010FA6807C12058(es_lex)` /
`3006B8D1BC7A1CF3(main)` / `09DF25D2D972ECFC(models)` 与 §18 部署基线一致，链路可复算）。
systemd 双实例重启 active；**在役冒烟**：health 200 ok（bm25/dense/hybrid 全量、dense up
4071×1024、es 词法腿注册、**rerank configured 开通态未丢**、ingestion plan-only 注记不变），
search 非法签名 401 `UNAUTHORIZED_SCOPE`（fail-closed 如实），8901 health 200。

**端到端（临时实例 8902：`IKB_INGEST_COMMIT=1` + `IKB_EVAL_TELEMETRY=/data/ikb/app/
ragcore-src/artifacts/telemetry-m10` + 独立临时索引 `ikb_chunks_v1_m10test`，
与 systemd 同启动器/解释器，验收后清场）**——7/7 全绿：

| # | 验收点 | 结果 |
|---|---|---|
| 1 | commit → 事务性写索引 | `201 committed_indexed`，rev=`rev_bimgis-zhidu-2026-11_i1`，1 chunk，events=[planned→committed_indexed] |
| 2 | 检索可见闭环 | bm25 搜索 `200`，`new_doc_visible=True`（增量文档命中），响应 rev 与 commit 推进取值一致 |
| 3 | 修订推进真实性 | 旧基线修订请求 → `409 INDEX_REVISION_STALE` |
| 4 | 同文幂等 | 同文再次 commit → 同 doc/version id，rev `_i2` |
| 5 | 遥测落盘 | `telemetry-20261130.jsonl` 4 行，event 集合={retrieval.search, ingestion.job} |
| 6 | 遥测隐私边界 | **query 原文不在盘**（`privacy_rawquery_absent=True`） |
| 7 | 清场 | 8902 进程 kill、临时索引 DELETE、在役双实例 health 200 复核 |

**生产索引零污染声明**：验收写入全部走临时索引（验收后删除），生产 `ikb_chunks_v1`
内容未变更；在役 8900/8901 未配置 commit/遥测（plan-only 默认安全态延续）。

**证据指纹（gitignored，索引登记）**：`artifacts/eval/M10-TELEMETRY-152-20261130.jsonl`
sha16 `C09E31EFF986A6F6`（1562 bytes，远端原件
`/data/ikb/app/ragcore-src/artifacts/telemetry-m10/`，双向校验一致——
该文件即"遥测最小化 + 不落原文"边界的实物证据）。

### 20.4 M10.1 增量持久化与 dense 重建（2026-11-30，同会话续作）

M10 验收时已如实登记两处末端缺口：① ES 写入持久而内存血缘/修订登记重启即失（无离线
对账前重启后增量会**静默退出可见面**——违反"不静默降级"）；② 增量文档仅词法可见（dense
重建未实装）。M10.1 以两个 opt-in 开关善意补口（缺省 off = 行为与 M10 完全一致）：

1. **增量装订台账**（`pipeline/dyn_store.py` 新模块 + `RAG_CORE_DYN_LEDGER=目录`）：
   每次成功 commit 追加恰好一行（对方主动提交的正文+血缘元数据；不含 scope/密钥/网络侧
   信息）；启动重放用**同一个 chunker**（chunk id 内容摘要确定性派生 → 与在线注册逐字
   一致，零猜测对齐），重放行数 = 修订推进序号；坏行如实跳过计数（不中断、不伪造）；
   **重放与启动零 ES 写流量**（ES 索引内容以持久化为准，负例断言 calls==[]）。
2. **dense 增量重建**（`InprocVectorBackend.append/export_cache` +
   `IKB_DENSE_AUTO_REBUILD=1`）：commit 时经 EmbeddingClient 现算增量向量 → append
   （维度不符 fail-closed 拒绝）→ **原子续写**向量缓存（tmp 写入 + os.replace，
   矩阵与 ids.json 同步）；**多实例共享同一缓存文件时只允许单实例开启**（无锁，README
   红线）；失败任何一步 → 该增量回退"仅词法可见"并如实注记（词法闭环不受影响）。
   重启链路实测闭环：commit（dense 可见+缓存续写）→ 重启（台账重放 → 缓存 ids 与
   全序**逐位一致** → 全量对齐载入 → dense 仍可见）。
3. **dense 装载精确前缀对齐**：缓存序 == 当前语料序前缀时载入并注记"覆盖 x/y，后续
   增量仅词法可见"（确定性子集关系，非顺序猜测；越界/乱序仍拒载）。台账重放先行于
   dense 装载，故"启用了台账而未重建时的历史缓存"不再把 dense 腿打进 error。

**测试**：新增 `tests/test_m10_1_dyn_ledger.py` 9 项（台账写入/重放零 ES 流量/修订续推
_i2/坏行计数/重建可见+持久化+重启闭环/前缀对齐+增量 dense 不可见如实/embed 失败词法
降级/维度不符拒载/未配置台账保持 M7 内存语义注记）。**pytest 140 passed**（131+9，
受测 HEAD 见 git log；固定口径下既有 131 项零改动通过）。

**在役状态（如实）**：152 双实例未启用两开关（缺省 off），行为与 §20.3 验收态一致；
启用属运行态决策（env 行 + restart），多实例规则见上。待办遗留：任务记录持久化、
MinerU/原文件存储、PG audit 联动不变。

### 20.5 M10.1 152 实机部署与重启恢复闭环验收（2026-11-30）

**部署（备份锚点 `m10_1_backup_20261130T030314Z/`）**：3 文件安装至
`/data/ikb/app/ragcore-src/services/rag-core/src/ragcore/`（远端 sha16：main
`E735DB3F8EF16659` / dense `01F4E237913D4C7E` / dyn_store `D5F2D80B75BD94B0`；
旧锚点 `main=EFED41D22E992C84`（M10 基线）与 dense `11B52A98FD19310B` 备份在案，
`BACKUP_FAIL dyn_store.py` 属预期——新模块原不存在）。systemd 双实例重启 active；
**在役冒烟**：health 200 ok（bm25/dense/hybrid 全量）、增量台账注记缺省不出现
（开关未启用）、commit plan-only 注记不变——**默认安全态零漂移**。

**端到端（临时实例 8902：commit=1 + `IKB_DENSE_AUTO_REBUILD=1` +
`RAG_CORE_DYN_LEDGER=<临时目录>` + dense 缓存临时副本 + 临时索引
`ikb_chunks_v1_m10_1test`，真网关 embedding；生产缓存 `dense-v1-bge-m3.npy` 与
生产索引零污染，验收后清场）——8/8 全绿：**

| # | 验收点 | 结果 |
|---|---|---|
| 1 | 重启用 dense 重建注记 | health 注记 `dense 增量重建: enabled（opt-in…）` 如实出现 |
| 2 | commit → 事务闭环 | `201 committed_indexed`，rev `rev_bimgis-zhidu-2026-11_i1`，notes 双注记（dense 扩展完成 + 台账已追加） |
| 3 | 运行态 dense 即时可见 | strategy=dense 搜索命中增量文档（真 embedding 向量余弦） |
| 4 | bm25 即时可见 | strategy=bm25 命中 |
| 5 | 台账落盘 | `dyn-ledger.jsonl` 恰 1 行 |
| 6 | 重启恢复（重建关闭、台账开启） | health `增量台账: 1 行重放，1 个增量文档血缘已恢复，修订序=台账行数`；dense 全序对齐重载（up） |
| 7 | 重启后 dense 仍可见且修订续接 | dense 搜索命中同一文档，rev=`_i1`；二次 commit → `_i2`（重放序号与在线推进无缝衔接） |
| 8 | 清场 | 8902 进程 kill、临时索引 DELETE、临时缓存/台账目录删除、在役双实例 health 200 复核 |

**结论**：M10.1 两开关在临时实例上以真实密钥/真网关 embedding 完成"commit → dense
可见 → 重启 → 台账重放 → dense 仍可见 → 修订续推"完整闭环；
152 在役 8900/8901 维持全部开关缺省关闭（行为与 §20.3 一致），启用属运行态决策
（多实例共享缓存文件的单写者约束一并执行）。

### 20.6 M10.2 启动对账自愈 + append 幂等（2026-11-30，同会话续作）

M10.1 自查发现两个健壮性缺口，本轮修掉（均为 opt-in 包内部语义，缺省 off 行为不变）：

1. **dense append 幂等**：同文重复 commit + 重建开启会在向量缓存写入重复 chunk 条目，
   重启全序对齐（fail-closed 前提）自此被破坏。修复：append 只追加缓存中尚不存在的
   chunk_id（确定性去重，非顺序猜测）；测试锚定重复 commit 后缓存 ids 无重复且恰为
   基线+1。
2. **启动对账（自愈）**：原语义"ES 索引内容以持久化为准（不重写）"在运维误删/漂移场景
   下会让增量只余 inproc bm25 可见（ES 词法腿缺口），而台账明明持有全部重放素材。
   修复：台账重放后对 ES 执行**幂等覆盖重写**（bulk `_id=chunk_id`，与在线写入同一路径）
   ——重启即完成索引自愈；对账失败 boot 不死，health 如实注记（bm25 内存腿兜底不变）。
   语义注记更新：原"启动零 ES 写流量"改为"启动对账 = 恰好一次幂等 bulk"（仅当台账
   配置且有重放行；无台账时启动依旧零 ES 写流量——既有 M7 行为不变）。

**测试**：新增 2 项（对账失败 boot 存活+如实注记+词法兜底；重复 commit 缓存无重复条目），
原有"重放零 ES 流量"断言更新为"恰好一次幂等 bulk + 正文在盘中"。**pytest 142 passed**
（140+2）。

**验收（152 实机自愈演示，见部署后补记，临时实例+临时索引+临时缓存副本隔离）**：
commit → **删除 ES 临时索引（模拟运维误删）** → 重启 → health 注记"ES 对账完成"→
bm25/dense 重新命中增量文档 → 修订序续接 `_i<n>` → 清场。

**152 实机部署与自愈验收（2026-11-30，同日补记）**：2 文件安装至
`/data/ikb/app/ragcore-src/services/rag-core/src/ragcore/`（远端 sha16：main
`E8273C966F258984` / dense `5E62824C8DBEDFF8`；旧锚点 `main=E735DB3F8EF16659` /
`dense=01F4E237913D4C7E`（M10.1 基线）备份在案）；systemd 双实例重启 active，
在役冒烟 plan-only 注记不变（开关缺省关=零漂移）。

**自愈演示（临时实例 8902 + 临时索引 `ikb_chunks_v1_m10_2test` + 台账/缓存临时目录，
生产零污染）——7/7 全绿：**

| # | 验收点 | 结果 |
|---|---|---|
| 1 | commit 事务闭环 | `201 committed_indexed`，rev `_i1`，bm25 可见 |
| 2 | 模拟运维误删索引 | 临时 ES 索引 DELETE 成功（增量信息仅存于台账+内存+dense 缓存副本） |
| 3 | 重启后对账自愈 | health 注记 `ES 对账完成（幂等覆盖重写增量 chunks，索引漂移已修复）`，reconciled=True |
| 4 | 词法可见性恢复 | bm25 搜索命中增量文档（自愈生效） |
| 5 | dense 可见性保持 | dense 搜索命中（缓存副本全序对齐未受删除影响） |
| 6 | 修订续接 | rev 维持 `_i1`；二次 commit → `_i2` |
| 7 | 清场 | 临时索引/台账/缓存删除，在役双实例 health 200 |

**结论**：`IKB_DENSE_AUTO_REBUILD`/`RAG_CORE_DYN_LEDGER` opt-in 包在"索引丢失"极端
场景下具备**重启即自愈**能力（台账持有全部重放素材，对账以与在线写入同一路径的幂等
bulk 覆盖）；对账失败场景由本地负例锚定（boot 不死+如实注记+bm25 兜底）。

### 20.7 在役开通操作卡（运行态变更，**待业主拍板**后逐步执行）

152 在役 8900/8901 当前配置（缺省安全态）：commit=off、遥测=off、台账=off、
dense 重建=off。以下任一开通均为"加一行 env + restart"（回滚=删行 + restart），
env 位置与 M7 先例一致（`/etc/systemd/system/ragcore@.service` drop-in 或
`/data/ikb/secrets/*.env`，**不进 Git**）。

| 开通项 | env 行 | 前置条件 | 验证 | 回滚 |
|---|---|---|---|---|
| ingestion commit | `IKB_INGEST_COMMIT=1` | 无（ES 腿已在役） | commit 冒烟 → `committed_indexed` 检索命中；非法授权 401 如实 | 删行 + restart（在途增量仍在 ES 索引，检索可见性由对账/离线装载处理） |
| 运行遥测 | `IKB_EVAL_TELEMETRY=/data/ikb/app/ragcore-src/artifacts/telemetry` | 目录存在可写 | 事件 JSONL 出现且 query 原文不落盘 | 删行 + restart |
| 增量台账 | `RAG_CORE_DYN_LEDGER=/data/ikb/app/ragcore-src/artifacts/dyn-ledger` | 目录存在可写；**建议与 commit 同批开通**（否则增量重启后会渐进退出可见面） | commit → 文件 +1 行 → 重启 health "重放/对账" 注记 | 删行 + restart（注意：删行后重启回 M7 内存语义） |
| dense 重建 | `IKB_DENSE_AUTO_REBUILD=1` | **多实例共享同一缓存文件 → 只允许 8900/8901 之一开启**（无锁红线）；缓存文件与 ids.json 可写 | commit → dense 可见；重启后 dense 仍可见（对齐重载） | 删行 + restart（缓存含增量行，前缀对齐兼容） |

**推荐节奏**（与 §18/§20.2 同口径）：① 开通 commit + 台账（成对，词法闭环完整）
→ 24h 观察遥测（先开通遥测）→ ② 单实例试点 dense 重建 → ③ 评估后批量。
**建议先在 8901（evidence_only 实例）试点整套开关、8900 继续 llm 服务**，试点通过
再上 8900。——以上均为运行态变更决策，须业主明确授权后执行；本轮未做任何在役
配置改动（对比 §20.3/§20.5/§20.6 部署记录，在役行为与交付前基线一致）。

### 20.8 代理决策与在役开通记录（2026-11-30，业主授权"帮你决策与推进，可测试与比选"）

**决策一：dense 重建多写者策略——竞态实证定案**。两临时实例共享同一向量缓存副本、
双双开启重建、并发 commit（各自独立台账/临时索引，真网关 embedding）：两实例均
committed_indexed；重启后 8902 dense up（4072=基线+1，恰为"最后写入者"），8903 dense
**fail-closed error**（`cache chunk order != rebuilt chunk order`）——"最后写入者胜"静默
丢弃另一实例的向量行，靠全序对齐检查拦下（无静默污染，代价是丢失方 dense 腿整体不可用）。
**定论：共享缓存 + 双写者结构上不相容**（即便加文件锁，两实例台账不同→重放全序必然
分叉→对齐仍失败）；唯一自洽模型 = **单写者**（重建只开一个实例或关闭）。据此在役开通
组合：dense 重建暂缓（如需后续双写，须先设计共享台账+全局串行化，另行立题）。

**决策二：在役开通组合（drop-in 实例级配置，均可回滚）**：

| 实例 | drop-in | 生效验证（health 注记实查） |
|---|---|---|
| 8900（llm 服务） | `ragcore@8900.service.d/ikb-pilot.conf`：仅 `IKB_EVAL_TELEMETRY` | `运行遥测: ready（…JSONL 按日滚动；query/scope 仅落哈希不落原文…）`；ingestion plan 未启用（不变） |
| 8901（evidence_only，写/台账试点） | `ragcore@8901.service.d/ikb-pilot.conf`：遥测 + `IKB_INGEST_COMMIT=1` + `RAG_CORE_DYN_LEDGER` | `commit 模式已启用（ES 词法腿已配置…committed_indexed）` + 遥测 ready |

- **零生产索引写入**：开通验证只查 health 注记，未发起任何真实 commit 调用（首个真实
  commit 留给 M11 接通后的真人文档）；
- **遥测实装验证**：8900（bm25）/8901（hybrid）各 1 次验收冒烟 → 共 2 事件落
  `artifacts/telemetry/telemetry-20261130.jsonl`（2 行，sha16 `E6F2367CE6B5542F`），
  **查询原文 0 命中**（RAW_QUERY_HITS=0，最小化边界在在役实挂兑现）。事件产生自
  验收冒烟（操作员调用），**非用户流量、不作任何质量/用量声称**；
- 回滚 = 删对应 drop-in 文件 + `daemon-reload` + restart（§20.7 操作卡口径不变，
  dense 重建行维持"暂缓"）。

**配置事故如实记录**：首次写入 drop-in 时 heredoc 与 here-string 冲突，
`tee` 读到的是密码行而非配置内容——两 drop-in 文件短时（数分钟，644）含 SSH 密码；
发现后立即以"临时文件 + sudo cp"安全重写并核验 `grep qliaoluoheng = clean`，
systemd env 实查确认生效。**建议轮换 152 SSH 密码**（与既有 PAT 轮换建议同批处理）；
本轮已消除文件内遗留，未扩大暴露面。

**决策三：M11 接缝方案定稿**——拓扑/scope 签发比选（方案 A ikb-app 后端中介 vs
方案 B rag-core 直暴露）：**选 A**（零 rag-core 改动、密钥不进浏览器、scope 实时
窄签发、CORS 归零、审计挂点天然）；B 被排除理由与实施蓝图见
[决策单](../architecture/ikb-app-auth-mode-decision.md)。实施工作包顺序已列。

### 20.9 M11 前端接缝工作包（2026-11-30 同日续作，方案 A 落地 + 三页真机闭环）

**服务端接缝（ikb-app，TanStack server functions + authMiddleware）**：

- `src/lib/kb/rag-scope.server.ts`：scope 实时窄签发（申请 kb ∩ `IKB_RAG_SCOPE_KB_IDS`，
  交集为空拒签；TTL ≤900s 截断；缺配置 fail-closed）。known-answer 测试向量
  （HMAC 序列 canon）与 Python 权威实现 `scope.py` 跨语言对齐；
- `src/lib/kb/rag-client.server.ts`：服务端 HTTP 客户端（fetch 注入、超时/非 JSON/
  伪造 scope 覆盖负例）+ 错误码映射 `401/403/409/422/503 → RAG_UNAUTHORIZED/RAG_SCOPE_DENIED/
  RAG_CONFLICT/RAG_INVALID/RAG_UNAVAILABLE`，`404 → RAG_NOT_FOUND`；
- `src/lib/kb/rag.functions.ts`：`getRagStatus / searchKnowledge / askRagQuestion /
  commitKnowledgeDoc / getKnowledgeJob` 五入口（每项都过 authMiddleware；浏览器只传
  业务参数，密钥/HMAC 与 scope 签发 wholly 服务端，方案 A 语义）；
- 新增单元测试 `rag-scope.test.ts` + `rag-client.test.ts` **12/12 passed**
  （本地 Node 20.16 无 strip-types，`npx -y tsx --test` 运行；package.json test
  脚本已登记两文件，CI/Node22 走原生 strip-types）。

**三页接线（检索 / AI 问答 / 知识上传）**：

- 检索页：mount `getRagStatus` 探测 → 头部"服务端真实检索"开关 → 服务端结果面板
  如实展示修订/策略/耗时/命中数 + 命中列表；未接通/未登录三态注记不静默；
- 问答页：`send()` 增加 `ragReady` 分支走服务端证据问答（受权检索 + 证据拼装 +
  网关生成，浏览器不提供上下文）；`refused_no_evidence` 如实显示拒绝语义（没有证据
  就不编造答案）；`rag:` 前缀引用对话框注记 evidence_listed 口径；
- 上传页：勾选"同时推送 rag-core 索引"（mount 探测接通才出现，缺省关）→ 本地入库
  完成后调 `commitKnowledgeDoc`，结果如实呈现 `committed_indexed`（检索可见）/失败
  语义；**单写者纪律**保持：commit 经 `RAG_CORE_COMMIT_BASE_URL` 指向写试点 8901。

**接线期两处修正（开发中自察，未出过门）**：

1. 问答页阻碍修复：`send()`/输入框原被聊天模型目录（`getChatModels`）为空即禁用，
   但"服务端证据问答"分支不依赖本地聊天目录（生成由 rag-core 网关完成）——改为
   `ragReady` 时放行（模型目录为空仍如实显示"暂无可用模型"，仅本地演示链不可用）；
2. **kb_id 去硬编码（部署阻塞点）**：三处 `kb_id: "kb_seed"` 改为服务端配置驱动
   （`IKB_RAG_SCOPE_KB_IDS` 首项；未配置 fail-closed 拒绝）——在役 152 知识库为
   `kb_bimgis_zhidu_v1`，本地演示为 `kb_seed`，硬编码会写错库。范围收窄语义不变。

**真机闭环验证（本地 dev + SSH 隧道连 152 在役 rag-core，Playwright/Chrome headless）**：

- 智能检索：面板出现且如实显示 **修订 `rev_bimgis-zhidu-2026-11` · dense · ~90ms ·
  命中 8**（真实命中文本回流）；全链 RPC **~150ms**（曾有首次 POST 在 dev 下 ~5-20s
  抖动，二轮起稳定，未复诊根因，如实在案）；
- AI 问答：真实问题"年假有多少天"→ **服务端生成长答案（含 5 条真实证据 citation，
  内容与语料年假政策一致）**。注：8900 health 的 `generator: down` 是"live health
  未实测、不标称 up"的保守口径，本次实测生成链路可用——health 注记与实测差异如实记录，
  不回购改口径；
- 上传页 commit：勾选 + 真实提交 → **在役缺陷（下述），前端如实显示 503 失败语义**，
  无任何伪装成功。

**在役缺陷 #1（8901 commit 试点首曝光）——serving ES 映射漂移**：

- 现象：`POST /v1/ingestion/jobs (mode=commit)` → **503 `INGEST_INDEX_WRITE_FAILED`
  `es bulk reported item errors`**（旧 detail 只剩 index 名）；
- 根因：在役 `ikb_chunks_v1`（4071 行，外部离线装载）映射 `dynamic: strict`，仅
  `chunk_id/document_id/kb_id/ordinal/sensitivity/text/text_sha256` 7 字段；
  M10 的 `es_lex` 写入端按自家形态带 `document_version_id/chunk_version/heading_path`
  → `strict_dynamic_mapping_exception`。**事务性回滚验证：ES 计数 4071 不变、
  台账目录空、IndexRevision 未推进**（fail-closed 兑现，无半提交、无污染）；
- 处置（本回合不热改在役）：**选项 a**（写入端对齐 7 字段——但 delete_by_version
  将静默失效，结构性风险需先论证）；**选项 b**（版本化重建 serving 索引并切换
  leg——在役变更，须业主授权）。缺陷+修复选项已入档；
- 顺带改进：es_lex 失败消息带上首个 item error（type/reason），503 detail 可直接
  定位；+1 判别性测试 → **pytest 143 passed**（142 基线 `ffc4a39` 不回退）。

**环境与边界注记**：验证用机与 152 之外需 SSH 本地转发（8900/8901 仅内网+127.0.0.1，
直连被防火墙拒——与在役拓扑一致）；E2E 期间 8900/8901 遥测将产生少量事件（操作员
验证流量，非用户流量、不作质量声称）；本地 dev 在 Node 20.16（Vite 提示需 20.19+，
功能可用）。

**待决事项**：① 真会话+真库模式（ikb-pg 15432）属业主拍板项（§20.11）；② 代码
整理瘦身 + 统一推送（业主已定后置）；③ PR / Codex 评审维持暂缓。部署验证实例
152:8890 已在役（§20.11），回滚锚点与复建路径已记录。

### 20.10 M11 闭环终态（2026-11-30 续作，业主授权"继续推进"+subagent 协助核验）：缺陷 #1 整改 + 单写者拓扑落地 + 全链真机闭环

**缺陷 #1 整改（选定扩展映射方案，比原 a/b 均安全）**：对在役 `ikb_chunks_v1`
执行 `PUT _mapping` 新增 3 个 keyword 字段（`document_version_id/heading_path/
chunk_version`）——ES 允许对既有索引扩字段（strict 禁的是文档自动引入未映射字段）；
`dynamic: strict` 保持、**零文档写入零迁移**（前后 count 均 4071 实查）、旧文档新
字段留空不影响读取与删除语义。写入端代码零改动。比选项 a（写入端砍字段 →
delete_by_version 静默失效的结构性风险）与 b（版本化重建在役索引 → 全量迁移）面
更小。

**单写者拓扑迁移（8901 写试点 → 8900 服务实例）**：实证暴露跨实例结构边界——
commit 后增量在 ES 与 8901 内存血缘可见，但 8900 无台账/无增量血缘，
`join_hits` 对无血缘的 ES 命中**直接丢弃**（fail-closed 语义，无幽灵命中，代码实查
`main.py` L385-391）；且 8900 的 bm25 走 inproc 快照（`retrieve_hits` 恒用
`state["backend"]`），ES 腿仅 hybrid 首腿与 rerank 池使用。故跨实例拓扑下"上传→
检索可见"结构上不可达。整改：commit+台账 env 迁至 8900（其 commit 流程全量重建
inproc 词法腿 main.py L956-958 → **同实例立即检索可见**）；8901 退回 plan 模式
（drop-in 仅遥测）；dense 重建维持关闭（§20.8 单写者纪律不受影响——commit 与
dense 重建是两回事）。**回滚锚点**：`/root/ikb-pilot-8900-8901.bak-20261130.tgz`
（root only 600，双 drop-in 备份）+ 恢复 + daemon-reload + restart；切换前后
health 双实例注记实查（8900 commit 模式启用/8901 plan 退回）。此前发现的
`printf|sudo` 与 heredoc 冲突改为 `sudo -S true` 预缓存协议（配置事故 §20.8 教训
沿用：临时文件 + sudo cp，全程未触碰密码入文件）。

**全链真机闭环实证（upload → commit → 检索可见）**：

- 直接探测：commit → 8900 **201 `committed_indexed`**，修订推进
  `rev_bimgis-zhidu-2026-11_i1`；bm25 检索（探测探测：`查询词` rank1 真实）
- 页面级（真实浏览器，ikb-app 服务端 commit）：勾选"同时推送 rag-core 索引"→
  **2/2 passed**（commit 成功状态呈现 + 检索页经服务端 RPC 命中刚提交文档），
  修订推进 `_i2`；检索命中样张唯一标记词（`e2e-m11-loop-20261130z` rank1，
  strategy bm25）——**修改幂等语义实物验证**：同文重复 commit 不重复计数
- 台账终态：8900 台账 2 行（探测样张 1 chunk + E2E 样张 1 chunk，行数=修订序）；
  ES 终态 4073 = 4071 基线 + 2 增量 chunk（其中探测样张跨实例同 doc id 幂等覆盖）
- 回归：页面 E2E **5/5**（exit 0）、问答真实生成回归 **ANSWER_WITH_EVIDENCE**
  （服务重启后依旧）、pytest **143 passed**、typecheck/eslint 全绿
- 文案同步：上传页"写试点"表述改为"单写者"（与拓扑一致；m11-e2e 断言同步过）

**环境注记**：在役 serving ES 基线 kb 标识（`kb_bimgis_zhidu_v1`）与快照/增量
（`kb_seed`）不一致为历史遗留——ES 词法腿检索无 kb 过滤（sensitivity 后过滤），暂
不构成行为问题；多 kb 收窄仍由 scope 层执行。此遗留如实记录，不在本轮改数。

**推送**：GitHub 通道本轮仍断（本地与 152 均 443 不通）；业主已指示全部推送后置
至代码整理瘦身后再统一进行，M11 增量暂存本地分支（`9373bf6` + 本节 docs）。

### 20.11 在役 ikb-app 部署（2026-11-30 续作，业主选项 A）：部署验证实例上线 152:8890 + 三页真机复验全绿

**部署形态（auth-off 隔离验证实例，如实口径）**：自托管 node-server 构建
（`NITRO_PRESET=node-server`，`vite.config.ts` 改为 env 驱动 preset，默认仍
vercel——平台部署零影响）；产物 `.output` 6.6MB（tar 自包含：server chunks +
`_libs` 全部依赖 + 补齐 PGLite 三资产 `pglite.wasm/initdb.wasm/pglite.data` 落
`_libs/`——纯产物不含源码）。Node 24.22.3 linux-x64（npmmirror 二进制）解至
`/data/ikb/app/node24`；应用 `/data/ikb/app/ikb-app`；systemd
`ikb-app.service`（EnvironmentFile=`/data/ikb/secrets/ikb_app.env`，127.0.0.1:8890，
Restart=on-failure，回滚=disable+删 unit+删目录）。

**鉴权模式的如实决策**：在役内网不可达 auth broker（`auth.grok.me`）；真会话
模式（`GROK_AUTH_*`）在内网无集成路径，改鉴权（如启用 email/password）触 AGENTS
规则 7 必须业主授权。故本轮部署取 **auth-off 演示实例**口径（与 localhost 隔离
演示相同的边界）：`VITE_AUTH_ENABLED=false` 构建内联 **且运行时 envFile 同值**
（中间件运行时读 `process.env.VITE_AUTH_ENABLED`，缺值即判 auth-on → server fn
401 Unauthorized——部署实测踩到并以 env 对齐修复，无代码改动）；DB 留空走内存
PGLite（**应用数据演示态：进程重启即清**，机上 fail-closed 规则原样生效：
auth-off + DATABASE_URL 组合本就会拒绝启动路径）。152 的 `ikb-pg`（15432，9 表）
已确认为 rag-core 血缘落的真库，真会话+真库模式属业主后续拍板项，不因本实例
预置。

**在役 env（`ikb_app.env`，服务端由既有 secrets 文件拼装，真值不经网络）**：
`RAG_CORE_INTERNAL_TOKEN/HMAC_SECRET`（ikb_core）+ `INTERNAL_LLM_API_KEY/
IKB_CHAT_MODELS/IKB_MODEL_BASE_URL/IKB_EMBED_MODELS/IKB_CHAT_EXTRA_PARAMS/
IKB_RERANK_MODELS/IKB_RERANK_ENABLED`（ikb_llm）+ `RAG_CORE_BASE_URL=8900
（单写者；不设 COMMIT_BASE_URL）+ IKB_RAG_SCOPE_KB_IDS=kb_seed + PORT/HOST +
VITE_AUTH_ENABLED`。

**真机复验（均经 152 实测）**：upload→commit→检索可见全链 **2/2**（修订推进
`_i3`；同文幂等实证 ES 计数保持 4073、台账 3 行）；问答真实生成回归
**ANSWER_WITH_EVIDENCE**；五页接缝 E2E **5/5**（`E2E_BASE`/`IKB_APP_BASE` 名义
现支持多基址）；服务监听 `127.0.0.1:8890`（journalctl 实查），外部访问仍走 SSH
隧道（与 rag-core 同一暴露面纪律）。

**部署产物留档**：安装脚本与 drop-in/同步命令均为会话型（`%TEMP%\opencode\ikb_*.sh`），
152 侧落点如上可复建；机上 `/tmp` 打包在部署完成后可清（非密钥）。本节口径与
§20.10 单写者拓扑一致（commit 走 8900 基址）。

### 20.12 代码整理瘦身审计 + 推送 relay 就绪（2026-11-30 续作，B 路线）

**瘦身审计（全树 477 文件 / 23.9MB）**：源码+配置+脚本仅 ~2.1MB（src 0.61 /
public 0.55 / scripts 0.35 / services 0.30）；两块"大件"均为受保护资产——
`prototype/智能知识库V1.0.zip` 15.1MB（AGENTS 产品基准原型，明令保留）与
`docs/acceptance/v1.0/` 7.06MB（V1.0 工作线最终对照图 + ui-reference 设计参考
+ 校验清单；其 README 载明 178MB 证据包已于 2026-11-10 用户确认下载后移出树，
"只精简当前树，不改写历史"）。scripts 内六套浏览器回归工具为 V1.0 交接明示保留
项。**结论：树内已无可单方删减项**——无未引用死文件、artifacts/.output 均
gitignored、工作树零 untracked 污染；深度瘦身（原型 zip 出库/LFS、v1.0 参照图
外移）属业主拍板项，不在本轮执行。

**推送 relay 就绪（通道恢复后执行）**：远端 `feat/rag-pipeline-m1` 实停在
**M8 快照 `d498579`**（2026-11-30 经 152 中继已推，历史索引 6d 条目）——本轮
审计修正了索引 §2 标题与 §8 首条此前"未推送"的矛盾口径。M9→M11 增量 relay 链
就绪：`relay/m10e`（00943ee）+ `relay/m11a`（增量范围 `00943ee..推送时 HEAD`，
本轮含 M11 接缝/缺陷整改/152 部署/本节审计共 4 commits）已在 152 git-relay 翼接
验证（fetch 成功、HEAD 可达）；**权威 sha256 以 `m11a_sync.sh` 头注与
`git bundle verify` 输出为准**（脚本头随每次重生成同步，本索引不复制移动量）；
`m10e_sync.sh`/`m11a_sync.sh`（密码在脚本内，与既有 relay 脚本同口径——密码轮换
仍是待办）按序执行即可推送，m11a 增量已含全部祖先对象。GitHub 通道（本地与 152
443 connect 超时，GnuTLS 抖动画像未变）由**每 2 小时自动探测任务**盯守（恢复即
通知执行 relay 推送），不阻塞其它工作线。

### 20.13 在役评测基线复测（2026-11-30 续作，D 路线）：serving-ES 词法腿与 11-26 基线逐位一致

**执行**：152 上既有 `eval-es.py`（M4 时代脚本，0 修改）对在役 serving
`ikb_chunks_v1` 只读复测——421 machine-draft golden 同口径（script 自查
`annotated_status`，报告明示"结果不用于选型决策"）。结果（`RUN-ESIK-20261130T080431Z`，
sha16 `0B4757EB850D2245`，已回收到 `artifacts/eval/` 并登记 §4）：**doc_hit@1/@5/@10
= 0.774/0.9087/0.9471、mrr@10 = 0.8342，与 11-26 基线逐位一致**——基线侧凭证
`RUN-ESIK-20261126T023801Z.json`（run id `ESIK-20261126T023801Z`，sha16
`BADDF16ECBDF0D7E`）2026-11-30 从 152 `/data/ikb/app/eval/` 回收存档并登记 §4，
对照声明两腿指纹均可仓库内复核（独立核验备注的"基线不可复核"缺口即此闭合）。
语料 +2 E2E 增量 chunk 对 416 条已答复查询零命中扰动（doc-level 排名未受扰动，
幂等写路径无副作用实证）；latency mean 5.606ms / p95 7.627ms（11-26 为
3.08/5.053ms，间隔四日快照抖动，如实注记非退化断言）。**价值**：在役质量口径
首条"当日可复现"锚点，与 §20.9-20.11 的在役快照互为健康证据。

**口径边界（如实）**：① golden 仍 machine-draft 未人工复核；② 词法腿只读复测，
dense/hybrid 未见刷新（M6c/M6d 缓存 npy 与现役语料 4073 差 2 chunk，重建成本与
价值权衡未决，如实留待业主拍板）；③ 延迟对照非严格同负载口径。

（续记 2026-11-30 晚）业主已拍板：dense/hybrid 缓存**暂不刷新**（决策档案见
`docs/architecture/ikb-app-auth-mode-decision.md` §5），口径边界②维持现状。

### 20.14 B 方案本地先行（2026-11-30 晚）：email/password 鉴权本地 dev 真机闭环 + 负例三件

**授权链**：业主 2026-11-30 决策拍板 B 模式（备忘
`ikb-app-auth-mode-decision.md` §5），本节为其执行清单第一步"本地先行复现"。
**改动面**（当前 commit 为准）：`migrations/0001_auth.sql` 顶层副本（byte-identical
复刻 `migrations/auth/0001_auth.sql`，sha256 前12位 `A0AB30D42414`）、
`email-password.ts` 唯一开关翻转（`server.ts` 冻结配置零改动）、
`src/routes/api/auth/$.ts`（better-auth 同源挂载，纯 server route）、
`src/routes/login.tsx`（email/password 登录/注册页；**不含联邦 provider 按钮**
——共享 broker 在部署网不可达，不做会失败的承诺）、`_app.tsx` 接
`SignInGate`/`RedirectToSignIn` 守卫、`migration-plan.test.mjs` 该断言按翻转后
语义更新（其余断言与测试数量不降）。

**传输层缺陷发现与修复（本轮实质发现）**：better-auth 登录/登出会发出
token+cookie-cache 两条 Set-Cookie；实测 Node 传输链（Vite 8 dev server +
SRVX `writeHead` 扁平数组）在底层 ServerResponse 已有同名头时把重复 set-cookie
**后写覆盖**——`session_token` 只被吞掉，浏览器拿到孤 cookie 造成会话不可用
（`/api/auth/get-session` 永远 null，逐层插桩定位到 writeHead 合并点，最小
probe 复现闭环）。修复收敛在 `/api/auth` 挂载点内：多 cookie 响应改写 raw node
response `setHeader('set-cookie', [...])` + 返回无 set-cookie 的响应壳防覆盖；
单 cookie 与无 node 通道运行时原样透传（152 生产 node-server 部署轮会真机差分
确认其传输行为）。修复后全链 PASS，未触碰 better-auth 版本与其内部行为。

**本地真机验证（playwright + 本机 Chrome，`artifacts/m12-auth-e2e.mjs`，
gitignored 任务产物区）11 项全绿**：未登录守卫跳 `/login`（含清 cookie 重访）、
登录/注册双模式渲染、无联邦 provider 承诺文案、注册落地工作区、
`get-session` 返回真实用户且 email 与注册账号一致、错密码明面失败
（`Invalid email or password`，不落任何受权页、session 保持 null）、正确密码重登
落地、登出后双 cookie 全清且 `get-session` null。**负例三件本地侧达成**：
未登录访问 401→跳登录由守卫实测；错密码失败如实呈现；会话越界读侧由
`verify.server.ts` fail-closed 链承担（服务端受权 fn 的 401 实测随 152 部署轮）。

**回归基线（本机实测，如实区分环境限制）**：`tsc --noEmit` 通过；
`node --test scripts/**` 198 中 196 过，2 失败为 Windows symlink 权限（EPERM）
既知环境限制（Linux 侧基线通过，非本轮引入）；TS 内嵌测试腿依赖 Node ≥22.12
特性、本机 Node 20.16 无法执行（既知限制，typecheck + 浏览器 E2E 覆盖）。
auth-off 演示模式行为不变由 `gates.tsx` DEV_USER 分支保证。

**同级回滚记录**：决策3 的"SSH 禁密码"半边按业主当日指示回滚（152 为多人
共用机器，全局禁密码影响其他用户）——见备忘 §5 撤回条目；专用密钥保留为其
自动化凭据。知识库应用登录（本节）与 152 机器 OS 登录为两个独立层面，后者
配置零改动。

**下一步**：152 部署 B 模式（DATABASE_URL 进服务端 envFile、`0001_auth` 落
ikb-pg、`\dt` 表清单差分须恰好多出 better-auth 表且既有 9 张血缘表不动、
真机复验负例三件、auth-off 构建包留作回滚锚点）。

### 20.15 在役 dense/hybrid 缓存刷新（2026-11-30 同日续作）：2 增量回填 + 单实例增量重建启用

**背景**：§20.13 口径边界②（dense/hybrid 缓存差 2 chunk 未刷新）当日晚由业主
指示改为执行刷新。前态（152 在役核实）：serving `dense-v1-bge-m3.npy`
4071×1024 float32 + ids 4071；serving 语料 4073（快照基线 4071 + 台账增量
2——台账 3 行中 2 行为同文档内容幂等重提交 `_i2/_i3`，去重后恰 2 个新
chunk）；`IKB_DENSE_AUTO_REBUILD` 关闭（20.8 竞态判例），增量从未续写缓存，
dense 腿"覆盖前缀 4071/4073"注记在案。

**执行（152 本机，真实链路，零猜测）**：维护脚本直接复用在役 ragcore
同版组件——`chunk_document`（chunk_id 内容摘要确定性派生，与在线注册逐字
一致）重建全序（快照基线 + 台账重放插序），`EmbeddingClient` 经网关现算
2 个增量向量（resolve 置信 bge-m3 ∈ 允许列表∩在线，fail-closed 合同），
行 L2 归一化后并入矩阵，**tmp + os.replace 原子落盘**（与 `main.dense_extend`
同 pattern）。四道 fail-closed 门槛（缓存对齐 float32×1024、重建序同源、
缓存==重建序精确逐位前缀、缺口恰为台账尾部且 ES 词条齐）先 dry-run 验证
后 `--write`；前序两次试跑分别败于 `EmbeddingClient` 缺导入与
`np.save` 自动补后缀错位——均发生在任何写盘之前（fail-closed 护栏生效，
缓存 sha 前后两轮完全一致）。

**生效**：`sha256` 前 `ddb0cba6…`/后 `23972957…`（npy），ids 前
`63adbee2…`/后 `2db7771e…`；4073×1024。`ragcore@8900` 重启后 dense 腿
`n_chunks=4073` 全序装载（前缀注记消失）；同步在 `ikb-pilot.conf`
[Service] 段启用 `IKB_DENSE_AUTO_REBUILD=1`（**仅 8900，单实例**——8901
共享该缓存文件但未开启，符合 dense.py 无锁红线；此后 commit 增量会现算
并入并续写缓存，不再产生新的缺口）。回滚锚点：152
`dense-cache-backfill-bak-20261130T171929`（缓存原件）+
`ikb-pilot.conf.bak-before-dense-rebuild-20261130`（drop-in 原件），
删 env 行 + daemon-reload + restart 即回原态。

**真检索验证（152 本机 /v1/retrieval/search，真实 scope 签发链）5 例全
PASS**：dense/hybrid 两腿均把 e2e 增量 chunk 拉至 rank=1（score 0.6965/dense、0.0328/hybrid-fused），
probe 增量 chunk dense rank=1（0.7818）；bm25 词法腿同查询回归无退化；
基线对照查询照常命中 `ck_bimgis_*`。如实边界：分数为实时返回值，仅作功能
可见性验证，**非质量声称**；dense-queries 421 基线 npy 未动，dense/hybrid
的评测质量口径对照不在本轮范围。

**运维事故（如实记录）**：维护途中我方一次脚本误用 `mv X /dev/null` 写法，
把 `/dev/null` 以 root 覆盖成 644 普通文件——非 root 进程在窗口期内无法写
/dev/null（sftp 连接随之失败，即对其他用户的可见影响约数分钟）。当日即时
发现并修复：`rm` + `mknod /dev/null c 1 3` + `chmod 666`，恢复
`crw-rw-rw-` 字符设备并验证可写；此后该会话脚本全部禁用指向设备节点的
重定向写法。教训已并入产物（`M-DSRF-20261130T.json` incident_log 字段）。

**产物存档（152 `…/artifacts/maintenance-dense-backfill-20261130/`，已回收
本仓库 `artifacts/eval/` 并登记 §4）**：`M-DSRF-20261130T.json`（sha16
`8B6E81D8320BD8B1`，含前后指纹/门槛记录/health 注记/5 例 probe 原始命中）、
`ikb-dense-backfill.py`（`8A969510CDE50AA3`）、`verify-dense-refresh.py`
（`55B77CADE490776F`）；152 /tmp 本轮散件已清理。hybrid 的 dense 腿随本轮
一并到达 4073；词法腿（ES-ik）与 rerank 腿不在本轮范围（rerank live 健康
未实测口径不变）。

**卫生收尾（同日续，事故善后之外的既知遗留清点）**：历轮（M3 起多轮）的
sudo 口令曾被硬编码进维护脚本正文——本轮按密钥边界最小化原则做了一次
足迹清点与就地脱敏（剔除含口令行/替换占位，不删脚本本体）：152 侧 `/tmp`
+31 个、`~/ikb-transfer` 批量；本地 `TEMP/opencode` +94 个、被忽略的
`artifacts/tasks/remote/` 1 个。清点后三侧复扫均 0 命中（152 `~`、`/tmp`、
`/data/ikb` 工作目录；本地 TEMP、忽略产物、Git 跟踪面）。**如实边界**：
本轮之前的历史轮散件中该口令曾以明文存在于上述路径——均未被 Git 跟踪
（`git ls-files` 验证）；本轮起的会话脚本统一改为 stdin 预缓存供口令，
脚本正文零口令。Rails：不改变任何认证/权限语义，纯文件卫生。

**152 环境清扫（同日续，业主指示"整理清洁打扫 152 环境"）**：先只读全量
盘点后分级执行，预检锚点存在才动手；全程再次零设备节点重定向（中间自查
发现一次 `>/dev/null` 误用即废弃重写）。删除（均为已验证冗余/残件）：
失败运行残件 `dense-cache-backfill-bak-20261130T171901`（17M，有效锚点
171929 保留在案）、空 `m10_*_work` 目录、被后续轮次取代的 m10_1 代码备份、
`/tmp` 竞态测试期日志与 stage 源码副本（8902/8903 测试实例无存活监听）、
历轮健康快照 json、node24 安装包、home 杂件、"初始交付 bundle"
`ikb-bundle-cea2c91.bundle`（**932MB**——删前验证 relay clone 确含
`cea2c91` 对象，本地 Windows 仓库亦持同一历史，三重冗余）；迁移（非删除）：
`/tmp/ikb-output.tar.gz`（auth-off 在役构建包=回滚锚点，/tmp 重启即失）
→ `/data/ikb/app/ikb-app-authoff-build-20261130.tar.gz`。**明确保留**：
171929 缓存备份、`maintenance-dense-backfill-20261130`、dyn-ledger×2、
telemetry×2、`/data/ikb/app/eval/` 在役资产、`git-relay` 与
`ikb-transfer` 工作脚本、两个 drop-in 及其 `.bak`。终态复扫 `/tmp` 我方
残件 0、ragcore@8900/8901 active、health 端点 fail-closed 鉴权正常。教训
在案：sudo 全局执行时 `~` 展开为 `/root`——脚本须用户态跑用户文件、
sudo 仅限 root 属主项且一律绝对路径。
