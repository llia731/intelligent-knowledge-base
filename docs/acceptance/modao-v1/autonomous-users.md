# 用户管理：自主阶段验收

日期：2026-11-09（Asia/Tokyo）。同一分支/PR #16，保持原 base 与 Draft 状态，未修改 main 或接入生产。

## 本页范围

恢复 78px 筛选卡、表格纵向位置、32px 头像、列宽、行高与原型搜索/新增 SVG。实现每页5条的真实分页、筛选复位、空态及首末页禁用。新增与现有本地启停保持原 store；新增/编辑弹窗使用真实焦点限制、Escape/遮罩关闭与触发按钮焦点恢复。

专项 **7/7**、相关历史 **6/6**，TypeScript 与开发构建退出 **0**，前后截图采集退出 0。原有 77 项断言及共同 helper 原字节保留；本页结果不冒称最终累积回归。

![修复前、原型与修复后](autonomous-20261109-users-comparison.png)

[下载原图、trace、实际导出文件、日志与源码快照](autonomous-20261109-users-evidence.zip)。ZIP CRC、全部 PNG 解码及逐文件 SHA256 已验证，另有归档 SHA256 文件。原生/共同字体/补充展开源 DOM 长图分开，1920×1080、DPR1、100%。补充长图不能冒充未经处理的原始视口。

## 失败与能力边界

7/7 专项、核心6/6 通过。首轮5/7：新增测试的非精确名称同时匹配全局与局部搜索，保留失败trace后改成 exact 定位，不改断言或功能来绕过失败。新增记录与启停刷新保持、0/1/5/6/11边界、授权原值不变均已验证。角色为既有普通用户标签；本地启停不能当真实登录禁用，不开发用户目录、角色分配或资料编辑接口。

运行时 pageerror 为 0。Google Fonts/Grok 代理失败仍保留在 console/failed request 记录；没有把外部失败写成控制台零错误。模型、权限、后台与源数据中的不足不以静态假成功补齐。

## 可追溯性

每个源码与脚本的受测 SHA256、归档时 HEAD、原 ZIP SHA、旧 77 与权限/查询/store 文件未修改证明见 provenance.json。该报告所在的阶段 Commit 由 `git log -- docs/acceptance/modao-v1/autonomous-users.md` 定位。commands.json 记录实际命令/工作目录/退出码；包内源码快照与 raw PNG/trace 可独立审查。

## 最终行盒补充修正（2026-11-09）

用户卡 413→407px；44px表头、首末60.5px/中间61px行、57px分页，双行文本20/16px。 专项7/7，类型检查与开发构建退出0。保留原报告/ZIP，增加新证据，不覆盖早期截图。必要历史回归由最终153项统一验证。

![补充修正前/原型/修正后](autonomous-20261109-users-rowbox-comparison.png)

[补充原图、trace与真实日志](autonomous-20261109-users-rowbox-evidence.zip)。控制台外部字体/目录失败仍原样保留，pageerror=0。原有77断言不变。

## 最终控制台独立诊断

[无效边界夹具的6/7严格复现与7/7修复](autonomous-users-fixture-diagnostic.md)。未修改UsersPage业务代码，全部边界和原77断言保留；最终153项将严格重跑。

## 最终累积确认

受测源码 `a0c06167405f018881c1010139e6efb205a60647`：类型检查、开发构建及最终原77+新增76共153/153通过，已覆盖本页和相关历史回归。此前中间截图与失败归档不改写；[本页最终原型/React图](autonomous-20261109-final-users-comparison.png)与[最新全量报告](autonomous-final-report.md)为当前结论。界面可人工复核，不代表生产业务或B04完成。
