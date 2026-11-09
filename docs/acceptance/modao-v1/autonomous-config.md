# 知识库配置：自主阶段验收

日期：2026-11-09（Asia/Tokyo）。同一分支/PR #16，保持原 base 与 Draft 状态，未修改 main 或接入生产。

## 本页范围

恢复 356px 上层与 344px 下层卡片、24px 间距及 7 个真实原型 SVG；本地名称去重并刷新恢复，分块与端点草稿随持久化恢复。禁用未实现的固定长度切换、语义去重、远端同步和嵌入模型选择；本地名称及连接编辑单独列出能力边界。

专项 **5/5**、相关历史 **6/6**，TypeScript 与开发构建退出 **0**，前后截图采集退出 0。原有 77 项断言及共同 helper 原字节保留；本页结果不冒称最终累积回归。

![修复前、原型与修复后](autonomous-20261109-config-comparison.png)

[下载原图、trace、实际导出文件、日志与源码快照](autonomous-20261109-config-evidence.zip)。ZIP CRC、全部 PNG 解码及逐文件 SHA256 已验证，另有归档 SHA256 文件。原生/共同字体/补充展开源 DOM 长图分开，1920×1080、DPR1、100%。补充长图不能冒充未经处理的原始视口。

## 失败与能力边界

原始两轮失败及 trace 保留：首轮列宽 0.047px 偏差与 output 抢占标签关联；修复精确列宽和 htmlFor 后发现参数已写入但表单刷新显示默认值（先于 store hydration 初始化）。现在依赖已保存 settings/connections 同步表单，5/5 专项、核心6/6 通过。未实现服务端索引/远端来源/调度器/真实模型切换，不能把本地重新分块等同语义向量构建。

运行时 pageerror 为 0。Google Fonts/Grok 代理失败仍保留在 console/failed request 记录；没有把外部失败写成控制台零错误。模型、权限、后台与源数据中的不足不以静态假成功补齐。

## 可追溯性

每个源码与脚本的受测 SHA256、归档时 HEAD、原 ZIP SHA、旧 77 与权限/查询/store 文件未修改证明见 provenance.json。该报告所在的阶段 Commit 由 `git log -- docs/acceptance/modao-v1/autonomous-config.md` 定位。commands.json 记录实际命令/工作目录/退出码；包内源码快照与 raw PNG/trace 可独立审查。
