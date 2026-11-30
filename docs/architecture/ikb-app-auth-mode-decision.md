# ikb-app 鉴权模式与真库：业主决策备忘

> 2026-11-30 立项（M11 部署后）。本文只陈述事实边界与选项，**不改任何代码/配置**；
> 任何鉴权或迁移变更均属 AGENTS 规则 7 管辖：须业主明确授权 + 业务依据 + 负例验证。

## 1. 背景事实（全部实查）

- 应用自带 Better Auth（`src/lib/auth/server.ts`），三态中"部署态"依赖联邦到共享
  broker（`https://auth.grok.me`，OIDC 发现 + genericOAuth）。**152 所在内网不可达
  该域名**（443 出网受限，探测自动化在案）——真会话模式在在役内网无集成路径。
- auth-off（`VITE_AUTH_ENABLED=false`）+ `DATABASE_URL` 设置 → `requireUserId`
  fail-closed 拒绝全部请求（`verify.server.ts` 定向负例逻辑，未改动）→ auth-off
  与真库**结构上互斥**（现已按此运行：152:8890 演示实例 = auth-off + 内存 PGLite，
  应用数据重启即清，已如实注记）。
- 152 已有真库 `ikb-pg`（pgvector pg18，`127.0.0.1:15432`，db `ikb`，user
  `ikb_loader`，凭据在 `/data/ikb/secrets/ikb_pg.env`）：已确认 **9 张 rag-core
  血缘/审计表**（`ikb_document/version/chunk/chunk_v2/audit_log/index_revision/
  load_run/parse_job/golden_query`）。应用侧 schema（`migrations/auth/
  0001_auth.sql`）**尚未应用**——待授权动作之一。
- 本地 email/password 开关 `emailAndPasswordEnabled=false`（frozen 注记：启用须改
  `email-password.ts` 一处 + 补 sign-up/sign-in 表单 UI + 通过鉴权类负例测试）。

## 2. 三个候选形态（互斥）

| 选项 | 内容 | 影响面 | 需要 |
|---|---|---|---|
| A 现状不变 | auth-off 演示实例（8890）继续，业主经 SSH 隧道访问 | 零改动 | 无；仅演示口径 |
| B email/password 本地会话 | 启用 `emailAndPasswordEnabled`，数据库切 ikb-pg（设 `DATABASE_URL`），应用 0001_auth 迁移落地后以真库持久会话/审计；浏览器真登录→受权检索→上传 commit 全链真真库 | 改 1 处 frozen 开关 + 登录 UI + 一次受控迁移（新表，不动既有 9 表）+ 账号种子策略 | **业主书面授权**（AGENTS 规则 7：鉴权/迁移）+ ExitCriteria：未登录 401 负例、密码错误负例、会话隔离负例 |
| C 自建/内网 OIDC | 内网部署 auth broker（新服务），复用现有 `GROK_AUTH_*` genericOAuth 路径 | 新增一个内网服务 + broker 侧 client 注册 | 新增基础设施立项（超出 ikb-app 范围） |

**推荐**：B（最小授权面：一个开关 + 一张 auth 迁移 + 明确负例清单；复用已有
better-auth 会话与迁移基建）；若内网统一账号体系是远期诉求则 B 先行、C 后议。

## 3. 若拍板 B 的执行清单（供授权后推进）

1. 授权确认（书面/对话记录）+ 变更范围圈定：`email-password.ts` 开关、登录 UI、
   `IKB_APP_BASE` 部署 env 增加 `DATABASE_URL`（ikb-pg 15432，值不经仓库）。
2. 本地先行：dev 环境接临时 DATABASE_URL 复现 0001_auth 迁移与会话流 → 负例三件
   （未登录 401 / 错密码 / 受权越界）→ 再动 152。
3. 152：构建 + 部署同 §20.11 流程；迁移经服务端一次性应用（`_migrations` 表记录），
   执行前后对 15432 表清单测前后差分（期望 +N 张 better-auth 表，9 张既有表不动）。
4. 浏览器真机复验三页 + 权限页/审计页行为与 hero 断言；回滚锚点 = auth-off 构建包
   保留在 `/data/ikb/app/ikb-app.bak`（当前 .output 保留即可回切）。

## 5. 决策记录（2026-11-30 业主确认）

**拍板：B（email/password + ikb-pg + 受控迁移）**——业主于 2026-11-30 决策对话中
确认采纳推荐项。授权范围与执行约束：

- 改动面限定：`email-password.ts` 开关、登录/注册 UI、部署 env 增加
  `DATABASE_URL`（值只进服务端文件，不经仓库/网络/文档）；
- 迁移面限定：仅 better-auth 新表（`_migrations` 记录），**既有 9 张血缘/审计表
  只读不动**；
- 顺序：本地先行复现迁移+会话流 → 负例三件（未登录 401 / 错密码 / 会话越界）
  → 152 部署 → 浏览器真机复验 → 回滚锚点保留 auth-off 构建包；
- 同批拍板（均采纳推荐项）：dense/hybrid 缓存暂不刷新（差 2 chunk，维护窗口
  顺带做）、深度瘦身保持现状（原型 zip 与 v1.0 参照图留在树内）、PR 于推送成功
  后即启动（前置=relay 推完成，远端 HEAD 与本地对齐）。

**同级决策：SSH 密钥化（同日执行完毕，独立工作线）**——业主确认"改密钥登录后
禁密码"。已落地：专用 ed25519（`opencode-ikb152-20261130`，无口令——内网自动化
用，私钥仅存本机 `~/.ssh/ikb152_ed25519`）+ sshd drop-in
`/etc/ssh/sshd_config.d/00-ikb-disable-password.conf`（PasswordAuthentication no，
前缀优先级压过 50-cloud-init yes，`sshd -T` 实测生效）。密码登录已被拒
（`Permission denied (publickey)`）；**回滚锚点 = 删 drop-in 文件 + restart ssh**
（主配置备份 `/etc/ssh/sshd_config.bak-ikbkey-20261130` 未动）。注意：账户密码
仍是 152 本机 sudo 凭据（relay 脚本、远端 sudo 流程不受影响），密码轮换作为 sudo
口令另议。

## 6. 后续执行日志（B 方案启动后追加）

（待填：本地先行迁移复现、负例三件、152 部署、复验与回滚记录）
