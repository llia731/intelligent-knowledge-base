# 智能知识库 V1.0 自主界面开发与最终验收

2026-11-09。原基线 `b3f562a9fd7b495b8b3fdf570adc8369e8a5f618`，最终受测源码 **`a0c06167405f018881c1010139e6efb205a60647`**。同一分支 `feat/modao-search-visual-phase1` / PR #16；base `feat/modao-library-visual-phase1`，Draft/Open 保持，不合并 main、不部署、不接入生产数据。

## 验收结论与范围

14 个主页面均已取得本轮最终同条件原型/React截图，可进入人工视觉复核。保留已完成的智能检索、知识管理；其余12页分阶段完成界面还原和真实本地交互修正，再补充三张表格行盒复核。**原77项 + 新76项 = 153/153** 系统 Chromium 浏览器用例通过；没有把重复复测次数加入总数。原77项脚本及共同 ready helper 原字节保留。

`npm run typecheck`、`npm run build:dev` 均退出0；构建体积告警原样保留。Node `v24.22.1`，npm `11.9.0`，Chromium 155.0.8059.79 built on Debian GNU/Linux 13 (trixie)。浏览器统一1920×1080、DPR1、100%，Asia/Tokyo；原生字体与共同 Noto Sans CJK SC 分开。153例应用 pageerror=0，外部字体/Grok请求与控制台错误未删除，详见原始报告及 receipt/external-errors.json。实际阻断为 `fonts.googleapis.com/css2` 和 `grok.com/grok-app-builder/extensions.js`，不能将扩展脚本失败误称模型目录调用失败。此结论是界面/本地演示阶段，不能等同真实业务或生产安全验收；本轮未重跑 npm test。

原ZIP两份独立解析结果一致：16画布中14业务页，141 ZIP条目，CRC通过；SHA256 `8c585bc0e158a22603410dc2578bf6fe9b6e6207285b124dd4eaf45c0646603b`。原始基线证据文件及权限/查询/store共51个文件内容核验不变；冻结期间357个源文件/脚本/资源 SHA256不变。

## 最终累积回归

| 套件 | 通过 | 退出码 |
|---|---:|---:|
| B01/B02/B03/B05核心 | 6/6 | 0 |
| V16个人中心 | 15/15 | 0 |
| V15分享 | 19/19 | 0 |
| 知识管理 | 13/13 | 0 |
| 智能检索 | 24/24 | 0 |
| 本轮12页与公共壳层 | 76/76 | 0 |

## 逐页完成状态与最终截图

![14页概览；完整原图见逐页链接](autonomous-20261109-final-overview.png)

“阶段可复核”表示结构和已定义本地行为通过浏览器检查；不表示相关生产服务完成。14页React均从同一最终源码取图；V15/V16原型旧证据保留，最终窗口截图/trace在核心53归档。

| 页面 | 当前状态 / 专项 | 原型与React最终对照 | 最终原始证据 |
|---|---|---|---|
| 首页 | 本轮界面阶段可复核 · 5/5 | [1920×1080对照](autonomous-20261109-final-home-comparison.png) | [最终归档](autonomous-20261109-final-artifacts.json) |
| 知识上传 | 本轮界面阶段可复核 · 12/12 | [1920×1080对照](autonomous-20261109-final-upload-comparison.png) | [最终归档](autonomous-20261109-final-artifacts.json) |
| 智能检索 | 保留既有验收并复测 · 24/24 | [1920×1080对照](autonomous-20261109-final-search-comparison.png) | [最终归档](autonomous-20261109-final-artifacts.json) |
| AI问答 | 本轮界面阶段可复核 · 8/8 | [1920×1080对照](autonomous-20261109-final-ask-comparison.png) | [最终归档](autonomous-20261109-final-artifacts.json) |
| 知识管理 | 保留既有验收并复测 · 13/13 | [1920×1080对照](autonomous-20261109-final-library-comparison.png) | [最终归档](autonomous-20261109-final-artifacts.json) |
| 权限设置 | 本轮界面阶段可复核 · 6/6 | [1920×1080对照](autonomous-20261109-final-permissions-comparison.png) | [最终归档](autonomous-20261109-final-artifacts.json) |
| 审计日志 | 本轮界面阶段可复核 · 6/6 | [1920×1080对照](autonomous-20261109-final-audit-comparison.png) | [最终归档](autonomous-20261109-final-artifacts.json) |
| 总览仪表盘 | 本轮界面阶段可复核 · 4/4 | [1920×1080对照](autonomous-20261109-final-dashboard-comparison.png) | [最终归档](autonomous-20261109-final-artifacts.json) |
| 用户管理 | 本轮界面阶段可复核 · 7/7 | [1920×1080对照](autonomous-20261109-final-users-comparison.png) | [最终归档](autonomous-20261109-final-artifacts.json) |
| 角色权限 | 本轮界面阶段可复核 · 6/6 | [1920×1080对照](autonomous-20261109-final-roles-comparison.png) | [最终归档](autonomous-20261109-final-artifacts.json) |
| 知识库配置 | 本轮界面阶段可复核 · 5/5 | [1920×1080对照](autonomous-20261109-final-config-comparison.png) | [最终归档](autonomous-20261109-final-artifacts.json) |
| 内容审核 | 本轮界面阶段可复核 · 5/5 | [1920×1080对照](autonomous-20261109-final-review-comparison.png) | [最终归档](autonomous-20261109-final-artifacts.json) |
| 系统日志 | 本轮界面阶段可复核 · 8/8 | [1920×1080对照](autonomous-20261109-final-logs-comparison.png) | [最终归档](autonomous-20261109-final-artifacts.json) |
| API密钥 | 本轮界面阶段可复核 · 4/4 | [1920×1080对照](autonomous-20261109-final-keys-comparison.png) | [最终归档](autonomous-20261109-final-artifacts.json) |

原型 source-editor.png 是原始离线编辑器截图；source-native/source.png 是从真实运行原型提取的DOM/SVG单页，未重新绘制，保留组件坐标与CID。source-full 是仅解除裁剪的补充长图，不能冒称原始1080视口。本轮最后一次角色显示顺序修正后，重新采集14页React，原型原图从同一未改ZIP的既有实测截图原字节复用；commands.json记录来源与每图哈希。所有未经缩放的原图、结构JSON和请求/错误报告在最终视觉ZIP内，解压打开 gallery/index.html 可逐页浏览。

## 差异与缺陷归类

| 类别 | 实际发现 | 处理与证据 |
|---|---|---|
| 原基线本地功能缺陷 | 上传不支持格式仍入库、超长静默截断，暂停/取消/离开页面后仍可能写入；知识库配置表单在持久化恢复前读取默认参数；用户页伪1/1分页；审核选择跨页签残留；后台总览子路由同时高亮 | 已最小修正。上传先做UTF-8/大小/格式校验并防迟到写入；参数随持久化恢复；真实分页；仅当前可见open审核单可批量处理；exact激活菜单。旧失败日志可从清理前Git树恢复。 |
| 已定义本地功能补齐 | 问答本地会话/收藏/复制失败反馈、角色草稿状态、用户/密钥/助手/帮助弹窗键盘闭环、日志当前页真实下载 | 浏览器实际鼠标、键盘、刷新、取消与失败路径验证；无服务的动作明确禁用或说明，未用静态检查替代浏览器。 |
| 基线遗留视觉差异 | 角色列表直接按权限枚举顺序显示，管理员位于末位，原型位于首位 | 依据实际原型CID/纵坐标添加页面显示序列；底层枚举与授权规则不变，严格顺序断言先5/6、后6/6。 |
| 本轮布局/样式问题 | 角色窄屏溢出、问答卡宽/源间距、日志行盒高度、首页旧margin叠加grid、SVG徽标蒙版、三张后台表格行盒 | 均在阶段修复后复测，中间图可从清理前Git树恢复。用户卡413→407px；密钥449→411px保留2条真实行（另有明确隔离四行夹具289px）；配置表y237/h219与七SVG位置严格断言。 |
| 测试/环境因素 | 冷启动Vite依赖优化触发动态导入重载；新增测试模糊名称同时匹配全局/页内搜索；辅助替换脚本一次格式不匹配 | 新增只读两轮14页预热；新定位器改精确名称而不改断言；辅助失败说明可从清理前Git树恢复。原77脚本和断言未删、未跳过、未降低。 |
| 仍有能力缺口 | B04细粒度非查看权限/动态角色、模型/向量、同步、真实分享、用户目录、网关/日志服务 | 作为真实业务待办保留，不能以页面完成覆盖。 |

原型与默认本地数据存在合理差异：权限页实际5名用户；密钥页有2条真实本地记录；审核显示实际单与计数；分块值保留真实280/40而非硬写原型512/64；无模型时发送禁用。示例指标、排行、动态、来源/计划/告警均标注，未删除真实记录以换取相似截图。

## 仍未完成的真实业务能力与人工确认

- **权限/安全/后端决策**：B04非查看列仍是草稿；动态角色、成员、租户/部门数据域、正式鉴权与服务端安全规则未实施。保持 AccessRole/Perm/ACL、空ACL行为与NeedPerm授权模型。
- **检索/问答服务**：语义/向量、可信相关度/召回率、复杂语法、附件/语音、生产模型与引用验证未接入；模型目录动态，无配置不伪造回答。首页助手仅本地预设。
- **上传/配置**：当前只做明确支持的本地UTF-8文本、1MiB/20k UTF-16边界。PDF/Office/OCR、原文件存储、目录/批量、远端采集、调度与真实嵌入服务需方案；正式限制不能照原型示例进度推导。既有 chunkText 的大小为软目标（短段可到约1.3倍）、重叠会夹紧到块大小一半，正式“最大”/重叠合同需确认；本轮未改分块算法。部分本地演示名称输入120字符上限也须在正式字段规范中确认。语义去重/模型切换不虚假开启。
- **分享/账号/密钥**：V15仅保存本地推荐摘要，未生成真实链接；演示用户不能登录，启停不是生产封禁；密钥只是本地演示元数据，无网关权限/配额/实时风控。完整演示值不持久化。
- **日志/监控**：客户端无IP/统一成功状态/Tokens/点击/召回协议，显示未采集；正式时区、导出合同、Bad Case闭环与统计采集需确认。真实服务状态不能从本地示例反推。
- **产品与视觉确认**：后台跨资源全局搜索仍只进入用户管理，跨实体检索合同待定义；原型未定义的正式编辑/移动/导出/版本业务不自行补造。离线原型缺失PingFang字库及fa5.css，原始字体不可用时用共同Noto对照，仍需人工复核品牌字形、少量字体渲染及数据性差异，不宣称逐像素零差异。

## 历史诊断与可追溯性

本报告的153项结果属于2026-11-09的受测源码，不自动证明清理分支；当前验证见[仓库清理验收](../repository-cleanup.md)。五个最终ZIP、校验值及最终图片原字节保留。核心53包含V15/V16的React图；独特的墨刀弹窗、展开态源图另保留于[原型弹窗证据](prototype-dialogs/README.md)。

2026-11-10按当前清理授权删除旧阶段报告、重复截图、失败日志和27个非最终包，未上传公开Release。它们不是五final包的逐字节副本：保留最终结论、修复分类及下列原始提交，可从清理前基线 `bacaf1355fcd9232c5275d81156fe0ac333fdc0b` 的Git树恢复旧过程记录。首轮无效用户边界夹具曾产生4条React key警告；先加断言复现6/7，再捕获完整模板恢复7/7。角色顺序断言曾复现5/6，页面排序修复后6/6；最终153采用这些严格断言之后的完整结果。旧环境字体/Grok请求失败仍在最终原始trace中，未把它们算作应用异常。

归档中的prePackagingHead/parentHead是打包时上下文，不一定是现分支祖先；请以testedSourceSha256、原型ZIP SHA、源图CID与下列阶段提交核对版本。此处不再依赖已删除的阶段文档。

## 本轮源码/测试阶段 Commit

- `be977b1a9f26e034dccae8a744a86cce0991bcec` — feat(permissions): restore source sections and accessible local permission controls
- `69c0de998f5aa8fb9b92ca93190b2be6423a99a1` — feat(roles): restore source matrix layout and isolate draft status
- `93d89e2b4fc3bedc98d848c2d91148e5ad9235b4` — feat(ask): restore source chat layout and accessible local interactions
- `cfbbec4b9d47b65eed47e24c21cbadcb90af26c4` — fix(upload): restore source layout and make local task cancellation reliable
- `f6b20f6b17d247da662b3a3cfb8c2a54429c1135` — feat(logs): restore source table and download actual local TSV exports
- `eec671a4e57bd6bde72d9bef08fc06e51f600c4a` — feat(audit): restore source sections and expose actual local trace metrics
- `04a025e0b52db15b82ed3de25476e3aa01b106b6` — fix(config): restore source cards and hydrate saved local settings
- `6b2c0688034736ad0034c569a3698de8caf9d153` — feat(users): restore source filters and accessible local record dialogs
- `a90424ef2a2f61c117bc7b5dbe9ebf6feb269a83` — feat(keys): restore source table and accessible one-time demo key dialogs
- `6d798c3aa4e3cb02e0a18503499072896477d8cd` — fix(review): isolate pending selections and restore source review layout
- `473f0ab7c14a78d4957974785e8b0670b5f02cdc` — feat(dashboard): restore source overview without inventing service metrics
- `edaa96696753ae6e8c63d00def667a6c8706e303` — feat(home): restore source homepage and accessible shared navigation
- `5ef501d5e2ad4bc89557c5157333dffef11869d0` — fix(users): match prototype table row boxes without hiding local records
- `fe91ed650416bb18aac2e94f8c0ef7074a116145` — fix(keys): match source row geometry while retaining actual demo keys
- `44971e95a25a7a7cb8f1c277998ed5c2b2a51252` — fix(config): match source row boxes and native index control states
- `6db007a281e8442e2724e2bd72bfe70477a6d38c` — test(audit): keep complete user fixtures and reject React key warnings
- `a0c06167405f018881c1010139e6efb205a60647` — fix(roles): match prototype display order without changing permission definitions

## 可下载的最终证据

- [autonomous-20261109-final-core53.zip](autonomous-20261109-final-core53.zip) — 65.1 MiB；[SHA256](autonomous-20261109-final-core53.zip.sha256)。
- [autonomous-20261109-final-search24.zip](autonomous-20261109-final-search24.zip) — 30.4 MiB；[SHA256](autonomous-20261109-final-search24.zip.sha256)。
- [autonomous-20261109-final-new32.zip](autonomous-20261109-final-new32.zip) — 22.6 MiB；[SHA256](autonomous-20261109-final-new32.zip.sha256)。
- [autonomous-20261109-final-new44.zip](autonomous-20261109-final-new44.zip) — 34.4 MiB；[SHA256](autonomous-20261109-final-new44.zip.sha256)。
- [autonomous-20261109-final-visual.zip](autonomous-20261109-final-visual.zip) — 18.2 MiB；[SHA256](autonomous-20261109-final-visual.zip.sha256)。

ZIP包含逐文件SHA256、CRC检查、PNG解码校验、实际命令/退出码、运行时版本和源码快照。最终 core53/search24/new32/new44 四包完整覆盖153例；视觉包覆盖14页。旧过程材料已按本轮授权移出当前文件树；历史版本仍可由Git恢复。

本地功能与结构阶段已完成所有可独立推进页面；下一阶段涉及上述产品、安全、后端与真实服务决策。PR说明在提交最终报告后同步更新；不改变Draft/Open、base或合并状态。最后报告提交仅增补文档与任务产物，受测源码保持此页顶部Commit与哈希记录。
