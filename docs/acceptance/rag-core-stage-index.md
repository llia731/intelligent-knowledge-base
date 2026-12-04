# RAG 后端（rag-core）阶段成果索引

> 更新日期 2026-11-27（§2 新增 `3f977a4` rerank 红蓝对照实现；§3 pytest 107 passed + 152
> rerank 开通；§4 新增 M6F/M6G/M6H/M7 产物；§6 新增 M6F 端到端红/蓝数据；§7 第 6 项开通落地、
> 6a 数据底座完成、6d ingestion 契约面交付；§8 新增 M6f 开通/M6G/M6H 图谱边界/M7 交付边界）。
> 受测源码：分支 `feat/rag-pipeline-m1`
> （本地 `main` 起 34 个提交，基于 `b8f9e20`，最新 `3f977a4`；按约定 **PR 暂不推送、未开
> PR、未合并**）。测试基线：pytest **107 passed**（本地系统 Python 3.12，`PYTHONPATH=src`，
> 受测 `3f977a4`）。本索引登记阶段产物的位置与校验方式；`artifacts/`（gitignored 任务产物）
> 中文件取用前先核对指纹，修改即失效，需重新登记。
>
> **2026-12-02 时效注记**：本索引**冻结于 M7（`3f977a4`）时点**，上行"PR 暂不推送、未开
> PR、未合并"为当时状态；现役分支 `feat/rag-pipeline-m1` 已开
> [PR #19](https://github.com/llia731/intelligent-knowledge-base/pull/19) 并经 relay 分批
> 推送（2026-12-02 远端=本地 `4ff4df49`，其后有未推本地 commit）。M8 之后的阶段实录与
> 在役部署档案见 `docs/architecture/gateway-concurrency-budget.md`（§6-§9）与
> `docs/architecture/ikb-app-b-container-152.md`（§9-§11）。本文件其余内容不改。

## 1. 文档地图（按任务进入）

| 文档 | 内容 |
|---|---|
| [rag-pipeline-m1-stage.md](rag-pipeline-m1-stage.md) | M1/M2 阶段实测记录（血缘/审计迁移、评测脚手架） |
| [rag-pipeline-review-m0-m2.md](rag-pipeline-review-m0-m2.md) | M0-M2 代码审阅记录 |
| [rag-pipeline-m3-m5-stage.md](rag-pipeline-m3-m5-stage.md) | M3→M6 逐里程碑记录：chunker v2、RRF 融合、QA 闭环、e2e 单文档全链路（§7）、密钥闭环（§8）、解析门禁（§10）、golden 复核（§10.8）、选型定论（§12）、dense/hybrid 实机（§13）、**M6d rerank 评测 + M6e 运行态统一与故障修复（§14）** |
| [../architecture/rag-service-design-v1.0-executable.md](../architecture/rag-service-design-v1.0-executable.md) | 服务设计（里程碑现状以阶段记录星标为准） |
| [../architecture/rag-service-contract-v0.2.md](../architecture/rag-service-contract-v0.2.md) | 接口细化契约 |
| [../architecture/ikb-app-auth-mode-decision.md](../architecture/ikb-app-auth-mode-decision.md) | ikb-app 鉴权模式与真库业主决策备忘（三形态互斥、建议 B、授权后执行清单） |
| [../../services/rag-core/README.md](../../services/rag-core/README.md) | 服务 README：代码地图、运行命令、环境变量、诚实边界 |
| [v1.0/README.md](v1.0/README.md) / [process-records-2026-11.md](process-records-2026-11.md) | 前端 V1.0 验收与仓库交接（独立工作线，与本索引不混用） |

## 2. 代码交付（commit 链；推送状态见 §8 首条——2026-12-03 推送 #4 落地，远端 HEAD=`41487e7101651bfc369e8cea1588c40fb834e5c3`；
> **2026-12-03 推送 #5（业主当次明示放行）已落地**：远端 HEAD=`f791dabd9f881560762947dcd0a642161b34e6de`，增量 12 commits（`0886fda`..`f791dab`，含 G4 轮2/轮3 全量选优结论、裁判/探针修复、财务线卡片开工单、算法架构三页、backlog 五行+Agentic RAG、业主采纳决断）；三步闸=泄漏扫描 clean → 增量 bundle（`41487e7..f791dab`，verify 通过）→ 152 净克隆（blobless + 3 次重试；GitHub 直连 reset 闪断如实）→ PAT stdin 注入（**修两处中继工具缺陷**：① bundle ref 名=HEAD 而非分支名，fetch refspec 改 `HEAD:` 映射；② `gh_push.env` 尾随 `\r`（len=41）叠加 `$GITHUB_TOKEN` 未导出，helper 子进程取到空密码——push #4 同坑复现，本次以内存 strip CR + export 修复，文件本身未动、值零回显、token 范围经 API header 核验=classic 含 repo）→ 箱上匿名 `ls-remote` 独立核对远端 HEAD==本地 HEAD 逐位一致。backlog B 段 token 轮换建议维持（业主动作））

> **2026-12-04 推送 #6（业主晨间复盘当次明示放行）已落地**：远端 HEAD=`5b615ea17629ead561fa656623de26267a50d206`，增量 `f791dab..5b615ea` 共 4 commits（`87a927c` push5 记录 / `97847a3` 批001 开工行 / `4a9e31d` 批001 全链收口台账三处 / `5b615ea` 业主四点拍板记录）。中继形态=泄漏扫描 clean → 增量 bundle `41487e7..5b615ea` 17 commits（52KB verify 双端 okay；12 commits 与远端已有对象重叠=冗余携带无害，远端实际快进 4）→ 箱上 fetch 进 `relay-m1b`（bundle HEAD refspec 映射沿用）→ push attempt 1 落地 + 箱侧匿名 ls-remote 实核逐位一致。**诚实披露**：首轮推送脚本带缺陷——AI 误加 `-u liaoluoheng` 使整链以普通用户运行、读不了 root:600 凭据，8×90s 重试全败且每一次零推送零污染（远端恒 f791dab，fast-forward 性质保障）；修正=去掉 `-u` 恢复 push #4 的 root 单层直跑形态 + 补 NO-TOKEN 哨兵防空推；`/tmp/push6-run.log` 属主冲突 tee 噪音如实记录、残件已清（不影响推送物）。门禁前置核对：瘦身审计（2026-11-30 入档）+ 本轮全部文档随 4 commits 上车。backlog B 段 token 轮换建议维持（业主动作）\n\n> **2026-12-04 推送 #7（业主当次明示放行，同日第二闸）已落地**：远端 HEAD=`1f08240bb0aa3bc8c5a97085a6e947100464b1a1`，增量 `5b615ea..1f08240` 共 5 commits（`37eb2ce` push#6+第三裁判预筛结果 / `2076138` 外审委托书 / `ed4ee66` 五件一次性文档归档 docs/archive / `9613514` 归档 README / `1f08240` 外审回执第七裁判并入审核包）。中继形态同 push #6：泄漏扫描 clean → 增量 bundle `relay7-20261204.bundle`（sha16 `04FF015968671DA8`，`5b615ea..1f08240` 5 commits 全增量零冗余；bundle verify 双端 okay）→ 箱上 fetch 进 `relay-m1b` 快进 `5b615ea..1f08240` → push attempt 1 落地（`11:00:08`）+ 箱侧匿名 ls-remote 实核逐位一致（本地直连 ls-remote 因 GnuTLS 闪断改走箱侧复核，如实注记）。脚本残件已清；PowerShell 写脚本引入的 UTF-8 BOM 致首行 shebang 噪音一行（bash 执行不受影响，推送物已核真）；本推送含文档归档结构变更（docs/archive/ 5 件搬移）与业主外审回执处理记录。人审方案=外部 LLM 审核接棒（业主 2026-12-04 确认无专家可用），详见审核包 §八

| commit | 内容 |
|---|---|
| `03820c8` | M3 chunker v2 结构感知（标题路径注入）；v1 parity 锚定 |
| `e95472e` | M4 RRF 融合适配器 + M5 单段 QA 端点 |
| `c6380f0`/`3c0ad22`/`487435d`/`9f502b7` | M3-M5 阶段记录 + 指纹登记 + 里程碑降星 + 网关存活探测记录 |
| `dd8b776` | `evidence_only` 诚实降级模式 + chunker v2 version_id 注入血缘 |
| `2a550fc` | e2e 单文档实机记录（PIG→MinerU→血缘→PG/ES→QA） |
| `e19ecea` | 网关 HTTP 错误按状态码与传输失败区分 |
| `041f750` | M5 生成正例闭环（真实网关 200 `generated`，E2E-FINAL 5/5） |
| `0c9444e` | M6 解析修复探针（文本层可用性证明） |
| `15fbda7` | M6 解析质量门禁 `parse_gate`（策略 b）+ 152 实机回归 |
| `52ba457`/`f31f10c` | golden 代理复核 pass + 对话内人工抽验收敛（q0279→keep） |
| `ba4bf04`/`cee4bd8` | 成果索引与 README 整理 + chunker/RRF 选型定论（§12，文档级口径重算） |
| `7f53d77` | 网关 embedding 通道 `EmbeddingClient`（独立允许列表 `IKB_EMBED_MODELS`，fail-closed；8 项 transport 注入单测） |
| `478130d` | §13 阶段记录 + 成果索引 + README 同步（dense 实机评测入档） |
| `c75fcbc` | 默认模型改**配置序语义**（chat+embed `resolve_model` 缺省取 `IKB_*_MODELS` 配置序首个在线；2 项判别性新测试） |
| `b092591` | **运行态 dense/hybrid 检索策略**（`InprocVectorBackend` 余弦缓存严格对齐 fail-closed + `ElasticLexBackend` ES 词法腿 + main.py dense/hybrid 端点与 health 组件；12 项新测试，92 passed） |
| `bbac08b` | **生成超参 env 注入**（`IKB_CHAT_EXTRA_PARAMS`，GLM 思考耗尽 content 空的运行态修复，2 项新测试 94 passed）+ M6d rerank 评测发现与三层口径配对分析 |
| `1a505f4` | M6d/M6e 阶段记录 + 成果索引 + README 同步 |
| `3f977a4` | **QA rerank 重排腿（红/蓝对照开关式）**：`RerankClient`（独立允许列表 `IKB_RERANK_MODELS`，批量合并校验 fail-closed）+ `IKB_RERANK_ENABLED` opt-in（lex60∪dense60 候选池 → `/rerank` → top_k；受权先于重排；503 `RERANK_UNAVAILABLE` 不退词法冒充；health reranker 如实）+ 13 项新测试（107 passed） |
| `8a9240b`/`4f2ca26`/`94676bb` | docs：rerank 开通与 M6G 轻图谱记录（§16）/ M6H 三层图谱抽取（§17）/ 产品框架贴合度评估与代码盘点（均为文档，无 src 变更） |
| 本次（M7） | **契约四端点补全：ingestion 任务面**（计划级 M7 边界）：`POST/GET /v1/ingestion/jobs`（文本直提 → parse_gate 判定 + chunker 分块计划**纯计算**；`mode=commit` 需 `IKB_INGEST_COMMIT=1`、仅登记内存态血缘、**IndexRevision 不生成/检索不可见**；写路径受权从严 401/403/503 负例全集；document/version id 内容摘要幂等；health `components.ingestion`）；契约文档增补实现状态注记（§〇）；12 项新测试，**pytest 119 passed** |
| M10（2026-11-30） | **检索可见闭环 + 运行遥测**：es_lex 写路径真实化（bulk refresh=wait_for / delete_by_query，chunk_version 入索引）；commit 事务语义（ES 写成功 → 血缘登记 + IndexRevision 推进 `_i<n>`，committed_indexed；无 ES 腿保持 committed_unindexed；写失败 503 事务性回滚）；dense 腿锁快照（增量仅词法可见如实注记）；遥测 `IKB_EVAL_TELEMETRY`（JSONL 按日滚动、query/scope 只落哈希、不作质量声称）；12 项新测试，**pytest 131 passed**（阶段记录 §20）|
| M10.1（2026-11-30） | **增量持久化 + dense 重建补口**：台账 `RAG_CORE_DYN_LEDGER`（commit 恰好一行 → 启动同 chunker 确定性重放，行数=修订序；坏行如实跳过；重放/启动零 ES 写流量）+ `IKB_DENSE_AUTO_REBUILD`（commit 时 embedding 扩展 dense 腿+原子续写缓存，重启全序一致重载实测闭环；多实例共享缓存仅单实例可开）；dense 装载允许精确前缀对齐（确定性子集，越界仍拒载）；9 项新测试，**pytest 140 passed**（阶段记录 §20.4）|
| M10.2（2026-11-30） | **启动对账自愈 + append 幂等**：台账重放后对 ES 幂等覆盖重写（修复误删/漂移增量缺口；失败 boot 不死如实注记）；dense append 只追加不存在 id（重复 commit 不产生重复缓存条目，重启全序对齐不被破坏）；2 项新测试，**pytest 142 passed**（阶段记录 §20.6）|
| M11（2026-11-30） | **前端接缝三件套（方案 A）+ 三页真机闭环**：scope 实时窄签发（跨语言 known-answer 向量）+ 服务端 HTTP 客户端（错误码映射）+ 五 server 入口（authMiddleware 全过）；kb_id 去硬编码（配置驱动 fail-closed）；检索/问答/上传真机验证（真实修订、8 命中、真实生成 + 5 证据 citation）；**曝光并整改在役缺陷 #1**——serving ES `ikb_chunks_v1` strict 映射漂移（commit 503 事务性回滚 0 污染实证）→ 扩展映射 3 字段整改（零迁移零写入，strict 保持）；**单写者拓扑迁移 8901→8900**（跨实例增量不可见结构边界实证：join_hits 丢无血缘命中）→ **upload→commit→检索可见全链真机闭环 2/2 + 修订推进 `_i2` + 内容幂等实物验证**；es_lex item error 诊断入 503；rag 测试 12 + 判别性 1 → **pytest 143 passed**（阶段记录 §20.9/§20.10）|
| M11 部署（2026-11-30） | **在役 ikb-app 部署验证实例 152:8890**：node-server 自托管构建（`NITRO_PRESET` env 驱动，默认 vercel 不变）+ Node 24 linux + systemd + 服务端拼装 env（真值不经网络）；auth-off 演示实例口径如实（内网无 auth broker，改鉴权须业主授权；应用数据=内存 PGLite 演示态）；auth-off 运行时缺 `VITE_AUTH_ENABLED` → server fn 401 的部署实测踩坑以 env 对齐修复（零代码改动）；**三页真机复验全绿**（全链 2/2 修订 `_i3`+幂等 4073 不变、问答 ANSWER_WITH_EVIDENCE、五页接缝 5/5）；ikb-pg 15432（9 表）确认为 rag-core 血缘真库、真会话+真库模式待业主拍板（阶段记录 §20.11）|
| 本次（M8） | docs：PR 前整备（验证矩阵/环境限制定性/红线扫描/PR 说明成稿，`acceptance/process-records-2026-11.md`）+ eslint 扫描面修正（artifacts/.tmp-driver 不再入 lint） |

## 3. 验证基线与远端（152）可验证状态

| 检查 | 结果 | 证据 |
|---|---|---|
| pytest 全套 | **119 passed** | 受测本次 M7（107 基线 `3f977a4` + 12 ingestion 端点项：plan 正例/幂等 id/commit 禁用与启用/受权 401×3/403×2/422×5/门禁透传/404 诚实/KB_NOT_READY/health 双态） |
| e2e 实机检查 7/7 | health/search 命中/证据编译/401 全簇 | `E2E-CHECKS-20261126T081355Z.json` sha `b038bf8f5348dd4d` |
| e2e 血缘汇总 | version `ver_09e7e2bcf8`（pending_review）、parse_job done、12 chunks + revision `idx_a534931d11c4` | `E2E-REPORT-20261126T162500Z.json` sha `cdfec4ff36661895` |
| 解析门禁实机回归 | GB18580→fallback_required，fb 覆盖率 43.6% | `GATE-CHECK.json` sha `7052cf7dc313373a` |
| 152 数据库 | 0002/0003 Apply；`ikb_chunk_v2` 7470 行（revision `idx_0fcbd91421a1`，embedding_model=`none-lexical-only` 如实）；v1 计数 4071/3869 未动 | 迁移记录见阶段文档 §6 |
| 152 ES | `ikb_chunks_v1`（词法腿运行态在用）+ `ikb_chunks_v2`=7470 演示腿；pg_jieba 未建成如实 | 同上 / 阶段文档 §14.3 |
| 152 服务实例 | **systemd** `ragcore@8900`（llm）/`@8901`（evidence_only），127.0.0.1 only；dense/hybrid 运行态已开通（`IKB_DENSE_VECTOR_CACHE`+`IKB_ES_URL`）；**rerank 重排腿已开通**（用户授权"继续推进"，`IKB_RERANK_ENABLED=1` + `IKB_RERANK_MODELS=bge-reranker-v2-m3`，health `reranker=down` 如实、QA `rr_note` 全命中，§16.1；回退 = 删行 + restart）；M6e smoke 全绿见阶段文档 §14.5，M6f 三臂评测见 §15 | systemd 单元 + smoke 记录 §14.5 / §16.1 |
| 152 12-03 部署 #4 | **GLM 呈现修复三文件在役落位**（presentation 新建/gateway_client/main，全量 sha 逐位双核；备份 `/data/ikb/backups/ragcore-deploy4-20261203T120739`）+ golden v1.2 交付 `/data/ikb/app/eval/`（sha `CC94D2240AB53E47` 逐位一致）；重启后双实例 active、`/v1/health` 双 200（8900 dense up 4073 chunks + ES 对账完成；**8901 dense 腿 fail-closed**：cache 顺序校验拒载——与本次三文件无关的既有运行态形态，词法/rerank 腿正常，在役 QA 批次不受影响已实证）；**呈现层在役效果核验 10/10 PASS** | PRESENT-VERIFY-20261203.json（§4）+ 152 航次日志 |
| 152 密钥 | `/data/ikb/secrets/ikb_core.env`、`ikb_llm.env`（600，服务端生成，值从不打印；`IKB_CHAT_MODELS=qwen3-instruct,GLM-5.3`、`IKB_EMBED_MODELS=bge-m3`、`IKB_CHAT_EXTRA_PARAMS` 关思考治理、`IKB_RERANK_MODELS=bge-reranker-v2-m3`） | §8 密钥边界 |

## 4. 评测产物指纹（`artifacts/eval/`，gitignored）

| sha256 前 16 | 文件 | 用途 |
|---|---|---|
| `f93282add8a84613` | RUN-M3-ESVS-20261126T154117Z.json | ES v1 vs v2 对照汇总（421 machine-draft 口径） |
| `918fa6be0b25c2ee` | RUN-M3-RANKINGS-20261126T154117Z.json | 逐查询 top10 排名（es-ik v1/v2；golden 复核证据源） |
| `6beaba6aeef9c5f1` | RUN-M3-RRF-20261126T154327Z.json | RRF 融合汇总 |
| `6a700bce6accc4b1` | RUN-M3-RRF-RANKINGS-20261126T154327Z.json | RRF 融合排名（指标重算数据源） |
| `b038bf8f5348dd4d` / `cdfec4ff36661895` | E2E-CHECKS/-REPORT | e2e 实机（见 §3） |
| `BADDF16ECBDF0D7E` | RUN-ESIK-20261126T023801Z.json | **在役 serving-ES 词法腿 11-26 基线**（421 machine-draft 同口径：doc_hit@1/@5/@10=0.774/0.9087/0.9471、mrr@10=0.8342、416 answered、latency mean 3.08/p95 5.053ms、4071 chunks；产物源自 152 `/data/ikb/app/eval/`，2026-11-30 回收存档——§20.13 逐位对照的基线侧凭证） |
| `0B4757EB850D2245` | RUN-ESIK-20261130T080431Z.json | **在役 serving-ES 词法腿复测基线**（2026-11-30，421 machine-draft 同口径：doc_hit@1/@5/@10=0.774/0.9087/0.9471、mrr@10=0.8342——与上行 11-26 基线（sha16 `BADDF16ECBDF0D7E`，4071 chunks）**逐位一致**，4073 chunks（含 2 E2E 增量 chunk）零命中扰动；延迟 mean 5.606/p95 7.627ms（11-26 为 3.08/5.053，快照抖动如实注记）；产物源自 152 `/data/ikb/app/eval/`，指纹见本表 |
| `8B6E81D8320BD8B1` | maintenance-dense-backfill-20261130/M-DSRF-20261130T.json | **在役 dense 向量缓存刷新实录**（2026-11-30，§20.15）：4071→4073（2 台账增量回填，DENSE_AUTO_REBUILD=1 单实例启用）；含前后 sha256、fail-closed 门槛记录、5 例真检索验证（dense/hybrid 见增量 rank=1、bm25/基线对照无退化）与 **/dev/null 操作事故的完整记录与修复验证**；备份=152 `dense-cache-backfill-bak-20261130T171929`（回滚锚点） |
| `7052cf7dc313373a` | GATE-CHECK.json | 解析门禁实机判定 |
| `9f821822cf64bd8a` | RUN-SELECTION-20261127T010555Z.json | **chunker/RRF 选型重算**（reviewed golden 双口径 + 配对检验，见阶段文档 §12） |
| — | selection-rerun.py（sha `bd8c63b35fa6968b`，同目录） | 上行数据的复算脚本，可直接重跑 |
| `e9d146982bad4db3` | M6CDENSE-20261127T025842Z.json | **dense/hybrid 152 实机评测**（bge-m3 dim1024，4071 chunks，含逐查询 dense/hybrid top10 排名与 17 条缺口回收明细，见阶段文档 §13） |
| `bb0bfef708b722c7` | dense-paired-analysis.json | hybrid/dense/es 配对 McNemar 检验（hybrid vs es @1 p=0.00011） |
| — | dense-paired-analysis.py（sha `a1c4f7fc1fbb13d2`，同目录） | 配对检验复算脚本，可直接重跑 |
| — | tasks/remote/m6c-dense-eval.py（sha `f7d6165839eb62a7`） | 152 现场评测脚本（chunker v1 重建 + 网关向量化 + RRF 融合，npy 缓存可断点续跑） |
| `664ebba363f3296f` | M6DRERANK-20261127T030842Z.json | **双 reranker 152 实机评测**（es60∪dense60 候选池；bge hit@1 0.8841 / qwen 崩坏 0.1618 如实；逐查询 rerank 排名；见阶段文档 §14.1） |
| `8b5f518d2e59bdc5` | rerank-paired-analysis.json | rerank-bge 三层诚实口径配对分析（A 聚合不伪造 p；B 相邻 run vs dense 10W/0L p=0.002；C 历史 13W/1L p=0.0018 带 disclaimer） |
| `98942c1bd195e0cb` | — | rerank-paired-analysis.py（同目录），三层口径复算脚本，可直接重跑 |
| — | tasks/remote/m6d-rerank-eval.py（sha `38bf52bf589f878a`） | 152 现场评测脚本（rerank batch64、双标签口径 + 缺口回收扩展） |
| `db8cdd6c8b1b4ed5` / `40b620f5b536d447` / `50cb32a15584a6aa` | M6FQA-…074549Z-blue_a / …074835Z-red / …074857Z-blue_a2 | **M6F QA 端点红/蓝对照**（8901 evidence_only，top_k=10，逐 query 状态+证据文档序+延迟） |
| `71fdd57c6f3d5a9f` | m6f-paired-analysis.json | 红蓝配对 McNemar（red vs blue 12W/1L p=0.0034；blue 复测 0W/0L 无漂移）；同目录 `.py` sha `ed636bba3ffb3211` 可复算 |
| `1899acc93dff26ee` | SMOKE-20261127T080009Z-red-enabled-port8901.json | **rerank 开通态运行核验**（evidence_only 冒烟 2 条，rr_notes=2/2，§16.1） |
| `225b567eed9602b4` | M7-SMOKE-20261127T084159Z.json | **M7 契约四端点 152 实机冒烟**（18/18 全绿：health×3/search/qa llm+evidence_only/ingestion plan+commit 边界+401/403/503+404 负例/同文幂等 id/committed 文档确认不入检索，§18.4） |
| M10 遥测事件样例（152 E2E 验收产出） | `artifacts/eval/M10-TELEMETRY-152-20261130.jsonl` | sha16 `C09E31EFF986A6F6`（1562B） | cmd+commit/search 事件形态与隐私边界（query 只落哈希） | 2026-11-30 |
| `9bd56a137f0365af` | M6G-RELATED-GRAPH-20261127T080224Z.json | **M6G 轻图谱演示数据**（89 节点 dense_topk 445 边 + 元数据引用 30 边 + sanity/抽样；非生产推荐结果） |
| `84ddd9060128146d` / `9cf298d6708f5835` / `d12851eb9917e27d` | M6HL2-STRUCT-…081123Z / M6HL3-LLMPILOT-…081411Z / M6HL3-LLMFULL-…081942Z | **M6H 图谱 L2 规则 / LLM 试点 / LLM 全量**（L2 span 溯源；全量 205 片 0 错、JSON 97.1%、关系 1290 条 span 溯源 94.4%，§17.2） |
| `0a95a1b3e6d5076d` | M6H-GRAPH-20261127T082029Z.json | **三层合并图谱**（646 唯一边，层间印证 32；L3 边全部 needs_review） |
| `1CAD59C3847E3CD7` | RUN-20261130T034131Z-a568ae86b4563863.json | **本地检索评测基线（M11 接线前置）**：固定快照演示语料 seed-2026-11（6 chunks，sha16 `75778a25`，数据性质如实"非生产数据"）；16 查询 recall@5/10=mrr@10=ndcg@10=1.0、p@5=0.2、fp@5_no_answer=0.0（演示语料全知全集，数字不作生产声称） |
| `E293B54E8669DC88` / `CA241F6C76B8F73B` | RUN-20261202T100117Z / T100126Z（config_hash 与上行同 `a568ae86b4563863`） | **G3 口径修订后首轮实跑**（2026-12-02，commit `21953f5`）：fp@5_no_answer=1.0、no_answer_queries=1、no_answer_top5_occupancy=0.8——旧口径该字段恒 0（假零实锤），报告内含口径修订注记（历史报告该字段不可与新版直接比较）；其余指标与上基线同 |
| `01f04aa86ccf31f2` | g2-citation-support-20261202/G2-CITE-SUPPORT-20261202.json（脚本 analyze.py `D521E9DA15B49D90`、摘要 SUMMARY.md `C9A1BFB1E67B7F05`） | **G2 机检原型（外审回灌 G2 收口，backlog §G）**：LEG2 832 行离线数值支撑 doc 级下界 + 三分型（文档ID/chunk后缀回声/真残差）+ 出处点名率。结论：真残差 GLM 42/17 行（支撑率 0.9964）、qwen 4/1 行（0.9993）——无大面积编造；GLM-5.3 呈现缺陷独立记（413/416 元话语泄漏 + 114 行 ID 回声）；两模型出处点名 0；18 行残差与 chunk 级支撑列为后续人工/在役项。**2026-12-03 残差点验收口**（见下行） |
| `e606739aaa9c1620` | g2-citation-support-20261202/G2-RESIDUAL-REVIEW-20261203.json | **G2 残差 46 token 点验终判（18 行=17 GLM+1 qwen 全覆盖）**：终判分型=条文号跨形态 18（Article NN↔第N条 cn 实读命中）/引用索引 11/chunk 后缀 5/日期变体 2（q0130 `03`↔科研管理办法"自2023年3月1日开始实施"实读）/截断 ID 回声 2（q0137 `20475`、q0356 `0129026`=S3 已清族）/明示计算 4（q0219 240/330/270=基数 400/550/450 与 60% 皆在证据文）/忠实补注 1（q0304 100%↔照常发放）。**正文数值编造=0**；保留位=q0206 `2008`（英文草稿对冲投机值"likely says something like"，自旗标非正文断言，1 个）+ q0219 `280/320`（推导值基数未核到，答案自披"按比例计算"，2 个）。**诚实边界**：点验人=AI 机器辅助判读，非业主署名人审；naive cn 命中与终判分型差 18 处（自动口径把引用索引/chunk 后缀误判 supported——人工复核层不可省）。过程材料：first-pass 上下文检索 `90A116E1528D6DBA`、round2 自动候选 `BF6F1FCAA2B9C691`、脚本四件 `3265504DBD593156`/`C0C1D84E54AA5D7B`/`8820E6B0B70AA12C`（first-pass/round2/round3）/`EF507A1DE21BFCF6`（终判） |
| `51ec11d94daab18d` | noanswer-zerohit-20261203/NOANSWER-ZEROHIT-20261203.json（探针输出 q0117-probe.out + 日期终核 q0130-q0206-final.txt 同目录） | **no_answer 域余 6 题零命中实核（业主采纳 external-2 后改进清单，在役 ES 直查 ikb_chunks_v1 text 字段）**：na_01..05=CITES/北斗三号/B1C B2a/量子比特等区分词全零命中、其余命中为词法噪声（片段判读无关：如"野生动物贸易公约"命中为合同履约条款）；**q0117 深查定案**={`两书一函` 全库仅 3 短语命中=印发通知封面/附件清单/责任清单职责行；正文结构词（提示单/运作流程/承诺书签订）全零命中；印发通知文档仅 2 chunk——机制正文确不在库}→ q0117 no_answer 双层裁决（golden 原判+external）站住，词面噪声不推翻。执行配置：ES 空 id 0 sudo（executed as liaoluoheng，非 root 面板），与 G2 honesty 注记"chunk 级需在役 ES"相补齐 |
| `BC0BC3D3A0EC2471` | present-verify-20261203/PRESENT-VERIFY-20261203.json（152 侧原档 `/data/ikb/app/eval/` 同包） | **`51cac0f` GLM 呈现修复在役效果核验（部署重启后真批次 10/10 PASS）**：A 组 8/8=LEG2 实测污染族（元话语/ID 回声）q0001/q0065/q0219/q0356/q0293/q0130/q0240/q0371 在役新生成——英文元话语开头 0、ID 回声形（doc=/bimgis_/裸 16+ 位/chunk 序号/括号 doc）0、fail-open 0，清洗注记 1–3 条/题如实触发（答案本就干净的注记更少=提示词层生效的正常形态）；B 组 2/2=qwen3-instruct 干净对照零注记零触碰。诚实边界：小真样（10 题）效力实证，非全量回归；对 LEG2 旧批不逐字硬比（问句同源、答案为重启后新生成）；8901 dense fail-closed 同窗如实记录（§3）。脚本 `/tmp/present-verify.py`（AST 校验上箱，152 会话内 sudo 执行） |
| `293BE5FAED4357A5` / `8A3F7C3AD6FE5F79` | RERUN10-20261203T011158Z.json（检索+问答）/ RERUN10-JUDGE2-20261203T014553Z.json（裁判重放=有效裁判腿） | **外裁差分 10 题在役重跑（external-2 收口动作，2026-12-03）**：业主两次 sudo 启动执行（口令零过会话），8900 在役链单遍。10 题（q0008/q0009/q0010/q0016/q0017/q0018/q0043/q0116/q0301/q0411）×3 策略 doc_seq + 20/20 generated 问答（每条 8 证据）。**过程披露**：首跑裁判腿因工装取文用错 ES 字段名（content vs 实际 text）全空证全零，作废不采信；裁判-only 重放（不重跑检索/生成，判同一份已录答案，text||content 回退 + fail-closed）74/74 课文抓齐，33/40 主裁 20/20 全覆盖、交叉裁 7 失败=GLM 裁判家族行为（LEG3R 146/416 同病） |
| `F3A436AD4CDF16E0` | rerun10-diff-20261203/DIFF-RERUN10-20261203.json（脚本 diff.py `8112A4EA6F07F416`、摘要 SUMMARY.md 同目录） | **rerun10 漂移对照结论**：A 检索腿 30/30 组合 doc_seq 与 LEG1（12-01）逐一完全相同=**零排名漂移**；B 裁判腿与 LEG3R 基线基本持平（GLM 4.0/0.84/3.4 vs 4.0/0.85/3.5；qwen 4.3/0.895/4.0 vs 4.5/0.915/4.3，微幅批次差 ≤1 分/≤0.15）；无状态漂移。诚实边界：生成非确定性→分差含批次差；external-2 不升 human-confirmed；外裁包 measured_baseline 组合口径仅 4/10 可复算吻合（厘清挂后续）；工装指纹 rerun10.py 修版 `EEB859A872E926BF`、裁判重放 `6551ABA19C288CE1` + 启动器 `AD09FC624F7F3D5C`。**2026-12-03 交叉位裁判解析失败家族修复**（7 失败位重放翻正，见下两行；JUDGE2 原值留痕不重写） |
| `6C61D696324272F9` | rerun10-diff-20261203/RERUN10-JUDGE3-CROSSFIX-20261203T061514Z.json（152 原档 `/data/ikb/app/eval/` 同 sha） | **交叉位裁判解析失败家族修复验收（在役真重放 7/7 翻正）**：JUDGE2 cross 解析失败 7/7 全为 GLM-5.3 裁判（英文推理链散文、全文零花括号，LEG3R 同病 146/416）→ `judge_protocol.py`（sha16 `01593E448EEDDF11`，修后 `pceval-leg3.py`/`rerun10-judge-replay.py` 同目录 fail-closed 挂载）三层修法=system 硬化（行为根因，对齐 51cac0f 服务端思路）+ **一次纠正性重试**（回喂裁判被拒散文+严格重指）+ 平衡花括号扫描兜底；首轮评分 PROMPT 与 LEG3R 逐字相同（程序校验）。重放：**2 direct+5 after_retry，unparseable/call_error=0**（52/52 证据 chunk 抓齐）；primary↔修复后 cross 分歧 |gap|≤1 全部零升级、7 行 reason 全实读零"证据为空"。诚实边界：after_retry 判值=看过自己被拒输出后 temperature=0 的重答，mode 标签随行入档不冒充首轮；primary与其余 33 行判值零触碰；external-2 不升 human-confirmed。**不重写历史**：新解析器对 LEG3R 全部 147 条历史失败 raw 幂等复判零翻转（verify-parity.py `45C97D1A65ACD1A5`），旧"留痕不补评"判定维持 |
| `EDC9A8302EE0F713` | g4-fixedpool-20261203/G4FIXEDPOOL-20261203T063706Z.json（152 原档 `/data/ikb/app/eval/` 同 sha；摘要 ANALYSIS-g4fixedpool.md 同目录） | **G4 固定池重排单因子消融（414/414 干净配对，零臂失败）**：两臂同一候选池（词法60∪dense60，装配逐位镜像在役 `_qa_retrieve_rerank`），唯一变量=/rerank 交叉编码器（bge-reranker-v2-m3，resolve_model 复验同语义）——收口 backlog"M6f 红蓝对照混杂候选池扩大"。结果：重排**不改变 top-10 找全**（hit@10 差 +0.005，配对 6 分歧 p=0.69 不显著），**显著改善前位**（hit@1 0.8816 vs 0.7729，+10.9pp；mrr@10 +0.073；配对@1 **57:12 p<0.0001**）；延迟分解 p50/p95：lex 10/13、dense 3/9、embed 42/53、**rerank 249/288ms**（M6f"+300ms=重排往返"归因成立，池扩大仅 ~13ms 级）。零在役变更零重启（纯箱侧工装 import 生产 ragcore：ES/dense/embed/rerank 同实现同索引）。诚实边界：golden=AI 代理复核非人工终审；蓝臂=同池打包序前缀（词法优先），测的是重排对该打包序的增量而非其它融合序普适结论（蓝臂 hit@1 与 M3 es-ik-v1 持久化完全一致=相干性校验）；零生成零裁判（证据选择层结论）；golden 只读（箱上无 yaml 副本 → 本仓 pyyaml 预转换 json `059D427AA2CDECA6` 供箱上零解析）。工装 `g4-rank-probe.py`+纯核 `g4_core.py`（对拍 selection-rerun.py/RUN-M3 双套历史实现通过） |
| `6F25AF8AC57D90F6` / `8903B290AED31680` | g4-fixedpool-20261203/G4FIXEDPOOL2-20261203T080944Z.json / G4ANSWERCMP-20261203T080342Z.json（152 原档同 sha；摘要 ANALYSIS-g4-round23.md 同目录） | **G4 轮2 三臂对照 + 轮3 答案质量层（业主委托选型，全量）**：轮2（414/414 ×2 pass 干净）A 重排常驻 hit@1 0.8865/hit@8 0.9831 vs B 关重排生产形态（进程内 BM25 top8，在役 `retrieve_hits` 同源镜像，台账 4071+2 增量重放）0.7657/0.9444；配对 hit@1 **61:11 p≈0**、hit@8 **16:0 p=3.1e-5**、hit@10 18:0 p=8e-6（B 在 k≥8 零翻赢）；复现性=重排两遍 408/414 序列逐字同、top1 翻 1（网关真实非确定性，结论级噪声）；延迟 rerank p50/p95 245/271ms vs BM25 44ms。轮3（120 题=差异题80+seed 对照40；GLM-5.3 温度 0 在役同源提示词；deepseek 主判+qwen 交叉，480/480 零解析失败）质量统计打平（忠实 3.42vs3.50 p=0.45、完整度 p=0.43）+ 幻觉行方向性 8 vs 18。相干性三源一致（蓝臂 0.7729=轮1=M3 基线；A pass2 0.8841=M6d rerank）。**终选建议=重排腿常驻生产**（四理由见分析页）——待业主确认后STATE 决断行入档。工装 probe2/probe3（箱上 sha `255…`→修版单调变更如实；修三处：快照真源 unit `RAG_SNAPSHOT_DIR=/data/ikb/app/serving`（ragcore-e2e launcher 默认在 systemd 下不生效）、drop-in 实例级 glob、裁判 PROMPT 哨兵替换防花括号；首轮 probe2 全量段错误=jieba 双进程抢建缓存如实记录后单独重跑） |
| `0FAC91D5073ED641` | eval/insightpro-cards-20261203/INSIGHTPRO-CARDS-PRESSCREEN-20261204T015506Z.json（152 原档 `/data/ikb/app/eval/` 同 sha） | **第三方裁判预筛轮（业主拍板执行：升格=维持 external-2 / 复核=外部 LLM 预筛）**：三号裁判=qwen3.5-122b（网关目录 19 模型实时拉取，`IKB_CHAT_MODELS` 允许列表内除生成位 GLM-5.3 与双裁判外唯一剩余可用位），44 卡=needs_human 6 全取 + 378 卡按 doc 分层等距抽 38（每 doc≥2/3-4 配额），同一 JUDGE_INSTRUCTION 契约。44/44 解析成功（43 direct+1 after_retry，零 unparseable；faith 4.93/supp 0.993/幻觉卡 0）。结果=① needs_human 6 张三号裁判 6/6 站队交叉位（support 分歧四张主审 0.2-0.5 vs 交叉&三号 1.0=主审严格位少数；幻觉卡 …608131:19 P=2/X=4/T=4，2/3 裁判否定幻觉存在），**口径纪律不动：分歧已触发即保持旗，多数不冒充通过**，6 张仍是后续人审最优先面；② 分层抽样 38 张 triple 分歧闸仅 1 张 FLAG（…608131:1，supp 差 0.75）——主审判值第三方视角无系统性漂移。过程注记：第一版对照 10 张伪旗=主档 v2 初版漏并 ckpt-judge 重建判值，当场补全（judge_source=batch-full/smoke-crossfill/ckpt-rebuild-no-raw 三态如实标注，378 ok 卡判值覆盖率 100%）后复算。预筛不改 audit_status（llm_reviewed 维持） |
| `8F89CE7B5119D64A` | eval/insightpro-cards-20261203/external-review-RECEIVED-20261204.json | **外审回执落档（第七裁判列）**：业主将外部 LLM 评审回执 7 行原样传回（人工环节执行）；逐字留档零改写，输出与委托书契约完全对齐（per_field 四值域零失配、每卡 reason 带原文引用）。**净结论**：① 4 张 support 分歧卡 E 全部 faith≥4/supp≥0.8 与 X/T 同向=主审 supp 分歧确认为口径差异（P 以"字段少"扣 supp）非卡片错误；② 幻觉卡 …608131:19 E 独立复核证实同一幻觉断言（"按…执行"误标"例外"，faith=3 全场最严）→ 幻觉存在性四裁判 2:2（P、E vs X、T），needs_human 旗证据增强、改稿方向明确；③ …131:15 E 实指"单填'长期'丢失禁止语义与适用场景"=字段信息量不足型缺陷确认（建议 re-gen/人工补录）；④ …131:1 分层 FLAG=T 的 0.25 差异未复现=孤立噪声，无需动作。E 均值 faith 4.43/supp 0.871/幻觉卡 1。口径不动：audit_status 维持 llm_reviewed、旗全保持（不撤不升，多数票不冒充通过）；gen contract 增量两点入档（多段头条款多子项摘录授权 / 字段信息量不足类观察）；例外字段 unsupported 再实证业主生产口径（三类高风险字段保留自检，党群/行政补批在跑） |
| `0D217E00ADE40CFF` | eval/insightpro-cards-20261203/external-review-SCOPE2-RECEIVED-20261204.json | **外审扩围轮回执（scope2，38 分层抽样 + not_machine 纲要复核）**：业主原样传回，38/38 四值契约解析零失配 + 1 张 machine_extractable 形态（schema 双态如实注记），键集与预筛分层抽样逐位一致；对照分析 `external-review-scope2-ANALYSIS-20261204.md`（sha16 `587DCD193062B6BC`）。净结论：E faith 均值 4.711 / supp 0.947（P=0.929/X=1.000/T=0.997）→ **抽样层四裁判高度同向，批001 判值面获独立背书**，主审 supp 严格位再次证实为口径差异；**E 新抓 2 张幻觉指认**（…9026:2 定义句入例外 / …73422081:2 经营租赁定义句——均为「分类定义文本填进例外字段」同族缺陷，三裁判同卡幻觉全 0，列 gen 契约收紧观察）；not_machine 卡 …9026:1 E 判可机提（待行政批收口后单卡 re-gen 实证，不成则维持人工补录）；4 张低危改稿批评入人审观察。旗不动、audit_status 维持 llm_reviewed（external-3 信号层） |
| `588AF46A3932BDF4` | eval/insightpro-cards-20261203/party-batch002.json（/data/ikb/app/eval/INSIGHTPRO-CARDS-20261204T030611Z.json 同 sha） | **党群线 batch002 终账**（ANALYSIS-batch002.md）：414 卡 gen 408+6 unparseable（修正晨间日志口误"414/414 全成功"）；自检 0 改稿 0 降级（三类高风险扣件零越位）；双裁判 414 全解析（P faith 4.778/supp 0.944；X faith 4.986/supp 0.996）；primary 幻觉 0 行；needs_human=7（4 口径旗 + 3 空卡旗）。**本轮关键发现——23 张全字段空卡三类分层**：~16 张口径内合理空（制定目的/附则，非缺陷）；≥1 张漏抽型空卡（…596561:18 被 X 抓到原文可抽而卡全空，已是 NH 旗）；**裁决盲区 3 张**（…39617:8/…256257:1/…3145345:1 gen unparseable 却被双裁判按"合理空"判满分——NH 判据无"空卡+gen失败强制旗"规则，3 卡清单如实入档待业主拍板补旗规则）。meta batch 字段标签错位注记（batch001-finance → 实为党群线）；gen 失败 6 卡单批 re-gen 待排；NH 7 张进外审 V3 扩围包 |
| `B27338B379793C51` | eval/insightpro-cards-20261203/party-batch002-FLAGGED.json | **empty-card 闸落地（业主拍板当轮执行）**：生产判据升版（insightpro-cards-batch.py 归并后对全字段空卡强制旗——gen 失败/合理空（目的依据、附则）/suspect 三态，幂等；batch 标签参数化 CARDS_BATCH_LABEL 修元数据错位）+ 存量派生档 party-batch002-FLAGGED（原档 588AF46A3932BDF4 不动）：党群 NH 7 → 23（新增 16 = 3 张误判满分 unparseable 卡补旗 + 13 张 suspect 空卡入人审面；purpose/ancillary 合理空 3 张不旗只注记）。箱上脚本已同步（双侧 sha16 `9F7B35AAFF4F76B2` 一致，`.prev` 留底）；在跑行政批不受影响、收口后走同款派生补旗 |
| `6BA2A70207005BD1` | eval/insightpro-cards-20261203/admin-batch003.json（/data/ikb/app/eval/INSIGHTPRO-CARDS-20261204T043200Z.json 同 sha；双侧回仓核验逐位一致） | **行政线 batch003 终账**（ANALYSIS-batch003.md，12:32 ALL-DONE rc=0 全程 86 分钟）：592 卡 gen 583+9 unparseable（规律显著 8/9 为总纲式第一条/大段条款）；自检扣件**首次真实咬卡**（rewrite=2、demoted=1，时限字段降级留人工实证三类高风险口径价值）；双裁判 592 全解析；needs_human 原判据 25 → 新 empty-card 闸派生档（`admin-batch003-FLAGGED.json` sha16 `03AE460E4883065B`）**35**（6 张曾被"合理空满分"误判的 gen 失败卡全部补旗、与党群批盲区同型；20 空卡 19 旗 1 豁免）；primary 名义幻觉行 4 行经语义甄别为 3 行缺失抱怨误入幻觉数组（judge 协议对空卡口径缺陷，改进点 #3）+ 1 行疑似真幻觉（…5466765762562:3"副董事长"归属，已被 NH 捕获）——账面原值保留不动；meta 标签错位同源注记 |
| `DE70CE264DCA1E32` | eval/insightpro-cards-20261203/INSIGHTPRO-CARDS-THREELINES-20261204T050231Z.json（人审总表 csv sha16 `009E5F9E3DC74B91`） | **三线初提卡片总档合档（首版，已被 T0612Z 刷新取代）**：财务 379 + 党群 414 + 行政 592 = **1385 条**（修正此前口头误报 1485——算术笔误，以本合档 tally 为准），仅注入 line 标签、判值/旗标/来源原线原样；合档输入为党群/行政原档（NH 7/25），与 empty-card 闸终面存在口径差 |
| `A1E67AB5F4AB74E9` | eval/insightpro-cards-20261203/INSIGHTPRO-CARDS-THREELINES-20261204T0612Z.json（人审总表 csv sha16 `8C58E8A353554967`） | **三线总档口径刷新**：改用新闸后 FLAGGED 派生档合档（party-batch002-FLAGGED / admin-batch003-FLAGGED），needs_human 真账 **64 张 = 财务 6 + 党群 23 + 行政 35**（修正此前"合计 58"漏计财务线 6 张既有 NH 旗）——人审总表 csv 筛 NH 即全公司完整人审面；卡片判值原样不动，仅合档输入换档 |
| `D3E6F28BA87FF315` | eval/insightpro-cards-20261203/external-review-scope3-packets-20261204.md | **外审 V3 扩围包（业主"出包"令）**：全部 needs_human 58 卡（党群 23 + 行政 35，源用新闸 FLAGGED 派生档），同 scope2 契约 + 两则协议话术（"字段留空/漏抽不是幻觉"防误用 + 空卡"是否其实可提取"附加问）；三号裁判值刻意不放入包保独立。**话术 v2 修订（同日，业主令：外部专家非本项目团队，避免内部黑话与 AIGC 腔）**：任务说明全面改写平实表达（"初稿整卡为空的卡"替代"空卡闸旗卡"、"并排对比参考"替代"第七裁判"、"可以提取出来"替代"机提"、补 JSON 示例+unsure 纪律），卡片内容零改动（body 从 # PARTY 起逐字保留）；单包 v2 磁盘 sha16 `D3E6F28BA87FF315`（v1 磁盘值 `5A50DBBFCB638781` 留此注记可回溯）。**上传播包**：`external-review-V3-packets-CODEX-20261204.zip`（44.5KB，zip sha16 `7C1E2EB74F21F526`，6 条目=4 md 分包+README 平实版使命书；解包逐条目字节位等校验 6/6、卡 id 并集 58 守恒）。分包磁盘值：PART1-PARTY `1B0CB6D32B00CD0D` / PART2-ADMIN-A `D5FD130AF5EE9C75` / -B `AF2E7C36135C1992` / -C 单卡 108KB 例外（…576562:13 责任清单第一条原件 40KB+ 附表，不强拆如实例外）/ -D `340B91DA1BFCF361`。约定输出=每卡一行 JSON 回执原样回传，我方并排对比处理（信号列，不改旗不升格）；行政批 B24 收口后如需增补按同契约续包 |
| `FCC38E8BB3E726E4` | eval/insightpro-cards-20261203/external-review-V3-CODEX-receipt-20261204.jsonl | **外审 V3 回执回收**（业主上传 Codex 外审，2026-12-04 原样贴回）：58/58 行 JSON 解析零容错、零重复、值域全合，卡集与包 58/58 守恒。并入排分析档 `external-review-v3-side-by-side-20261204.md`（sha `7EC93BFCD28DC31F`）：① faith 完全一致 23/58、差 ±1 内 43/58（74.1%）、≥2 差 15 张=两种口径模式（10 张空卡打分语义之差——外审"整卡为空判 1/0.0" vs 内部契约"留空≠幻觉判 5/1.0"，无实质冲突；5 张责任清单表格链卡外审站交叉裁判，P 过严——其中 :3 卡外审唯一幻觉指认"副董事长"与 P 的 conflict 旗同向，属表格续行归属争议）；② **空卡附加问主信号：38 空卡中外审判 34 张（89.5%）其实可提取并给建议值+引句，4 张不可提取全部是党群线原则/务虚条款**——反向证实 gen 失败主因是抽取能力而非条款不可结构化，为失败卡定向 regen 提供外审口径证据（**是否立项须业主拍板**）；判值/建议值零回写卡片、零撤旗、零升格 |
| `42188277A8915608` | eval/insightpro-cards-20261203/admin-round2-menu-20261204.md | **第二轮行政块候选菜单**（业主"第二轮行政块"令）：快照 89 份 − 已入批 43 份（财务 12/党群 16/行政首批 15）= **候选 46 份**（修正口头"约23"估计）；A 组体系文件 2 份（331,816 字 ISMS 巨型建议单独立项）、B 组制度正文 ~28 份、C 组短文 ~7 份、D 组党群务虚 ~9 份（部分与 batch002 主题重叠需去重）+ 1 组重复挂载需择一；三套圈选方案（推荐方案一 B 组 28 份≈+350-400 条 / 全量 46 / 高频最小步 10-12 份）待业主拍板，批脚本+新空卡闸已就位发车即跑 |
| `C6E6867AF857CC8A` | eval/insightpro-cards-20261203/admin2-b24-20261204.json（/data/ikb/app/eval/INSIGHTPRO-CARDS-20261204T072615Z.json） | **行政二轮全量 B24 收口**（24 份 / 580 条款，批次 `admin-round2-b24`）：gen direct 453 + after_retry 73 + unparseable 54 = **90.7% 解析**；自检改稿 0、字段降级 0、双裁判失败 0、幻觉行 0；needs_human **63 = 60 空卡闸旗（54 gen 失败 + 6 直抽空卡，口径豁免 0）+ 3 裁判旗**。**生产闸派生复核 newly=0**（emptyflag 复跑零漏旗，三连验证 pilot 15/15 → B24 60/60 全过）。失败分布：科研 3 份 26（长条款/表格密集，与外审 V3"34/38 空卡其实可提取"互证 → 定向 regen 提案已立档待拍板）。终账分析 `ANALYSIS-batch004.md`（sha `6992CFB4F4171A4A`）、FLAGGED 派生档 `FE1BFF1F03E6094C` |
| `3C59D334E50A3E63` | eval/insightpro-cards-20261203/INSIGHTPRO-CARDS-THREELINES-20261204T073012Z.json（人审总表 csv sha `EDC00300B8451AA3`） | **三线总档刷新至 1965**（`merge-three-lines.py` 三线齐参：财务 379 + 党群 414 + 行政 592 + admin-r2 580）——行政二轮首次入总档；旧档 T0612Z（A1E67AB5F4AB74E9）行保留为 superseded；中途缺参空跑产物 T073006Z 已删除（`party/admin` 计 0 为无效档，如实注记） |
| `C2BC257EEE333AEA` | eval/insightpro-cards-20261203/agroup-trialcut-20261204.md（等待期件①） | **A 组体系文件试切评估**：窗口切分（500-1000 字）对体系文件**否决**——800 字窗口 90-94% 跨条款拼接；ISO/GB 编号行锚法为正解（覆盖率 97-99%）。A2（QEHS 63k 字）≈215 锚片/实质 ~150 条可先行单批；A1（ISMS 331k 字）2,337 锚片/实质 ~1,300 条须**分册三批**（6 个巨型片 18.5k/9.7k/7k 字踩中长条款失败形态）；义务条款占比仅 32-44%，立项价值中等待拍板 |
| `B4E2E32519C486C0` | eval/insightpro-cards-20261203/party-dgroup-dedup-checklist-20261204.md（等待期件②） | **党群 D 组批前去重核查**：菜单 9 项对账——"两个责任"细则**快照不存在**（如实注记）、容错纠错已入 B24、廉洁意见规程挂行政侧移交 C 组；未入批实际 7 份，**3 份锚全准入**（职代会 31 锚/董事会决议跟踪 17/授权办法 17 ≈ +65 条 D 轮可即行）、3 份零锚暂缓（三重一大二级机构意见主题重叠 2023-69 已批/纪检监察考核全文无条款号/"两会一层"权力清单=清单型且系已批卡外部依据件，不为凑数硬切片） |
| `354B36B3CD802C91` | eval/insightpro-cards-20261203/ask-prestudy-result-20261204.md | **问答预研执行收口**（预注册协议，业主"执行"令当日）：15 题×2 腿 + 双裁判判值（deepseek-v4.1-flash 主判 / qwen3-instruct 交叉，judge_protocol 传输层逐字复用）。**预注册主判：A/B 组合计引用正确率 基线 8/10 vs 卡片增强腿 10/10 = +20pp ≥10pp → 立项信号成立**（信号层）；A 组 +40pp（基线 3/5——2 题数值正确但条款错位，卡片附加后 5/5 全对位）；B 组 0pp（同文跨卡基线 rerank 已可达，边界如实记）；C 组负例双腿 grounded 零幻觉（拒答行为不劣化）。部署差异如实注记：在役 8900 快照=7 份种子演示文档（制度语料不在其上）→ 双腿走评测侧同码实例 8902（env 密钥/允许列表/网关继承在役进程，快照=制度语料 89 份 sha256 `2bb7997b…`+manifest 校验，在役零触碰，跑毕即停）；判值协议差异注记：phase2 verdict 被卡片 `_normalize` 剥键（expected_hit 丢失）→ P2B 解析层适配重跑为准。**待人工项：逐题引用条款号眼核（30 条）**。产物：题集 `43C45DFDAAD9515D` / 采集 `F686CFC1A5AA0A6C` / 对照腿 v2 `473E218CCC70248A` / 判值终档 `1D4DFECDA001461E` |
| `2F6BBBA081F1918E` | docs/architecture/insightpro-cards-ask-evidence-proposal-20261204.md | **问答实役化实施方案（拍板件·零执行）**：依据预研 +20pp 立项信号，立档四个拍板问题——①P0 前置（在役 8900 实例装载制度语料快照，现仅 7 份种子演示文档、变更窗件）②形态 A（ragcore 进程内装配分支，建议：`card_augment` 可选字段默认 false + 卡片 BM25 适配器 + env `IKB_CARD_INDEX` 未配置=行为与现状逐位一致）vs B（独立卡片服务进程）③上线闸=独立验收集 ≥30 题（A×12/B×12/C×6，seed 固定，与预研 15 题不相交）+ 预注册阈值（A 组差 ≥10pp/幻觉差 0/C 组不劣化/时延 ≤500ms）+ 人工眼核（预研 30 条欠账一并闭）④执行授权窗口。成本账 ≈200-300 行代码、验收集 180 次网关调用、注入不加生成次数；**进场使 G4/RERUN10 基线失效须消融重跑**已注记；判值不改 audit_status、卡片层 fail-closed 不静默降级。backlog「在线引用核验实役化」行与 algorithm-layer 时间线行已同步回填证据列；监控自动化 ikb-cards-admin2-watch（B24 收口触发使命已完成）已停 |
| `18CF328D661CA534` | eval/insightpro-cards-20261203/ANALYSIS-partyD3.md | **党群二轮（D3）65 条收口**：去重清单准入三份锚全制度（职代会31/董事会跟踪17/授权办法17）一次发批，复用 B24 全链零契约改动。收割 65/65（gen direct56+retry7+unparseable2；自检 demote0；**双裁判 0 失败全 direct、hallucinated_claims 全零**）；NH=4（空卡2+evidence_support_gap≥0.5×2）；空卡闸派生 newly=0；锚覆盖 65/65 零缺位。**总档刷新 1965→2030**（finance379/party414/**party-r2 65**/admin592/admin-r2 580），sha16 `FC516BC1C7D9E66A`，id 零重复，可作答池 1899。清单第4-6份维持暂缓（零锚/重叠/清单型）。产物：输入 `6E600578C804A546`/产物 `D3F080DB5E7FA666`/FLAGGED `18CF328D661CA534` |
| `880A43630CF29731` | eval/insightpro-cards-20261203/ANALYSIS-regen34.md | **regen 34 空卡定向重发（P2）收口**（提案 P2 路径，业主"按顺序推进"放行）：34 卡条款原文全部自原批输入找回（admin15×19+party16×15 零缺位，输入 `65121F9B75ECAF57`），同契约整卡重发（fresh ckpt 隔离）。**诚实账：PASS 生产闸仅 10/34（29.4%）**——gen 成功 18/失败 16（表格密集/续行链/列举长句形态如预判）；双裁判 34 全 direct 0 失败；gen 成功但裁判不过 8（faith<3/support<0.5/幻觉行）。回拼 splice-regen34.py 整卡替换（`_regen_of` 注记来源）party5（NH23→18）+admin5（NH35→30）；**总档刷新 sha16 `F700AC4A251AE1C9`**（2030 张 id 零重复，NH 131→**121**，可作答池 1909），回拼摘要 `splice-regen34-result.json`。结论：外审"可提取"预判与生成器实抽能力存在系统差距——P2 部分成立，余 24 张维持 NH 归 P1 补录（建议值引句可复核）；判值零重算、未过闸零回写、在役链零触碰 |
| `2B4DA15BB0EF4858` | eval/insightpro-cards-20261203/SPECS-PROBE-20261204.md | **技术规范线 P0 只读盘点探针（全链 GET，零写零凭据尝试零登录猜测）**：匿名可达性实测——规范库 API 全端点闭在 PIGX OAuth2 后（4 个探测端点全 424 "Full authentication is required"），无凭据即无法盘点；主 JS 为平台壳（3.64MB，300 懒加载 chunk），业务端点面经 chunk `publicBase.93368b2f.js` 露出（knowledgeBase 树 / publicKnowledgeBase 节点与数据集——**仅记录，含写面端点从未调用**）。盘点路径收敛二选一待业主拍板：A=给只读演示账号/token 续跑探针（清单/格式分布/锚法/表格密度抽样，admin-round2-scan 同方法学）；B=业主直接给导出清单走 P1 先导批。先导批技术前置（ragcore MinerU 位）不依赖该平台账号，只依赖规范文件本体 |
| `E17062CE39AC512D` | eval/insightpro-cards-20261203/flag-regen-notmachine-20261204.json（/data/ikb/app/eval/INSIGHTPRO-CARDS-20261204T034151Z.json 同 sha） | **not_machine 单卡 re-gen 实证（回应外审 E 判可机提）**：…9026:1（接待管理办法第一条·制定目的条款）以生产形态（GLM-5.3 3000-token+禁思考链）单卡全链 re-gen——**gen 仍 unparseable 失败**（与批001 not_machine 定性一致，外审"可机提"建议经生产实证不成立，维持 not_machine=人工补录口径）；新 empty-card 闸首战实战正确（该卡被判 `empty_card_gen_unparseable` 旗 needs_human，双裁判再不会把 gen 失败卡误判满分——P/X 判值仅作并排信号）；judges 判该卡 P=5/1.0（实指"原文含制定目的、依据等可抽信息，完整度 0"）vs X=5/1.0（判目的条款合理空）——同一分裂形态再次出现。结论：**…9026:1 维持 not_machine=人工补录**，人审时可用外审 E 的建议字段（适用对象=公司接待管理）作参照。379/379 满账路径维持人工补录，不改口径 |
| `（docs 归档 docs/archive/）insightpro-cards-finance-plan-20261203.md` | 卡片小试开工单（业主三拍板：财务线/初提清单/外部 LLM 审核） | **财务线 12 份正式清单实证到 doc id 级**（409 条号锚 ≈8.1 万字；0 条号"会计政策"1 份如实剔除注记）；确认岗=外部 LLM 交叉审核（`judge_protocol` 主审+交叉，audit_status=llm_reviewed external-2 不升 human-confirmed，分歧升 needs_human）；**轻量扣件=证据自我核验**（初稿后逐字段 supported/partial/unsupported/unsure 自评，不过改稿一轮再降级"不机提留人工"——agentic 最小 agent 实证价值；与交叉裁判串行不互替）。产物 `insightpro-cards-finance-plan-20261203.md`，批001 已开跑（见下行） |
| `D435AED0B24C1838`（smoke）/ `CA82B828FAE9A6F3`（全量批001，152 原档同 sha） | eval/insightpro-cards-20261203/INSIGHTPRO-CARDS-20261203T093631Z.json（smoke 3 卡）/ INSIGHTPRO-CARDS-20261204T010111Z.json（全量 379 卡；152 原档 `/data/ikb/app/eval/` 双 sha 逐位一致）| **卡片小试批001 冒烟收口 + 全量跑毕（2026-12-03 业主明示“推进到需人工环节为止”，选型权在 AI）**：链路=生成（GLM-5.3 温度 0，只依据该条原文，禁外部知识）→ 证据自我核验（五字段 supported/partial/unsupported/unsure + 改稿一轮，仍不过降级 not_machine 留人工）→ 双裁判（deepseek-v4.1-flash 主审 + qwen3-instruct 交叉，`judge_protocol` 单一来源；分歧 =faithfulness≥2 或 evidence_support≥0.5 或幻觉存在性不一致或任一裁判未解析→needs_human）。冒烟 CARD_LIMIT=3 全链绿（自检 3/3 零改稿、裁判 3/3、needs_human=0，单卡全链 ~40s 并发3），三条总则抽取成色人工抽核通过（空字段如实留空零编造；摘录逐字；裁判 mode 全 direct 零重试；主审/交叉 completeness 有正常分歧 2vs5 不触分歧条款；自检对空字段报 supported=无违规语义注记入档）。**工装坑如实**：进度日志在持锁块内调用带锁 log()→ threading.Lock 不可重入自锁死（gen 3 卡落盘后进程僵死，数据无损）——修法=日志改无锁打印（GIL 下单行 print flush），死锁进程 pkill 清场后 checkpoint 幂等续跑实证。注入集=12 份条款切分 379 条（行首锚；`bimgis_…1553` 2 个非行首锚 FLAG any=34 如实）。**全量批001 终态（2026-12-04 晨收口）**：gen 332/379 成功（47 张全 unparseable 零 call_error）、自检改稿 2 张降级 0、双裁判 379/379 零解析失败、幻觉行 primary/cross 双 0；needs_human 终口径 = gen_ok 4（全 support 分歧；运行日志早段 18 含 14 张 gen 失败空卡的分歧=工装口径混杂已修正如实并档）。**过程事故如实**：judge 段 181 卡处本地管道截断（`Select-Object -First`）殃及 ssh 致远端进程死亡（箱侧无 nohup）→ nohup detach 幂等续跑 198 张完成；判值重建带 `_judge_source` 标注（153 张 raw 因进程死亡丢失、判值数字无损）。修复链路见下行 |
| `1BEE5DAF0EC4857A`（修复批002）/ `B10B006D1BD61328`（bad5 变体） | eval/insightpro-cards-20261203/INSIGHTPRO-CARDS-20261204T012802Z.json / INSIGHTPRO-CARDS-20261204T013206Z.json（152 原档同 sha 逐位） | **卡片小试修复链路终账 378/379（2026-12-04 晨，业主选优授权内）**：修复批002 = 47 张失败卡以 `GEN_MAX_TOKENS=3000` 全链重跑（隔离 ckpt `hard47`，批001 原档不动），**42/47 翻正**（faith 4.619/support 0.920/needs_human 4/幻觉行 1——字段级有价值幻觉：差旅费报销执行依据误标"例外"，双裁判分歧闸正确拦截）；bad5 变体 = 剩余 5 张 raw 解剖定性为 **GLM-5.3 英文思考链散文**（与条款长度无关 128–442 字，6600–10000 字符 "Let me analyze..." 跑满 3000 token 到不了 JSON，LEG3R 裁判散文同病），硬化 system 禁思考链+直接以 `{` 开始后 **4/5 翻正**（faith 4.750、needs_human 0）。**终账：378/379 机提成功；唯一 not_machine=`bimgis_2047576672800129026:1`**（接待办法制定目的条款，机提本不适格）。实验B（自检扣件增量对照，332 卡原稿直判，`2DBD02FEDE35777E`）=判值面打平（faith +0.045/support −0.007/幻觉双 0/needs_human 4 vs 5），机制面自检抓到双裁判未点的 2 处字段越界——扣件取舍挂业主。主档 `INSIGHTPRO-CARDS-MASTER-20261204V2.json`+人读 csv（三段归并，needs_human 并集口径终值 6=batch001×4+repair47×2，带来源前缀）；分析页 `ANALYSIS-batch001.md`；业主审核包 `docs/architecture/insightpro-cards-review-kit-20261204.md`。**人工环节**：needs_human 6 张+not_machine 1 张人审、升格规则三选一、扣件取舍、推送放行（commit 栈本地积压） |
| `（docs 侧）algorithm-layer-architecture-20261203.md` | 算法层架构三图（现状/预想/前后置链路） | 全组件代码锚实证（分块 para-280-40-v1/inproc BM25/ES-ik/dense cos 无 ANN/RRF/交叉编码器重排/拒答+sanitize/台账单写者/G4 方法层）；缺失项如实零标注（查询改写/MMR/在线引用核验/多轮/ANN/反馈闭环），新增模块统一上线闸（固定候选池消融+裁判协议+延迟入账）；**target-state 色标图**（绿=在役/橙虚线=backlog 待批/灰虚线=占位）独立成页；Agentic RAG 三步走挂 backlog（卡片小试=第一实证） |
| `（docs 归档 docs/archive/）insightpro-trial-three-point-review-20261203.md` | 三点复核交付（提请案 `389FED295BA835B3` 的待批三点做成可拍板形态） | **InsightPro 三点复核**（快照只读复算，89 docs 全 internal）：①主题线候选实证——财务（13 份，条号密度最高组）/党群（18 份，与 421 题评测族重叠省题集）/行政（41 份量大需切块）三线初提；②候选清单已核制度正文在快照 content 可查全文（非标题壳，附件型通知主文件含正文）；③工时口径=AI 初稿 1-2 人日 + 专家确认 350-500 条目约 20-40 人时（1-1 专家人周关键路径，与提请案一致）；解析层条款/页码弱点如实（卡片必须人审，不能机提机发）。三点决策选项列于文末待业主圈 |
| `—` | services/rag-core/tests/test_search_strategies.py 新增 crash-window 负例 | **G5 五类负例映射补缺口**：既有覆盖=③重复提交幂等（`test_duplicate_commit_with_rebuild_no_duplicate_cache_ids`+closed_loop idempotent）、④回滚 stale（`test_stale_index_revision`+409 断言）、⑤增量续写 dim 失配 fail-closed（`test_rebuild_dim_mismatch_rejected_fail_closed`）；**本轮补齐**①/②"两件分开写 crash window"双向行数失配拒载负例（矩阵新+ID表旧 / ID表新+矩阵旧 → 装载 fail-closed 拒、dense 腿 disabled、词法腿不受影响）。在役实态自纠：8900 commit=1+台账+dense 重建已于 2026-11-30 业主授权启用（见上 6b/294 两处更正）；8901 plan-only=单写者约束成立 |
| `01593E448EEDDF11`（箱 /tmp/crossjudge + 本仓具同） | judge_protocol.py（裁判协议单一来源）+ 修复案三件：重放 `04BA27954AB8F11E` / 编排测试 `9FFF16F399F8B175`（parity 矩阵 10 行+编排 6 态，stub 无 LLM）/ 逐字校验 `45C97D1A65ACD1A5`（PROMPT 逐字同 + 历史 raw 幂等复判） | 交叉位裁判家族修复工装；持久挂载=与 pceval-leg3.py / rerun10-judge-replay.py 同目录（缺件直接关断，绝不静默退回旧行为）；pceval-leg3.py 接入后 parse_outcomes 直方图与 mode/raw/raw_retry 随行入档 |
| — | tasks/m6h-l2-structure.py（sha `85e54dfacf04f1cc`） / m6h-combine-graph.py（sha `5ae95e82cdaa483f`） | L2 规则抽取 / 三层合并脚本（可复算） |
| — | tasks/remote/m6h-l3-llm-extract.py（sha `38d171717bb52d3a`） / m6h-l3-full.py（sha `b1a1d1c08d22f747`） | L3 试点 / 全量抽取脚本（152 网关 chat，凭据 env 零打印） |
| — | tasks/remote/m6f-qa-redblue-eval.py（sha `a9ebed4920c95ee7`） | 152 现场三臂评测脚本（8901 QA 端点，凭据经 env 零打印） |
| — | tasks/remote/m6f-llm-probe.py（sha `d3f9239bceca1e5d`） / m6f-deploy.sh（sha `d62c76fcb27bd883`） | 8900 llm 模式红臂定性探针 / 开关部署脚本（blue|red|restart + health 核验） |
| — | tasks/m6g-related-graph.py（sha `494bc5a3fec623e4`） | M6G 轻图谱构建脚本（dense 缓存复用 + 题名双层索引，可复算；本地对齐资产见 §4 依赖文件） |

其余 `RUN-20261125*`（M0-M2 早轮）、GW-SMOKE、E2E-TL/m2_textlayer 为过程记录，以阶段文档引用为准。

## 5. golden 复核产物（`artifacts/eval/golden-review/`，本轮新增）

| sha256 前 16 | 文件 | 内容 |
|---|---|---|
| `9eb8e1f85c6ac35b` | GOLDEN-REVIEW-REPORT.json | 汇总：verdict 计数、双口径指标、master 复核摘要（run GOLDEN-REVIEW-20261126T094725Z） |
| `df521840b19907d9` | GOLDEN-REVIEW.md | 复核报告（方法、结果、口径注明、剩余人工项） |
| `27b534d19524db4a` | （corpus 侧）`artifacts/corpus/bimgis-zhidu-2026-11/queries/golden-v1-agent-reviewed.yaml` | **复核后 golden**（421 条，annotated_status=agent-reviewed；非人工专家终审） |
| `9fb51747f741ac7b` | MASTER-FIXES.json | 主控终审修正 3 处全留痕（q0116→relocate、q0368→keep、q0279→keep） |
| `8ec58883df02c3ee` / `712043f26d6b3702` | EVIDENCE-TRACE.json / EVIDENCE-AUDIT.json | 证据溯源：83/83 IN-SCOPE、0 条编造；328 条逐字 + 83 条转述型审计 |
| `917eca5d87d2f07e` | verdicts_merged.json | 421 条合并判定明细（batch_01..08 原始判定 + 修正） |
| `7f6afeef742e6581` | SEED-GOLDEN-REVIEW.md | seed golden-v1（17 条）独立复核：17/17 正确（fixtures 未动） |
| `92de8a80aa4f49f6` / `6d7bc6c7f2b5efb1` | GOLDEN-MECHANICAL-VERIFY-20261202.json / golden-mechanical-verify-20261202.py | 机械层质量校验（2026-12-02）：S1-S6 六项全过、可复算；S6 澄清 v1 头部哈希口径（语料快照哈希，非 v0 文件哈希） |
| `97bbe86fc8c728e3` | human40-review-pack-20261202.json（生成器 build-human40-pack.py `1e2e351ef7cad781`） | 40 题人审打分包（案 v2 比选定稿：A 拒答域 7 ∪ B 差分 12 ∪ C 多文档 4 ∪ 实测弱 25 去重；逐题=标注事实+LEG3R 主裁实测+幻觉旗标） |
| `49ecff42b5269482` | human40-worksheet-20261202.html | 40 题人审工作台（本地零网络；内嵌 30 份被引文档全文；localStorage 草稿+JSON/MD 导出；Edge headless 渲染+交互冒烟 PASS；首版 persistSave 缺陷同日修复已披露） |
| `7b7537d166da8038` | human40-review-ingest.py | 回灌脚本（三道闸全实测：覆盖闸/TEST-FIXTURE 合成闸/差分核；dry-run 机制自测全过；--apply 写 golden-v1.1 human_* 层，真实回灌首执时验证）。**2026-12-03 扩版二（旧 `870bf15b4b3f7453`、首版 `43c3f0cc8522e84c` 依次作废）**：`--layer external` 真实命名层 + **节点制确认记录**（confirmation_record 三节点：采纳决策/questionable 处置策略/覆盖边界——业主修订口径"诚实=准确归属，不是禁词"，确认策略是人拍的；自检改为 confirmation_record≥3 节点+not_covered 必须明示，替代原 human-confirmed 非否定式禁令）+ rationale/note 兼容 + **潜伏 bug 修复**（GP 双 artifacts；human 路径从未真实落盘故未暴露）；负例自测=合成闸 exit 1、非法层名 exit 2 |
| `CC94D2240AB53E47` | `artifacts/corpus/bimgis-zhidu-2026-11/queries/golden-v1.2-external-adjudicated.yaml`（**2026-12-03 已随部署 #4 交付 152 `/data/ikb/app/eval/`**，箱侧 sha 逐位一致；旧 `CE700CEC63F784E3` 作废=仅文件头确认记录改节点制，数据字段逐位同源） | **golden v1.2 业主采纳 external-2 全裁层（2026-12-03 --apply 首次真实落盘）**：421 题不变；external_verdict 全 40（keep20/q8/rel3/exp2/na7 原值入档）；working_verdict **零变更**（评测可比性不损；8 题 questionable 显式维持现值+external_questionable 旗标）；working_expected_docs 5 题修正（q0008/q0016/q0017 改指、q0018/q0301 补单）；头字段 confirmation_record（采纳决策/questionable 处置策略/覆盖边界三节点，not_covered=18 残差 token 与 no_answer 余 6 题待点验）+rerun_reference（`293BE5FAED4357A5`/`8A3F7C3AD6FE5F79`）。差分 10 题受影响重跑对照已于同日完成（见上行）；回归 172 passed。**not_covered 两项已于同日收口**（§4 两行）——golden 文件本身不改（保持箱侧交付 sha `CC94D224` 一致）：not_covered 字段是 apply 时刻的覆盖边界快照，收口状态以本台账为准 |

## 5b. 外部核验包（`artifacts/audit/`，2026-12-02 业主指令新增）

| sha256 前 16 | 文件 | 内容 |
|---|---|---|
| `b21f3e22e78031a0` | （scripts 侧）`scripts/external-audit-pack-builder.py` | 核验包生成器（可复算；双包模式；含出包泄漏门禁与 manifest） |
| `db5e585efa6d7fee` | external-audit-pack-20261202.zip | honesty 包：**台账诚实性核验**（38 件 + 使命书四探针 P1-P4 + findings schema；215KB；mandate 标题更名致重打 `0305baec…→db5e585e…`，文件集不变） |
| `c4be76476f9d7bdc` | external-audit-pack-tech-20261202.zip | tech 包：**技术路线先进性与可行性核验**（44 件=同 38 件+6 件实测聚合分析；五探针 T1 选型评级/T2 评测方法论/T3 前瞻路线可行性/T4 工程债/T5 技术押注；components/bets 强制 schema） |
| `e7cb05f0e9e78f2c` | （audit 侧）`external-review-github-brief-20261202.md` | **GitHub 直审版提示词**（业主定：外部 LLM 直接审查 GitHub 仓库，不投喂文件包；三层路径框定——`services/rag-core` 全源码必读、`docs/deploy` 有意排除；要求报告头写明实际读到的 commit 号；五个问题 + 输出 JSON schema + 报告开头复述三条；文末附路线图摘要兜底；业主侧备忘不外贴）。2026-12-02 业主批"避免 AIGC 感与词汇堆砌"→ 全文按平实语体重写，问题与结构不变；指纹 `f49635df13905183`→`e7cb05f0e9e78f2c` |

| `2f1258114ca12b8e` | （audit 侧）`external-review-RECEIVED-20261202.md` | **外部审查原文留档**（业主 2026-12-02 从外部 LLM 会话原样粘贴回传；外部读锚 `a70cd16`；本方核验：15 处行号引用逐行命中、12 个关键数字与实录一致，无更正项；结论"现有路线可行沿用/P4 有条件/P5 暂缓生产"与 roadmap 同向，作外部佐证；逐条处置见 backlog G 段） |
| `389fed295ba835b3` | （docs 归档 docs/archive/）`insightpro-trial-proposal-20261202.md` | InsightPro 条款卡片小试提请案（外部审查新增建议的立项前评估页：目标/最小小试口径/五项对照判据/成本边界/待批三点） |
| `a906052bb1fb3316` | （scripts 侧）`external40-adjudication-pack-builder.py` | 40 题外部裁决材料包生成器（可复算；逐件泄漏门禁；与快照/打分包均不含生成） |
| `131c8ddfc69b4c1d` | （golden-review 侧）`external40-answers-GPT6-20261202.json` | **external-2 层裁决回传（原样落盘）**：GPT-6 Codex 全裁 40 题，provenance 三条复述齐+30/89 覆盖边界自报；分布 keep20/questionable8/relocate3/expand2/no_answer7；经回灌脚本三闸干跑全过 |
| `fe90f349bb2a8d60` | （out 侧）`out-external2-GPT6-20261202/human40-ingest-report.json` | external-2 差分报告：差分 10 题（5 处裁决变更+5 处同值修正文档列表）+重跑对照清单 10 题；本次未跑 --apply（external-2 不写 human 层）；我方抽查实核 3 题逐字命中/q0117 行号偏差如实记录 |
| `5b139a3fe6e25c4d` | `external40-adjudication-20261202.zip` | **外部 LLM 全裁 40 题材料包**（2026-12-02 业主拍板"外部全裁、external-2 层、人审另排"后产出；34 文件=任务书[五值域 keep/questionable/relocate/expand/no_answer+输出模板+三条复述] + README + snapshot-meta + 40 题打分包 `97bbe86fc8c728e3` + 30 份被引快照全文[带 title/collection/sensitivity 抬头] + manifest 逐件 sha16；452KB；自检三方指纹 PASS、值域与回灌脚本对齐 PASS。首版重打披露：任务书一句缠句修正，`05325AA412990B3F`→`5B139A3FE6E25C4D`，差异仅任务书文字） |

排他说明：外部核验包不替代 40 题人审（外部 AI 复核 vs 人工语义层终审，互补不互替）；
回灌按 findings/组件评级逐条实录比对，属 LEG4 口径的外部复核层。

机器草稿基准：`artifacts/corpus/bimgis-zhidu-2026-11/queries/golden-v0.yaml`
sha256 `f971d4be2d0bb649…`（原件未改动）；语料快照 `snapshot.json` sha256 `2bb7997b6eb6e3d9…`；
89 份期望文档全部在快照内。

## 6. 复核后指标（同 ranking 数据、文档级去重口径；n=414）

| 指标 | machine-draft | agent-reviewed |
|---|---|---|
| RRF doc_hit@1 / @5 / @10 | 0.6923 / 0.9303 / 0.9399 | 0.7053 / 0.9444 / 0.9541 |
| RRF mrr@10 | 0.7939 | 0.8070 |
| es-ik-v2 mrr@10 | 0.8348 | 0.8439 |

口径不可混用：M3 报告 hit@10=1.0 为 **chunk 级**口径；本表为**文档级去重**口径。

**选型定论（2026-11-27，阶段文档 §12）**：① 服务检索索引维持 **chunker v1**（v2 无显著增益且不优于 v1，
v2 保留为结构元数据载体）；② **词法 RRF 无文档级增益**（hit@1 0.69-0.71 < ES 0.77），其增益仅限
chunk 级证据多样性，适配器保留用于 rerank 前证据池与 dense hybrid 评测；③ M3 汇总文件
`doc_hit` 字段实为 chunk 级口径（历史不回改，新报告统一真文档级口径）。

**dense/hybrid 实机评测（2026-11-27，阶段文档 §13，agent-reviewed 口径 n=414）**：

| 通道 | hit@1 | hit@5 | hit@10 | mrr@10 |
|---|---|---|---|---|
| es-ik-v1 | 0.7729 | 0.9493 | 0.9589 | 0.8486 |
| dense-v1-bge-m3 | 0.8164 | 0.9565 | 0.9638 | 0.8768 |
| **hybrid(es-ik-v1+dense-v1)** | **0.8261** | **0.9662** | **0.9758** | **0.8912** |

配对检验：hybrid vs es @1 = 27胜/5负 **p=0.00011（显著）**；dense 单腿 vs es p=0.060（不显著，
不构成替换依据）；ES 缺口 17 条 dense 补回 9 / hybrid 补回 8；hybrid 反向损失仅 1 条（q0024）。

**M6d rerank 实机评测（2026-11-27，阶段文档 §14.1，agent-reviewed 口径 n=414，本 run live）**：

| 通道 | hit@1 | hit@5 | hit@10 | mrr@10 |
|---|---|---|---|---|
| es-ik-v1（live） | 0.7729 | 0.9565 | 0.9807 | 0.8525 |
| dense-v1-bge-m3 | 0.8164 | 0.9614 | 0.9758 | 0.8791 |
| hybrid(es+dense) | 0.8188 | 0.9710 | 0.9783 | 0.8891 |
| **rerank-bge(es60∪dense60)** | **0.8841** | **0.9807** | **0.9879** | **0.9274** |
| rerank-qwen3 | 0.1618 | 0.6522 | 0.8696 | 0.3653 |

**跨 run 基线漂移事实**：es-ik-v1 live @10 0.9807 vs M3 持久化 0.9589——跨 run 比较作废，
rerank 结论只采 run 内 + 三层配对（阶段文档 §14.2）口径。**决断**：rerank-bge 数据支持开通
（显著优于 dense；vs 相邻 run hybrid 6W/1L p=0.125 未达显著），但接入属 API 行为变更
（QA 证据链路换腿），本轮先落成**开关式红/蓝对照能力**（见下 M6F），运行态默认关闭。

**M6f QA 端点红/蓝对照（2026-11-27，阶段文档 §15，evidence_only 8901，agent-reviewed n=414，top_k=10）**：

| 臂 | hit@1 | hit@5 | hit@10 | mrr@10 | 检索延迟（中位） |
|---|---|---|---|---|---|
| blue（M5 词法 BM25 基线） | 0.7657 | 0.9420 | 0.9493 | 0.8431 | 22 ms |
| **red（lex60∪dense60→rerank-bge）** | **0.8865** | **0.9734** | **0.9758** | **0.9261** | 322 ms |

配对：red vs blue **12 胜 / 1 负，p=0.003418（显著）**；同 run blue 复测逐 query 一致
（0W/0L，无漂移界证）；延迟 +300ms 系重排网关往返（batch64）。诚实口径：红臂为
**池换腿+重排组合效应**，rerank 单因子证据在 M6d（10W/0L p=0.002）；唯一负例 q0007
（llm 抽查显示生成层主动声明证据跨域，特征如实记录）；**运行态终态=默认 blue**
（开关值移除、health reranker=disabled 实测核验），开通落盘仍属独立决策节点。

## 7. 下阶段入口清单

1. ~~**chunker v1 vs v2 + RRF 选型重跑**~~ **已完成（2026-11-27，阶段文档 §12）**：服务索引维持 chunker v1；
   词法 RRF 无文档级增益，保留为 rerank 前证据池与 dense hybrid 用。
2. ~~**dense/重排腿接入**~~ **已完成（2026-11-27，阶段文档 §13/§14/§15）**：dense/hybrid 评测（§13，
   hybrid hit@1 0.8261 p=0.00011 显著）+ rerank 双模型评测（§14.1，bge hit@1 0.8841）
   + 运行态三策略开通（§14.3-14.5）+ **rerank 红蓝对照开关式落地与端到端评测（§15，red hit@1
   0.8865 vs blue 0.7657，12W/1L p=0.0034）**。
3. **批量血缘接入范围**（用户决断项）：e2e 已验证 document_id 命名与 manifest 映射可行；
   语料缺口新事实——《安全生产"两书一函"工作机制》《安全防灾应急指挥调度机制》两附件**正文缺失**
   （仅印发通知行），补录后 q0116 覆盖注记与 q0117/q0118 no_answer 判定需回填。
4. ~~**allowlist 默认模型决断**~~ **已完成（2026-11-27，commit `c75fcbc`）**：缺省按
   `IKB_CHAT_MODELS`/`IKB_EMBED_MODELS` **配置序**取首个在线模型（弃用字典序）；
   152 实机生效（QA 默认落 qwen3-instruct，中文正常生成）。
5. ~~**运行态统一与部署形态**~~ **已完成（2026-11-27，用户决断③，阶段文档 §14.3-14.5）**：
   systemd 双实例（8900 llm / 8901 evidence_only，接管替换 nohup）+ ES adapter 注册运行态
   （`IKB_ES_URL`/`IKB_ES_INDEX`）+ dense/hybrid 开通（npy 常驻 ~16MB，ids 重建序全等校验
   fail-closed，不引入独立向量库）+ 实机 smoke 全绿；运行态故障（GLM 思考耗尽致 content 空）
   已发现、修复并验证（§14.4，commit `bbac08b`）。
6. ~~**rerank 开通落盘**~~ **已落地（2026-11-27，阶段文档 §16.1，用户授权"继续推进"）**：
   152 env 单行 `IKB_RERANK_ENABLED=1` + restart，核验 = health 两实例 200（`reranker=down`
   如实）+ 8901 冒烟 rr_notes=2/2 + 8900 llm 3 条回归全 generated；回退 = 删行 + restart
   （蓝态=M5 验收行为，随时可达）。延后考虑项 = 重排延迟优化（当前 +300ms/查询）、
   蓝腿池扩展单因子分解实验（未跑，如实记录）。
6a. **M6G/M6H 相关推荐产品化**（决策节点，数据底座已备齐三层）：L1 元数据 + L2 结构规则
   + L3 LLM 全量抽取已完成（§17，646 唯一边、层间印证 32，LLM 全库实测 ~4.5 分钟）；
   待决项：① services 端图谱 API 是否暴露及形态（未做，未进前端）；② 部门实体归一化
   （别名分裂/误拓名清单见 §17.3）；③ L3 边语义人工终审（agent 抽验 15 条已记录，
   非人工专家终审）；LLM 全图抽取的"慢"疑虑实测推翻，**语义核验人力才是瓶颈**。
6b. ~~**ingestion HTTP 任务面**~~ **已交付（2026-11-27，§18，M7 边界=计划级）**：契约 v0.1 四端点中的最后两端点落地——`POST/GET /v1/ingestion/jobs`（文本直提 → parse_gate + chunker 计划，纯计算；commit 需 `IKB_INGEST_COMMIT=1`、仅登记内存态血缘、IndexRevision 不生成/检索不可见），本地 12 项负例+152 实机 18/18 冒烟；**索引可见性已打通（2026-11-30，M10 §20：commit → ES 写入 → IndexRevision 推进 → 词法检索命中，事务性 + 幂等负例锚定；M10.1 §20.4：重启恢复=台账重放（行数=修订序）、dense 增量重建 opt-in 实装（原子续写缓存，重启全序一致重载）——"增量仅词法可见"降为未启用重建时的默认注记）**；**仍开放（运行态/运维侧）**：~~台账与重建两开关在役启用决断~~（**2026-12-03 更正：8900 已于 2026-11-30 由业主授权启用**——drop-in `ikb-pilot.conf`：`IKB_INGEST_COMMIT=1`+`RAG_CORE_DYN_LEDGER`+`IKB_DENSE_AUTO_REBUILD=1`，单写者迁移已执行、恢复备份在箱；8901 维持无 commit=单写者约束已成立）、MinerU/原文件存储接入（§7-2 并案）、任务记录持久化、~~152 在役 commit 开通决断~~（同前，已开通）；
6d. ~~**PR 前整备**~~ **已完成（2026-11-27，`docs/acceptance/process-records-2026-11.md`）**：全仓验证矩阵（pytest 119/typecheck/lint 0 errors）、三条环境限制定性、红线扫描全绿、PR 说明成稿；**已推送（2026-11-30，152 中继，远端 HEAD=`d498579` 与本地一致）**；开 PR 待用户/Codex（入口与正文见 m8-pr-prep §6.5/§三）；合并前置=CI（Linux/Node24）复跑 TS 测试腿/build:dev/check:auth 三项；
6c. ~~**契约文档对齐现实**~~ **已完成（2026-11-27，§18.1）**：`rag-service-contract-v0.1.md` 增补实现状态注记（§〇：search/qa/health 已实机交付、ingestion 计划级、debug 未实现），不再滞后现实；
7. **解析门禁生产校准**：门禁规则 R1/R2 阈值按更多文类校准；文本层提取并入采集侧工具链。
8. ~~**五项业主决策**~~ **已拍板（2026-11-30，决策对话，全采纳推荐项，备忘
   `docs/architecture/ikb-app-auth-mode-decision.md` §5）**：① 鉴权=**B**
   email/password + 真库 ikb-pg + 受控迁移（授权生效：改动面/迁移面/顺序/负例
   四条约束随授权一并给定，执行日志见备忘 §6）；② dense/hybrid 缓存暂不刷新
   （差 2 chunk，维护窗口顺带）；③ SSH 凭据=密钥化后禁密码（**同日已执行完毕**：
   ed25519 专用键 + sshd drop-in 禁密码验证通过，回滚锚点=删 drop-in+restart，
   账户密码仍为 sudo 凭据）；④ 深度瘦身=保持现状（原型 zip/参照图留树内）；
   ⑤ PR 于 relay 推送成功后即启动（前置=远端 HEAD 对齐）。

## 8. 诚实边界（取用本索引前必读）

- reviewed golden 为 **AI 代理复核（用户授权）**，非人工专家终审；全部非 keep 条目已对话内逐条终审
  （relocate/expand 维持，q0279 升级 keep），仅剩 q0006/q0007/q0130 三条 **语料缺口**悬置。
- 评测语料为固定快照演示语料 + BIMGIS 真实制度语料（非生产服务数据）；网关/152 状态是当日实测快照，非常绿。
- 远端分支 `feat/rag-pipeline-m1` 当前 HEAD=**`d7fbec745a4b7b7591868de751018e39d2d6c298`**
  （2026-12-04 推送 #10，业主当次明示放行=当日第二轮"按顺序推进/请持续推进"：12 commits 上车——
  推#9 记录 / V3 外审回执回收+并排分析 / regen 提案 / B24 收口+总档 1965 / 出题 v2 /
  问答预研执行收口（+20pp 立项信号）/ 实役化四问拍板件 / D3 党群 65 条收口+总档 2030 /
  技术规范拍板件 / regen P2 执行收口（10/34 过闸、NH 131→121、总档 `F700AC4A251AE1C9`）；
  增量 bundle `relay10-20261204.bundle`（`8aaad64..d7fbec7`，md5 `e8db3977…`，本地 verify okay，
  箱侧 fetch 校验 tip 逐位一致 + 快进保护）→ push attempt 1 落地 `16:37:12` +
  箱侧匿名 ls-remote 哨兵实核逐位一致；三门闸=泄漏扫描 clean → bundle verify → relay 推送）；
- **PR 已开并更新 → 已合并**：`feat/rag-pipeline-m1 → main` = **#19**
  https://github.com/llia731/intelligent-knowledge-base/pull/19 （业主 2026-12-04
  "开PR"令；早前授权轮已建，本轮 PATCH 标题+正文至 M1 形态——三线初提档案 1385 卡

  + 外审证据 + 空卡闸升级，含数据性质声明与验证锚）；PR 说明稿 pr-body-m1.md 本地留底。
  **PR #19 已于 2026-12-04 merge（业主当次"按顺序推进/请持续推进"两轮明示，菜单 #4）**：
  merge commit=`f66d6e286bb1b4835cea4907ed00b81852135a73`，main HEAD 对齐 f66d6e2；
  merge 前状态核=state open / mergeable True / head_sha=d7fbec7（含推送 #10 全量）；
  `mergeState=unstable` 溯因=一个挂死 `validate` check-run（in_progress 无结论、0 statuses），
  非保护规则阻断（branch protection 未设必过检查），如实注记；merge 方式=merge commit。
  152 部署是独立环境验证，不代表生产部署完成。
- **推送 #11（2026-12-04 晚，业主当日放行令"自由度最大化"范围内事后告知项）**：
  `c4db685..fe6869e` **2 commits 上车**——形态 A 代码全套（`1be5e7e`）+ 上线闸收口
  档案（本 §9）（`fe6869e`）；增量 bundle `relay15-20261204.bundle`
  （`c4db685..fe6869e`，sha16 `D152811D27B3C95F`，本地 verify okay，FF 保护 FF-OK）
  → push 落地（三门闸=泄漏扫描 clean → bundle verify → relay 推送）
  → 箱侧 ls-remote 哨兵实核远端 tip=`fe6869e` 逐位一致；
  **网络异常留痕**：推送窗内箱侧到 github.com 默认 DNS IP（20.6.7.17）TCP 挂死
  （curl 实证 30s 超时），api/codeload 端点正常；采用 /etc/hosts 短窗改写到实测可达 IP
  （20.247.166.64）+ 推送完原样恢复（备份 /etc/hosts.relay15.bak，恢复已执行，
  窗口含一行注释标记，未影响在役/其他项目——箱上无内网外 github 依赖）。
- **推送 #13（2026-12-04 晚，当日"持续推进"范围）**：`40add4f..8154a57`
  **1 commit 上车**——闸评收官工装（复算器固化 + restrict 派生 + 演练/工作单/
  telemetry 对账注记 + dense 重建设计稿）；增量 bundle `relay17-20261204.bundle`
  （`40add4f..8154a57`，本地 verify okay，FF-OK）。**网络抖动留痕**：首推 GnuTLS
  中断（且当轮 `/etc/hosts` 改写 IP 也失效）→ 探测手按停（零改写零残留）→
  数分钟后默认路径恢复、箱侧探测+重试循环第 1 轮即落地 `40add4f..8154a57`，
  哨兵实核 tip=`8154a57` 逐位一致；hosts 全程未触碰（retrier 语义=探不活不推）。
- dense/hybrid/rerank 结论限于**本评测口径**（固定快照语料 + chunker v1 索引 + bge-m3 dim1024）：
  配对检验基于同一标签集的查询配对，p 值为选型参考非生产验收；152 venv 本轮补装 numpy 2.5.1/
  PyYAML 6.0.3（离线 wheel，路径记录于阶段文档 §13），已如实留痕。
- **152 live ES 腿存在跨 run 波动**（es-ik-v1 live @10 0.9807 vs M3 持久化 0.9589）：任何跨 run
  指标直比较无效，rerank 结论只采 run 内 + 配对（带 disclaimer）口径（§14.2 三层诚实口径）。
- qwen3-reranker 崩坏（0.1618）未深挖根因，仅如实记录；GLM-5.3 关思考后输出语言漂向英文为
  模型层特性，运行态默认由配置序落到 qwen3-instruct。
- **M6f 红蓝对照边界**：红臂增益为池换腿+重排**组合效应**（单因子里程碑见 M6d）；red vs blue
  蓝腿为 inproc BM25 基线（ES 词法腿属池构成因子之一）；延迟 +300ms/查询实测（中位 22→322ms）；
  评测实例为 evidence_only，llm 模式仅 3 条定性抽查（q0007/q0116/q0378，含跨域证据混入
  模型自曝与两书一函通知页口径）；开通后运行态核验见 §16.1（llm 3 条 + 冒烟 2 条）。
- **M6G 轻图谱边界**：产物为**演示数据**（gitignored，非生产推荐结果）：推荐质量无 golden、
  无准确率声称；dense 文档向量 = chunk 均值归一化（近似）；print_family 边因"通知即正文
  载体"语料命名结构性为 0（如实记录，不造边）；服务端未暴露图谱 API，未进前端。
- **M6H 图谱抽取边界**：L3 LLM 边机器可验下界=JSON 合规 97.1% + span 逐字溯源 94.4%
  （1218/1290），**语义正确性未经人工专家终审**（AI 代理抽验 15 条：based_on 6/6、
  administered_by 5/5 成立，1 条 via=suffix 需确认）；965 条 LLM 提及因 target 无库内文档
  不造边（供语料补录回填）；L2 supersedes 仅 1 条且 needs_review（前身旧版不在库）；
  部门实体别名分裂与个别误拓名已知（entity 归一化未做）；"全图抽取太慢"经实测推翻
  （205 片 ~4.5 分钟），瓶颈在语义核验人力。
- 运行态 dense 向量为 **bge-m3 评测缓存复用**（4071×1024 npy，ids 与 chunker v1 重建序全等
  校验）：chunk 新增/修订时缓存失效重建策略尚未自动化（fail-closed 拒载，不会错序使用），
  列入后续运维待办。
- **M7 ingestion 交付边界**：入参为**文本直提**（≤200KB UTF-8 TXT/MD/CSV）——文件保存/解析框架（MinerU）/原文件存储仍归上游（契约 §四 MinerU 边界未动）；`mode=commit` 仅登记内存态血缘记录（进程重启即失）且 **IndexRevision 不生成，检索不可见**（152 实机行为锚定：committed 文档 bm25 检索确认不含）；任务记录非持久化已在 404 message 如实；152 在役双实例维持 plan 模式（commit 未启用=交付默认安全态）。 **M10 更新（2026-11-30）**：commit 闭环已实现（ES 写成功 → committed_indexed，检索可见，修订推进 `_i<n>`；写失败 503 事务性回滚；无 ES 腿保持 committed_unindexed）；152 在役实例仍未配置 commit/遥测（升级部署独立待决）——**2026-12-03 更正：此句过时**，8900 已于 2026-11-30 业主授权开通 commit/台账/dense 重建（drop-in `ikb-pilot.conf` + `override.conf` llm 模式；备份与回滚说明在箱 unit drop-in 注释内），M7 边界注记对 8901（plan-only）继续有效；遥测事件 JSONL 为在线运营数据，**不作质量声称**。8901 维持 plan-only（M7 边界注记对其继续有效）。

## 9. InsightPro 形态 A 上线闸：「卡片证据增强问答」30 题通过（2026-12-04）

**结论：预注册上线闸（四阈值）全部 PASS** —— 增强腿相对基线腿：确定性引用触锚
A 组 **+25pp**、合计 79%→96% 不劣化；幻觉行合计差 −1（交叉裁判 0，无增量）；
C 组 grounded 率 83.3%→100%；卡面检索环节时延增量 p95=+48ms / max=+79ms（≤500ms）。

- **代码面**：形态 A 全套（`commit 1be5e7e`，本地）——`card_augment` 请求参数
  （缺省 False=逐位一致路径，`test_card_augment_default_off_identical` 背书）、
  `CardFaceIndex`（schema fail-closed + master sha16 入 indexes）、`IKB_CARD_INDEX`
  opt-in 载入 + health ready/error 注记 + QA 装配分支（基线证据原序原文本保留，
  CARD 条目「卡片库|文书|条款」前缀续位追加，refused 不救场）；全量 181 passed。
  **基线腿与在役缺省路径逐位一致的保障**：同实例双腔对照设计 + 单测锚定。
- **预注册与执行**：题集独立 30 题（A12/B12/C6，seed 可复现，与预研 15 题零重叠；
  `ask-launchgate-questions-20261204.json` sha16 `69BE54EB81A3088E`）；判值协议与预研
  逐字同款（主裁 deepseek-v4.1-flash / 交叉 qwen3-instruct、temp=0、system 硬化+一次
  纠正重试）；120 次判值调用 **全部首轮 direct 直出、零 error**；采集双腿 60/60 全 200。
- **闸实例形态（在役零触碰证据链）**：8902 独立评测实例（127.0.0.1 监听 + token 鉴权），
  env 自在役 8900 `/proc` 克隆后闸内改向（快照/遥测落闸内目录、`IKB_INGEST_COMMIT`
  移除、`RAG_CORE_DYN_LEDGER` 移除——台账重放会触发 M10.2 启动 ES 幂等覆盖重写，
  属红线，故闸基线面=语料快照全量 4071 块、改动 2 块增量不参与）；dense 缓存为评测侧
  自建派生件（4071×1024，嵌入走内网网关 bge-m3，25.2s）；在役 8900/8901 pid/台账
  （3 行，mtime 11-30）/dense 缓存（mtime 11-30）闸前后零变化，8900 health 收尾 200。
- **判值键修复（诚实留痕）**：judge_protocol `_normalize` 旧键族未搬运本次扩展键
  `expected_hit`/`hallucination_rows` → 从同轮留痕 raw（首轮 direct 原文 120/120
  可解析且含键）补回 `verdict` 字典，既有字段与 reason 零改动
  （`judges.verdict_key_repair` 记录内嵌于判值终档）。
- **交付件（artifacts，gitignored→stage-index sha16 指针）**：
  题集 `69BE54EB81A3088E` / 采集 `ask-launchgate-run-answers-20261204.json`
  `FFDF58267C02CE5B` / 判值 `ask-launchgate-run-judged-20261204.json`
  `43AF958CBA705A94` / 结果档案 `ask-launchgate-gate-result-20261204.md`
  `D984E7273263CE1D` / 摘要 `ask-launchgate-gate-summary-20261204.json`
  `DD80C53AC20DE031`。
- **人工步欠账（保留）**：逐题引用条款号眼核（30 题预注册 §五-4 人工步 + 预研 30 条
  一并）待业主动作；判值为 AI 双裁判（temp=0 同轮相对差口径），非人工终审。
- **负例防线证据**：C 组 LC30 基线腿编造"退休返聘薪酬"（主抓 2 幻觉行、判 no），
  增强腿如实拒答+边界明示（match）——卡片锚约束对负例防线的正向证据（6 题 C 组
  grounded 83%→100%，双裁判一致）。
- **复算件（固化进 repo，第三方可重算）**：`services/rag-core/tools/ask_launchgate_report.py`
  ——阈值计算器函数化（`compute` 纯函数 + `render`，纯单测 6 例守四阈值判值），对判值终档
  （`43AF958CBA705A94`）重算输出与交付档案**逐位一致**（md `D984E7273263CE1D` /
  summary `DD80C53AC20DE031` 双 sha16 实核，2026-12-04 当轮验证）。
- **裁判分歧工作单（judge_protocol 分歧升级条款执行件）**：双腿双裁判
  比对=15 处分歧条目（expected_hit 11 处全为同方向「主裁偏严」partial/no vs
  交叉 match/partial；仅幻觉行数核对 4 处）；无一处含对增强腿不利的
  判值翻转；头号人工抽检件=LC30 基线腿 no-vs-partial（编造定性分歧）。
  人工抽检单 + 逐题引用条款号眼核单：
  `artifacts/eval/insightpro-cards-20261203/ask-launchgate-review-worksheet-20261204.md`
  sha16 `AB3B958BA8C7BDDB`。
- **telemetry 对账（闸实例）**：64 行全可解析（qa.answer 61 + retrieval.search 3），
  字符串字段无一 >40 字符（只落哈希纪律实证）；qa.answer=30 题 distinct 哈希，
  29 题 ×2 腿 + 1 条**已定性废弃次**（首题 LA1 card 腿 gen=971ms/ev=8，为
  被中止的首轮采集先发、正式轮重发 gen=722ms 收录于终档——`-final` 命名由来，
  不构成采集面虚增）。
- **P0 工单演练（在役零动作）**：`tools/build_card_index.py` 增
  `--restrict-doc-ids` 白名单参数（4 项新单测），以装载快照 89 doc id 清单实测
  → 总档 2030 卡 **doc_not_in_scope=0**，限制派生卡集与闸内索引 `81F4F569E0F54224`
  **逐位等价**——"装载语料口径"与"总档口径"当下无差；工单勾选项 2 就此实证关闭
  （[rollout workorder §五](insightpro-cards-rollout-workorder-20261204.md)）。
  演练件：doc id 清单 `8AA49EAF2EBEF06C` / 演练索引 `9B677538B4110D39`
  （卡集与在役候选索引逐位同，仅 meta 时间戳异，在役开通照命令重跑为准）。
- **后续（P0，待业主变更窗授权）**：在役 8900 制度语料快照装载（保种子文档+控制问题
  验收+可回滚）——本闸通过仅完成**代码面与评测面**，在役语料装载是独立变更窗事件，
  未授权不动。
