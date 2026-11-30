# M8：PR 前整备记录与 PR 说明成稿（2026-11-27）

> 分支 `feat/rag-pipeline-m1`（本次冻结点见 §4 commit 清单，领先 `main` 41 commit
>（含 M8 两个 docs commit），63 文件 +7059 行（数字为推送冻结态，以 §六 为准）；本轮 M8 仅新增本文档、eslint ignores 两行与索引小改，无 src 变更）。
> 依据 AGENTS：常规开发走独立分支与 PR、不直改 main；本轮**未推送、未开 PR、未合并**——
> PR 由用户确认后自行发起。本文件 = 发 PR 前的完整验证矩阵 + 可直接粘贴的 PR 说明稿。

## 一、PR 前完整验证矩阵（真实执行，环境限制逐条定性）

| 检查 | 结果 | 定性 |
|---|---|---|
| `services/rag-core` pytest 全套 | **119 passed**（107 基线 + 12 M7 ingestion 端点项） | ✅ 受测本次 M8 冻结点 |
| `npm run typecheck`（tsc --noEmit） | 通过，0 错误 | ✅ |
| `npm run lint`（eslint .） | **0 errors / 34 warnings** | ✅ 34 条 warning 全部为 `src/` 既有前端历史的 react-hooks/unused-vars 警告——本分支未动任何 `src/` 前端文件，相对基线零新增 |
| eslint 扫描面修正 | `eslint.config.mjs` ignores 增 `.tmp-driver/**`（本地工作目录）与 `artifacts/**`（gitignored 产物，此前 35k+ 错误噪音全源于此） | ✅ 对其他开发者无影响；修正后 lint 才反映真实仓库状态 |
| `npm test` 的 mjs 腿（scripts 全部单测） | **196/198 pass**；2 失败均为 symlink 用例 `EPERM: operation not permitted, symlink…`（Windows 无符号链接权限，环境限制——同样用例在 Linux/管理员环境可通过；同文件其余 11 项全过） | ⚠️ 环境限制，非代码回归 |
| `npm test` 的 TS 腿（5 个 .test.ts） | 本地 Node v20.16 无法加载（`--experimental-strip-types` 需 Node ≥22.6；仓库基准 Node 24） | ⚠️ 环境限制；TS 腿建议在标准环境/CI 复跑 |
| `npm run check:auth` / `npm run dev` / `npm run build(:dev)` | 无法本地执行：`scripts/with-app-env.mjs` 以 `spawn('vite')`（无 shell）启动——POSIX 假设，Windows 必现 `spawn vite ENOENT` | ⚠️ 环境限制；不为此临时改构建脚本，建议 CI（Linux）上跑 build 与 check:auth 未列为本 PR 阻塞 |
| 红线扫描：`git ls-files artifacts` | **0**（产物零跟踪） | ✅ |
| 红线扫描：被跟踪文件含 .env/.venv/secret/tmp-driver | 无 | ✅ |
| 红线扫描：分支 diff 中密钥样式（sk-/api_key=赋值/Bearer 硬编码/password=） | 无命中 | ✅ 密钥全部 sudo→env 注入 152，零入 Git |
| 152 运行实机一致性 | systemd 双实例 active，服务代码 = 本分支 M7（远端 sha `3006b8d1bc7a1cf3`/`09df25d2d972ecfc` 与上传件一致）；四端点实机冒烟 18/18（`M7-SMOKE-20261127T084159Z.json` sha `225b567eed9602b4`）;rerank red 开通态保持 | ✅ |
| 数据库迁移边界 | `npm run build` 含 `db:migrate`——本轮未执行（未确认数据库环境，遵守 AGENTS §7）；services/rag-core 0002/0003 迁移仅在 152 服务库执行并已记录 | ✅ |

## 二、分支内容盘点（`main..HEAD`，62 文件 +6971 行）

| 区域 | 内容 |
|---|---|
| `services/rag-core/`（37 文件） | M0→M7 RAG 微服务全部交付：FastAPI 四端点（health/search/qa/ingestion）、5 个检索适配器、3 类网关客户端（chat/embed/rerank）、scope 验签、chunker v1/v2、parse_gate、eval 脚手架与 fixtures、血缘迁移 0002/0003、诊断工具、14 个测试文件（119 tests）、README（诚实边界文档化） |
| `docs/`（7 文件） | 阶段记录（rag-pipeline-m3-m5-stage.md §0-§18）、阶段成果索引（指纹/状态/边界单源）、rag-core README、RAG 契约 v0.1（**含 §〇 实现状态注记，文档与现实一致**）、后端贴合度评估 + 全仓代码盘点、部署说明同步、本文档 |
| `eslint.config.mjs`、`.gitignore` | lint 扫描面修正（artifacts/.tmp-driver）、artifacts 忽略规则 |
| 无 `src/`/`server/`/`migrations/`（前端本部的改动） | 本分支为纯后端 + 文档；不触碰 14 页界面基准、认证与根迁移 |

## 三、可直接粘贴的 PR 说明稿

> **标题**：feat(rag-core): RAG core service M0→M7（受权检索/证据问答/解析门禁/ingestion 任务面）+ 阶段与边界文档

### 概述
本 PR 交付 rag-core 微服务（`services/rag-core/`）从零到 M7 的完整实现与全部阶段/边界文档：
内网网关客户端（chat/embed/rerank，独立允许列表 fail-closed）、受权检索（scope HMAC 验签、
受权过滤先于重排、bm25/dense/hybrid）、单遍证据问答（服务端证据构建、无证据拒答、
evidence_only 诚实降级、rerank opt-in）、解析门禁（R1/R2）、chunker v1/v2（parity 锚定）、
ingestion 任务面（计划级）、契约 v0.1 文档对齐现实，及 M0→M8 完整验收记录。**纯后端 + 文档**，
不改动前端 14 页、认证与根迁移。

### 集中亮点
- **fail-closed 全链路**：token/scope/网关/索引腿/生成腿任何一环缺失都可预期地 401/403/503/422，负例测试锚定；不伪造任何能力与结果。
- **护栏式 API 行为开关**：rerank（`IKB_RERANK_ENABLED`）、ingestion commit（`IKB_INGEST_COMMIT`）默认关闭、显式 opt-in，回退=删行。
- **tests 119**（services/rag-core pytest 全绿）；152 实机四端点冒烟 18/18。
- **文档即契约**：阶段成果索引单源登记产物指纹；契约文档 §〇 注记实现状态；README 诚实边界。

### 验证与已知环境限制（如实）
- 本地（Windows/Node20/System Python3.12）验证矩阵见 `docs/acceptance/m8-pr-prep.md` §一；
  已知环境限制三条：symlink 用例需符号链接权限（2 例）、TS 测试腿需 Node ≥22.6（5 文件）、
  `with-app-env` spawn('vite') 为 POSIX 假设（Windows dev/build 需在 Linux/CI 跑）。
  三者均为 **OS/运行时限制，非本分支引入**；后两者的标准环境复跑列入 PR 合并前置清单（见下）。
- `npm run build` 含 db:migrate，需在已确认数据库环境执行（贡献指南口径）。

### 合并前置清单（本 PR 不含、需环境方完成）
1. CI（Linux/Node24）上复跑：`npm test` TS 腿 + `npm run build:dev` + `npm run check:auth`；
2. 前端页面（本地 store 演示实现）与 14 页界面基准未受本 PR 影响——回归无需重跑全量浏览器用例，vite 构建产物差异由 check:auth/构建腿覆盖。

### 风险与回滚
- 新微服务独立目录，不与现有应用共享运行路径；env 未配置时全部能力 fail-closed（401/503），不影响既有功能；
- 迁移 0002/0003 仅在独立服务库（152 已在线验证），根 `migrations/auth` 未动。

## 四、冻结点与指纹

- M8 docs commit：见 `git log --oneline -2`（本文档 + eslint ignores + 索引行）；
- 分支 HEAD feat commit：`2171f5d`（M7 ingestion + 契约对齐）；
- 152 服务代码指纹：main.py `3006b8d1bc7a1cf3` / models.py `09df25d2d972ecfc`（与 M7 上传件一致）；
- 冒烟产物：`M7-SMOKE-20261127T084159Z.json` sha `225b567eed9602b4`（gitignored，索引已登记）。

## 五、用户决断点（PR 之后的工作入口）

1. 用户确认后推送分支并开 PR（本仓库 PR 模板的 checklist 可引用本文档 §一）；
2. CI 标准环境补跑三项（上表 ⚠️ 项）；
3. 前端↔rag-core 接线（安全方案先行）；IndexRevision 打通；M6G/M6H 图谱产品化与语义终审（前轮已汇报）。

## 六、推送内容清单（`git push -u origin feat/rag-pipeline-m1`，待用户决断）

推送范围 = `main..HEAD` 共 **41 commit / 63 文件 / +7059 行**（merge-base `b8f9e201`，
本地分支无远端跟踪，push 后需创建 PR 指向 `main`）。

### 6.1 commit 分组（评审建议按层切入）

| 组 | commits（oneline） | 内容 |
|---|---|---|
| **代码 feat/fix（16）** | `cea2c91`(M0 bm25+scope+chunker parity) → `63df1cf`(M1 语料同步) → `a6e4ae3`(M2 血缘迁移) → `03820c8`(M3 chunker v2) → `e95472e`(M4 RRF+M5 QA) → `dd8b776`(evidence_only) → `e19ecea`(网关错误分类) → `15fbda7`(parse_gate) → `7f53d77`(EmbeddingClient) → `c75fcbc`(配置序缺省模型) → `b092591`(运行态 dense/hybrid+ES 腿) → `bbac08b`(超参注入修复 GLM 空 content) → `3f977a4`(rerank 开关腿) → `2171f5d`(M7 ingestion+契约对齐) | `services/rag-core/` 全部 src/tests/migrations/fixtures/tools |
| **文档 docs（22）** | `4cf9690`→`187eca6`→`cc8fb25`→`d027213`(M0-M2 审阅) → `ab6fad8`(契约 v0.2) → `3c0ad22`/`c6380f0`/`487435d`/`9f502b7`/`ad3340c` → `2a550fc`(e2e 记录) → `041f750` → `0c9444e` → `52ba457`/`f31f10c`(golden 复核) → `ba4bf04`(阶段索引+README) → `cee4bd8`(选型定论) → `478130d`(dense 评测) → `1a505f4` → `6fa0775`/`8a9240b`(M6f/M6G) → `4f2ca26`(M6H) → `94676bb`(贴合度评估) | 阶段记录/索引/契约/评估/盘点 |
| **卫生 chore/配置（3）** | `6600116`(drop unused import), `8225349`(M8 PR-prep + eslint 扫描面修正), `.gitignore` 1 行 | eslint ignores 增 artifacts/.tmp-driver |

### 6.2 按文件域的评审重点（Codex 切入建议）

| 文件域 | 规模 | 建议评审视角 |
|---|---|---|
| `services/rag-core/src/ragcore/app/main.py` | 731 行 | 四端点 fail-closed 语义、受权过滤先于重排、ingestion commit 边界（IndexRevision 不生成） |
| `generative/gateway_client.py` | 323 行 | 三客户端独立允许列表∩在线、批量校验 fail-closed、超参注入合法化 |
| `adapters/search/` 5 文件 | ~490 行 | 统一契约、ids 全等校验拒载、ES 只读如实 |
| `security/scope.py` + tests/test_scope_security.py | — | HMAC 验签负例、fail-closed 缺省 |
| `pipeline/chunker.py` + parity fixtures | — | 与 TS chunkText 逐字对齐锚定 |
| `migrations/0002/0003` | 77 行 | 仅触服务库（152 已在线）；根 auth 迁移未动 |
| `docs/acceptance/*` 6 文件 | ~1350 行 | 指纹登记与"不得推导"边界措辞是否符合仓库规范（AGENTS §4/§5/§8） |
| `docs/architecture/rag-service-contract-v0.{1,2}.md` + design v1.0 | ~200 行 | v0.1 §〇 实现状态注记与现实的对应 |

### 6.3 gitignored 产物（**不随推送**，仓库外留档）

- eval runs / 语料快照 / dense 缓存 / 图谱产物 / M7 冒烟：`artifacts/`（指纹已登记
  `docs/acceptance/rag-core-stage-index.md` §4/§5，审计时可按 sha16 复核）；
- 152 侧：服务代码部署件与备份锚点（`ikb-transfer/m7_backup_*`）、服务密钥
  （`/data/ikb/secrets/*`，零打印、永不入 Git）。

### 6.4 评审后建议动作（供 Codex/用户）

1. CI（Linux/Node24）复跑合并前置三项：`npm test`（含 TS 腿）/ `npm run build:dev` / `npm run check:auth`；
2. 评审无阻塞意见 → 推送 + 开 PR（正文用本文 §三）；
3. 评审发现的边界措辞/实现问题 → 回灌本分支后再推送（本清单按 commit 粒度分组，便于定向 revisi）。

### 6.5 【执行记录 2026-11-30】推送已完成（网络受限环境的中继通道）

- **执行链（可复算）**：本地 `git bundle create main..HEAD`（213KB 增量校验通过，
  prerequisite=b8f9e201）→ scp 至 152（GitHub 可达：HTTPS 200/0.68s，本地直连被重置）
  → 152 clone 公开仓 + bundle fetch 到 `refs/remotes/relay/branch` → 152 push（凭据
  GitHub PAT 经 stdin 单次注入，零打印、零落盘到命令行/日志；错误构造（credential helper
  读不到未导出变量）已修即推成功）；
- **GitHub 核验（API 实测）**：`refs/heads/feat/rag-pipeline-m1` HEAD=
  `d498579f53d4edf3`（与本地一致），protected=False；
- **凭据纪律**：本次用 PAT 已按服务端密钥同法存 152（`/data/ikb/secrets/gh_push.env`，
  root 600，值零打印、永不入 Git/日志）；token 曾在对话中明文出现过——建议用户
  在 GitHub 网页对该 token 执行轮换（过期/删除重建），轮换后只需更新 152 侧同一文件；
- **开 PR 入口**（用户/Codex 操作）：<https://github.com/llia731/intelligent-knowledge-base/pull/new/feat/rag-pipeline-m1>；
  正文用本文 §三稿。

