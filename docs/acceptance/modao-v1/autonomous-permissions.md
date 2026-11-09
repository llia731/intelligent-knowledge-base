# 权限设置：自主阶段验收

日期：2026-11-09（Asia/Tokyo）。同一 PR #16/分支，未修改 base、Draft 状态、main 或生产环境。此前 PR16 证据原样保留。

## 范围与结果

恢复 1280px 内容宽度、角色区 (445,168,1280,184)、成员区起点 (445,376)、原型顺序、22 个真实 SVG、下方回收/安全策略设计说明。新增本地成员搜索及空态。角色说明弹窗使用 Radix，鼠标/Tab/Escape/遮罩/焦点归还已实测。

专项 6/6、相关 V16 历史回归 15/15；TypeScript/开发构建退出 0，截图采集退出 0。原有 77 项脚本与 ready helper 逐字节保留。本页不以单页回归冒称最终累积回归。

![修复前/原型/修复后](autonomous-20261109-permissions-comparison.png)

[下载完整原图、trace、日志与源码快照](autonomous-20261109-permissions-evidence.zip)，旁有 SHA256 文件。原生、共同字体和展开源 DOM 的补充长图分开保存；后者有 geometry audit，不能冒充原始视口。实际浏览器 1920×1080、DPR1、100%。

## 状态及能力边界

本地用户、知识库集合及角色标签与原型四名示例用户不同，表格高度随实际数据变化；保留本地数据而未伪造原型人物或成员权限。矩阵保留五种 AccessRole 与 checkbox，未把原型 管理/编辑/查看/无 的展示值映射成新安全规则。原型的成员授权、新增/编辑/删除与 HR、项目、加密、多租户、向量隔离、注入/输出防护服务尚未接入，相关入口禁用或显著注明设计示意。

这些是基线缺口与待确认事项，不能称为本次新增失败或真实业务完成。全局壳层和 PingFang 原生字形差异仍保留。AccessRole/Perm/store/query 的原字节与基线相同，不修改鉴权规则。

每个用例隔离新 context，仅合成本地/种子数据；role/status 操作不访问生产。页面运行时异常为 0；外部字体/Grok 代理失败保留在 JSON，不报成控制台零错误。真实截图与几何结果在包中。

## 可追溯性

本页提交可用 `git log -- docs/acceptance/modao-v1/autonomous-permissions.md` 查找；包中 provenance 保存受测工作树每个源码 SHA256 与父 HEAD `15e8f02a7ebcfe2330b4e96e5a4e0bceaf236d1f`，不把父提交误称为已包含未提交修改。commands.json 记录实际命令、退出码，stdout 与 trace 原样保留。

## 最终累积确认

受测源码 `a0c06167405f018881c1010139e6efb205a60647`：类型检查、开发构建及最终原77+新增76共153/153通过，已覆盖本页和相关历史回归。此前中间截图与失败归档不改写；[本页最终原型/React图](autonomous-20261109-final-permissions-comparison.png)与[最新全量报告](autonomous-final-report.md)为当前结论。界面可人工复核，不代表生产业务或B04完成。
