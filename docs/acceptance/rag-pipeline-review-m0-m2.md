# 交付内容审阅：M0 / M1 / M2（当前已完成内容整理）

> 审阅日期：2026-11-26。受测源码：分支 `feat/rag-pipeline-m1` @ commit `187eca6`（未推远程、未开 PR，按指示）。
> 方法：源码通读 + 产物文件核对 + 152 实测复验（sudo 已授权）+ 测试重跑。本审阅为 evidence-backed 复核，非复述。

## 一、M0：检索基线与评测脚手架（commit `cea2c91`）

### 交付物

| # | 内容 | 证据/复核结果 |
|---|---|---|
| 1 | rag-core FastAPI 服务骨架（health + `POST /v1/retrieval/search`，仅 `strategy=bm25`） | `src/ragcore/app/main.py` 通读：fail-closed 启动（快照缺失→degraded+检索 503 KB_NOT_READY）；dense/hybrid 路径 503 如实（RETRIABLE 含 EMBEDDING_UNAVAILABLE；IndexRevision 缺失→INDEX_REVISION_STALE 409） |
| 2 | 仓内确定性 Okapi BM25（`inproc-okapi-v1`，jieba cut_for_search，k1=1.5/b=0.75） | `adapters/search/inproc_bm25.py`；bm25s 因出网受限列为对照项（未引入，非缺失） |
| 3 | chunker 与真实 TS chunkText 输出 parity（`CHUNK_VERSION=para-280-40-v1`） | fixtures `eval/fixtures/chunk-parity/batch-1.json`；**152 的 ragcore-src 与本地 HEAD chunker md5 一致（AC5C6374…）**——装载链算法血缘已锚定 |
| 4 | 语料快照 seed-2026-11（sha256 入 manifest，篡改负例覆盖） | `eval/fixtures/corpus-2026-11/{manifest,snapshot}.json` |
| 5 | authorized_scope HMAC 验签 fail-closed（密钥未配置一律 401；hmac.compare_digest 常时比较；expires_at 过期拒绝；max_sensitivity 校验） | `security/scope.py` 通读确认 |
| 6 | golden-v1 查询集 17 条（machine-draft，待人工复核，报告如实标注） | `eval/fixtures/queries/golden-v1.yaml` |
| 7 | 评测驱动 run_sweep（产物带语料哈希 + config_hash） | 基线报告 `RUN-20261125T092304Z-17cc775b9d42f71a.json`（语料 sha256 `2bb7997b…`，config_hash `17cc775b9d42f71a`） |
| 8 | 测试 27 项（api/bm25/chunker-parity/snapshot/scope-security） | 本轮重跑 33 passed（含本次新增 6 项 tools 单测） |

### 复核后的判定

- **M0 达标**。fail-closed 语义（401/409/503 分级与 retriable 标注）在代码层真实落实，测试覆盖完整。
- 诚实边界：golden（17 与 421 两条）均为 machine-draft **未人工复核**——两份报告均如实标注"不用于选型决策"。

## 二、M1：语料采集（自建管线入口）（commits `30f186f`…`6600116`）

### 交付物

| # | 内容 | 证据 |
|---|---|---|
| 1 | 只读采集客户端 `tools/pig_client.py`（滑块自动验证 + AES 双加密登录；凭证过期自动续登；文档分页/详情/原文件下载；**API 层无 upload/parse/enabled/delete 写方法**） | 实测登录成功；下载 9 份 PDF 全部 md5 与管理端登记一致；`PII` 掩码（含手机号形态字符串）单测覆盖；负例（424 过期）自动续登复验 |
| 2 | 同步工具 `tools/sync_public_standards.py`（默认 dry-run；`--apply` 受控采样：每 dataset 前 N、总字节预算、单文件超预算跳过、原子写、manifest sha256） | dry-run 全子树清单：**INVENTORY-20261126T144312.json，182 dataset / 33,321 文档**（sha256 `6123a49bad7658e1…`） |
| 3 | 采样语料快照（两轮 9 份 PDF：5 份 36.4MB / 4 份 4.2MB，md5 全部一致） | `artifacts/corpus/SNAPSHOT-20261126T144*/`（gitignored） |
| 4 | 单测 6 项（纯函数） | `tests/test_tools_pig.py`；全套 pytest 33 passed |
| 5 | 设计 v1.0 可执行文档（补 README 引用缺口 + 评审 4 缺口修订 + §5 Agent 编排层） | `docs/architecture/rag-service-design-v1.0-executable.md` |
| 6 | 契约 v0.2（自建决策、RRF/权限下推、审核状态映射红线、Agent 编排层） | `rag-service-contract-v0.2.md` |

### 复核后的判定

- **M1 达标**。采集链路（登录→树→清点→下载→md5 复核→manifest 登记）全程只读且幂等；PII/凭据不入 Git 已 grep 复核。
- 关键事实澄清（供后续规划）：管理端是 RAGFlow 上层平台，其 `state=DONE` 只代表管理端解析状态，**不是本产品审核通过**（红线已写入契约 §五）。

## 三、M2：存储与解析联调（commit `a6e4ae3`）

### 152 已就位的基础设施（前期会话建成，本次复核确认）

| 组件 | 现状 |
|---|---|
| `ikb-pg`（pgvector/pg18） | 127.0.0.1:15432，库 `ikb`，v0 schema（ikb_document/ikb_chunk/ikb_golden_query/ikb_load_run）+ jieba GIN 对照索引；89 文档 / 4071 chunks 装载完成（load_run sha 链完整） |
| `ikb-es`（ES 8.17.4+IK） | 127.0.0.1:19200，双索引 `ikb_chunks_v1`(4071)/`ikb_std_chunks_v1`(3869)，cluster green |
| ES+IK 评测 | doc_hit@5=0.9087 / mrr@10=0.8342 / p95=5.05ms（421 machine-draft；与本地 BM25 基线同口径 0.9062/0.8267 双侧一致） |
| std 语料腿 | 55 篇抓取（17 无文本层剔除）→38 篇 / 3869 chunks；doc_hit@5=0.8167、p95=2.66ms |
| 运行时 | `/data/ikb/app/pylib`（ES 8.19.3/psycopg2/jieba 0.42.1/yaml）+ bare venv；loader 以 `PYTHONPATH=pylib` 运行 |

### 本次新增（获 sudo 授权）

| # | 内容 | 验证 |
|---|---|---|
| 1 | `migrations/0002_m2_lineage.sql`：`ikb_document_version`（md5 血缘 + audit_status CHECK）/`ikb_parse_job`（parser/parse_version/`parser_unavailable`）/`ikb_audit_log`（审核留痕）。**只新增，不动前期 v0 表与既有装载链** | psql Apply 成功；事务冒烟（插入/约束/回滚）；**非法审核状态负例被 CHECK 显式拒绝**；ROLLBACK 后零残留复查 |
| 2 | MinerU 正例 1：`POST /file_parse`（223KB 真实 PDF sha256 `09e7e2bc…` 前后一致）→ 200 `completed`，MinerU v3.0.5，1.5s，md_content 1984 字 | 已验证 |
| 3 | MinerU 负例 1：不可达端点 → `parser_unavailable` 语义确认 | 已验证 |
| 4 | 设计 v1.0 M2 行与 MinerU 边界段回填实测证据；交付记录新增 §7 完成补记 | commit `a6e4ae3`/`187eca6` |

### 复核后的判定

- **M2 达标**（设计判据"真实 MinerU 正负例各 1"满足；存储/血缘/审核红线在 schema 层落实）。
- 边界说明：MinerU 正例产物（5.3KB JSON）暂存 152 `/tmp`，是联调验证产物非语料资产；正式解析管线（M3 起）落 `/data/ikb/app`。

## 四、当前已完成内容总览（截至 `187eca6`）

```text
已交付（分支 feat/rag-pipeline-m1，本地 10 commits，测试 33/33）：
  M0 ✅ BM25 基线 + 评测脚手架 + fail-closed 鉴权        （cea2c91）
  M1 ✅ 自建管线启动：可执行设计 v1.0 + 契约 v0.2
      + 只读采集客户端 + 全子树清单 33,321 文档
      + 受控采样下载 md5 全对（30f186f..6600116）
  M2 ✅ 存储/血缘/审核迁移（0002）+ 前期 ikb 基础设施复核
      + MinerU 正负例实测（a6e4ae3/187eca6）
待决/未完成：
  M3   结构感知分块强化 + 检索后端选型评测（双索引已有数据可作输入）
  M4   融合检索 API（dense 需要 Qdrant 容器与 BGE-M3；未动工）
  M5/M5+ QA 证据链 / Agent 编排                （未动工）
  M6   增量同步与运维手册                      （未动工）
外部依赖风险（建议处置）：
  - 管理站密码在诊断会话中出现（未落盘未入库），建议按安全规范轮换
  - golden（17+421 条）均为 machine-draft，人工复核待安排
  - 152 无公网出网（pip 镜像不稳定：aliyun 时通时断）；依赖以 pylib 快照为准
```

## 五、审阅中发现的问题与建议（按优先级）

1. **152 的 ikb 基础设施与本次 0002 迁移同库混用**：前期 v0 schema 与 0002 血缘表同在 `ikb` 库。M3 起若引入正式 `IndexRevision` 管理，建议将"演示装载链"与"正式契约表"的库/schema 边界明确（当前以注释边界约定，可接受但需在 M3 前定稿）。
2. **golden 人工复核是 M4 验收的硬前提**：421 条 machine-draft 已支撑对照观察，但不能作为选型/验收依据——建议安排领域复核窗口。
3. ** Kum Gong 采集规模**：全子树 33,321 文档（估计 >30GB）尚未全量采集；M3 需先定磁盘预算与下载窗口。
4. **chunker parity 双侧锚定**：152 装载链与本地 HEAD chunker md5 一致是好事；但 M3 若改 chunk 策略，IndexRevision 必须重算（负例已有）。

## 六、结论

- M0/M1/M2 三里程碑**按其完成判据达标**，证据链完整（源码 commit、sha256 清单、152 实测、测试 33/33）。
- 全部产物均诚实标注 identity（machine-draft / 非生产 / gitignored 声明）与 fail-closed 语义。
- 建议下一步进入 **M3（结构感知分块 + 后端选型评测）**，可直接复用 152 双索引与 ikb 装载链作同语料对照输入。
