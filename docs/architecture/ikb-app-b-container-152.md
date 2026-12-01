# ikb-app B 模式容器化部署（152，2026-12-01）

业主指示：项目操作尽量进容器、直连容器内 ssh 服务，避免影响 152 上其他用户
与项目环境（152 为多人共用机器）。本文记录首个容器化部署的完整口径，作为
后续运维与重建的事实来源。

## 1. 形态

```
              操作者 PC / 代理
                  │ ssh（专用密钥 ikb152_docker_ed25519 → 新配置项 ikb152-ikbapp）
                  ▼ :2289 容器 sshd（key-only、无密码、禁 root）
┌─ 152 宿主 Docker ─────────────────────────────────┐
│  容器 ikb-app-b （image ikb-app-b:20261201.2）      │
│    sshd :2289（宿主 LAN 可达，仅密钥）              │
│    ikb-app :8891（NODE 进程绑 127.0.0.1——宿主 LAN  │
│    不可直连，访问一律经 ssh 隧道）                  │
│    user ikb (1001)；no privileged；2g 内存/2 CPU   │
│    restart=unless-stopped；--network host          │
└────────────┬───────────────────────────────────┘
             │ 127.0.0.1 直连（host network）
   ragcore:8900/8901 · ES:19200 · ikb-pg:15432 · ikb-app:8890(auth-off)
   （全部在役资产原样；8890 演示实例=回滚锚点，未动）
```

- **host network 取舍**：ragcore/ikb-pg 全在宿主环回上；host network 让容器
  内 `RAG_CORE_BASE_URL=http://127.0.0.1:8900`、`DATABASE_URL=…15432` 与
  在役 8890 同口径直连，无任何桥接/端口翻译层。边界代价=容器内进程与宿主
  共享网络命名空间（见 §6 隔离边界）。
- 8891 绑 127.0.0.1：对其他租户最小暴露面；多用户真实访问走 TLS 入口（§4c）。
- 8891 的 `__Host-` cookie 要求安全上下文——LAN http 直连拿不下登录 cookie。

### 4a. ikb-pg 备份底线（2026-12-01 当日追加，业主拍板"先备份后权限"）
ikb-pg 已含真实账号数据（better-auth 4 表 + 9 张 `ikb_*` 血缘表），补齐首个
备份防线：

- systemd `ikb-pg-backup.timer`：每日 04:20 + 随机延迟至 10min、
  `Persistent=true`（错过的 run 重启后补跑）。宿主只新增一个 root oneshot
  单元 + timer；执行体是 `/data/ikb/maintenance/ikb-pg-backup.sh`，
  **宿主触面仍是 `docker exec` 级**（pg_dump 在 ikb-pg 容器内跑出国流）。
- 口径：`pg_dump -Fc` 全库 custom 格式 → `/data/ikb/backups/ikb-pg/`
  （root:700），保留最近 **14** 份；凭据走 root:600 env 文件 source，
  日志/manifest 零明文密码。
- **诚实验证**：每份备份落盘即刻跑 `pg_restore --list`（容器内 stdin），
  必须出现全部表对象才算成功——首份备份 2.3MB、28 表对象条目（14 表×
  建表+数据）verify OK；manifest.sha256 逐份记账（首份物存证
  `b0623fcf865a79aa…`）。
- **诚实边界**：单机备份（同盘另一目录），防误删/防损坏，不防整盘灾难；
  异机备份与 ES/dense 缓存备份未含（ES 索引可由源文档重建，dense 缓存
  亦可重算——重建成本已记录，无需等同备份）。备份失败留给 owner 主动
  查 journal（尚未接告警通道，152 无内网 SMTP）。

### 4b. 真权限系统核心上线（migrations/0002，2026-12-01 业主授权实施）

业主三项拍板：首个 system_admin=业主注册邮箱（锚定待业主注册后执行）、
粒度=**按角色授权知识库**、先备份（§4a）后权限。已上线（镜像
`ikb-app-b:20261201.5`）：

- **迁移**：`migrations/0002_rbac.sql`（只建结构+角色目录三行：system_admin/
  content_reviewer/civilian_user）——`_migrations` 台账 `0001+0002`，
  `\dt` 14→18（恰尔多出 ikb_role/ikb_user_role/ikb_kb_registry/ikb_role_kb，
  9 张血缘表原封）。
- **受控初始化**（容器内 `rbac-init.mjs`，幂等）：注册在役 env 允许列表 KB
  （= `kb_seed`，与 ES/dense 在役索引一致）进 `ikb_kb_registry`；为
  civilian_user/content_reviewer 各授该 KB（**行为保持快照**：今天任何
  登录用户可检索的，就是这两行授权；现在变成了显式可审计可撤销的授权行）。
  system_admin 锚定待业主把注册邮箱报来后单独执行（0 行=诚实待定状态，
  init 输出如实打印）。
- **服务端裁决**（不再有"换装系统"当真门禁用）：检索/问答/写入三处按
  `authMiddleware` 的 userId 实时读权限（20s 有界缓存）；scope 签发点
  `buildSignedScope({kbIds})` 收窄=角色授权 ∩ 部署允许列表（部署允许列表
  仍是信任边界，授权行不能反向张开它）；**零授权=拒绝**（fail-closed，
  无静默回退）；**写入语义收紧**：commit 仅 content_reviewer/system_admin
  （普通用户=检索/浏览——原型矩阵口径，诚实记录为行为变化）。
- **验证**：loader 单测 7/7（DI 缝）、client 收窄+零授权拒绝单测、mjs
  腿回到基线 196/198（2 例已知 Windows symlink 历案）、tsc/eslint 干净；
  容器内**真实检索烟雾**：容器→ragcore 8900→ES，http 200 / 3 hits /
  top-1 15.8204 / 100ms / `rev_bimgis-zhidu-2026-11_i3`（ именно 在役索引）；
  16 项浏览器 E2E 在 `.5` 镜像上回归全 PASS。
- **诚实边界**：①管理员授权操作 v1=受控 SQL（已完成首例：业主注册账号
  `liaoluoheng-shixi@schdri.com` 已于 2026-12-01 锚定为 system_admin——
  INSERT 0 1 实证、`ikb_user_role` 全表恰 1 行 system_admin、密码零过手；
  后续改授权仍走受控 SQL），管理页面是后续工作包；②`ikb_kb_registry` 的
  title 暂=kb id 占位（真实名待管理页）；③个人中心的 demo 角色切换仍是
  本地演示数据（界面已标注），真实角色由 `getMyRbac` 服务端返回、已具备
  读取接口。

### 4c. TLS 入口（ikb-tls，2026-12-01 当日追加，多用户真实访问路径）


```
浏览器 → https://10.150.150.152:9443 → [容器 ikb-tls nginx:alpine] → http://127.0.0.1:8891
```

- 容器 `ikb-tls`：`nginx:alpine`（宿主既有镜像，digest
  `nginx@sha256:fb4658584bd9…`），`--network host`，128m，`unless-stopped`；
  证书/conf 均为宿主只读挂载、零写回。
- 证书：自签名 `CN=ikb-app-b.intranet`，SAN=`IP:10.150.150.152,DNS:localhost`
  （152 无 FQDN，IP SAN 是诚实独一解）；3650 天；位于 root:600
  `/data/ikb/secrets/tls/`。**诚实边界**：自签名=浏览器一次性"不安全"提示
  （继续访问即可，连接是真 TLS）；换正式证书需域名+签发链，单独立项。
- `BETTER_AUTH_URL` 已改指 `https://10.150.150.152:9443`（`ikb_app_b.env`
  由专用改写器仅动该行、零回显；env 烘焙在容器创建时，故容器重建生效）。
  trustedOrigins 随之锁定该单一 origin——**8911 隧道 localhost 路径因此
  失效**（better-auth 对 credentialed POST 校验 Origin，这是预期收紧）。
- 端口面：`9443=0.0.0.0`（多用户入口）、`8891` 仍 `127.0.0.1`（只有反代能
  触达）、`2289=0.0.0.0`（专用密钥 sshd）。
- **验收**：真实 Chromium E2E 16 检查经 `https://10.150.150.152:9443` 全
  PASS（负例三件+RBAC 分槽五件含在内）；post-E2E ikb-pg `user=4/session=4`
  真实行计数；`/api/auth/*` 同源会话经反代回来正常。E2E 脚本新增
  `IKB_INSECURE_TLS=1` 开关（仅跳过自签名证书提醒页，不弱化任何检查断言）。

## 2. 构建（宿主机零 repo 残留）

- relay bundle（sha16 `45E90A573CE8C28A`，`ac01e3c..4173c21` 共 5 commits）
  上箱收件至 `~/ikb-transfer/git-relay/repo`（`relay/m11a` 快进）。
- 构建**不经 152 npm registry**：合规本地构建产物直供——
  `NITRO_PRESET=node-server node node_modules/vite/bin/vite.js build`
  （vite 直调，绕过 `npm run build` 尾部连跑的 db:migrate；`VITE_AUTH_ENABLED`
  未设 → auth-on 内联）。产物 sha16 `7F68DC096056D7A2`
  （ikb-app-authb-build-20261201.tar.gz）。
- build context：`/data/ikb/app/ikb-app-ctc`（Dockerfile + 构建包 +
  mig-scripts + migrations + 最小 pg 树 node_modules[14 包] + sshd conf +
  authorized_keys）；整包 sha16 `C756F80B71F7392C`。
- 镜像 `ikb-app-b:20261201.2/.3`（base：`docker.xuanyuan.run/library/node:24-bookworm-slim`
  ——镜像源实测可达；apt 装 openssh-server；`useradd -p '*' ikb` 解锁账户
  供公钥登录；.3=同 Dockerfile 的固化重建，fresh 容器即带解锁账号）。
- entrypoint：`sshd` + `exec env PORT/HOST node server/index.mjs`；
  **迁移不在 entrypoint**——单独受控执行（§3）。

## 3. 受控迁移（验收线全过）

- 容器内：`docker exec ikb-app-b node /srv/mig/scripts/migrate.mjs`
- 前后 `\dt` 差分：9 张 `ikb_*` 血缘表 → **14 表**
  （恰好多出 better-auth `account/session/user/verification` + `_migrations`
  记账表；无任何删除）。
- 幂等复验：重跑输出 `up to date`（基础键=basename 记账）。
- `_migrations` 表由此首次落地于 ikb-pg。

## 4. 运行时 env（`/data/ikb/secrets/ikb_app_b.env`，root:600）

由装配器（`assemble-env-b.py`，幂等、永不回显值）从在役 `ikb_app.env` 派生：

- **继承**：RAG_CORE_INTERNAL_TOKEN / RAG_CORE_HMAC_SECRET /
  INTERNAL_LLM_API_KEY / IKB_MODEL_BASE_URL / IKB_EMBED_MODELS /
  IKB_CHAT_* / IKB_RAG_SCOPE_KB_IDS / RAG_CORE_BASE_URL / IKB_RERANK_*
- **覆盖/新增**：`PORT=8891`、`HOST=127.0.0.1`（绑环回）、
  `DATABASE_URL`（由 ikb_pg.env 的 IKB_PG_* 拼装、密码 URL 编码）、
  `BETTER_AUTH_SECRET`（openssl 取随机 hex32，装配器幂等重启保鲜）、
  `BETTER_AUTH_URL=http://localhost:8891`
- **显式剔除**：`VITE_AUTH_ENABLED`（在役 auth-off env 对运行时开关
  `gate-identity.server.ts` 有实读——B 容器构建产物已是 auth-on，绝不能
  继承 `false`；这是 env 装配里唯一的语义性雷区）。

## 5. 验收记录（真实浏览器 + 真实服务）

- 通道：`ssh -N -L 8891:127.0.0.1:8891 ikb152-ikbapp`（专用容器通道）。
- E2E：`artifacts/m12-auth-e2e.mjs`（`IKB_APP_BASE=http://localhost:8891`）
  **16 检查全 PASS**：SignInGate 守卫、/login 表单、无联邦假按钮、
  sign-up 落库、get-session 同源回读、负例三件（清 cookie 守卫、错密码
  诚实失败 `Invalid email or password`、登出 null）、重登、RBAC 分槽
  五件（新账号默认普通用户、头像真名、切角色仅本账号、第二账号独立、
  回访恢复）。
- 数据面：post-E2E ikb-pg `user=2 / session=2 / account=2`（真实行计数）。
- 迁移幂等 + 容器restart 自愈（GET /、GET /login、sshd 2289 全部回归）。
- 在役兄弟无扰动：ragcore@8900/8901、ikb-app.service(8890) 持续 active。

## 6. 诚实边界：容器隔离了什么、没隔离什么

| 隔离了 ✅ | 未隔离 ⚠️ |
|---|---|
| 文件系统事故半径=容器内（/dev/null 类故障不再波及宿主） | Docker daemon 与宿主内核共享（daemon 故障波及所有容器，平台固有） |
| 容器内"root"（装包/脚本）≠ 宿主 root | host network=网络命名空间共享（绑定端口宿主可见） |
| 起停/删除=宿主零残留（repo 不散落宿主） | 与在役服务的交互仍真实发生（只读调用；ikb-pg 只含已授权的 better-auth 迁移） |
| `__Host-` cookie 硬约束（Secure）；LAN http 直连拿不下 cookie | 访问路径=ssh 隧道/未来 TLS；在役 8890 的 LAN http 形态不在本轮改动范围 |

## 7. 运维速查

```
容器状态     sudo docker ps --filter name=ikb-app-b
兜底备份     systemctl list-timers | grep ikb-pg-backup；/data/ikb/backups/ikb-pg/（保最近 14 份）
             手动备份 sudo systemctl start ikb-pg-backup.service；日志 journalctl -u ikb-pg-backup -o cat
TLS 入口     sudo docker ps --filter name=ikb-tls；curl -k https://10.150.150.152:9443/login
换证书       openssl 重签 → 替换 /data/ikb/secrets/tls/ → docker restart ikb-tls
             （env 的 BETTER_AUTH_URL 若换 origin 需同步改写并重建容器）
日志常见面   sudo docker logs ikb-app-b --tail 50
重启         sudo docker restart ikb-app-b           # unless-stopped 自愈
迁移（幂等） sudo docker exec ikb-app-b node /srv/mig/scripts/migrate.mjs
表清单       docker exec -e PGPASSWORD=… ikb-pg psql… -c '\dt'
容器频道     ssh ikb152-ikbapp                        # 根目录 /srv/ikb-app, /srv/mig
重建镜像     上下文=/data/ikb/app/ikb-app-ctc → docker build -t ikb-app-b:<tag> …
回滚         docker rm -f ikb-app-b（8890 演示实例未动，说话即回原态）
             ikb-pg 的 better-auth 表回退须单独立项（无带迁移的回滚脚本，
             不在无授权下自动做）
```

## 8. 事故与教训（本轮全部当场修复）

- Dockerfile `COPY dir/` 语义坑：内容拷贝导致的 `node_modules/node_modules`
  嵌套——迁移器 `pg` 解析失败（被 fail-closed 接住，表清单零变化）。
- `Subsystem sftp` 重复定义 → sshd fatal 不起（sftp-server 已由基础镜像
  sshd_config 提供，drop-in 不得重复）。
- `useradd` 默认 shadow 锁 → sshd 拒登录（`User ikb not allowed because
  account is locked`）——`usermod -p '*'` 解锁，Dockerfile 已固化
  `useradd -p '*'`。
- sudo timestamp 在非交互 ssh 会话不可依赖 → 会话脚本一律每次供密码
  （管道式 `printf | sudo -S`），严守"每次都自含、零缓存假设"。
- 本会话纪律维持：全脚本零设备节点重定向。

## 9. 指纹索引

| 产物 | sha16 |
|---|---|
| relay bundle ac01e3c..c51c896（7 commits） | `F32152F69FCA541A` |
| authb 构建包 tar | `7F68DC096056D7A2` |
| build context 整包 | `C756F80B71F7392C` |
| 镜像 ikb-app-b:20261201.3（已由 .4/.5 替进——`.5`=现役，RBAC 版：构建包 sha16 `FF507009FA13C672`，image id `5de6fe84e075cc06`） | `fb11979aa8947d7f`（.3 层史） |
| migrations/0001_auth.sql | `A0AB30D42414`（sha12） |
| 容器 ssh 公钥指纹 | `0r4DrerGfevKCdDMQAsxUtfWur3GdX5Mo9hR+yEukTA` |
