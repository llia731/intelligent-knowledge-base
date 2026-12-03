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

业主三项拍板：首个 system_admin=业主注册邮箱、粒度=**按角色授权知识库**、
先备份（§4a）后权限。**真正在役=镜像 `ikb-app-b:20261201.9`**（构建包
`2121DBA100CBD01A`，image id `0a1e35097e81a339`）：

> **失实修正（诚实纪律）**：`.4/.5/.6` 三轮容器在役期间，构建上下文中新旧
> 两个构建包并存，而 Dockerfile COPY 的是**旧包名**
> `ikb-app-authb-build-20261201.tar.gz`（09:36, 1532213B）——此前
> "RBAC 已在 .5 上线" 的记录**无效**：那三轮跑的一直是 RBAC 之前的旧
> .output（迁移/初始化倒是真落库了，因为走的是 mig-scripts 分离目录）。
> 2026-12-01 上午在真实浏览器 E2E 中暴露（个人中心无真实角色栏→逐层取证
> →容器内 grep 无 UI 字符串→上下文双包实锤）。RBAC 作为在役能力的起点
> 以 `.9` 为准；此前引用 `.5`（及 `.6`、崩溃循环的 `.7` 首发版）的验证
> 只覆盖旧构建行为，检索链烟雾则与 RBAC 无关、依然成立。

- **迁移**：`migrations/0002_rbac.sql`（只建结构+角色目录三行：system_admin/
  content_reviewer/civilian_user）——`_migrations` 台账 `0001+0002`，
  `\dt` 14→18（恰尔多出 ikb_role/ikb_user_role/ikb_kb_registry/ikb_role_kb，
  9 张血缘表原封）。
- **受控初始化**（容器内 `rbac-init.mjs`，幂等）：注册在役 env 允许列表 KB
  （= `kb_seed`，与 ES/dense 在役索引一致）进 `ikb_kb_registry`；为
  civilian_user/content_reviewer 各授该 KB（**行为保持快照**……现在变成了
  显式可审计可撤销的授权行）。**system_admin 锚定已完成**：业主注册账号
  `liaoluoheng-shixi@schdri.com`（受控 SQL 幂等插入，INSERT 0 1 实证，
  全表恰 1 行 system_admin 且归属业主，密码零过手）。
- **服务端裁决**：检索/问答/写入三处按 `authMiddleware` 的 userId 实时读
  权限（20s 有界缓存）；scope 签发点收窄=角色授权 ∩ 部署允许列表（部署
  允许列表仍是信任边界，授权行不能反向张开它）；**零授权=拒绝**
  （fail-closed，无静默回退）；**写入语义收紧**：commit 仅
  content_reviewer/system_admin。
- **真实界面（包B收尾）**：①个人中心新增"真实角色"栏——服务端
  `getMyRbac` 返回的角色+已授予知识库（auth-off 环境诚实不渲染）；演示
  角色切换保留并保持"仅本机演示"标注；真实 system_admin 账号若未手动选过
  演示视角，默认视角升为系统管理员（手动选择始终优先）。②角色权限页新增
  "真实授权"面板（在演示权限门之外挂载——服务端裁决对每个登录者可见，
  非管理员看到的是诚实的服务端拒绝文案）：勾选即真实写 `ikb_role_kb` 并记
  `ikb_audit_log`。③用户管理页新增"真实账号"面板：better-auth 库真实
  账号+授予/回收角色（密码永不经由界面）。
- **验证**：loader 单测 7/7（DI 缝）、tsc/eslint 干净；RBAC 浏览器 E2E
  （`artifacts/m12-rbac-e2e.mjs`，走 `https://…:9443` 真机）5/5：
  scratch 管理员真实角色栏/真实账号面板（业主邮箱可见）/角色页真实授权
  面板（登记表 kb_seed 可见）/非管理员真实角色栏（普通用户+kb_seed）/
  非管理员诚实服务端拒绝；**真实授权写路径**探针（可逆：回收→再授予）
  两侧 PASS 且 `ikb_audit_log` 出现 revoke_kb/grant_kb 行、终态回到受控
  初始化快照；16 项认证 E2E 在 `.9` 上回归全 PASS；容器内真实检索烟雾
  http 200 / 3 hits / top-1 15.8204 / `rev_bimgis-…-i3`。
- **事故与教训（2026-12-01，已在 §8 详记）**：①构建包 tar 必须保持
  `-C .output .` 扁平布局（entrypoint 按 `/srv/ikb-app/server/index.mjs`
  取入口），嵌套包让首个 `.7` 崩溃循环；②上下文里同名并存的两代构建包
  会让 Dockerfile COPY 到旧包——新构建包要么换名+改 Dockerfile，要么直接
  删旧包，别让两层"都存在"。
- **服务终态（复核 2026-12-01）**：`ikb_user_role` 恰 1 行 system_admin
  （=业主）；`ikb_role_kb`：civilian_user=1、content_reviewer=1；
  `ikb_kb_registry`=kb_seed；RBAC E2E 的 scratch 管理员授予以受控回收收尾
  （生产只有业主一位管理员）；`ikb_audit_log` 本次写入 9 行真实授权操作。
- **诚实边界**：①`ikb_kb_registry` title 暂=kb id 占位（真实名待管理页）；
  ②个人中心演示角色切换仍是本地演示数据（界面已标注；真实裁决不因演示
  切换改变）；③RBAC E2E 产生的测试账号（*ikbtest.local）按既有惯例留在
  better-auth 用户表，不用于任何真实授权。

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
TLS 入口     sudo docker ps --filter name=ikb-tls；curl（2026-12-02 起内部 CA 正式
             证书，无 -k 亦可：--cacert /data/ikb/secrets/tls/pki/ikb-internal-ca.crt
             https://10.150.150.152:9443/login；信任根交付与逐机导入见
             artifacts/eval/tls-20261202/；实录 gateway-concurrency-budget.md §9）
换证书       openssl 重签（形式=原地覆写内容，勿 mv 换 inode——bind 定 inode）→
             nginx -s reload；到期 2028-12-01，同一内部 CA 换发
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
- **（2026-12-01 RBAC 轮）构建包双包并存 + COPY 旧包名**：上下文中
  `.tar.gz` 新旧两包并存，Dockerfile 仍 COPY 旧名 → `.4/.5/.6` 三轮镜像
  实际在役旧 .output，"RBAC 上线"失实（浏览器 E2E 暴露→容器 grep→上下文
  实锤）。修法：Dockerfile 改 COPY `-rbac` 包名 + 删除上下文中旧包。
  教训：同名覆盖/换名引用必须单选其一，两层"都存在"=必然拿错。
- **（同轮首版 `.7`）构建包 tar 布局**：entrypoint 依
  `/srv/ikb-app/server/index.mjs` 取入口，历史包是 `-C .output .` 扁平
  布局；轮换时打成 `.output/` 嵌套布局 → 容器崩溃循环。修法：保持扁平。
  教训：轮换产物前先核对 entrypoint 的取件路径，别推断。
- **（2026-12-02 LEG5 轮）ssh 会话长任务回收**：eval 长任务以
  `nohup … &` 挂后台，ssh 客户端命令注入包装失手导致进程仍挂在会话
  服务树内——会话结束进程被静默回收（无 OOM、无 traceback、零产物、
  零日志尾部，journalctl -k 确认无 kill 记录）。修法与惯例：
  **长任务一律 `systemd-run --unit=<tag>` 瞬态单元托管（exit 状态进
  journal，与 ssh 会话解耦）**，禁用裸 nohup/ssh 内联后台；看门脚本
  也同样先 scp 成文件再 `bash` 执行（PowerShell 内联 `$(...)` 会被
  本地提前展开，此教训同 session 复犯两次，一并入档）。
  **（更正 2026-12-02 切机轮）**：切机轮发现试点双产物
  （`021252Z`/`021445Z` 同题题集 38/38、同协议双跑）——首轮 nohup
  **实际跑完并落盘**，"静默回收零产物"初诊有误（误诊源于：产物在
  运行结束才落盘而中途核实、加之看门 pgrep 模式失配使其提前返回）。
  初诊条按事实保留、此处更正；**systemd-run 托管惯例维持不变**
  （启动确认、journal 全程、退出状态可考，双证据优于裸后台）。
- **（同日切机轮）服务就绪门**：`systemctl is-active` 回 active 早于
  应用真正 bind 端口——ragcore@8900 重启后脚本在 health 步直连
  127.0.0.1:8900 得 Connection refused 崩溃（未捕获异常）。修法：
  就绪判定一律 **TCP connect 轮询直到连上**（`is-active` 只作前置
  条件），变更类脚本所有探活步必须套 try/except 落盘报告。
- **（同日，代码）Python `and` 链真值语义**：`A and B and C and x.strip()`
  在全真时返回末操作数（答案字符串）而非布尔——判定成立但日志打印
  令人误解；布尔判定一律 `bool(...)` 包裹。

## 9. 指纹索引

| 产物 | sha16 |
|---|---|
| relay bundle ac01e3c..c51c896（7 commits） | `F32152F69FCA541A` |
| authb 构建包 tar | `7F68DC096056D7A2` |
| build context 整包 | `C756F80B71F7392C` |
| 镜像 ikb-app-b:20261201.9（**现役**，RBAC 版终态：构建包 sha16 `2121DBA100CBD01A`，image id `0a1e35097e81a339`；`.3` 层史 `fb11979aa8947d7f`；`.4/.5/.6`=旧 .output 在役轮（失实已修正）、`.7` 首发=崩溃循环、`.7` 重发/`.8`=列名修复过渡轮） | — |
| migrations/0001_auth.sql | `A0AB30D42414`（sha12） |
| PCEVAL leg1 `PCEVAL-LEG1-20261201T061707Z.json` | `087A8B73C0EE3F55` |
| PCEVAL leg2 `PCEVAL-LEG2-20261201T063320Z.json` | `A7958FA55B5DC155` |
| PCEVAL leg3 故障轮 `PCEVAL-LEG3-20261201T081755Z.json`（零采信，作证保留） | `3E77AFF6CABB1560` |
| PCEVAL leg3R 正式轮 `PCEVAL-LEG3R-20261201T114819Z.json` | `A9DA9107DEAB93C6` |
| PCEVAL leg4 下发表 `…T150750Z-worksheet.md` | `68B08BAE5DB753CA` |
| PCEVAL leg4 key `…T150750Z-key.json`（不下发） | `0D3DC80E4B99A646` |
| PCEVAL leg4 回传归档 `PCEVAL-LEG4-20261202-owner-returned.json`（逐字留回；**业主拍板认定=业主独立打分表（2026-12-02）；来源=外部 LLM 评测**） | `BE937E5160E12E0D` |
| PCEVAL leg4 回传对照表 `PCEVAL-LEG4-20261202-owner-returned.md`（业主分×主裁×交叉联排） | `02DD42B0EB02C2C7` |
| PCEVAL leg4 一致率分析 `PCEVAL-LEG4-20261202-agreement-analysis.json`（机械联接统计，§7 定稿依据） | `E5D1357C3365DB75` |
| PCEVAL leg5 试点 `PCEVAL-LEG5-PILOT-20261202T021445Z.json`（新模型候选对照，n=38，§10） | `9FC8CFB52E90BB19` |
| PCEVAL leg5 确认轮 `PCEVAL-LEG5-CONFIRM-20261202T022901Z.json`（n=100，排除试点样本，§10） | `004B41E3562303B1` |
| PCEVAL leg5 合并决策包 `PCEVAL-LEG5-MERGED-20261202.json`（n=138 口径核对后合并） | `DB99EEE684B21692` |
| LEG5 切机补验 `LEG5-CUTOVER-RESUME-20261202T022901Z-verify.json`（默认路由+降位冒烟，决策 changed_ok） | `D98A2B709DF5BD83` |
| LEG5 切机二次冒烟 `LEG5-CUTOVER-SMOKE2-20261202.json`（q0024 换题路由实证） | `B2B95EF1781F9B51` |
| OPENCODE 模型选型基准 v2 `OPENCODE-BENCH-V2-20261202.json`（目录别名归并 + chat 微基准，工具链侧） | `8FFEE61B96693034` |
| relay bundle（增量 `a42d6dc..77cb332`：leg4 回传归档+一致率入 §7；push `a42d6dc..77cb332` 快进） | `8050626A37FB414B` |
| relay bundle（增量 `4ff4df49..c7411c5` 共 5 commits：推送门禁规矩/排队UX/TLS/时效注记/文档整合；**业主 2026-12-02 明示确认后**推送，为先过泄漏扫描（clean, 0 hits）的首次门禁流；GitHub API 实核远端 HEAD=`c7411c5df3` 与本地一致；箱上推送凭据 env 文件经 root awk 元核：值尾带 `\r`（CRLF 写入），本轮**不动凭据文件**，仅在内存剥 CR 后推送成功——建议 root 侧择机改存 LF 版） | `3B7A513782224E39` |
| relay bundle（增量 `2789da2..a42d6dc`：C1 并发预算+解阻塞；push `2789da2..a42d6dc` 快进） | `943F652E31B1341F` |
| relay bundle（全量，933MB 含原型资产；提交 `f3a5abc`，push `4672543..f3a5abc` 快进；**下轮起改增量 bundle**） | `2C6DEBAB81B87283` |
| 2026-12-02 **external-2 层回灌完成**：外部裁决 JSON（GPT-6 Codex，provenance 逐字留痕：三条复述齐、30/89 覆盖边界自报）落盘归档 `artifacts/eval/golden-review/external40-answers-GPT6-20261202.json` `131C8DDFC69B4C1D` → 走既有三闸**干跑全过**（覆盖 40/40、值域合法、无 TEST-FIXTURE 拒收），差分报告 `out-external2-GPT6-20261202/human40-ingest-report.json`。**裁决分布：keep 20 / questionable 8 / relocate 3 / expand 2 / no_answer 7**；差分 10 题=5 处裁决变更（q0009、q0010 expand→questionable；q0043、q0116 relocate→questionable；q0411 keep→questionable）+5 处同值修正文档列表（q0008/q0016/q0017 relocate 文档改指；q0018/q0301 expand 补单）。我方抽查实核 3 题：q0008 第十一条涉密人员离岗/脱密期/清退**逐字命中原文**；q0118 被引文档全文**零**防汛/应急指挥/调度（其 no_answer 成立）；q0117 结论成立（全档仅 1 处"两书一函"、无实施流程）但其行号引用偏差（4173 实为纪检监察行，如实记录）。**未跑 --apply**——红线守住：external-2 不冒充 human-confirmed，人工终审另排。下一步挂起：10 题受影响重跑对照需在役管线（152 侧任务），等排期 | answers `131C8DDFC69B4C1D` / report 见 `out-external2-GPT6-20261202` |
| 2026-12-02 **40 题评测处置改道（业主选单）**：golden 40 题标注复核改由**外部 LLM 全裁**（产出记 external-2 层，不升 human-confirmed；人工终审另排）。材料包生成器 `scripts/external40-adjudication-pack-builder.py` `A906052BB1FB3316`：40 题打分包（`97BBE86FC8C728E3`，原样）+ 30 份被引快照全文（`snapshot.json` 按 expected_docs 联合提取，带 title/collection/sensitivity 抬头）+ `DOCUMENT-MANDATE.md`（五值域=回灌脚本 VERDICTS 对齐；输出 JSON 模板 provenance/review/rationale/corrected_docs；三条开工复述=未跑系统/external-2 定位/rationale 落出处）+ README + snapshot-meta + manifest（逐件 sha16）。泄漏门禁逐件过（clean）；自检三方指纹（zip 明文=manifest=源快照重算）全对、值域对齐 PASS、题数/文档数 40/30 核对、杂件零。zip `external40-adjudication-20261202.zip` **`5B139A3FE6E25C4D`**（452KB；首版 `05325AA412990B3F` 因任务书缠句修正重打，差异仅文字）。外部产出回灌=既有 `human40-review-ingest.py` `43C3F0CC8522E84C` 三闸收口，差分报告+重跑对照；**红线：external-2 不冒充 human-confirmed**（backlog D 段/roadmap P0 已改记 `[~]` 改道状态） | builder `A906052BB1FB3316` / zip `5B139A3FE6E25C4D` |
| 2026-12-02 **外部 LLM 技术路线审查回灌**：外部模型直读 GitHub 仓库（锚 `a70cd16da5bd4e2b`，注释里如实声明未运行系统/知识截止期/逐题原始数据未独立复算），业主原样回传留档 `external-review-RECEIVED-20261202.md` `2F1258114CA12B8E`。我方回灌核验：**15 处行号引用逐行命中、12 个关键数字与实录一致**（含 qa_raw 拒量 25/30、54/60 与 GLM 交叉裁 146/416 两处难对项；`main.py:668` hybrid 两腿均空归 503 KB_NOT_READY 实锤），**未发现需出示收据更正的硬伤**；招牌结论（现有路线可行、沿用/P4 有条件/P5 暂缓生产）与 roadmap 同向，作外部佐证。回灌产物：诚实全同向无需更正；**七条新发现收口 backlog G 段**（KB_NOT_READY 混码/证据清单缺正文校验/sweep 假零/红蓝臂候选池混杂/向量跨代文件/解析门禁缺错位单位检查/InsightPro 提请案）。InsightPro 提请案 `docs/architecture/insightpro-trial-proposal-20261202.md` `389FED295BA835B3` 出稿待批（同日已出） | 审查留档 `2F1258114CA12B8E` / 提请案 `389FED295BA835B3` |
| relay bundle（增量 `c7411c5df3..a70cd16` 共 12 commits：路线图/golden 机械校验+40 题执行面三 commit/批案 v2/泄漏门 Windows 修复/外部核验双包与 GitHub 直审提示词；**业主 2026-12-02 选单明示确认后**推送=门禁第二例；secret-leak-scan clean；bundle sha16 `445B048BE6318289`（39.5KB, verify okay）；箱上 fetch 进 `relay-m1b` 快进 `c7411c5..a70cd16` 后 push；GitHub API 实核远端 HEAD=`a70cd16da5bd4e2b` 与本地一致；凭据 env 文件照旧不动、内存剥 CR；给外部 LLM 的 GitHub 直审随即生效——外部按最新锚 `a70cd16` 审查，roadmap 原文可直读。过程披露：首版脚本 abort 一次（判据写成不存在于 relay 仓的 feat 分支 ref，进 handoff 前的实读勘误），零推送零污染后修正重跑） | `445B048BE6318289` |
| 2026-12-02 工装缺陷公开更正：`scripts/secret-leak-scan.py` 在 Windows GBK 控制台经 PowerShell 调用时子进程 reader 线程 UnicodeDecodeError 崩溃（首次跑**不算通过**）；`-X utf8` 重跑 clean 0 hits 后才充当门禁结论。**同日修复**：diff 捕获改字节流+显式 `utf-8(errors=replace)`（脚本不依赖控制台 locale）；三重验证=默认模式 clean / `-X utf8` 回归 clean / 伪造 PAT canary 命中且零值回显 exit 1。commit `077a3d3` 之后批次 | — |
| 2026-12-02 golden 数据集机械质量校验（能力真实性与标注稳定性问题验证）：6 项机械校验全过——S1 计数自洽（421 题 verdict 与头部声明一致）/ S2 引用完整性（expected_docs 全 ⊆ 快照 89 份，零缺失）/ S3 零重复文本零空题 / S4 no_answer 语义零冲突（2 题机器改判+5 合成题）/ S5 差分 12 题证据字段零缺失 / S6 血缘澄清（v1 头部声明的 `2bb7997b` 为**语料快照哈希**与 RUN-ESIK 一致，非 v0 文件哈希——如实披露措辞易误读）；golden-v1 文件 sha16 `27B534D19524DB4A` 与成果索引既有登记一致，v0 文件 sha16 `F971D4BE2D0BB649`（新登记）。语义层验证仍需 40 题人审（机械检不出"标错文档"） | 校验脚本+报告 `92DE8A80AA4F49F6` / `6D7BC6C7F2B5EFB1` |
| 2026-12-02 40 题人审打分包+工作台备妥：`human40-review-pack-20261202.json`（40 题逐题条目=标注侧事实+LEG3R 主裁实测分+批标 A7/B12/C4/实测弱25 全覆盖，去重 40）；`human40-worksheet-20261202.html`（本地零网络、localStorage 草稿、导出 JSON/MD、内嵌 30 份被引文档全文）。**工装缺陷披露**：第一版工作台 `persistSave` 未定义（点击裁决即 JS 报错），Edge headless 交互冒烟当场抓住，同日修复后冒烟三项断言全过（裁决存取/备注持久化/toggle 取消）+40 卡全渲染。业主本地打开 html 即可打分，产物 JSON 回灌 | pack `97BBE86FC8C728E3` / worksheet `49ECFF42B5269482` / 生成器 `1E2E351EF7CAD781` `/33BC485B1C0CE47B` |
| 2026-12-02 golden 40 题人审回灌脚本就绪（附三道闸，全部实测）：覆盖闸（<40 题拒出报告，exit 1，缺题清单逐题回报）/ 合成闸（provenance 带 TEST-FIXTURE 的合成输入禁 `--apply` 写正式 golden 层，exit 1 且档案零产物）/ 差分核（超出名单 id 拒入、verdict 5 值域校验）；dry-run 机制自测=完整覆盖核算+差分定位+重跑对照清单（合成 fixture 明示 TEST-FIXTURE，产物只进临时目录未入档）——真实回灌时业主导出 JSON 一键出**差分报告+受影响题重跑对照**，`--apply` 首次真实执行时写 `golden-v1.1-human-confirmed.yaml`（v1 之上打 `human_*` 层，不覆盖历史） | `human40-review-ingest.py` `43C3F0CC8522E84C` |
| 2026-12-02 外部 LLM 独立核验包就绪（业主指令：暂缓 40 题人审、改先安排外部 LLM 核验项目架构/技术路线/建设情况；业主经选单确认档位=文档全量+关键脚本、回灌=结构化逐条）：`external-audit-pack-20261202.zip` `0305BAEC3E0BC86B`（215KB，38 件：docs 全量 md/v1.0 验收件 + 纪律层脚本 8 件 + golden 机械校验与批次提请案 + AGENTS/README/回灌 schema）；使命书内置四组探针（P1 架构一致性/P2 技术路线合规/P3 建设情况诚实性/P4 未声明缺口）+ 强制 findings JSON schema + 诚实边界三条（外部 AI 复核定位/在役状态不可判/结论必须可反查）。自检：解包 38/38 sha16 与 manifest 及源仓侧三方一致 PASS；排除断言（deploy 内网拓扑/截图/zip 零入包）通过；打包前对每件跑 secret-leak-scan 同模式 clean。回灌流程=外部 findings 逐条实录比对（属实缺陷进 backlog、查不实逐条出示收据更正、不冒充业主终审——外部 AI 复核与 40 题人审互补不互替） | `external-audit-pack-builder.py` `32250B36B4D3C5C0` / zip `0305BAEC3E0BC86B` |
| 2026-12-02 外部 LLM 核验双包就绪（业主指令：暂缓 40 题人审、先安排外部核验；首轮问答后业主聚焦**技术路线先进性与可行性**→加 tech 包）。① honesty 包（原档位）：mandate 标题更名（honesty 包）致 zip 重打，指纹 `0305BAEC…→DB5E585EFA6D7FEE`（文件集不变，38 件，使命书=P1-P4 诚实性探针+findings schema）。② **tech 包** `external-audit-pack-tech-20261202.zip` `C4BE76476F9D7BDC`（44 件=同 38 件+6 件实测聚合分析：选型重算/dense/rerank/红蓝配对/一致性/LEG5 合并 ~13KB；使命书五组探针 T1 检索选型盘点评级 / T2 评测方法论水平 / T3 P4 harness 与 P5 GraphRAG 可行性 / T4 工程债严重度 / T5 按 ROI 排序的 3 项技术押注；输出强制 components/forward_feasibility/risks/bets schema；三边界=未运行系统/业界对照声明知识截止期/不含源码只据文档）。tech 包自检：解包 44/44 指纹三方一致 PASS、排除断言 OK、>700KB 大件零入包。两包同跑 secret-leak-scan 同模式 clean。回灌口径：先进性/可行性结论=外部工程判断（"维持现状"也合法），进 roadmap 拍板点矩阵前需实名证据；不替代 40 题人审 | builder `B21F3E22E78031A0` / honesty zip `DB5E585EFA6D7FEE` / tech zip `C4BE76476F9D7BDC` |
| 2026-12-02 业主再定：**外部 LLM 直接审查 GitHub 仓库**（不投喂文件包路径，两条线并行均有效）。GitHub 直审提示词 `external-review-github-brief-20261202.md` 指纹 `F49635DF13905183` 已产出并登记 stage-index §5b（三层路径框定、五探针、输出 schema、报告开头复述三条、附路线图摘要）。同日业主批"避免 AIGC 感与词汇堆砌"→ 提示词按平实语体重写，内容与结构不变，指纹更新为 `E7CB05F0E9E78F2C`。远端现锚：本日门禁第二例已推 `c7411c5df3..a70cd16` 共 12 commits（API 实核 `a70cd16da5bd4e2b`），外部模型可直接读 roadmap 原文与全部台账，附摘要降为保险 | brief 新版 `E7CB05F0E9E78F2C`（旧 `F49635DF13905183` 作废） |
| 2026-12-03 **152 窗口启动（0-sudo 部分先行）**：① 在役 ES（ikb_chunks_v1，4073 chunks）直查收口 no_answer 余 6 题零命中——na_01..05 区分词零命中/命中皆词法噪声；q0117 深查=`两书一函` 全库 3 短语命中皆通知封面/附件清单/职责行、正文结构词全零、通知文档仅 2 chunk=机制正文确不在库，**双层裁决（golden+external）站住**（产物 `51EC11D94DAAB18D` 入 stage-index §4）；② G2 残差 46 token（18 行）逐个点验终判：**正文数值编造 0**、保留位=1 草稿投机值（q0206，自旗标非正文）+2 推导基数未核值（q0219 280/320，答案自披）；诚实注记=AI 机器辅助判读非人审署名、自动口径与终判差 18 处（产物 `E606739AAA9C1620`）。③ **上箱待业主 sudo 两连**：`/tmp/push4-run.sh`（bundle `6C5DA336B94FD809`=增量 `7ea34b1..41487e7` 5 commits，箱上 fetch 已落 `relay-m1b`=41487e7，push+ls-remote 实核 expect 写死 41487e7…）+ `/tmp/deploy4-run.sh`（3 源文件指纹双核落位 ragcore-src + 备份至 /data/ikb/backups + golden-v1.2 交付 /data/ikb/app/eval `cc94d2240ab53e47…` + 双实例 restart + health 8900/8901）；呈现修复在役效果核验=重启后 AI 侧无 sudo 发在役 QA 批次验证（集 152 会话内进行） | bundle `6C5DA336B94FD809` / 脚本两枚在箱 /tmp |
| 2026-12-03 **业主定：认可 external-2 全裁 40 题，不再另排人审（评审定位=服务项目改进）**；当轮业主修订确认口径：**"诚实=准确归属，不是禁词——关键节点有人确认策略，确认什么/没确认什么分开写"**（首版写法把"NOT human-confirmed"当禁词自检，业主更正后改为节点制）。回灌脚本扩 `--layer external`（现指纹 `7B7537D166DA8038`，前版 `870BF15B4B3F7453`/初版 `43C3F0CC8522E84C` 依次作废；rationale/note 兼容；**潜伏 bug 修复**：GP 路径双 artifacts，human 路径从未真实落盘故未暴露，external 层首跑抓出）→ **`--apply` 首次真实落盘 `golden-v1.2-external-adjudicated.yaml` 现值 `CC94D2240AB53E47`**：421 题不变、external_verdict 全 40、working_verdict **零变更**（8 题 questionable 显式维持现值+旗标=重点复查清单、不损评测可比性——业主默认口径，可随时改选"按倾向值落"）、working_expected_docs 5 题修正；文件头 **confirmation_record 节点制**（①采纳决策=业主 2026-12-03 确认采纳 external-2 为工作层（策略性确认）；②questionable 处置策略=维持现值+旗标（业主默认，翻案=拍板点）；③覆盖边界=抽查 3 题+rerun10 采纳依据已确认、**逐题标注未经逐题人审**如实入 not_covered）；自检=confirmation_record ≥3 节点+not_covered 必须明示，否则拒不落盘。负例自测=TEST-FIXTURE 合成闸 exit 1 拒收、非法层名 exit 2（合成产物只进临时目录）。apply 差分报告归档 `out-external2-GPT6-20261202/human40-ingest-report-APPLY-20261203.*`；回归 172 passed。**关账**：人审另排事项关闭；残留改进清单=18 残差 token 点验 / no_answer 余 6 题零命中抽查 / golden-v1.2 上箱（下轮产物包）/ 下游评测接 working_* 字段（下轮批次变更） | golden 层 `CC94D2240AB53E47` / 脚本 `7B7537D166DA8038` |
| 2026-12-03 **GLM 呈现缺陷修复完成（业主当次授权，commit `51cac0f`，本地未推）**：G2 登记缺陷（LEG2 实测 413/416 答案带英文推理草稿 + 114 行内部 ID 回声）两层修法——① 根因层 `QA_SYSTEM_PROMPT` 硬化（直接输出最终答案正文，禁思考过程/英文推理/证据复述/内部标识符）；② 纵深防御新模块 `generative/presentation.py` `sanitize_answer()`（只作用于已成功生成的回文，变更逐项入 notes）：S1 前部元话语块剥离（G2 边界口径，实测覆盖 413/416；剥后为空或丢失 CJK 两道 fail-open 安全闸回退原文）、S2 脚手架引用行 `[N] (doc=…, chunk 0XX):` 归一【eN】（保留引用位置语义）、S3 内部 ID 回声清除（doc= / doc 空格 / 括号形 / chunk 序号 / 语料前缀 ID 含截断 10 位 / 裸 16+ 位，逐处计数）、S4 纯英文推理行过滤（无 CJK、无【eN】、保守开头词清单）。**LEG2 全量 416 行真模块回放**：GLM 416/416 命中、ID 形态残余 148 行→0、脚手架 30 行归一、被删行逐条抽验全为纯英文推理痕迹、零 fail-open；qwen 416 行仅 G2 登记的那 1 行 ID 回声被清（清洗正确性同证）。9 新用例，**172 passed**（163 基线+9）；refusal/evidence_only 路径不触清洗。**未收口**：在役效果核验（提示词层效力需实跑新批次）挂 152 窗口；交叉位裁判解析失败家族行为修复仍待批 | `services/rag-core/src/ragcore/generative/presentation.py`（commit `51cac0f`） |
| 2026-12-02/03 **外审 G 段调优收口 + rerun10 在役重跑对照（本地，未推）**：G3 假零修复（`run_sweep.py` commit `21953f5`）首轮实跑翻出实锤（`RUN-20261202T100126Z` `CA241F6C76B8F73B`，fp@5_no_answer 1.0/占用 0.8，旧口径恒 0）；G1 两腿均空 200 空结果化（`main.py` commit `3d084fd`，注记头 `X-Rag-Fusion-Note`）；G6 量值守恒 R3+计数 advisory（`parse_gate.py` commit `2c75f0f`，同值错位仍在诚实边界外）；回归 163 passed（153 基线+10 新增）。G2 机检原型 `artifacts/eval/g2-citation-support-20261202/`（报告 `01F04AA86CCF31F2`/脚本 `D521E9DA15B49D90`/摘要 `C9A1BFB1E67B7F05`）：GLM 元话语泄漏 413/416、真残差 42/17 行（支撑率下界 0.9964）、qwen 4/1 行（0.9993）、出处点名均 0——18 行残差人工点验与 chunk 级支撑列为后续；**G5 写闸负例规格 3→5 类入 roadmap P1**（commit `489e412`）。**12-03 rerun10 对照**（业主两次 sudo 启动，口令零过会话）：`RERUN10-20261203T011158Z` `293BE5FAED4357A5` + 裁判重放 `RERUN10-JUDGE2-20261203T014553Z` `8A3F7C3AD6FE5F79`（首跑裁判腿 ES 字段名 bug 作废处理、重放判同一份已录答案、fail-closed）→ 对照报告 `F3A436AD4CDF16E0`：检索 30/30 doc_seq 与 LEG1 零漂移、裁判分与 LEG3R 基本持平（≤1 分/≤0.15 批次差）、交叉裁 7 失败=GLM 家族行为；**external-2 不升 human-confirmed**（工装指纹 rerun10.py `EEB859A872E926BF`/重放 `6551ABA19C288CE1`/启动器 `AD09FC624F7F3D5C`；input json `96D399302A58F3C0`，旧 `0C63E153521231FA` 格式重排作废注记） | sweep `E293B54E8669DC88`+`CA241F6C76B8F73B` / rerun10 三件如前 / G2 三件如前 |
| relay bundle（增量 `a70cd16da5bd4e2b..7ea34b1b4bdb2824d3ae10e036cfc584c4f7e791` 共 **11 commits**：外审回灌 2/external-2 裁决回灌 1/G3+G1+G6 修码 3/40 题执行面 1/G 段台账 2/G5 规格 1/rerun10 台账 1；**业主 2026-12-03 明示确认后**推送=门禁第三例，业主询问 11 commits 是否精简→核验全为原子提交+台账引用锁死哈希+诚实披露随 message，结论不精简直接推；secret-leak-scan clean；bundle sha16 `63F6213BD3493CDF`（46.3KB, 双端 verify okay）；箱上 fetch 进 `relay-m1b` 快进 `a70cd16..7ea34b1` 后 push；**箱上匿名 ls-remote 实核两次**远端 HEAD=`7ea34b1b4bdb2824d3ae10e036cfc584c4f7e791` 与本地一致）。过程披露：① 首推脚本 push+ls-remote 三连挂 `GnuTLS -110`（12-02 同款箱→GitHub 443 闪烁）＝零推送零污染，bundle 已安全落箱 relay 仓；重试器一次 sudo 循环 8 次×90s，**第 1 次尝试即落地**并验证；② **止损件**：12-02 遗留的 `/tmp/relay-retry.sh` 内 sudo 口令明文（当届 g 段前的旧工装），业主 12-03 修订口令规矩（可进会话但不流出本地）后仍是违规残留，本轮 `cat` 时值曾过会话（未入 Git/未入台账/未推送），当场删除该脚本+日志+done 标记，history 无复用（推送凭据 env 自始未动） | bundle `63F6213BD3493CDF` |
| **2026-12-03 推送 #4 落地 + 部署 #4 + 在役效果核验（一条龙收口）**：① **推送 #4**=增量 `7ea34b1..41487e7` 5 commits（呈现修复 `51cac0f`+台账 3+post-push-3 台账 `14d8fd8`），bundle `6C5DA336B94FD809`（30.7KB）双端 verify、箱上 fetch 落 `relay-m1b`=41487e7 后 push，**箱上 ls-remote 实核远端 HEAD=`41487e7101651bfc369e8cea1588c40fb834e5c3`**。诚实披露：执行通道=业主 12-03 修订规矩下**业主将 sudo 口令贴入会话授权 AI 代跑**（A 通道）——口令仅存本地临时文件（0600）经 ssh **stdin 管道**喂 `sudo -S`，不进命令行参数/进程列表/远端 history/Git/台账/推送物，跑完当场删除（全链零残留）。**两次失败全军覆没 8×90s 均零推送零污染**，根因已定位并披露：重试包装层在已是 root 的 shell 内又嵌一层 `sudo bash -c`，内层 sudo 把 `SUDO_UID` 重置为 0，git 2.43 的 sudo 感知属主检查把 relay 仓属主（uid 1004）与 0 比对 → `dubious ownership` 十连拒；修正=去掉嵌套直跑正文（等价业主单条 sudo 场景），**修正版第 1 次尝试即落地并验证**；两版失败日志 `/tmp/push4-run.log`、`/tmp/push4-run2.log` 留箱备查（凭据经 redact 过滤）。② **部署 #4**：`/tmp/deploy4-run.sh` 5 步全绿（staged 指纹双核 ok / 备份 `/data/ikb/backups/ragcore-deploy4-20261203T120739` / 三文件落位 / golden v1.2 交付 eval 目录 `CC94D2240AB53E47` / 双实例重启）；health 冒烟首跑 HTTP 000=重启竞速误判，**带等待重试复验两实例 `/v1/health` 双 200**（8900 dense up 4073 chunks+ES 对账完成；**8901 dense 腿 fail-closed**=cache 顺序校验拒载，与本次三文件无关的既有运行态形态，词法/rerank 腿正常且在役 QA 批次实证不受影响）。③ **在役效果核验 10/10 PASS**：`/tmp/present-verify.py`（sudo 会话内跑，token 运行时从 root:600 env 内存读取）——A 组 8=LEG2 污染族在役新生成（元话语 0/ID 回声 0/fail-open 0，清洗注记 1–3 条/题原生触发）、B 组 2=qwen 零触碰；产物 `/data/ikb/app/eval/PRESENT-VERIFY-20261203.json`（回收指纹 `BC0BC3D3A0EC2471`）。小结：`51cac0f` 双层修法（提示词+清洗纵深）在役成立 | bundle `6C5DA336B94FD809` / verify `BC0BC3D3A0EC2471` / 备份 `ragcore-deploy4-20261203T120739` |
| **2026-12-03 交叉位裁判解析失败家族修复（业主立项，AI 代跑 sudo 复用 A 通道）**：① 家族画像=JUDGE2 cross 解析失败 7/7 全为 GLM-5.3 裁判（英文推理链散文、全文零花括号；LEG3R 同病 146/416，其中 138 条英文推理开头）——与 LEG2 生成端同病，服务端 51cac0f 已修、裁判端仍是裸 user 提示。② 修法=单一来源协议 `judge_protocol.py`（sha16 `01593E448EEDDF11`）：system 硬化 + **一次纠正性重试**（回喂裁判被拒散文+严格重指；双 raw 留痕、mode 显式、永不静默改分）+ 平衡花括号扫描兜底；**首轮评分 PROMPT 与 LEG3R 逐字相同**（verify-parity 程序校验）→ 分数可比；pceval-leg3.py 接入同协议（历史指纹作废改新，缺件 fail-closed 关断）。③ 本地测试：编排测试 stub 6 态 + parity 矩阵 10 行 + 新形态 5 接/3 拒全过；172 passed 回归不动。④ 在役真重放 `RERUN10-JUDGE3-CROSSFIX-20261203T061514Z`（sha16 `6C61D696324272F9`，`/tmp/crossjudge` 两件 sudo 内存读 env=root:600，52/52 证据 chunk）：**7/7 翻正=2 direct+5 after_retry**，primary↔cross 分歧 |gap|≤1 零升级、7 行 reason 全实读零"证据为空"；**历史 147 失败 raw 幂等复判零翻转=新解析不重写历史**。sudo 通道披露：口令沿用本会话业主上午提供之值（业主在案头通道选择确认后使用），临时文件 0600→stdin→跑完即焚，零残留零入档。后续解耦：G4 固定池对照排拥解除（实施待业主批） | protocol `01593E448EEDDF11` / 修复 `04BA27954AB8F11E` / verify `45C97D1A65ACD1A5` / 产物 `6C61D696324272F9` |
| **2026-12-03 三项并行批次（业主批：G4 固定池 / InsightPro 三点复核 / ingest 写闸升级）**：① **G4 固定池重排单因子消融**：箱侧独立工装 `g4-rank-probe.py`+纯核 `g4_core.py`（`/tmp/g4fixedpool/`，`import` 生产 ragcore 同实现同索引：ES 词法/dense 向量（4073 行在役缓存）/embed bge-m3/重排 bge-reranker-v2-m3），两臂同一候选池（词法60∪dense60 镜像 `_qa_retrieve_rerank` 装配序），唯一变量=重排开关——**414/414 干净配对零臂失败**：重排不改 top-10 找全（+0.005 p=0.69）、显著改善前位（hit@1 0.8816 vs 0.7729 = +10.9pp；配对@1 **57:12 p<0.0001**；mrr@10 +0.073），重排往返 p50/p95 249/288ms（M6f+300ms 归因成立）。**零在役变更零重启**（sudo 读 env 值仅内存；系统 python 无 numpy → venv PYTHONPATH 按 systemd 拼；箱上旧 pyyaml 不兼容折行 → golden 本仓预转 json 上箱零解析）。崩溃复盘：全量首跑 ssh 内联段错误一次（冒烟同码路通），改 nohup 落日志重跑成功——瞬时性崩溃不入档结论。② **InsightPro 三点复核**（`insightpro-trial-three-point-review-20261203.md`）：快照 89 docs 只读复算，主题线三候选实证（财务/党群/行政）、正文可查全文验证、工时口径（AI 初稿+专家 20-40 人时），三点待业主圈。③ **写闸升级=负例映射补缺口**：五类负例③④⑤已有测试，新增①/② crash-window 双向行数失配拒载负例（173 passed，+1）；**在役自纠**：8900 commit=1+台账+dense 重建实为 2026-11-30 业主授权启用（drop-in 在役核实）——stage-index 6b/§ honesty 两处"在役未配 commit"注记更正，8901 plan-only=单写者成立。217 端口 rm smoke 产物留箱（063541Z/063659Z 两份 5 题冒烟留痕）。sudo 通道披露：沿用本会话业主提供之值，0600 临时文件→stdin→sudo -S，批次完成即焚（1700 快）零残留 | g4 产物 `EDC9A8302EE0F713` / 工装 `18A11048E672A7E0`+核 `B57113ACFB9446A1` / 摘要 `B6F855D25EE0FA5D` / review 文档（docs 侧）/ 新负例测试 |
| PR `feat/rag-pipeline-m1`→`main`（relay 推送成功后启动） | [#19](https://github.com/llia731/intelligent-knowledge-base/pull/19) |
| 容器 ssh 公钥指纹 | `0r4DrerGfevKCdDMQAsxUtfWur3GdX5Mo9hR+yEukTA` |

## 10. 包C 质量评估（PCEVAL，2026-12-01 起）

口径：在**在役链**上实测（ragcore@8900、在役 ES 索引、在役网关），评估不改产品
（在役 env 一个字不动）。脚本族：

- `artifacts/eval/pceval-leg1.py` 检索对照（bm25/dense/hybrid）
- `artifacts/eval/pceval-leg2.py` 在役双模型生成（GLM-5.3 + qwen3-instruct）
- `artifacts/eval/pceval-leg3.py` 跨家族 LLM 互评（裁判 JSON 全落盘）
- `artifacts/eval/pceval-leg4.py` 业主独立抽查模板（表内不含裁判分，防锚定）

执行方式：脚本 scp 上箱 `/tmp` 后 root 执行；凭据一律运行时 source
root:600 env（`ikb_core.env`/`ikb_llm.env`），零回显、零落盘、零口令入脚本正文。

### 10a. 裁判模型选型（实测：网关 19 模型清单 + 探针）

| 角色 | 选型 | 实测依据 |
|---|---|---|
| 主裁判 | `deepseek-v4.1-flash` | 第三方独立家族（避开 Qwen/GLM 同族互评嫌疑）；探测 200 + 非空回复 |
| 交叉裁判 | `qwen3-instruct` ↔ `GLM-5.3` | 跨家族互评，均属在役 `IKB_CHAT_MODELS` 目录 |
| 被评对象 | 同在役双模型 | 评产品真实生成，非沙盒排练 |
| 检索腿 | 不动（dense bge-m3 / rerank bge-reranker-v2-m3 / hybrid） | 只对照，不改配置 |

落选如实注记：`llm_thinking`、`qwen3.8-next` 探测 http 200 但**回复内容为空**
（思考型输出内容不在本字段或被 max_tokens 吞）——网关当前配置下不可直接当裁判，
不硬凑；`qwen3.5/qwen3.5-122b` 备选交叉裁判；`agent_llm/coder/vlm_*/tts/asr`
与本包无关不候选。

### 10b. 腿1 检索对照结果（421 golden 中 416 可评，0 请求错误）

产物 `/data/ikb/app/eval/PCEVAL-LEG1-20261201T061707Z.json`，sha16
`087A8B73C0EE3F55`（152 本地与本仓 `artifacts/eval/` 双份，逐位同哈希）。

| 指标 | bm25 | dense | hybrid |
|---|---|---|---|
| doc_hit@1 | 0.7620 | 0.8029 | **0.8197** |
| doc_hit@5 | 0.9279 | 0.9447 | **0.9495** |
| doc_hit@10 | 0.9399 | 0.9519 | **0.9519** |
| mrr@10 | 0.8361 | 0.8636 | **0.8802** |
| 延迟 mean/p50/p95 (ms) | 28.3/22.3/66.2 | 57.7/54.1/75.2 | 62.7/60.6/78.7 |

配对（McNemar 精确二项）：hybrid vs bm25@hit1 = 40胜/16负 **p=0.00184（显著）**；
hybrid vs dense@hit1 = 27胜/20负 p=0.382（不显著）；dense vs bm25@hit1 = 46胜/29负
p=0.064（不显著）。hybrid 的增量主要来自对词法腿的补强，与 11-27 M6 选型结论一致。

诚实边界：标签=pg `ikb_golden_query` 机器草稿（421 行全 `machine-draft`，非人工
专家终审）；纯检索腿，无 LLM 参与；串行单轮实测、零回放零模拟；p 值仅为选型参考。

### 10c. 腿2/3/4（生成 + 裁判 + 抽查）

leg-2 完成（416 题×2 模型=832 行，零请求错误，全 `generated`；产物
`PCEVAL-LEG2-20261201T063320Z.json` sha16 `A7958FA55B5DC155`）。延迟实测：
GLM-5.3 mean≈12.5s，qwen3-instruct mean≈2.3s（差~5.4×，模型默认序取舍待质量分齐后定）。
全量首轮腿2 因误存 `evidence`（实际字段 `evidence_map`）终止重跑——教训：先核对
响应 schema 再写保存路径；腿3 裁判腿首两跑分别折在 `bytes.encode` 与
`PROMPT.format` 花括号陷阱（已改哨兵两步替换+本地 10/10 边界测试，见
`artifacts/eval/test-leg3-parse.py`）。

**腿3 故障轮与正式轮**：首轮 `PCEVAL-LEG3-20261201T081755Z`（sha16
`3E77AFF6CABB1560`）跑完后发现主裁 552/832、交叉 675/832 返回 200 但正文为空——
根因=思考型推理吃满 `max_tokens=700`（A/B 实证：700→finish=length 正文空、
4000→合法判定 JSON；`enable_thinking=false` 单裁 2.2s 零推理）。故障轮保留
作证、零采信；正式轮 `PCEVAL-LEG3R-20261201T114819Z`（sha16 `A9DA9107DEAB93C6`）
以均匀关思考口径重判 832×2：主裁 deepseek-v4.1-flash 416/416×2 全覆盖零解析
失败；GLM 当交叉裁判 146/416 输出散文无 JSON（非截断非错误）留痕不补评——
反向佐证主裁选型。主裁均值：忠实度 GLM-5.3 4.55 / qwen 4.79、完整度 4.18/4.53、
证据支撑 0.927/0.968；可比池 n=268 双裁偏差小。分歧升级 2 例（q0014/q0024，
均完整度 3 vs 5）。

**腿4 抽查表**：`PCEVAL-LEG4-20261201T150750Z-worksheet.md` sha16
`68B08BAE5DB753CA`（20 行=升级 4+分层步进 16；数值泄漏实测=0，防锚定成立）；
裁判分映射 key.json sha16 `0D3DC80E4B99A646` 仅留档不下发。**2026-12-02 打分
回传 20/20 并完成一致率联算**：回传批为外部 LLM 评测产出（业主侧拟稿），
**业主同日拍板认定其为业主独立打分表**（认定责任在业主侧，来源事实保留入档）；
与主裁一致率 ±1=90%/85%（分层清洗批 87.5%/93.75%）；升级 4 条随主裁 2/随交叉 2。
§7 依此定稿。建议终态：**qwen3-instruct 默认序首位**（回传批忠实度方向与主裁
一致 4.2>3.9；完整度 4.6≈4.5 打平，幅度小不改判），待业主对**生产部署变更**
放行后走受控窗口。详见 `docs/acceptance/package-c-quality-eval-20261201.md`。

**LEG5 候选试点（2026-12-02）**：`PCEVAL-LEG5-PILOT-20261202T021445Z.json`
sha16 `9FC8CFB52E90BB19`。业主提名 `qwen3.5-122b` 后首查目录=19 模型；
前置探测：122b 裸 user 形态思考吃满 token（LEG3 同款）且
`enable_thinking=false` 不生效——正式 chat 形态（system+user+
chat_template_kwargs）则 38/38 reason_len=0（**不外推，两形态分别记录**）。
试点：38 查询（分层步进+锚点；LEG2 双模型证据 6 条不一致如实登记，重放
统一用 GLM 行证据）、三候选同证据同参数（4000/0.2）重放、主裁
deepseek-v4.1-flash：**qwen3.5-122b faith 4.763 / compl 4.553 / evsup
0.959 / 1.96s / 零故障**，逐题胜 7 平 28 负 3 于现役 qwen3-instruct
（4.658/4.500/0.941/1.97s 同查）；qwen3.8-next 介于两者。信号为正、
幅度 0.05-0.1 属试点噪声量级。结论口径：试点 n=38 只对该样本负责；
换序属生产 env 变更**待业主放行**（建议：n=100 确认轮 → 受控窗口
改允许列表序）。首轮 nohup 跑批与 systemd-run 托管重跑**双产物并存**
（`021252Z`/`021445Z` 同题集 38/38 同协议，决策包以托管轮 `021445Z`
为准；首轮 own 分 faith 4.868/compl 4.605，方向一致幅度同级；初诊
"静默回收零产物"更正见 §8）。

**LEG5 确认轮（2026-12-02，业主批准 n=100）**：
`PCEVAL-LEG5-CONFIRM-20261202T022901Z.json` sha16 `004B41E3562303B1`
（100 条全新查询，排除试点样本与锚点，同口径；systemd-run 托管 900s，
300 generation+300 判断全部成功零故障）。**合并决策包
`PCEVAL-LEG5-MERGED-20261202.json` sha16 `DB99EEE684B21692`（n=138，
同口径两轮机械合并，口径核对通过方合并）**：

| | qwen3.5-122b | qwen3.8-next | qwen3-instruct（现役） |
|---|---|---|---|
| 忠实度 | **4.812** | 4.790 | 4.768 |
| 完整度 | **4.616** | 4.594 | 4.580 |
| 证据支撑 | **0.968** | 0.964 | 0.961 |
| 延迟 s | 1.892 | **1.785** | 1.858 |
| 故障 | 0/138 | 0/138 | 0/138 |

逐题（122b vs 现役）：胜 14 / 平 117 / 负 7；差值分布
d_faith：-1×5、0×122、+1×11（均值 +0.043，中位 0）。
**结论口径（如实）**：122b 非劣且三指标小幅一致占优、2:1 净胜比、
零故障、延迟同档——数据支持换序但优势幅度小；换序=生产 env 变更，
**须业主放行**，建议允许列表序 `qwen3.5-122b,qwen3-instruct,GLM-5.3`
+ 受控窗口冒烟（含思考形态负例：裸 user 探测用例防参数回归）。

**LEG5 CUTOVER（2026-12-02，业主明示"切换默认序到 qwen3.5-122b"放行）**
：受控执行 `pceval-leg5-cutover.py`：预检门（在役密钥自检：LEG2 生产
验证的内联 sign_scope，与 `ragcore.security.scope` canonical 序列化
逐字同型 + verify 自检——箱上 system python3 无 ragcore 模块（仅
`/data/ikb/app/venv` 有），消除解释器假设）→ 生产形态探针（1024 +
在役 `IKB_CHAT_EXTRA_PARAMS={"chat_template_kwargs":{"enable_thinking":
false}}` 合并 → finish=stop content=227 reason_len=0 PASS；裸 1024
诊断=reason_len=342 但 content 仍在——预算内思考未吞正文，在役 extra
注入下 reason_len=0）→ env `IKB_CHAT_MODELS` 单行改写
`qwen3-instruct,GLM-5.3` → `qwen3.5-122b,qwen3-instruct,GLM-5.3`
→ restart ragcore@8900 → 冒烟。过程两段：
①主脚本在 health 步因"systemctl active≠端口就绪"Connection refused
崩溃（§8 就绪门教训，env 已改+重启完成+冒烟未做）；
②补验 `pceval-leg5-cutover-verify.py`（TCP 就绪轮询 0.0s 即通）：
health status=ok（generator=down=配置未 live 标称，app 层设计内诚实
口径非故障）、冒烟1 默认路由（无 model_id）→ **model_id=qwen3.5-122b
answer_status=generated 0.74s**、冒烟2 显式 qwen3-instruct →
generated 1.08s（降位可用）；二次冒烟 `pceval-leg5-smoke2.py` 换题
q0024 默认路由 → **qwen3.5-122b generated 3.6s 带证据 8 条
route_ok_second_query**，8900/8901 均 active（8901=evidence_only
不生成，进程内旧序待自然拾取，行为无影响，如实记录）。
**决策：`changed_ok`。回滚路径固化：`IKB_CHAT_MODELS=qwen3-instruct,
GLM-5.3` + restart（一行可逆）。** 归档：
`LEG5-CUTOVER-RESUME-20261202T022901Z-verify.json`
sha16 `D98A2B709DF5BD83`、`LEG5-CUTOVER-SMOKE2-20261202.json`
sha16 `B2B95EF1781F9B51`。

**OPENCODE 模型选型调研（2026-12-02，开发工具链侧——opencode 代理模型，
与生产 QA 链无关，勿混淆）**：`OPENCODE-BENCH-V2-20261202.json`
sha16 `8FFEE61B96693034`（152 源 `OPENCODE-BENCH-V2-20261202T030821Z`）。
业主问"opencode 是否从 GLM-5.3 换网关其他模型"。发现与结论：
①**目录别名归并**（证据级）：temp=0.2 同探针下 `coder`/`agent_llm`/
`llm_instruct`/`llm_thinking`/`qwen3.5-122b`/`qwen3.8-next` 输出
**逐字节一致**，`qwen3-instruct` 亦同（同型 3 探针复核一致）；模型
自述身份均 qwen3.5 系（qwen3.5-plus/"Qwen"）→ 19 名字实际 ≈3 个
chat 后端（qwen3.5 池 8 名 / deepseek 家族 / GLM-5.3）+非 chat 腿；
②**chat 形态微基准（n=6，判分器修正后）**：指令贴合 qwen 池
4/6、deepseek 4/6、GLM-5.3 2/6（GLM 输出元话语+撞 finish=length+
toolcall 出散文不遵 JSON；其 clamp patch 实际正确但埋在散文里）；
diff_window 全体 F（unified diff hunk 头行数算错，qwen 池全体 -1,4
对 3 行文件）；③**边界如实**：chat 形态≠代理形态——本项目全程
GLM-5.3 代理形态运行良好（工具调用与编辑纪律实证），chat 探针只有
方向性参考；GLM"思考入正文"（reason_len=0 但英文推理散文出现在
content）疑似服务模板问题；④判分器三连 bug（工具名比对错、clamp
断言写错、先例 v1 diff 全 F）**全数入档修正**，重判离线完成；
⑤建议：换与否则看 **opencode 实盘 A/B**（向既有 internal provider
加 qwen3.5-122b 注册 = 同网关零新凭据，再跑一个受控 worktree 任务
双模型对比），未经实盘不动 opencode 默认。

**OPENCODE 实盘 A/B（2026-12-02，业主批准注册实施）**：注册
`qwen3.5-122b`/`coder`/`deepseek-v4.1-flash` 进既有 internal provider
（同网关同凭据路径，零新密钥处理，config 热加载验证）。同受控任务
（`pceval_rollup.py` CLI + pytest 测试，独立机械验收：pytest 复跑/
CLI 实测数字与我独立计算比对/git status 范围检查）×四模型
隔离 worktree（GLM-5.3 控制组）。**结果：四者全部通过验收，质量无
可分辨差异**（数据均与 pooled 件互证一致；qwen 5 测试、coder 6、
deepseek 5、GLM 8——GLM 测试最全且主动清理 __pycache__，schema
不符四者均如实退出码 2 处理）——**chat 微基准对 GLM 的指令贴合
负面信号在代理形态未复现**（坐实"chat≠代理"边界）。wall 差异：
qwen/deepseek ~40-60s，GLM 观察 ~6.5min（mtime 口径；混杂因素：
调度/探索风格，但与 chat 基准 10× 延迟方向一致）。别名后端相同
⇒ coder 无独立价值；deepseek-v4.1-flash 兼主裁（产品链角色分立
规矩，开发链不受限）。产物 `artifacts/eval/opencode-ab-20261202/`
（sha16：qwen A026AAD9F17DAE5D/A111FE27161A132F、coder
D79E1C98A76788E6/2A5BB975582D428C、dsflash 4977645907D21032/
12EDE50CC999E619、glm 1D1A3438E156A61E/4C8E73186808CE69）。
**建议（待业主拍板）**：opencode 默认可切 qwen3.5-122b
（质量零回退证据、速度优势存在、GLM 保留注册随时可回），或维持
GLM 默认（连续性优先）——一行 config 可逆。
