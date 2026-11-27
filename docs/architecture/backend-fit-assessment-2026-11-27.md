# 后端/算法与产品设计框架贴合度评估 + 代码盘点（2026-11-27）

> 受测状源：分支 `feat/rag-pipeline-m1`（HEAD `4f2ca26`，pytest 107 passed）；前端/认证未改动。
> 基准：[产品说明](../product/v1.md)（墨刀 V1.0，14 页功能矩阵）、[架构说明](overview.md)、
> [RAG 服务契约 v0.1](rag-service-contract-v0.1.md)。本文只核对现状，不新做产品设计、
> 不改动认证/迁移/权限。

## 一、结论摘要

**架构骨架符合产品设计框架的约束方向；工程完成度是"两层孤岛"中间态，如实如下：**

1. **算法层已按既定约束落地且数据面达标**：rag-core 的受权检索（scope 签名先于召回/重排）、
   服务端证据构建、无证据拒答、动态模型目录、bm25/dense/hybrid + rerank 开关式运行态，
   直接对应产品说明的硬约束"生产检索必须在服务端验证身份与作用域，过滤未授权后再召回"
   与契约 v0.1 的对象模型（Document/Version/Chunk/IndexRevision/Evidence 血缘链）。
   检索质量在固定语料上有实机评测支撑（红/蓝配对 p 值口径）。
2. **契约对齐但契约文档滞后于现实**：`rag-service-contract-v0.1.md` 标注"未实现草案"，
   现实是 `/v1/retrieval/search`、`/v1/qa/answer`、`/v1/health` 已实机交付（152 运行态），
   `/v1/ingestion/jobs` 系列仍未实现（152 端 e2e 走库内血缘链验证）。契约文档应增补
   "已实现部分"注记（单独任务，避免文档与现实漂移扩大）。
3. **前端 14 页与后端尚未接线**（真实差距）：页面仍是本地 store 演示实现（历史 153 项
   浏览器回归验过的界面基准），rag-core 的检索/问答没有进任何页面调用路径——这符合
   诚实边界（本地演示数据已标识），但"产品框架 14 页的生产闭环"未完成；
4. **因此答案分两半**：技术选型与治理框架（算法、安全、测试纪律）= 符合设计框架；
   数据链路（页面→服务端→持久化）= 尚未贯通，属产品说明已列明的正式业务缺口，非偏离。

## 二、贴合适配矩阵（产品框架 → 现状）

产品框架四根支柱（产品说明 + 架构说明约束）逐项对照：

| 产品框架要素 | 契约/需求出处 | 现状 | 贴合判定 |
|---|---|---|---|
| 界面基准（14 页） | 墨刀 V1.0 | 前端 React/TanStack 已按原型实现，153 项浏览器回归（历史 SHA 验收） | ✅ 界面基准符合；均为本地演示态 |
| 认证/身份 | 未与本地演示 ACL 形成生产闭环 | Better Auth + 会话 + server 端身份校验在位（`src/lib/auth`，PG 迁移 0001） | ✅ 框架在位；知识库级 ACL 生效闭环待做 |
| 服务端检索（授权下推） | 产品说明"生产检索…"硬约束 | rag-core `POST /v1/retrieval/search`：bm25/dense/hybrid 三策略实机开通；scope HMAC 验签 fail-closed；**受权过滤先于重排** | ✅ 符合 |
| 服务端问答（可信证据） | 契约 Evidence 对象；产品"可信引用" | `POST /v1/qa/answer`：服务端构建 evidence（chunk_id+版本指向）、无证据拒答（`refused_no_evidence`）、evidence_only 诚实降级模式；rerank opt-in 运行开关（红/蓝已验） | ✅ 符合 |
| 模型目录动态化 | 产品说明已确认例外规则 | `IKB_CHAT_MODELS/EMBED/RERANK` 允许列表 ∩ 网关在线，配置序缺省；无目录如实不可用；qwen3 崩坏如实记录 | ✅ 符合 |
| 文档解析/入库 | 契约 `POST /v1/ingestion/jobs` | parse_gate（R1/R2 门禁）+ chunker v1/v2 + 血缘（Document/Version/ParseJob/Revision 表，152 库 7470 chunks）在库与管线层可用；**HTTP 任务面未暴露**、MinerU/原文件存储未接 | ⚠️ 半实现：管线在、接口面缺 |
| 分块参数契约 | 产品说明待确认项 3 | 本地算法软目标已实测定论（chunker v1 + 文档级口径）；正式契约仍待产品方确认 | ⚠️ 数值口径齐、产品规则未签 |
| 权限/审核/审计/分享/API 密钥 | 14 页正式缺口清单 | 后台多为本地演示（诚实标注）；审计已有本地查询轨迹与可计算指标；服务端不可信审计/配额/风控未做 | ❌ 未实现（已如实列缺口） |
| 运营指标/统计 | 首页/总览正式缺口 | 无真实运营统计源；演示数据全部标注 | ❌ 未实现（原型未定来源） |
| 诚实性约束（数据/能力不伪造） | AGENTS.md 全局 | 全部演示数据显式标识；无伪造检索结果/任务状态/分享成功；模型登记≠推理健康已有明文 | ✅ 符合 |

**一句话**：产品设计框架里"必须服务端可信"的部分（检索/问答/授权/证据/模型治理），后端
不仅做了而且有实机评测与负例验证；14 页的正式业务缺口是产品说明本身就列为"待做"的清单，
当前差距是"接线与生产化"，不是"违背框架"。

## 三、代码盘点（分支 `feat/rag-pipeline-m1`，HEAD `4f2ca26`）

### 3.1 仓库总览

| 顶层目录 | 规模 | 性质 | 职责 |
|---|---|---|---|
| `src/` | 91 文件（.ts 47/.tsx 24/.css 19） | 产品前端 | 14 页 React/TanStack 页面 + 本地知识业务 + 认证，均为墨刀基准的界面实现与本地演示逻辑 |
| `server/` | 2 文件 | 生产基建 | `middleware/grok-pwa.ts`：PWA/预览服务端中间件 |
| `migrations/` | `auth/0001_auth.sql` | 生产 | Better Auth 认证 schema（唯一正式迁移入口） |
| `scripts/` | 42 文件（.mjs 33） | 构建/验收工具 | Vite 插件、迁移/预览脚本、墨刀原型自动回归 8 件套、原子写等 |
| `services/rag-core/` | 26 源文件 + 14 测试（除 `.venv`/缓存） | RAG 后端微服务 | M0→M6 全部交付（见 §3.3） |
| `docs/` | 45 文件 | 文档 | 产品/架构/验收/部署（本文件新增于此） |
| `artifacts/` | gitignored 任务产物 | 非仓库内容 | eval runs、语料快照、远端脚本（位置与指纹见成果索引） |
| `prototype/` | 原始包 | 设计基准 | 墨刀《智能知识库 V1.0》离线原型 ZIP |

### 3.2 前端/应用层明细（`src/`）

| 子路径 | 文件（关键） | 职责与状态 |
|---|---|---|
| `src/routes/_app/` | 14 页 `.tsx` + 15 页级 `*-visual.css` | 首页/知识上传/智能检索/AI 问答/知识管理/权限设置/审计日志/后台 7 页；全部对齐墨刀原型布局；数据走本地 store（功能矩阵逐一标注正式业务缺口） |
| `src/lib/kb/` | `store.ts`(20.6KB Zustand 持久化)、`seed.ts`、`chunk.ts`、`query.ts`、`local-search.ts`、`access.ts`、`ask.functions.ts`、`model-catalog.server.ts`、`types.ts` | 本地知识业务：文档/会话/审核/ACL/密钥元数据的 Zustand 持久化、分块与本地查询演示、经认证的模型目录和问答服务函数（配置 DATABASE_URL 后该演示问答拒绝生成——fail-closed 口径） |
| `src/lib/auth/` | `server.ts`、`gate-identity/gate-session.server.ts`、`middleware.ts`、`isolation.server.ts`、`verify.server.ts` 等 22 文件 | Better Auth 全套：会话、预览/部署身份校验、来源隔离、sign-in gate（含单测） |
| `src/components/`、`src/lib/og/`、`src/lib/app-data/` | — | 公共组件/分享弹窗、OG 图、原环境连接器 |

### 3.3 RAG 后端 `services/rag-core` 模块明细（生产算法资产）

| 目录/文件 | 职责 | 测试 |
|---|---|---|
| `src/ragcore/app/main.py`（28.9KB） | FastAPI 应用：`/v1/health`（组件级健康+notes 口径）、`/v1/retrieval/search`（bm25/dense/hybrid 策略路由+受权下推）、`/v1/qa/answer`（llm/evidence_only + rerank opt-in 候选池重排，503 fail-closed） | endpoint 全覆盖 |
| `src/ragcore/adapters/search/` | `inproc_bm25.py`（快照 BM25）、`es_lex.py`（ES-ik 词法腿）、`dense.py`（向量缓存余弦）、`rrf_fusion.py`（RRF）、`base.py`（统一适配器契约） | 4 项 |
| `src/ragcore/generative/gateway_client.py`（16.8KB） | 内网网关客户端：ChatClient（生成超参注入治理）、EmbeddingClient、RerankClient；各自独立允许列表 ∩ 在线校验、批量校验 fail-closed | 3 份 |
| `src/ragcore/security/scope.py` | authorized_scope HMAC 签验（fail-closed：无 token/secret 一律 401） | ✓ |
| `src/ragcore/pipeline/` | `chunker.py`（v1/v2）、`parse_gate.py`（R1/R2 解析门禁，GB18580→fallback_required 实机验证） | ✓ |
| `src/ragcore/protocols/models.py` | Pydantic 对象（Document/Version/Chunk/Evidence 等，契约 v0.1 对齐） | ✓ |
| `src/ragcore/eval/` | `corpus.py`/`metrics.py`/`run_sweep.py`（评测脚手架）+ `eval/fixtures/`（golden-v1、段落对齐语料） | ✓ |
| `migrations/0002_m2_lineage.sql`、`0003_m3_chunk_v2.sql` | 血缘/审计与 chunk v2 表（**152 服务库独立执行**，7470 行在线） | 152 实测 |
| `tools/` | `pig_client.py`（PG 门面）、`diag-api.py`、`export-corpus.mjs`、`sync_public_standards.py` | 诊断/采集工具 |
| `tests/`（14 文件） | 107 passed 全套（本地系统 Python 3.12，`PYTHONPATH=src`） | — |

### 3.4 工具与文档

- `scripts/`：33 个 `.mjs` 构建/验收脚本（墨刀回归 8 件套、PWA 插件、原子写、迁移计划），
  均带独立 `*.test.mjs`（10 个）；2 个 `.py` 为墨刀 ZIP 审计工具；
- `docs/`：45 文件（产品/架构/验收/部署/界面参考 16 个 `.md` + 24 张验收截图 + 证据 JSON）；
- `services/rag-core/.venv`：本地无用（无 pytest），真实运行依赖见 pyproject 注释——
  清理属后续整理任务，不在本轮（未确认无用不得删除）。

## 四、衔接目录（下一动作建议，均为列出的决断/工作项）

1. 前端↔rag-core 接线（契约 v0.1 已具备检索/问答两端点；需网关层暴露与 token 管理——涉及安全边界，属人工授权任务）；
2. `rag-service-contract-v0.1.md` 增补"已实现"注记（文档对齐现实，避免契约漂移）；
3. ingestion HTTP 任务面（契约已有草案，管线在位，缺接口）；
4. 152 语料回填后图谱/评测口径回填（§17 遗留 + 965 条库外引用回填基线）。
