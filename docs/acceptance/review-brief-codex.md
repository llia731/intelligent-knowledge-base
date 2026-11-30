# Codex 评审任务书：阶段定位、技术路线与处理方式符合性判定（2026-11-30）

> 本文档写给即将对本分支（`feat/rag-pipeline-m1`）进行人工/AI 评审的 Codex 会话。
> 目标不是泛泛 code review，而是回答三个**判定性问题**（§四输出格式）。
> 分支已推送 origin，开 PR 入口：
> <https://github.com/llia731/intelligent-knowledge-base/pull/new/feat/rag-pipeline-m1>。

## 一、三个判定问题（评审结论必须逐条正面回答）

1. **当前所处阶段**：以 [产品说明](../product/v1.md) 14 页功能矩阵与
   [阶段成果索引](rag-core-stage-index.md) 为基准——分支交付处于哪个阶段？
   "可 PR 的阶段性交付"这个定位是否成立、是否有过度声称？
2. **技术路线是否符合预期**：rag-core 的选型与分层（受权检索/证据问答/门禁/ingestion
   计划级边界、fail-closed 全链路、开关式部署、评测先行的量入为出启用）是否与
   [产品设计框架](../architecture/backend-fit-assessment-2026-11-27.md §二) 约束方向一致？
   有没有走偏的路线（例如该做没做、做了但在文档里隐去）？
3. **处理方式/手段是否符合规范**：对照 [AGENTS.md](../../AGENTS.md) 十条约束——
   数据性质标识、能力真实性、密钥边界、认证/迁移不动、测试完整性、git 协作——
   本分支的实现与文档是否有违反或擦边？

## 二、阅读路径（约 30 分钟自顶向下）

| 顺序 | 材料 | 判点 |
|---|---|---|
| 1 | `AGENTS.md` | 工作约束十条（评审的**判据本身**） |
| 2 | `docs/README.md` → [贴合度评估](../architecture/backend-fit-assessment-2026-11-27.md) | 我们自己对"符合/差距"的结论，供 Codex **证伪** |
| 3 | [m8-pr-prep.md](m8-pr-prep.md)（PR 总入口）§一/二/三/六 | 交付范围、验证矩阵、环境限制定性、评审切入分组 |
| 4 | [阶段成果索引](rag-core-stage-index.md) §3/§4/§7/§8 | 状态与指纹一致性、诚实边界完整性 |
| 5 | [契约 v0.1 §〇](../architecture/rag-service-contract-v0.1.md) | 文档与现实是否有漂移 |
| 6 | 代码（按杠杆度降序）：`security/scope.py` → `app/main.py`（四端点 fail-closed 与"受权过滤先于重排"）→ `generative/gateway_client.py` → `adapters/search/*` → `pipeline/{chunker,parse_gate}.py` | 正确性/负例覆盖 |
| 7 | `docs/acceptance/rag-pipeline-m3-m5-stage.md`（§12-§19 抽查） | 结论是否有数据支撑、口径是否一致（文档级 vs chunk 级） |

## 三、评审维度与判据（逐项给 pass/fail + 证据引用）

| # | 维度 | 通过判据（示例性） |
|---|---|---|
| A | 安全 | scope HMAC fail-closed；受权过滤在召回/重排之前；ingestion 写路径从严（403>503>422 全覆盖）；无任何客户端声明被信任 |
| B | 诚实性 | 演示数据显式标识；无质量声称缺 golden 依据（如"准确率 X%"）；capabilities 边界与 live 状态不冒充（generator/reranker health 口径） |
| C | 测试 | 119 tests 与声称行为逐一对应；负例（401/403/503/422）是否真的覆盖了文档里列的每个 fail-closed 分支 |
| D | 路线 | 每个能力上线都对应已记录的红/蓝实验或选型定论（§12-§16），没有"未验证即默认启用" |
| E | 边界 | 未实现项（debug 面、MinerU 写路径、前端接线、图谱 API）与"未做"表述一致，无隐匿 |
| F | 密钥/迁移 | 仓库无密钥、build 不隐式迁移（`npm run build` 的迁移属既有流程）；0002/0003 只触服务库 |
| G | 可维护性 | 模块职责与架构文档一一对应；README/docs 与代码签名一致 |

## 四、要求 Codex 输出的格式

请输出一份评审报告，结构如下（便于用户直接决断）：

```
## 结论（三行，每行 ≤2 句）
- Q1 阶段定位：…
- Q2 技术路线：…（符合/偏离 + 一句证据）
- Q3 处理方式：…（符合/违反 + 条目号）
## 分级发现（每条必须带 file:line 或 doc:§ 引用）
BLOCKER: …      # 不修不能合并
MAJOR: …        # 应修，可随 PR 或紧随其后
MINOR: …        # 可择期
QUESTION: …     # 需要用户/业务方决断而非代码修改
## 对 §一 三问的证据链
（引用你实际打开过的文件与行）
## 建议的下一步顺序
```

## 五、评审时的三个提醒（避免误判）

1. **gitignored 产物不在仓库**：`artifacts/` 里所有评测产物/图谱/冒烟 JSON 的真实性
   靠阶段成果索引的 sha16 指纹锚定——评审"质量声称是否有依据"时**先查索引再质疑正文**；
   本地/152 才能看到原件。152 中继现场：`ikb-transfer/git-relay/repo`。
2. **环境限制 ≠ 代码问题**：m8-pr-prep §一 的三条 ⚠️（symlink EPERM、TS 腿需 Node≥22.6、
   `spawn('vite')` POSIX 假设）是 OS/运行时限制，复现失败不能直接当回归计数；
   若在 Linux/Node24 下也有失败，那才是 BLOCKER。
3. 前端 14 页是**有意未动**的（本地演示实现 + 界面基准已另经浏览器回归验收）——
   "为什么 PR 里没有前端改动"不是缺陷；"文档是否如实说明了这一点"才是评审点。

## 六、交接快照（写报告时引用的硬事实）

> **M10 增补（2026-11-30，评审前请叠加阅读）**：检索可见闭环
> （§20 已交付：commit → ES 写入 → 修订推进 `_i<n>` → 词法检索可见，
> pytest **131 passed**）；遥测 opt-in（query/scope 只落哈希，不作质量声称）。
> 评审 Q2/Q3 时请把 §20 一并纳入证据链；152 在役实例行为边界见 §20.2。
>
> **M10.1/M10.2 叠加增补（2026-11-30 同日）**：增量持久化台账 + dense 重建 opt-in
> （§20.4/§20.5：重放恢复血缘/修订序、dense 重启可见闭环，152 实机 8/8）；启动
> 对账自愈 + append 幂等（§20.6/补记：模拟删索引 → 重启 → 幂等 bulk 对账修复 →
> 可见性恢复，152 实机 7/7；**pytest 142 passed**，受测 HEAD `ffc4a39`）。全部
> opt-in 缺省关闭，152 在役 plan-only 语义零漂移（§20.2 边界继续有效）。


- 分支：`feat/rag-pipeline-m1`（origin HEAD `6561aa7`，含 M9 登记文档）；
- 规模：`main..HEAD` 43 commit / 64 文件 / 约 +7100 行（M8/M9 docs 含评审任务准备）；
- 测试：rag-core pytest **119 passed**；typecheck 通过；lint 0 errors / 34 既有警告；
- 152 运行态：systemd 双实例（8900 llm / 8901 evidence_only），四端点实机冒烟 18/18
  （`M7-SMOKE-20261127T084159Z.json` sha `225b567eed9602b4`，gitignored，指纹在索引 §4）；
- 待用户/Codex 决断清单（阶段外部）：开 PR、CI 三项复跑、前端接线安全方案、
  IndexRevision 打通、M6G/M6H 图谱产品化与 L3 边语义人工终审。
