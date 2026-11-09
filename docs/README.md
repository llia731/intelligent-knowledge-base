# 文档导航

本目录按资料用途组织。历史文件保留其原始核查日期和适用版本；技术方案、接口草案与研究记录不自动代表已经实现或获得产品批准。

| 目录 | 内容 | 使用说明 |
|---|---|---|
| [architecture/](architecture/) | 代码审计、系统升级方案、RAG 服务契约 | 设计和研发参考；接口草案需评审后才能作为实现依据 |
| [adr/](adr/) | 架构决策记录 | 记录已确认决策及适用范围 |
| [planning/](planning/) | 产品矩阵、原型清单、前端要求、研发任务 | 需求和计划基线；按文档日期判断是否仍适用 |
| [upstream-research/](upstream-research/) | RAGFlow、LightRAG 源码研究 | 固定上游版本的技术研究，不代表已集成上游服务 |
| [acceptance/](acceptance/) | 页面验收、截图、回归测试及历史证据 | 以对应报告中的受测 SHA、时间和测试范围为准；ZIP 归档清单见 [archive-inventory.md](acceptance/modao-v1/archive-inventory.md) |
| [deploy/](deploy/) | 部署环境示例 | 示例不包含真实密钥；目标环境需单独核验 |

## 建议阅读顺序

1. [产品实现矩阵](planning/v1-product-implementation-matrix.md)
2. [原型页面清单](planning/modao-v1-prototype-page-inventory.md)
3. [现有代码审计](architecture/current-code-audit.md)
4. [技术升级实施方案](architecture/implementation-upgrade-plan.md)
5. [RAG 核心接口草案](architecture/rag-service-contract-v0.1.md)
6. [研发任务与验收计划](planning/implementation-backlog.md)
7. [V1.0 最终界面验收报告](acceptance/modao-v1/autonomous-final-report.md)
8. [独立视觉验收报告（2026-11-05 历史记录）](acceptance/modao-v1/visual-audit.md)
9. [视觉验收复现步骤](acceptance/modao-v1/visual-audit-reproduce.md)

## 文档状态约定

- **已确认决策**：有明确确认记录，按决策文档的适用范围执行。
- **设计草案**：用于讨论和实施准备，未评审前不作为正式接口合同。
- **历史审计**：仅描述文档所列日期和源码 SHA 的状态。
- **验收报告**：只证明报告列明的测试范围、环境和受测源码，不外推到未测试的生产能力。
- **部署示例**：只提供配置字段示意，不得放入真实密钥。
