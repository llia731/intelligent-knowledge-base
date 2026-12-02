# 生成并发预算（C1 运营件）——设计与实施记录

日期：2026-12-02。状态：**已实现（pytest 153/153）→ 12-02 业主窗口放行后 152 在役
部署完成 + 真机冒烟通过（本节附录）**。授权依据：业主 2026-12-01"产品闭环自主比选
迭代"授权 + 12-02 明示"接着完成 C1"指令放置部署窗口；本件属 srv 代码变更，
改动点对未配置 env 的实例**行为逐位不变**（opt-in 语义）。

## 1. 依据（全部实测，非推演）

- 2026-12-01 包C 实测：内网网关是问答链唯一共享瓶颈（GLM ≈12.5s、qwen ≈2.3s
  端到端，详见评估报告 §3）；网关为内网共享资源，"别人也在用，抢不到就排队"。
- 代码现状（实施前）：`/v1/qa/answer` 为 `async def`，但 `gw_client.chat` 为同步
  阻塞调用**内联执行于事件循环**——单实例一次长生成期间事件循环整段冻结，
  该实例上所有请求（含 health/检索）头阻塞；实例间亦无并发预算。

## 2. 设计决策（我拍板，业主否决权保留）

| 决策 | 内容 | 理由 |
|---|---|---|
| opt-in 开关 | `IKB_GEN_MAX_CONCURRENCY`（正整数） | 与重排腿/ingest commit/dense rebuild 同一"启动期开关"仓库惯例；未配置=行为与历史版本逐位一致，部署零风险 |
| 闸的位置 | app 层包裹 `gw_client.chat` 调用 | 只限生成 chat；embed/rerank 是检索链短调用（实测毫秒级），纳入预算会饿死检索——口径如实写死在文档与代码注释 |
| 满额语义 | **快速 503 GENERATOR_BUSY**（retriable=true），不排队不假等待 | fail-closed 家族纪律：不做不可判定的长等待；重试决策交给调用方/前端（友好排队属前端 UX 后续件） |
| 全链并发上限 | Σ(各实例 N) 实例级叠加 | 进程内信号量（threading.BoundedSemaphore），无跨进程锁依赖；两实例=2N |
| 非法配置 | status="error" 如实不生效，不猜测 | 与 CHAT_EXTRA_PARAMS 注入同款 fail-closed |
| health 可见 | 启用/异常时注记 max/active/rejected_total | 未配置不编造条目（opt-in 语义 invisible-by-default） |
| 解阻塞 | 生成调用 `run_in_threadpool`（行为保持） | 头阻塞回归线测试化：生成在途时 health 即时响应 |

## 3. 实施与测试（受测 commit 见 PR #19）

- `src/ragcore/generative/budget.py`：`GenerationBudget`（BoundedSemaphore + 计数）/`GeneratorBusy`
- `src/ragcore/app/main.py`：budget 装配（create_app 期捕获）+ QA 生成线程池化与
  闸包裹 + `RETRIABLE` 增 `GENERATOR_BUSY` + health 注记
- `tests/test_generation_budget.py` **10 项**：
  disabled 直通、满额拒+释放、异常路径释放、非法 env 三态 fail-closed、
  端点满额快速 503（真同循环并发，第二路 503 retriable / 第一路 200）、
  未配置=双路 200（历史行为）、**头阻塞回归线**（生成在途 health <1.5s）、
  health 注记显隐
- 全量回归：**pytest 153 passed**（基线 143 + 新 10），零既有测试改动

## 4. 部署预演（152，待窗口确认后执行）

1. 同步 `ragcore-src`（既有蓝/红部署惯例，`m6f-deploy.sh` blue|red 模式）
2. 在役 env 追加一行：`IKB_GEN_MAX_CONCURRENCY=2`（8900 llm 实例；8901 为
   evidence_only 不触生成腿，可不设）
3. `restart` + health 核验（注记应出现"生成并发预算: max=…"）+ 双并发冒烟
   （一路在途第二路 503 GENERATOR_BUSY，负例真机验证）
4. 回滚 = 删 env 行 + restart（opt-in 语义可逆，零迁移零数据写入）

预算取值建议（拍板依据）：152 现用拓扑=单 llm 实例（8900），对外入口 9443 唯一；
初始 N=2（peer 实测 GLM 单并发 12.5s 的硬约束下，2 路并发已显著改善多人共用
体验，且只占网关总容量的极小份额）。后续压测件（C2）出曲线后再校准。

## 5. 诚实边界

- 本件是**并发护栏**；容量数字由 §7 C2 真实压测给出（10/20 路两窗口实测）。
- GENERATOR_BUSY 的前端呈现（"模型忙，请稍后重试"）属前端 UX 后续件；当前契约层面
  已带 retriable=true + budget detail（前端即可据此如实呈现）
- 事件循环解阻塞覆盖生成腿；embed/rerank 短调用内联不动（有实测毫秒级依据）

## 6. 152 在役部署实录（2026-12-02，业主窗口放行）

1. **部署前核账**：远端 `ragcore-src` 25 个 .py 与本地 HEAD 逐文件 sha 对比——
   行尾归一化后仅 3 文件真实差异且全部为本地 HEAD 增量（main.py=C1 本体、
   budget.py 新文件、es_lex.py 503 细节增强）；CRLF 行尾差异 7 文件内容同型；
   **远端内容核验无 git 外热修**，安全最小同步（远端=严格旧版本祖先）。
2. **同步**：compile 门先行（箱上 python3 对 3 件 py_compile 通过）→ cp 至
   `/data/ikb/app/ragcore-src/services/rag-core/src/ragcore/`（main.py/budget.py/
   es_lex.py）+ chown root:root + 清 `__pycache__`；前一版留 `.c1-backup/`。
3. **env 单行**：`IKB_GEN_MAX_CONCURRENCY=2` 写入 `ikb_llm.env`（挂载核验：
   ragcore@8900 挂 ikb_llm.env；ragcore@8901 仅挂 ikb_core.env——evidence_only
   不触生成腿，预算不适用，口径与设计一致）。
4. **重启 + health**：双实例 active；8900 health 注记"生成并发预算: max=2…"
   rejected_total=0 在位（opt-in 可见）。
5. **真机冒烟** `C1-BUDGET-SMOKE-20261202T034541Z.json`（152 源，回传
   `artifacts/eval/C1-BUDGET-SMOKE-20261202.json`）：3 路并发 QA（LEG2 评测题、
   合法签名 scope）→ **2×200 generated（122b 默认路由，lat 4.6/4.8s）+
   1×503 GENERATOR_BUSY 快速拒（0.98s）**；decision=BUDGET_GATE_OK +
   rejected_counted（rejected_total=1 正确累计）；**头阻塞回归线**：生成在途
   health 0.004s（<1.5s 阈值）。
6. 回滚线：删 env 行 + restart（opt-in 语义，零迁移零数据写入）；上一版代码
   备份于远端 `.c1-backup/`。
7. C2 容量压测（10/20 路）在预算入役后执行，记录另见 §10 C2 条目。

## 7. C2 真实并发压测实录（2026-12-02，进行于 C1 入役后；脚本
`artifacts/tasks/remote/c2-stress.py`，受测窗口 2026-12-02T03:48Z ± 03:51Z）

### 7.1 口径（如实）

- **合成压测**：LEG2 评测轮转题 12 条 + 正法签名 scope，对着在役 8900（默认路由
  qwen3.5-122b）打真实 HTTP 并发；预算 env 在位 max=2——**压的是"预算护栏后"的
  实际服务容量**，共享网关与其他租户负载是显著混杂因素，数字只对本窗口负责。
- 每级并发 N∈{10, 20} 三相：`retrieval`（/v1/retrieval/search strategy=bm25，
  不受生成闸约束）/ `qa_raw`（QA 单次尝试，如实呈现预算拒绝）/ `qa_retry`
  （同一入参，调用方最多 3 次尝试 + 退避 1s/2s——契约上重试属调用方）。
- 逐请求原始数据全落盘（`artifacts/eval/c2-stress-20261202/`，8 件 sha16 全录）。

### 7.2 数字（R1 汇总 + R2 修正）

| 相 | n=10 | n=20 |
|---|---|---|
| retrieval（词法 bm25） | **30/30 ok**，p50 165ms / p90 197ms，吞吐 57.7/s | **60/60 ok**，p50 310ms / p90 323ms，吞吐 61.2/s |
| qa_raw（单次契约） | ok=5（吞吐 0.36/s；ok p50 5.4s），**拒 25 全部快速 503**（p50 ≈1.0s） | ok=6（0.27/s；ok p50 9.8s / max 16.5s），拒 54 |
| qa_retry（≤3 次+退避） | ok=11/30（37%）平均尝试 2.43 次，p50 总时延 7.2s / max 13.4s | ok=16/60（27%），均值 2.78 次，p50 16.7s / max 28.5s |

- 收敛一致性：两轮 ok 吞吐（0.27–0.43/s）稳定贴合 2 生成槽位 × 单答 4–9s 的
  物理约束（≈0.3–0.5/s 上限区间），闸语义自洽。

### 7.3 容量结论（如实授权引用范围）

1. **生成容量**：单实例设计容量=同时 2 路生成；10–20 路同发时超并发请求**全部
   快速 503**（现证体 `GENERATOR_BUSY retriable=true budget{max=2,active=2}`）。
   这是护栏后设计容量（Σ双实例=2N），不是峰值能力声称。
2. **检索腿不是瓶颈**：词法检索两级并发零失败、p90≤323ms——检索容量远大于
   生成容量，与 C1 设计"只限生成 chat"的口径互证。
3. **调用方退避重试显著提升送达但不消除等待**：n10 送达率 17%→37%，n20 10%→27%；
   代价是等待上浮（p50 7→17s）。"如实呈现模型忙/前方排队"
   的前端 UX 件价值由此坐实（backlog C 段排队体验条）。
4. **网关并发下延迟上浮**：n20 生成 ok p50 9.8s（n10 5.4s），如共享网关同时被
   多方占用，单答延迟将进一步上浮——延迟 SLO 属网关侧资源议题，不在本件范围。

### 7.4 诚实更正（脚本缺陷两条，公开更正）

- 首轮脚本把 503 拒绝体的 `error_code` 字段当 `error`/`code` 解析 → 打印中
  `busy_rejected=0 / other_fail=25|54` **分类错误**；现场并发抓 body 复核：
  503 即 GENERATOR_BUSY（retriable=true，budget{max=2}）——**数字有效、标签修正**。
- 首轮 qa_retry 相因同一缺陷无真正重试（err=null 触发提前 break）→ 该相
  首轮数字**作废**，以 R2（`error_code` 修正后重跑）为准；本轮 4 分钟内
  单独重跑，未烧多余网关配额。
