# 运行与部署

使用 Node.js 24 与锁文件：`npm ci`。开发命令为 `npm run dev`，默认端口8080；不要绕过环境包装器直接运行Vite。类型、开发构建、单元/鉴权和lint分别执行 `npm run typecheck`、`npm run build:dev`、`npm test`、`npm run lint`。

## 环境边界

- 实际环境值、`.grok/app-env.json`、账号、API Key和数据库URL不提交仓库。测试用固定夹具不是部署配置。
- 鉴权默认开启；`VITE_AUTH_ENABLED=false`只用于隔离的localhost演示测试，不能作为生产建议。开发/构建/预览统一经过 `scripts/with-app-env.mjs`；运行中可用 `npm run check:auth` 检查一致性。
- 内部模型配置字段见 [internal-model-env.example](internal-model-env.example)，规则见 [模型目录决策](../architecture/internal-chat-model-catalog.md)。服务端密钥不能改成VITE变量暴露给浏览器。
- 原型、localStorage演示数据和Mock能力不构成生产业务数据；正式检索授权、数据模型、作业与备份恢复须另行设计。

## 构建、迁移与预览

`npm run build:dev`只做开发构建。验证开发代码时优先使用此命令；正式构建的数据库边界见下文。

**`npm run build`会在构建后调用`npm run db:migrate`。** 正式环境先确定目标数据库、凭据、现有迁移记录和备份/回退方案，再由有权限的操作人执行；不要对未知数据库试跑。保留`migrations/`及认证schema、迁移规划测试，不能为精简删除。

没有`DATABASE_URL`时，现有迁移器在建立连接前直接退出0，日志注明跳过。确认没有数据库变量或其他环境文件注入后，可在这种隔离环境验证完整构建；这只验证构建及无数据库分支，不等于真实SQL迁移通过。

本地构建产物可用 `npm run preview` 查看；云预览管理使用已有`preview:restart`/`preview:stop`。`vercel.json`、Nitro中间件、预览桥接和PWA资产属于现有运行平台机制，不能按普通页面引用判断无用。部署前核对构建产物、环境注入、认证、数据库、网络、健康检查及备份，不将开发构建通过等同生产部署完成。
