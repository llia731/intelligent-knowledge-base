# V1.0 开发交接

> **2026-12-02 时效注记**：本文为 2026-11-10 时点的 V1.0 交接归档，"当前合并状态以
> PR #17 为准"为**当时**状态；现役开发入口为 `feat/rag-pipeline-m1`
> （[PR #19](https://github.com/llia731/intelligent-knowledge-base/pull/19)）。以下内容不改。

以下带日期的整理与验收记录保留当时的分支及 PR 状态。统一开发入口见下方“接手方式”；当前合并状态以 [PR #17](https://github.com/llia731/intelligent-knowledge-base/pull/17) 为准，历史分支无需作为克隆入口保留。

2026-11-10（Asia/Shanghai）。开始前重新fetch确认基线`988597ff9269b08934bf67bb14baba597105a392`、分支`chore/repository-cleanup-integration`及干净工作树。本轮完成工程文档、历史证据外部交付和设计依据整理，不重构业务；现有PR #17继续Draft/Open、目标main。

## 2026-11-11 收尾复核

在远程与本地均为`2c0eb5fbfe631cd12cb7105c9e82ec3e05bd038e`、工作树干净的基础上继续整理。24张验收及弹窗参考图改用页面/组件名称，更新文档与JSON索引；图片字节、历史来源、原始结果和9套geometry数据保持不变。认证相关6个文件仅修正注释，明确默认开启、显式`false`才关闭；去除注释后的编译输出逐一比对相同。按用户要求保留内网IP和模型配置示例原文。

本次重新执行`npm run typecheck`、`npm run build:dev`、`npm test`、`npm run lint`，全部退出0；单元测试257/257，无skip；Lint仍为0 error、33条既有warning。111条本地文档链接、24张图的哈希和解码、布局清单哈希、外部归档及五内包SHA256/CRC、原型ZIP和`git diff --check`均通过。没有运行带数据库迁移的`npm run build`。

本次365个非文档文件的受测SHA256摘要为`86f1abdab445bbd4bc11d13eb9a98963a4939a388784ebdfed855099a59660ab`，计算方式同下方交接记录。测试、依赖与业务逻辑未改动；六套浏览器153/153保留为下方`2c0eb5f`的历史实测结果，本次未重跑。新日志与校验记录独立保存于任务产物`/workspace/work/final-touchup-20261111/`。

归档仍可在当前任务目录读取，外层哈希不变；这不代表已有永久下载地址。[归档清单](v1.0/archive-manifest.json)将长期位置明确标为待登记，[索引](v1.0/README.md)补充了迁入内部存储后的复核步骤。模型动态目录的独立业务验收留待后续研发。

## 接手方式

从[README](../../README.md)克隆统一开发基线 `main`，按[CONTRIBUTING](../../CONTRIBUTING.md)安装Node24依赖、配置隔离localhost演示、运行类型/构建/单元及六套浏览器回归。[AGENTS](../../AGENTS.md)列明产品、安全、状态真实性和测试约束。模块职责见[架构说明](../architecture/overview.md)，14页及能力边界见[产品说明](../product/v1.md)。

```text
README.md / AGENTS.md / CONTRIBUTING.md
package.json / package-lock.json / vite.config.ts / vercel.json / startup.sh
src/          React页面、组件、知识状态、服务函数与认证
server/       平台中间件
migrations/   数据库与认证迁移
public/       实际使用的SVG、图片及平台资源
scripts/      构建/环境/迁移/预览、单元和浏览器测试
prototype/智能知识库V1.0.zip
docs/
  README.md
  product/v1.md
  architecture/overview.md
  architecture/internal-chat-model-catalog.md
  architecture/rag-service-contract-v0.1.md
  deploy/README.md
  deploy/internal-model-env.example
  acceptance/handoff.md
  acceptance/v1.0/
    README.md / report.md / results-20261109.json / archive-manifest.json
    overview.png / home.png / search.png / …  （概览和14页对照）
    ui-reference/  （9张独特原图、dialogs.md、layout.json、manifest.json）
```

## 2026-11-10 整理结果

| 项目 | 基线 | 当前 |
|---|---:|---:|
| 受控文件数 | 438 | 407 |
| 文件字节合计 | 198.28 MiB | 23.35 MiB |
| ZIP（含原型） | 6 | 1 |
| 图片（含SVG） | 239 | 228 |
| scripts文件 | 42 | 42 |
| 直接依赖 | 34 | 34 |

统计不含.git、node_modules和被忽略的生成/测试输出。五个历史最终ZIP及sidecar共10文件移出当前Git树；旧清理报告和大逐文件清单由本交接说明接替，详细旧记录可从基线Git恢复。将保留验收材料集中到v1.0，避免两套目录。历史结果JSON及15张最终图仅移动，字节不变。

V15/V16从34文件/6,660,403字节收敛为12文件/2,309,070字节，依据独特状态保留9图，删除9张重复编辑器图及2张字体副本。九份geometry全字段语义合并：4754节点实例去重至1349节点，可重建原JSON数据；关键控件索引与React文件见[dialogs.md](v1.0/ui-reference/dialogs.md)。两份来源校验记录并入manifest，PNG原字节、解码和来源校验通过。

代码复核涵盖路由、动态路径、构建插件、运行时和测试引用。未发现可确认再删的组件、整份CSS或依赖；两对共1175字节的相同SVG分别服务用户/后台导航并有原型来源，保留。PWA/OG/预览及动态cover资源继续保留。唯一非文档修改为package名称与锁文件元数据统一为`intelligent-knowledge-base`，以及startup.sh改为进入脚本自身目录；从/tmp以模拟命令验证路径修正。业务、认证、权限、迁移源码和全部测试脚本没有改动，锁定依赖版本未变。

## 外部归档交付

文件：`intelligent-knowledge-base-v1.0-final-evidence.zip`，178,897,200字节。SHA256：`467e0663652afd87b66c43f54895d4550f4717071c6a5702b6cc8640fe2c217c`。归档及外层.sha256输出到`/workspace/work/exports/intelligent-knowledge-base/`，经本次Codex工作区文件入口交付；用户明确确认完整下载后，才移除仓库原件。

外层7成员全部ZIP_STORED：五个原始ZIP、README.md、SHA256SUMS.txt。未解压重建内层ZIP。五内包源sidecar校验、ZIP CRC、封装后逐成员SHA及外层SHA/CRC全部通过。完整五包哈希和大小见[archive-manifest.json](v1.0/archive-manifest.json)，获取与校验见[成果索引](v1.0/README.md)。未上传公开Release。当前工作区路径不是永久团队下载地址。

## 2026-11-10 验证记录（2c0eb5f）

Node v24.22.1、npm11.9.0、系统Chromium。非文档文件树365文件的受测SHA256摘要为`48b1aa6907ee6db293726a0289f302071021b82befcf8d69ae2b79703d656207`（按排序路径、NUL、文件SHA、换行计算），提交前再次核对；原始日志、结果、截图和trace保存在本次任务产物，不提交Git。

| 检查/命令 | 结果 |
|---|---|
| npm ci | 退出0，锁定依赖安装通过 |
| npm run typecheck | 退出0 |
| env -u DATABASE_URL npm run build | 退出0；构建前确认无数据库变量/.env文件，迁移器日志明确跳过，未连接真实数据库 |
| npm run build:dev | 退出0 |
| npm test | 退出0，198脚本+59源码=257/257，无skip |
| npm run lint | 退出0，0error、33条既有warning |
| 文档中的localhost启动及check:auth | 启动成功；开发与构建鉴权配置一致 |
| 六套Chromium回归 | 全部退出0；6+15+19+13+24+76=153/153，无skip，pageerror=0 |
| 文档链接、ZIP/图像/来源校验、git diff --check | 通过 |
| 密钥泄漏检查 | 当前受控文本高置信度凭据模式无命中；24份构建客户端JS无服务端密钥变量/私钥标记，不代替正式安全审计 |

六套原有断言逐字节保留，1920×1080、DPR1，先两轮14页预热再完整运行。字体/Grok扩展的外部请求失败仍保留在结果中，没有当作应用pageerror或删除日志；既有chunk/use-client打包告警和lint告警也保留。

[历史报告](v1.0/report.md)的153项属于2026-11-09受测源码a0c0616；上一轮988597f也曾独立通过257/153。本表是本轮重新安装、构建与实际运行结果，没有复用旧通过状态。无DATABASE_URL时的build成功只证明无数据库构建路径，不代表真实SQL迁移通过。

## 生产能力与人工确认

- 尚未完成：正式身份/组织/租户和B04细粒度权限闭环、业务数据服务端持久化、复杂文件解析/存储/异步索引、授权检索与可信证据链、生产模型链路验收、真实分享、网关配额及统一日志监控。
- 需要产品与安全决策：身份来源和数据权限、原文件存储/保留策略、解析与索引合同、生产模型/检索方案及原型未定义的正式业务行为；沿用[产品说明](../product/v1.md)和接口草案中的边界。
- 需要维护者登记：已下载证据归档的长期受控存储及访问方式；需要新接手研发人员按贡献指南做一次干净克隆验证，并人工评审PR #17。

未改main、未合并PR、未force push、未删除其他分支或改写历史；历史对象仍含已移除大文件，完整clone大小不会随当前文件树等比例减少。本轮没有接入生产服务或真实凭据。
