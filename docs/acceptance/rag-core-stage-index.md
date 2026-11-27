# RAG 后端（rag-core）阶段成果索引

> 更新日期 2026-11-27（§4 新增 dense 实机产物；§6 新增 hybrid 结果；§7 第 2 项完成）。受测源码：分支 `feat/rag-pipeline-m1`（本地 `main` 起 28 个提交，
> 基于 `b8f9e20`，最新 `7f53d77`；按约定 **PR 暂不推送、未开 PR、未合并**）。
> 测试基线：pytest **80 passed**（本地系统 Python 3.12，`PYTHONPATH=src`，受测 `7f53d77`）。
> 本索引登记阶段产物的位置与校验方式；`artifacts/`（gitignored 任务产物）中文件取用前先核对指纹，
> 修改即失效，需重新登记。

## 1. 文档地图（按任务进入）

| 文档 | 内容 |
|---|---|
| [rag-pipeline-m1-stage.md](rag-pipeline-m1-stage.md) | M1/M2 阶段实测记录（血缘/审计迁移、评测脚手架） |
| [rag-pipeline-review-m0-m2.md](rag-pipeline-review-m0-m2.md) | M0-M2 代码审阅记录 |
| [rag-pipeline-m3-m5-stage.md](rag-pipeline-m3-m5-stage.md) | M3→M6 逐里程碑记录：chunker v2、RRF 融合、QA 闭环、e2e 单文档全链路（§7）、密钥闭环（§8）、解析门禁（§10）、golden 复核（§10.8）、待人工决断节点（§11） |
| [../architecture/rag-service-design-v1.0-executable.md](../architecture/rag-service-design-v1.0-executable.md) | 服务设计（里程碑现状以阶段记录星标为准） |
| [../architecture/rag-service-contract-v0.2.md](../architecture/rag-service-contract-v0.2.md) | 接口细化契约 |
| [../../services/rag-core/README.md](../../services/rag-core/README.md) | 服务 README：代码地图、运行命令、环境变量、诚实边界 |
| [v1.0/README.md](v1.0/README.md) / [handoff.md](handoff.md) | 前端 V1.0 验收与仓库交接（独立工作线，与本索引不混用） |

## 2. 代码交付（commit 链，均在本分支、未推送）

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

## 3. 验证基线与远端（152）可验证状态

| 检查 | 结果 | 证据 |
|---|---|---|
| pytest 全套 | **80 passed** | 受测 `7f53d77`（72 基线 + 8 项 embedding 通道单测） |
| e2e 实机检查 7/7 | health/search 命中/证据编译/401 全簇 | `E2E-CHECKS-20261126T081355Z.json` sha `b038bf8f5348dd4d` |
| e2e 血缘汇总 | version `ver_09e7e2bcf8`（pending_review）、parse_job done、12 chunks + revision `idx_a534931d11c4` | `E2E-REPORT-20261126T162500Z.json` sha `cdfec4ff36661895` |
| 解析门禁实机回归 | GB18580→fallback_required，fb 覆盖率 43.6% | `GATE-CHECK.json` sha `7052cf7dc313373a` |
| 152 数据库 | 0002/0003 Apply；`ikb_chunk_v2` 7470 行（revision `idx_0fcbd91421a1`，embedding_model=`none-lexical-only` 如实）；v1 计数 4071/3869 未动 | 迁移记录见阶段文档 §6 |
| 152 ES | `ikb_chunks_v2`=7470；pg_jieba 未建成如实（PG 全文对照腿缺位） | 同上 |
| 152 服务实例 | 8900（llm）/8901（evidence_only）双模式，127.0.0.1 only，nohup 常驻（systemd 列入下阶段） | E2E-CHECKS |
| 152 密钥 | `/data/ikb/secrets/ikb_core.env`、`ikb_llm.env`（600，服务端生成，值从不打印） | §8 密钥边界 |

## 4. 评测产物指纹（`artifacts/eval/`，gitignored）

| sha256 前 16 | 文件 | 用途 |
|---|---|---|
| `f93282add8a84613` | RUN-M3-ESVS-20261126T154117Z.json | ES v1 vs v2 对照汇总（421 machine-draft 口径） |
| `918fa6be0b25c2ee` | RUN-M3-RANKINGS-20261126T154117Z.json | 逐查询 top10 排名（es-ik v1/v2；golden 复核证据源） |
| `6beaba6aeef9c5f1` | RUN-M3-RRF-20261126T154327Z.json | RRF 融合汇总 |
| `6a700bce6accc4b1` | RUN-M3-RRF-RANKINGS-20261126T154327Z.json | RRF 融合排名（指标重算数据源） |
| `b038bf8f5348dd4d` / `cdfec4ff36661895` | E2E-CHECKS/-REPORT | e2e 实机（见 §3） |
| `7052cf7dc313373a` | GATE-CHECK.json | 解析门禁实机判定 |
| `9f821822cf64bd8a` | RUN-SELECTION-20261127T010555Z.json | **chunker/RRF 选型重算**（reviewed golden 双口径 + 配对检验，见阶段文档 §12） |
| — | selection-rerun.py（sha `bd8c63b35fa6968b`，同目录） | 上行数据的复算脚本，可直接重跑 |
| `e9d146982bad4db3` | M6CDENSE-20261127T025842Z.json | **dense/hybrid 152 实机评测**（bge-m3 dim1024，4071 chunks，含逐查询 dense/hybrid top10 排名与 17 条缺口回收明细，见阶段文档 §13） |
| `bb0bfef708b722c7` | dense-paired-analysis.json | hybrid/dense/es 配对 McNemar 检验（hybrid vs es @1 p=0.00011） |
| — | dense-paired-analysis.py（sha `a1c4f7fc1fbb13d2`，同目录） | 配对检验复算脚本，可直接重跑 |
| — | tasks/remote/m6c-dense-eval.py（sha `f7d6165839eb62a7`） | 152 现场评测脚本（chunker v1 重建 + 网关向量化 + RRF 融合，npy 缓存可断点续跑） |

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
评价态=离线评测；**服务运行态 dense/hybrid 仍 503 如实**，开通待部署形态决断。

## 7. 下阶段入口清单

1. ~~**chunker v1 vs v2 + RRF 选型重跑**~~ **已完成（2026-11-27，阶段文档 §12）**：服务索引维持 chunker v1；
   词法 RRF 无文档级增益，保留为 rerank 前证据池与 dense hybrid 用。**下一步动因已明确**：
   agent-reviewed 口径下 17/414 查询 ES top10 召回缺失 → dense/rerank 腿（下项）。
2. ~~**dense/重排腿接入**~~ **评测腿已完成（2026-11-27，阶段文档 §13）**：`EmbeddingClient`（commit
   `7f53d77`，80 tests）+ 152 实机 hybrid(es-ik-v1+dense-bge-m3) hit@1 0.8261（p=0.00011 显著优于
   ES 0.7729），17 条 ES 缺口补回 9/8。**遗留**：reranker 腿（qwen3-reranker/bge-reranker-v2-m3 已实测
   可用、未评）与运行态开通（下一项部署决断联动）。
3. **批量血缘接入范围**（用户决断项）：e2e 已验证 document_id 命名与 manifest 映射可行；
   语料缺口新事实——《安全生产"两书一函"工作机制》《安全防灾应急指挥调度机制》两附件**正文缺失**
   （仅印发通知行），补录后 q0116 覆盖注记与 q0117/q0118 no_answer 判定需回填。
4. **allowlist 默认模型决断**：现默认 GLM-5.3（字典序）；qwen3-instruct（4.4s）更快，需显式配置指定。
5. **运行态统一与部署形态**（用户决断项，与 dense 开通联动）：ES adapter 注册进服务运行态 +
   IndexRevision 校验；**dense/hybrid 运行态放开需定**：4071 chunk 向量的常驻方式（内存 / npy 缓存 /
   独立向量库）、`IKB_EMBED_MODELS` 服务端配置、chunk 新增/修订时的向量增量构建与失效策略；
   进程常驻 systemd 化。
6. **解析门禁生产校准**：门禁规则 R1/R2 阈值按更多文类校准；文本层提取并入采集侧工具链。

## 8. 诚实边界（取用本索引前必读）

- reviewed golden 为 **AI 代理复核（用户授权）**，非人工专家终审；全部非 keep 条目已对话内逐条终审
  （relocate/expand 维持，q0279 升级 keep），仅剩 q0006/q0007/q0130 三条 **语料缺口**悬置。
- 评测语料为固定快照演示语料 + BIMGIS 真实制度语料（非生产服务数据）；网关/152 状态是当日实测快照，非常绿。
- 本分支未推送远端、未开 PR、未合并 main；152 部署是独立环境验证，不代表生产部署完成。
- dense/hybrid 结论限于**本评测口径**（固定快照语料 + chunker v1 索引 + bge-m3 dim1024）：配对检验
  基于同一标签集的查询配对，p 值为选型参考非生产验收；152 venv 本轮补装 numpy 2.5.1/PyYAML 6.0.3
  （离线 wheel，路径记录于阶段文档 §13），已如实留痕。
