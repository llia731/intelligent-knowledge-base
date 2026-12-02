# 生成并发预算（C1 运营件）——设计与实施记录

日期：2026-12-02。状态：**已实现（pytest 153/153），152 在役部署待业主窗口确认**。
授权依据：业主 2026-12-01"产品闭环自主比选迭代"授权；本件属 srv 代码变更，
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

- 本件是**并发护栏**，不是容量结论；"能支撑多少人"的数字由 C2 真实压测（10/20 路）
  给出，届时另记档
- GENERATOR_BUSY 的前端呈现（"模型忙，请稍后重试"）属前端 UX 后续件；当前契约层面
  已带 retriable=true + budget detail（前端即可据此如实呈现）
- 事件循环解阻塞覆盖生成腿；embed/rerank 短调用内联不动（有实测毫秒级依据）
