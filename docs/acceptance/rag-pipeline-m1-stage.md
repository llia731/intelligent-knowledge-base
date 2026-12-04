# 阶段交付记录：rag-pipeline M1（供审核决断）

> 受测 Commit：`6600116db54202418d493b14cbf44742214ad5c1`（分支 `feat/rag-pipeline-m1`，本地未推远程，未开 PR）
> 日期：2026-11-26。验证环境：Windows 开发机（本机）+ 内网文档源管理站（HTTP）。
> 本记录为验收证据索引，正文结论以受测 commit 源码为准。

## 1. 阶段目标回顾

授权指令：先盘点项目与外围环境/系统，再自主推进，直至形成阶段性可直接交付的内容供审核决断。
既定产品路线（已确认）：**自建 RAG 管线**（解析/分块/索引/融合自主），不依赖开源 RAG 成品（RAGFlow 等仅作存量语料采集入口）。

## 2. 外围环境盘点结论

| 项 | 结论 |
|---|---|
| 本机 | 开发/回归机；Python 3.12，依赖齐（fastapi/jieba/Crypto/PIL/numpy/requests）；可直连管理站 |
| 152（10.150.150.152） | Ubuntu 24.04 / 32C / 249G / RTX 5090 / 1.9T 盘（余 568G）；目标角色=长期运行层（rag-core 服务、PG/Qdrant 容器、embedding、MinerU 联调） |
| 152 限制 | `docker.sock` 权限缺失（sudo 需密码，交互式可过，未获授权不擅动）；无公网出网，pip 仅阿里云镜像可达（HTTP 200）；当前无 fastapi 等包，需自建 venv |
| 172.16.14.246:40040（MinerU） | 152 侧 TCP 可达；本机不可达 |
| 文档源管理站 | 本机/152 均可达（HTTP 200）；PIG 框架 + RAGFlow 上层平台 |

## 3. 本阶段交付物（M1，全部在受测 commit 内）

| # | 交付物 | 位置 | 验证证据 |
|---|---|---|---|
| 1 | 管理站只读采集客户端（滑块自动验证 + AES 双加密登录 + 凭证过期自动续登；文档分页/详情/原文件下载；**API 层不提供任何写操作**） | `services/rag-core/tools/pig_client.py` | 端到端真实登录成功并采样下载（见 §3） |
| 2 | 公共-技术规范子树同步工具（默认 dry-run；`--apply` 受控采样下载 + md5 复核 + manifest sha256 + 原子写 + 超预算跳过） | `services/rag-core/tools/sync_public_standards.py` | 全子树清单 + 采样下载一致（见 §3） |
| 3 | 全子树只读清单 | `artifacts/corpus/INVENTORY-20261126T144312.json` | sha256 `6123a49bad7658e1…`；**182 dataset / 33,321 文档** |
| 4 | 采样语料快照（两轮：5 份 36.4MB / 4 份 4.2MB；每份文件 md5 均与管理端登记一致） | `artifacts/corpus/SNAPSHOT-20261126T144700/`（引用其一） | manifest sha256 `9f724238ae97…`；`md5_mismatch=[]` |
| 5 | 可执行设计 v1.0（补齐 README 引用缺口；评审 4 缺口修订 + §5 Agent 编排层） | `docs/architecture/rag-service-design-v1.0-executable.md` | commit `ab6fad8` |
| 6 | 契约 v0.2（自建决策、RRF/权限下推、审核状态映射红线、Agent 编排层） | `docs/architecture/rag-service-contract-v0.2.md` | commit `ab6fad8` |
| 7 | 单测（纯函数 6 项：点坐标格式/密码加密/缺口求解/PII 掩码/叶子收集/安全文件名） | `services/rag-core/tests/test_tools_pig.py` | `python -m pytest`：**33 passed**（M0 27 + 新增 6） |

## 3. 端到端真实链路验证（非 mock）

在受测 commit 上实际执行（全程只读 API：登录/树/文档分页/下载）：

1. 自动登录（blockPuzzle 滑块按列梯度求解 + 三段 AES 链）→ 拿到 `access_token`
2. 公共库树 → "专业技术规范" 子树 → 182 个叶子 dataset
3. 逐 dataset `document_total` → 总 33,321 文档
4. 采样下载 → 原文件字节流＋md5 与管理端 `sourceFileMd5` **逐文件复核一致**
5. 凭证过期中间态已覆盖：服务端 424"用户凭证已过期" → 客户端自动续登重试成功（有单测与实跑双证据）

## 4. 合规与安全自检

- 采集器只读（API 层结构性无写方法）；个人知识库（约 80）默认不采；`rows/entries` 经 `strip_pii` 掩码，手机号形态字符串不落盘。
- 管理站密码/ph 明文**未出现在任何已跟踪文件**（`git ls-files | grep` 复核；凭据仅进程环境变量注入）。
- 前端 bundle 内的公开常数（登录 AES key、aj-captcha fallback key、OAuth client Basic 头）按"公开契约"注释登记——建议后续视安全评估决定是否轮换管理站密码（已在设计文档风险注记）。
- 产物目录 `artifacts/` 已 gitignore；`.idea/` 本次补入 ignore。

## 5. 待决事项（需审核决断）

| 项 | 供选择 |
|---|---|
| ① PR/推送 | 按指示**暂不推送**；代码清理已做一轮（死代码/风格）。是否清理完成以审核为准 |
| ② M2 存储落地 | 需在 152 建 PG 容器（当前用户无 docker 权限，sudo 密码交互可用但未获授权）。建议授权"为 rag-core 新建独立容器组"而非全量 sudo |
| ③ 采集规模策略 | 全量 33,321 文档预计 >30GB；M2 磁盘预算与下载节奏（限速/夜间窗口）需确认 |
| ④ 管理站凭据轮换 | 平台密码在诊断会话中出现（未落盘/未入库），建议按安全规范轮换 |
| ⑤ golden 查询人工复核 | M0 golden-v1（17 条 machine-draft）待产品/领域复核，影响 M4 验收口径 |

## 6. 下一步（按序，需上面 ②③ 授权后动工）

1. 152：建 rag-core 专用容器组（PG + 对象存储目录），systemd 占位 → M2 表结构落地（Document/Version/ParseJob/Ext）
2. 采集器接入 M2 表（登记→去重→下载队列→manifest 归档），保留 dry-run 模式作日常巡检
3. MinerU 联调（152 侧直连 172.16.14.246:40040）：负例（不可达→队列暂停并如实标注）+ 正例各 1

---

## 7. M2 完成补记（2026-11-26，commit `a6e4ae3`）

按用户批复（②批准 sudo、①PR 继续暂缓）执行：

- **152 现状盘点**：发现前期会话已建 `ikb-pg`（pgvector/pg18，127.0.0.1:15432）与 `ikb-es`（ES 8.17.4，127.0.0.1:19200，
  含 IK 分词器），`bimgis-zhidu-2026-11` 语料（89 制度文档/4071 chunks）经 ikb-transfer 装载完成、双索引（ikb_chunks_v1/ikb_std_chunks_v1）
  与 421 条 machine-draft golden 的 ES 评测报告均已就位（ESSTD/ESIK 报告如实标注"不用于选型决策"）。
- **0002 迁移（本次新增，只追加不改既有表）**：`ikb_document_version`（md5 血缘 + audit_status CHECK：pending_review/approved/
  rejected/source_unavailable）、`ikb_parse_job`（parser/parse_version/status 含 parser_unavailable）、`ikb_audit_log`。
  验证：psql Apply 成功；事务冒烟含**非法审核状态负例**（CHECK 拒绝，事务中止回滚）与 ROLLBACK 零残留复查。
- **MinerU 实测**：正例 1（POST /file_parse → 200 completed，MinerU version=3.0.5，1.5s，md_content 1984 字，
  输入 PDF sha256 `09e7e2bc…` 前后一致）+ 负例 1（不可达端点 → parser_unavailable 语义）。
- 至此 **M2 判据达成**。M3（结构感知分块 + 检索后端选型评测）的既有双索引对照可作输入。
