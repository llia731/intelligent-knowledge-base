# 文档导航

新接手者先读[根README](../README.md)和[贡献指南](../CONTRIBUTING.md)，再按任务进入下列文档。AI助手同时遵守[AGENTS](../AGENTS.md)。

| 用途 | 入口 |
|---|---|
| 产品范围、14页功能矩阵、当前能力与生产缺口 | [产品说明](product/v1.md) |
| 模块职责、数据流及后续接入边界 | [架构说明](architecture/overview.md) |
| 已确认的内部动态模型目录规则 | [模型目录决策](architecture/internal-chat-model-catalog.md) |
| 尚未批准实施的后端接口草案 | [RAG服务契约](architecture/rag-service-contract-v0.1.md) |
| RAG 后端阶段成果索引（M0→M6 交付、指纹与下阶段入口） | [阶段成果索引](acceptance/rag-core-stage-index.md) |
| 后端/算法与产品框架贴合度评估 + 全仓代码盘点 | [贴合度评估](architecture/backend-fit-assessment-2026-11-27.md) |
| 分支 PR 前整备：完整验证矩阵、环境限制定性、PR 说明成稿 | [PR 准备](acceptance/process-records-2026-11.md) |
| Codex 评审任务书：三问判定 + 维度判据 + 输出格式 | [评审任务书](acceptance/process-records-2026-11.md) |
| M11 前端接线：拓扑/scope 签发决策单（比选定稿） | [M11 决策单](architecture/ikb-app-auth-mode-decision.md) |
| 运行与部署、环境字段及迁移边界 | [部署说明](deploy/README.md) |
| 历史最终验收、14页对照和证据归档索引 | [验收成果](acceptance/v1.0/README.md) |
| 分享窗口、个人中心及菜单的设计状态、布局与来源 | [界面设计参考](acceptance/v1.0/ui-reference/dialogs.md) |
| 最新仓库交接、实际验证与对应源码 | [开发交接记录](acceptance/process-records-2026-11.md) |

历史验收仅适用于报告中的受测版本；新提交的验证结果单独记录。模型目录决策、接口草案和真实业务能力的状态应分别核对，不能将界面完成等同生产服务交付。过程材料可从Git历史追溯，历史证据归档的位置与完整性说明以验收成果索引为准。
