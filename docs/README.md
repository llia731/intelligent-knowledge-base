# 文档导航

新接手者先读[根README](../README.md)和[贡献指南](../CONTRIBUTING.md)，再按任务进入下列文档。AI助手同时遵守[AGENTS](../AGENTS.md)。

## 活文档（当前有效）

**产品与架构基线**

| 用途 | 入口 |
|---|---|
| 产品范围、14页功能矩阵、当前能力与生产缺口 | [产品说明](product/v1.md) |
| 模块职责、数据流及后续接入边界 | [架构说明](architecture/overview.md) |
| 已确认的内部动态模型目录规则 | [模型目录决策](architecture/internal-chat-model-catalog.md) |
| RAG 服务契约 v0.1（现行契约基座）＋ v0.2 增补修订 | [契约 v0.1](architecture/rag-service-contract-v0.1.md) / [v0.2](architecture/rag-service-contract-v0.2.md) |
| RAG 服务设计（v1.0 可执行版，取代纯口头设计稿） | [可执行设计](architecture/rag-service-design-v1.0-executable.md) |
| 算法层架构（对照版） | [算法层架构](architecture/algorithm-layer-architecture-20261203.md) |
| RAG 工具路由备忘 | [tool-notes](architecture/rag-tool-notes.md) |

**运行、部署与台账**

| 用途 | 入口 |
|---|---|
| 阶段成果总索引（推送记录、产物 sha、诚实边界） | [阶段成果索引](acceptance/rag-core-stage-index.md) |
| 滚动待办与 subdivided 三步走 | [backlog](backlog.md) |
| 容器/152 运营流水（含推送门禁形态沿革） | [container-152](architecture/ikb-app-b-container-152.md) |
| 网关并发预算与探针纪律 | [并发预算](architecture/gateway-concurrency-budget.md) |
| 认证模式决策单 | [M11 决策单](architecture/ikb-app-auth-mode-decision.md) |
| 在役模型目录与网关清单 | [模型目录](architecture/internal-chat-model-catalog.md) |
| 运行与部署、环境字段及迁移边界 | [部署说明](deploy/README.md) |

**InsightPro 条款卡片小试（进行中）**

| 用途 | 入口 |
|---|---|
| 业主审核包（终账 + 四点拍板执行结果） | [业主审核包](architecture/insightpro-cards-review-kit-20261204.md) |
| 外部 LLM 评审委托（7 张争议卡 + 任务话术） | [评审委托书](architecture/insightpro-external-review-brief-20261204.md) |

**验收记录与证据**

| 用途 | 入口 |
|---|---|
| 仓库交接、PR 准备、评审任务书、验证实录 | [过程记录](acceptance/process-records-2026-11.md) |
| RAG 后端阶段成果索引（M0→M6 交付、指纹与下阶段入口） | [阶段成果索引](acceptance/rag-core-stage-index.md) |
| 阶段固化叙述（M0-M2 复盘 / M1 阶段页 / M3-M5 阶段页 / PackageC 评测组） | [M0-M2 评审](acceptance/rag-pipeline-review-m0-m2.md) / [M1 阶段](acceptance/rag-pipeline-m1-stage.md) / [M3-M5](acceptance/rag-pipeline-m3-m5-stage.md) / [Package C](acceptance/package-c-quality-eval-20261201.md) |
| 历史最终验收、14页对照和证据归档索引 | [验收成果](acceptance/v1.0/README.md) |
| 分享窗口、个人中心及菜单的设计状态、布局与来源 | [界面设计参考](acceptance/v1.0/ui-reference/dialogs.md) |

**历史归档（位置搬运、内容原样）**

| 用途 | 入口 |
|---|---|
| 已收口/被取代的一次性文档（提请案、三点复核、开工单、路线图快照、 envisioned 图） | [归档目录](archive/README.md) |

## 阅读纪律

历史验收仅适用于报告中的受测版本；新提交的验证结果单独记录。模型目录决策、接口草案和真实业务能力的状态应分别核对，不能将界面完成等同生产服务交付。过程材料可从Git历史追溯，历史证据归档的位置与完整性说明以验收成果索引为准。归档文档里的引用按归档时刻状态原样保留；活文档中的路径引用以本文档与实际磁盘为准。
