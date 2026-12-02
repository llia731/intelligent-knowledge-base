# 项目待办清单（2026-12-01 整理）

维护约定：每条注明责任人（**我**=开发侧 / **业主**=需你决策或操作 / **双方**）与
依据出处；完成后不删除、标注状态与日期，保持台账可追溯。

## A. 本周收尾（包C 交付链，责任人：我）

- [x] 腿3（裁判互评）产物验收核 sha 并拉回本仓（2026-12-01 完成：故障轮
      `3E77AFF6CABB1560` 留痕零采信；正式轮 LEG3R `A9DA9107DEAB93C6` 双份同哈希）
- [x] 评估报告补 §4/§5 数字 + 运维文档 §10c + 指纹索引（2026-12-01 完成；
      主裁全覆盖 0 解析失败，GLM 交叉裁 146 次解析失败如实定性不补评）
- [x] 阶段 commit（7 文件：README 状态句、产品主旨/治理条款、工具化演进记录、
      用例集设计稿、PO 台账、运维文档、正式报告）+ relay 推送（2026-12-01，
      commit `f3a5abc`，push `4672543..f3a5abc` 快进成功）
- [x] relay 推送成功后启动 PR（2026-12-01 完成：
      **[#19](https://github.com/llia731/intelligent-knowledge-base/pull/19)**，
      正文含全部验证凭据与诚实边界）
- [x] 抽查表 20 条交付业主（表内无裁判分实证=数值泄漏 0；文件
      `artifacts/eval/PCEVAL-LEG4-20261201T150750Z-worksheet.md` sha16
      `68B08BAE5DB753CA`，152 源区可取）
- [x] C 段收尾批次 relay 推送（2026-12-02 完成，**业主当次明示确认**后执行，为
      推送门禁规矩首例）：泄漏扫描 clean（0 hits，Windows 控制台须
      `python -X utf8` 调用）→ 增量 bundle `4ff4df49..c7411c5` 共 5 commits
      （门禁规矩/排队UX/TLS/时效注记/文档整合，sha16 `3B7A513782224E39`）→
      箱上凭据 stdin 注入推送，`4ff4df4..c7411c5` 快进，GitHub API 实核远端
      HEAD=`c7411c5df3` 与本地一致
- [x] `scripts/secret-leak-scan.py` Windows 健壮性修（2026-12-02 完成）：diff 捕获改
      字节流 + 显式 `utf-8(errors=replace)` 解码，子进程 reader 线程不再受控制台
      locale 摆布。验证三重：默认模式 clean 0 hits（原 GBK 崩溃场景）、`-X utf8`
      回归 clean 不劣化、canary 负例命中且仅报 file:line+pattern（不回显值，
      exit 1 拒推）——门闸语义未变，仅环境健壮性修复——(我)

## B. 业主侧动作（依赖 A 完成或由你决定时点）

- [x] 20 条独立打分回传（评分口径与裁判一致；不受裁判分影响）——**(业主)**
  **2026-12-02 完成闭环**：回传 20/20（外部 LLM 评测产出，逐字归档 sha16
  `BE937E5160E12E0D`），**业主拍板认定其为业主独立打分表**（认定责任业主侧，
  来源事实保留入档）；一致率 ±1=90%/85%（分层批 87.5%/93.75%），报告 §7
  已定稿。复评工具留档：本机打分界面 `artifacts/eval/PCEVAL-LEG4-worksheet-
  scorer.html`（草稿自动存、可导出 JSON，供后续任何批次复用）
- [ ] 安排 codex 独立评审本阶段报告与原始判定件——**(业主)**
- [ ] （可选）外部 GLM 裁判腿：若要，自行将 key 放 152 root:600 env，我经手锁零回显——**(业主授权后)**
- [ ] （**必做**）内网网关 key 与 GitHub PAT 轮换：2026-12-01 会话内网关 key 与
      GitHub token 各有一次明文出现（key=业主粘贴；token=API 报错 repr 一次性带出，
      已零复述、输出已污染不可回滚）——两者均建议尽快轮换：网关 key 只更新
      `/data/ikb/secrets/ikb_llm.env`；token 更新 `/data/ikb/secrets/gh_push.env`
      并顺手为值去 `\r`——**(业主)**
- [ ] 预拍板：工具化评测阈值（L1/L2 路由正确率 ≥95% 灰度；L3 误答零容忍）——
      设计稿 `docs/architecture/rag-tool-notes.md` 等候批示——**(业主)**

## C. 运营能力（依据：本阶段实测；责任人：我，需你排期）

- [x] 网关并发预算与解阻塞（2026-12-02 已实现 + pytest 153/153；设计决策与部署
      预演见 `docs/architecture/gateway-concurrency-budget.md`）——**12-02 业主窗口
      放行已入役**：3 文件最小同步（main.py/budget.py/es_lex.py，远端在役核账=
      旧版祖先无脱队热修）+ env 单行 `IKB_GEN_MAX_CONCURRENCY=2`（8900 llm 实例，
      8901 不挂该 env 文件）+ 双实例重启 + health 注记在位 + 真机冒烟
      `C1-BUDGET-SMOKE-*.json`：3 路并发 QA = 2×200 generated（122b 默认路由）+
      1×503 GENERATOR_BUSY 快速拒（0.98s）、rejected_total=1 正确累计、生成在途
      health 4ms（头阻塞回归线通过）。回滚 = 删 env 行 + restart
- [x] 真实并发压测（10/20 路问答+检索，出容量结论）——2026-12-02 完成于 C1 入役后：
      词法检索 20 路 60/60 全过（p90 323ms，吞吐 ~61/s，检索非瓶颈）；生成在预算
      max=2 下单实例有效容量=2 路同发/吞吐 0.27-0.43 answers/s，超并发全部快速
      503 GENERATOR_BUSY(retriable)；调用方退避重试把 n10/n20 送达率 17→37% / 27%，
      代价等待 p50 7→17s——排队 UX 前端件价值坐实。合成压测/演示语料/共享网关，
      数字只对本窗口负责；脚本 error_code 解析缺陷两条公开更正（qa_retry 首轮作废
      重跑）。实录与指纹见 `gateway-concurrency-budget.md` §7 与
      `artifacts/eval/c2-stress-20261202/`
- [x] 排队用户体验（如实呈现"模型忙/前方 N 人"，不假装卡死）——2026-12-02 完成
      并 9443 真浏览器验证：503 GENERATOR_BUSY 分立为 `RAG_GENERATOR_BUSY`
      （retriable 透传），ask 页如实显示"模型忙（请稍后重试）"附上游真实详情
      （预算上限 2），**不编造"前方 N 人"**（服务器无队列深度数据）。占满 2 槽
      真机命中 attempt=1；无占位正相控真问答+真证据照常。E2E 工装两缺陷公开更
      正（首两轮假 PASS 作废）。实录/截图/指纹见 `gateway-concurrency-budget.md`
      §8 与 `artifacts/eval/queueux-20261202/`；部署 ikb-app-b:20261202.1，
      回滚=旧镜像 20261201.9
- [x] 确认 ragcore 8900/8901 双实例的使用拓扑（负载分担 or 备份 role，实测口径入档）
      ——2026-12-02 三探针实测（docker ps/容器 conf、systemctl cat 单元、env 文件、
      ss 监听、health）：**角色分立，非负载分担、也非热备**：8900=RAG_CORE_ANSWER_MODE=llm
      （问答），8901=evidence_only（仅检索/证据，无生成腿，不能接管问答角色）；
      业务流量全部固定走 8900（app 两套 env 的 RAG_CORE_BASE_URL 均指 127.0.0.1:8900），
      8901 当前**零业务消费者**（评测/演示端口）；在役链 9443(ikb-tls nginx ssl)→
      8891(/srv/ikb-app app-B)→8900。8901 的定位如实在档：evidence_only 形态的
      评测/演示端口，如需负载分担须改 app 侧上游路由（当前无此配置）
- [x] TLS 证书正式化（现为自签，浏览器需手动放行）——2026-12-02 完成：
      152 建内部 CA（4096 位，CA 密钥 root:600 存
      `/data/ikb/secrets/tls/pki/`，从不外发），签发服务器证书
      （CN=10.150.150.152，SAN 含 IP+localhost，**有效期至 2028-12-01**），
      **原地覆写**挂载文件（nginx bind 定 inode，mv 替换会致容器 stale——已
      规避）+ nginx reload；箱上无 `-k` curl 链验证 ssl_verify=0→200。
      真浏览器无放行开关 E2E 通过（Chromium 经系统信任库直连，真实注册→
      真问答+真证据，截图 `31180DFFC1A4F33B`）。**边界如实**：访问者侧信任
      是逐机人工导入（交付 `artifacts/eval/tls-20261202/`
      tester-trust-root-note.md + 信任根 `8F65227D5C433EFD`，含 Firefox
      独立库与撤销说明）；回滚=恢复 `.tls-backup-20261202/`+reload

## D. 数据与模型决策（数据到位后开做）

- [x] 模型默认序取舍：~~裁判分（腿3）+ 延迟（GLM 慢 ~5.4×）齐后定 GLM-5.3 vs
      qwen3-instruct 的默认与分工~~ **(2026-12-02 闭环，被子级演进覆盖)**：
      LEG5 双轮 n=138 合并（qwen3.5-122b 忠实度 4.812/完整度 4.616/证据
      支撑 0.968/1.89s 零故障，逐题 14 胜/117 平/7 负于原默认
      qwen3-instruct）+ 业主拍板换序 → 允许列表序
      `qwen3.5-122b,qwen3-instruct,GLM-5.3` 受控执行完成（152 文档
      §10 CUTOVER 记录）；GLM-5.3 降兜底位未退役
- [ ] golden 标签升级：40 题人审批执行（执行面已备好 2026-12-02：批案 v2 比选定稿
      40 题 = AI 差分 12 ∪ 拒答域 7 ∪ 多文档 4 ∪ 实测弱 25 去重；打分包
      `human40-review-pack-20261202.json` `97BBE86FC8C728E3` + 工作台
      `human40-worksheet-20261202.html` 已入 `artifacts/eval/golden-review/`，
      内嵌 30 份被引文档全文，本地零网络；业主打开页面逐题裁决→导出 JSON 回灌）
      ——**(业主认可范围后打分，我侧回灌出差分报告+重跑对照)**
- [ ] L4 多跳题收集：业务真实出现才入库，不捏造（硬闸）

## E. 产品缺口（长期候选，均为原产品文档"正式业务缺口"既有项，非新立项）

- [ ] 内容审核真实状态机（现仍演示态，界面如实标识）
- [ ] 原文件存储 + PDF/OCR 解析 + 批量上传
- [ ] 真实文件分享服务
- [ ] API 密钥配额与调用风控
- [ ] 运营统计 / 推送 / 服务监控

## F. 长期候选（有前置条件，未立项）

- [ ] **harness 工程化：三子系统**（业主方向，2026-12-01；术语对齐业界拆分）
  - **runtime harness**（在役底盘）：权限闸、审计、fail-closed、步数/预算封顶、工具注册表
  - **eval harness**：评测通道独立于运行时（PCEVAL 为第一实例）；候选组件在评测中持
    **受控沙箱权限**（仅限评测库+审计标记），过考才换正式在役权限
  - **capability adapter**：组件缝位（Generator 已双模型/Retriever/Reranker/Judge/
    解析双通道/图谱腿/文件解析器）；晋级规则=注册≠上岗
  - 与业界对齐说明：业界将 agent harness 与 eval harness 分立；"受控沙箱权限"为
    两者衔接件，防止候选组件借正式权限越界，也避免评价被运行时锁死
  - 前置：包C 基线（在跑）→ 缝位契约抽取 → 逐组件经 eval 晋级
- [ ] 工具化编排（单遍问答降级为工具之一）——前置：包C 基线 + 路由用例集通过
- [ ] 数据图谱腿（GraphRAG）——前置：真实多跳样本 + 包C 基线可比；并入 harness 后即"第三把椅子"
- [ ] 迁移台账例行：152 `\dt` 差分定期复核、`_migrations` 台账巡检

## 运维惯例（非待办，固化条目）

- **凭据传递通道隔离**：凭据值只在 152 侧由业主直接写入 root:600 env，不过会话
  （AGENTS.md 第 6 条硬规则，2026-12-02 起）；AI 侧仅核元信息（文件存在/变量名/格式）
- **relay 推送三步闸**：①`scripts/secret-leak-scan.py` 拒推门（命中不显示值）
  → ②增量 bundle（全量 933MB 教训已入 §9）→ ③推送输出带 token 型号 redact 过滤
- 152 无 SMTP：备份 `.journal` 主动巡检（建议加入周例清单）
- ssh 偶发噪音以退出码与输出判定（Windows 端已知噪声）
- 评估产物双份（152 + 本仓 `artifacts/eval/`）逐位同哈希后入指纹索引
