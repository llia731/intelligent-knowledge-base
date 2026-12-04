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
  **决策2 当日晚改为执行**（业主直接指示"完成 dense/hybrid 缓存刷新"）：
  已完成——2 台账增量回填 4071→4073 + 8900 单实例启用 `IKB_DENSE_AUTO_REBUILD=1`，
  真检索 5 例验证通过；实录见 `rag-pipeline-m3-m5-stage.md` §20.15 与
  本备忘 §6 同日条目。

**同级决策：SSH 密钥化（同日执行完毕，独立工作线）**——业主确认"改密钥登录后
禁密码"。已落地：专用 ed25519（`opencode-ikb152-20261130`，无口令——内网自动化
用，私钥仅存本机 `~/.ssh/ikb152_ed25519`）+ sshd drop-in
`/etc/ssh/sshd_config.d/00-ikb-disable-password.conf`（PasswordAuthentication no，
前缀优先级压过 50-cloud-init yes，`sshd -T` 实测生效）。密码登录已被拒
（`Permission denied (publickey)`）；**回滚锚点 = 删 drop-in 文件 + restart ssh**
（主配置备份 `/etc/ssh/sshd_config.bak-ikbkey-20261130` 未动）。注意：账户密码
仍是 152 本机 sudo 凭据（relay 脚本、远端 sudo 流程不受影响），密码轮换作为 sudo
口令另议。

**局部撤回（2026-11-30 当日，业主指示）：SSH 禁密码半边回滚**——152 为多人共用
机器，全局 `PasswordAuthentication no` 会挡住其他用户的密码登录。已删除该 drop-in
并重启 sshd，生效配置恢复 `passwordauthentication yes`（实测：pubkey-only 探测
不再当场 `publickey` 拒绝、进入密码提示等待）。**保留**：专用密钥仍在
authorized_keys（对其他用户无影响的加性变更），自动化会话继续走密钥；sudo 口令
未动。今后如需收口 SSH 认证，须先与 152 其他用户确认（建议仅对高权限账户禁密码），
不在单方授权范围内。

## 6. 后续执行日志（B 方案启动后追加）

### 2026-11-30 B 模式本地先行（本地 dev 真机完成）

**落地内容**（与 §3 执行清单对应，当前 commit 为准）：

1. `migrations/0001_auth.sql`：better-auth schema 顶层副本（从
   `migrations/auth/0001_auth.sql` 字节级复刻，sha256 前12位 `A0AB30D42414`）——
   `src/lib/db` 的 PGLite dev bootstrap 与 `scripts/migrate.mjs` 均只扫
   `migrations/` 顶层，复制上来才会被应用；`auth/` 子目录约定保持不变。
2. `src/lib/auth/email-password.ts`：`emailAndPasswordEnabled = true`（唯一
   frozen 开关翻转；`server.ts` 冻结预接线未动一行）。
3. `src/routes/api/auth/$.ts`：better-auth 同源挂载
   （`createFileRoute("/api/auth/$")` server handlers → `auth.handler(request)`，
   纯 server route，客户端树自动剪除）。
4. `src/routes/login.tsx`：email/password 登录/注册双模式页（在 `_app` 壳之外；
   不渲染任何联邦登录按钮——共享 broker 在部署网不可达，不做会失败的假承诺）。
5. `src/routes/_app.tsx`：`<SignInGate fallback={<RedirectToSignIn />}>` 包裹
   `<Outlet />`（会话 pending 时不渲染，防未登录闪屏；auth-off 时行为不变，由
   `gates.tsx` 内 DEV_USER 分支保证）。
6. `scripts/migration-plan.test.mjs`：auth schema 断言由"翻转前在 glob 目录之外"
   更新为"翻转后在顶层生效"（配对的 byte-identity 测试自动转为生效校验）；
   其余断言一律未降。

**本次必须有的一处兼容修复（`$.ts` 内，非 better-auth 问题）**：Node 传输层
（Vite 8 dev server + SRVX `writeHead` 扁平数组）在底层 `ServerResponse` 已有
同名头时会把重复 `Set-Cookie` 以"后写覆盖"合并——实测登出响应只留下最后一个
`session_data` cookie，`session_token` 被吞造成会话不可用（最小复现：路由返回
两个 set-cookie 的 Response，HTTP 只出去一个）。修复 = 多 cookie 响应改走
raw node response `setHeader('set-cookie', [...])`（数组值按 RFC 逐条保留），
再把返回的 Response 壳剥掉 `Set-Cookie` 以防下游 writeHead 覆盖；单 cookie 响应
与无 raw node 通道的运行时原样透传。该 shim 写在 `/api/auth` 挂载点内，不触碰
`server.ts` 冻结配置与 cookieCache 设计（后续 152 构建包若 nitro 传输层同样受损，
此 shim 不破坏其正确性）。

**验证（真实浏览器，playwright + 本机 Chrome，脚本 `artifacts/m12-auth-e2e.mjs`
+ `m12-auth-debug.mjs`，gitignored 任务产物区）**：

- 未登录访问 `/` 与清 cookie 后再访 `/` → 守卫跳 `/login`（负例1：未登录守卫）；
- `/login` 含 email/密码/（注册时）确认字段；无联邦 provider 承诺文案；
- 注册 → 落地工作区 → `get-session` 返回本人（email 匹配）；同源会话真实；
- 错密码 → `[role=alert]` 显示 Better Auth 原话 `Invalid email or password`，
  不落任何受权页面，`get-session` 保持 null（负例2：错密码明面失败）；
- 正确密码重登 → 落地工作区，session email 匹配（会话越界负例3的读侧同源验证
  由 `verify.server.ts` fail-closed 链承担，152 部署轮再做服务端侧 401 实测）；
- 登出 → 200、`session_token`+`session_data` 双 cookie 全清、`get-session` null
  （要求 POST 携带 JSON body，415 为协议要求而非缺陷）；
  截图 `artifacts/auth-e2e-signedin-home.png`（同区）。

**回归基线（本轮环境实测）**：`tsc --noEmit` 通过；`node --test scripts/**`
198 中 196 过，2 个失败均为**环境限制**（Windows 无符号链接权限 EPERM，与
sign-out-plan / with-app-env 的 symlink 用例，Linux 侧基线通过、非本轮引入）；
TS 内嵌测试腿依赖 Node ≥22.12 的 `--experimental-strip-types`，本机 Node 20.16
无法执行（既知限制，靠 typecheck + 浏览器 E2E 覆盖，不降断言）。152 侧（Linux）
跑完整测试时 2 个 symlink 用例应通过。

**152 部署面预告（下一轮）**：`DATABASE_URL` 进服务端 envFile；`migrations/`
顶层 applier 应用 `0001_auth`（basename 去重语义，已应用不重复跑）；前后
`\dt` 表清单差分必须恰好多出 better-auth 各表、既有 9 张表不动；auth-off 构建
包保留为回滚锚点；`Vertical-specific` 无改动。

### 2026-11-30（同日续）演示 RBAC 与真实账号打通（业主授权"请求完成打通"）

**方式（诚实边界保持）**：演示角色/权限矩阵/审计 actor仍是**本地演示数据**
（未接入认证系统、无服务端权限表——不伪造权限判定）。打通=按真实账号**分槽**：

- store 新增 `activeUserKey`/`accessRolesByUser`（persisted）；
  `bindRealUser(userKey, name)` 把登录用户绑定到自己的槽位；`DemoRoleBridge`
  （挂 `_app` SignInGate 内）在 store 水合（hydration）完成后绑定；
- 真实新账号默认演示角色=`普通用户`（auth-off 的 dev-user 保持`系统管理员`，
  演示实例与既有页面 E2E 行为零变化）；切换视角只写本人槽位，回访即恢复；
- 打通可观测点：侧栏头像/审计日志 actor 用真实账号名；个人中心"演示角色"
  控件语义更新并如实标注"按当前登录账号独立保存、不影响其他账号、未联动
  认证系统"。

**浏览器真机验证（`artifacts/m12-auth-e2e.mjs` 扩至 16 检查，全绿）**：新账号
默认`普通用户`、侧栏头像字母来自真实账号名、切换`内容审核员`仅本账号生效、
第二账号独立为默认槽、首账号回访恢复已选视角。

### 2026-12-01 B 模式容器化部署上 152（业主指示"尽量在 Docker 里用"）

**形态**：152 Docker（29.6.1，机器既有惯例）内单容器 `ikb-app-b:20261201.2`
——容器 sshd :2289（专用密钥 ikb152_docker_ed25519 → `ikb152-ikbapp`，key-only）
+ ikb-app :8891（绑 127.0.0.1，访问走 ssh 隧道）；`--network host` 直达在役
ragcore 8900/ikb-pg 15432；无 privileged，2g/2CPU，`unless-stopped`。在役
8890 auth-off 演示实例原样保留为回滚锚点。

**口径**：构建=vite 直调 + `NITRO_PRESET=node-server`（合规路径，绕过
`npm run build` 连跑迁移；auth-on 内联），宿主机零 repo 散落（build context
`/data/ikb/app/ikb-app-ctc` 是唯一宿主工作面）；受控迁移容器内
`migrate.mjs` 单独执行——ikb-pg **9 张血缘表 → 14 表**（恰尔多出 better-auth
四表 + `_migrations` 记账），幂等复验 `up to date`；env 装配器从在役
`ikb_app.env` 派生容器 env（**显式剔除 `VITE_AUTH_ENABLED`**——运行时实读
开关，绝不能继承在役的 `false`；`BETTER_AUTH_SECRET` 幂等随机生成）。

**验收**：真实浏览器 16 检查全 PASS（经 ssh 隧道，含负例三件与 RBAC 分槽
五件）；post-E2E ikb-pg `user/session/account=2/2/2` 行计数实证；容器重启
自愈复验；在役 ragcore@8900/8901、8890 持续 active。完整运维文档=
`docs/architecture/ikb-app-b-container-152.md`（形态/构建/env/验收/诚实
边界/速查/事故与教训/指纹索引）。

**诚实边界**：`__Host-` cookie 要求安全上下文——LAN http 直连 8891 拿不下
登录 cookie，真实访问路径=ssh 隧道（后续正式共享须 TLS 升格，如实记录）；
容器隔离范围与残留面（文件系统事故半径等）见该文档 §6 对照表。

### 2026-11-30（同日晚）dense/hybrid 缓存刷新执行（决策2 由业主指示改为执行）

在役 152 维护窗口完成：serving dense 缓存 4071→4073（2 台账增量回填，
复用在役 `chunk_document`/`EmbeddingClient` 同版链路，四道 fail-closed
门槛 + tmp/os.replace 原子落盘），`ragcore@8900` 重启后 dense 腿 4073 全序
装载；`ikb-pilot.conf` 单实例启用 `IKB_DENSE_AUTO_REBUILD=1`（8901 未开，
无锁单写者红线合规）；真机真检索 5 例 PASS（dense/hybrid 见增量 rank=1，
bm25/基线对照无退化）。产物 `M-DSRF-20261130T.json`（sha16
`8B6E81D8320BD8B1`）回收 `artifacts/eval/` 登记索引 §4。**运维事故如实**：
维护途中 `/dev/null` 曾被我方脚本以 root 覆盖为普通文件（约数分钟，sftp
受影响），当日即时 `mknod` 修复并验证 `crw-rw-rw-`；详见 §20.15 事故记录。
回滚锚点=152 `dense-cache-backfill-bak-20261130T171929` +
`ikb-pilot.conf.bak-before-dense-rebuild-20261130`。

---

# 附：M11 前端接线：部署拓扑与 scope 签发决策单（2026-11-30，比选定稿）

> 合并注记（2026-12-02）：原独立文件 `m11-frontend-wiring-decision.md` 与本备忘同属 M11 决策语境，**逐字并入本档**（仅降 this 原标题为一节并加注），原文件删除。

> 决策状态：**代理决策已定稿**（业主 2026-11-30 授权"帮我进行决策与推进，可进行测试
> 与比选"）；实施开工前如业主提出异议可推翻重议，实施期间按本文档执行。

## 〇、问题定义

产品 14 页（用户端 7 + 后台 7）当前为本地演示数据（两层孤岛：前端 ↔ ikb-app ↔ rag-core
未通）。M11 要把"检索/问答/上传→检索可见"接到真实服务端，其中**安全接缝**是先决：

1. 浏览器侧凭什么讲话（认证与会话）；
2. rag-core 的 `X-Internal-Auth` 令牌与 scope HMAC 签名**留在哪一侧**；
3. 跨域与部署拓扑如何取舍。

铁律（AGENTS）：服务端密钥/令牌不进浏览器；scope 签发方即信任根。

## 一、拓扑与签发方案的比选

| 维度 | 方案 A：**ikb-app 后端中介（推荐✓）** | 方案 B：rag-core 直暴露给浏览器 |
|---|---|---|
| 信任边界 | 令牌+HMAC 密钥只住 ikb-app 服务端；浏览器拿**会话 Cookie**，无任何服务密钥 | rag-core 需新增面向浏览器的令牌签发端点（成为 OAuth 类发证方），服务器密钥面扩大到检索服务 |
| rag-core 改动 | **零**（契约不变：`X-Internal-Auth` + 签名 scope 由 ikb-app 注入） | 需新签发/刷新/跨域错误语义（新增安全面=新增审计面） |
| scope 语义 | 每次请求 ikb-app 依**会话权限实时签发**窄 scope（kb_ids/sensitivity/排除表），撤销即时生效（短过期） | 浏览器持长效凭证，撤销延迟 |
| 部署 | ikb-app 与 rag-core 分工已存在（M7 已验证 8900/8901 调用面），无 CORS | 必须处理 CORS+浏览器细节（预检、错误面泄漏） |
| 审计 | ikb-app 侧可完整记录"哪个用户→哪个 scope→哪次查询"（对接 PG 审计面的天然挂点） | rag-core 裸记请求，用户身份需另行透传 |
| 失败模式 | ikb-app 不可用=整页不可用（与现状一致） | 检索服务暴露面扩大（DoS 面/错误信息面） |

**定论：选 A**。理由浓缩：它复用已验收的信任模型（M0 令牌 + M4/M5/M7 实机调用链），
零 rag-core 改动、零新安全面；方案 B 违背"最小暴露"且需要新的签发协议设计，收益只有
"省一层代理"，在 14 页产品内网场景毫无必要。

排除项（不做）：直连 ES/直接读快照等"第三方案"——绕过授权过滤与 revise 校验，直接
违反受权先于检索的红线，不进入比选。

## 二、方案 A 落地形态（实施蓝图，M11 工作包级）

```
浏览器(14页) ──会话Cookie──> ikb-app(FastAPI/既有) ──X-Internal-Auth+签名scope──> rag-core(8900/8901)
                                     │
                                     └─ 会话→scope 签发器（新模块）：
                                        依用户会话权限实时构窄 scope（kb/敏感级/排除表）
                                        expiration_minutes≤15，签发即记审计
```

- ikb-app 新增服务端代理端点：页面每类语义一个（检索/问答/上传+状态查询），请求体
  与 rag-core 契约对齐，**scope 由服务端生成**——浏览器永远只传业务参数+会话；
- 上传→检索闭环走到 rag-core `mode=commit`（试点 8901 已具备开关，见 §20.7/§20.8）；
- 错误面转换：rag-core 401/403/409/503 在 ikb-app 侧翻译为页面可展示语义（fail-closed
  不降级，如 409 修订过期→提示刷新重试）；
- 会话层现状如实：ikb-app 目前演示会话，真实账号体系接入属于 M11 之后议题（本决策单
  只定接缝，不虚构账号系统）。

## 三、相关的在役决策（已由代理拍板，见阶段记录 §20.8）

- 遥测双开（8900/8901）；commit+台账试点开在 **8901**（写试点与证据链路实例同位，
  8900 保持 llm 服务纯读）；dense 重建暂缓（竞态实证：共享缓存双写者结构不相容）。

## 四、实施顺序（下一步工作包）

1. ikb-app scope 签发器 + 三代理端点（先 401/403 负例全集，同 M7 纪律）；
2. 用户端 3 页接真实检索/问答（检索页、问答页、上传页）→ 后台 4 页接血缘/任务查询；
3. 全链路真实浏览器验证 + 遥测回查（在线数据仍不作质量声称）。
