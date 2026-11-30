# rag-core（RAG 后端服务，当前阶段状态）

独立检索/问答服务（FastAPI，仓库内 `src/ragcore/`）。设计依据与接口定义见
[rag-service-design-v1.0-executable.md](../../docs/architecture/rag-service-design-v1.0-executable.md)
（设计）与 [rag-service-contract-v0.2.md](../../docs/architecture/rag-service-contract-v0.2.md)（接口细化）；
逐里程碑实测记录见 [阶段成果索引](../../docs/acceptance/rag-core-stage-index.md)。

## 实现进度（截至 2026-11-30，M10/M10.1 分支 HEAD，pytest 140 passed）

| 里程碑 | 内容 | 状态 |
|---|---|---|
| M0 | 进程内 BM25（jieba + 仓内 Okapi 实现，`bm25s` 缺席如实登记）、服务身份令牌 + `authorized_scope` 验签（fail-closed 全 401） | ✅ |
| M1-M2 | 血缘/审计迁移 0002（document_version / parse_job / audit_log / PG+ES baseline）、语料快照评测脚手架 `eval/` | ✅ |
| M3 | chunker v2 `para-280-40-v2-struct`（标题路径注入）、迁移 0003（`ikb_chunk_v2` + `ikb_index_revision`）、双通道对照评测 + RRF 融合适配器（M4 提前验证，152 实机 7470 chunks） | ✅（§12 选型定论：服务索引维持 chunker v1） |
| M4 | `adapters/search/rrf_fusion.py`（RRF k=60、缺腿 fail-safe 降级与登记）；文档级路径不作 ES 替代（§12），实证用于 dense hybrid 融合（§13） | ✅ |
| M5 | `generative/gateway_client.py`（允许列表∩网关在线、生成前复验、fail-closed）+ `EmbeddingClient`（独立允许列表 `IKB_EMBED_MODELS`，批量校验 fail-closed）+ `POST /v1/qa/answer`（无证据拒答不触网；真实网关正例已闭环）+ `evidence_only` 诚实降级模式 | ✅（生成超参治理见 §14.4） |
| M6 | 解析质量门禁 `pipeline/parse_gate.py`（策略 b：MinerU 为主、文本层兜底；R1 覆盖率/R2 关键行；文本层空=`gate_skipped` 不视为通过），152 实机回归 fb=1 | ✅（生产阈值校准待做） |
| M6e | **运行态 dense/hybrid 开通**：`adapters/search/dense.py`（余弦缓存 ids 严格对齐 fail-closed）+ `es_lex.py`（ES 词法腿）+ main.py 三策略与 health 组件；152 systemd 双实例 smoke 全绿 | ✅（阶段文档 §14.3-14.5） |
| e2e | 单文档全链路真实跑通：PIG 采集 → MinerU 实时解析 → 血缘登记（pending_review）→ chunker v2 → PG+ES → 服务检索/QA，7/7 实机检查通过 | ✅（批量接入待范围确认） |
| M7 | ingestion HTTP 任务面 `POST/GET /v1/ingestion/jobs`（文本直提 → parse_gate + chunker 计划纯计算；写路径受权从严 403×2；任务记录内存态如实） | ✅（§18） |
| M10 | **检索可见闭环**：`es_lex.py` 写路径真实化（bulk `refresh=wait_for`，`_id=chunk_id` 覆盖式幂等，`chunk_version` 入索引防漂移）+ commit 事务语义（ES 写成功 → 内存血缘登记 + IndexRevision 推进 `_i<n>`，committed_indexed 检索可见；无 ES 腿保持 committed_unindexed；写失败 503 `INGEST_INDEX_WRITE_FAILED` 零变更）；bm25 腿增量重建、dense 腿锁定快照（增量仅词法可见，如实注记）；**运行遥测** `IKB_EVAL_TELEMETRY=<目录>`（JSONL 按日滚动，query/scope 只落哈希，best-effort，在线数据不作质量声称） | ✅（§20；152 在役实例维持既有部署，commit 开通待运维决断） |
| M10.1 | **增量持久化与 dense 重建**（M10 两处末端缺口的善意补口）：① 增量装订台账 `RAG_CORE_DYN_LEDGER`（opt-in；commit 恰好一行，重放=同一 chunker 确定性一致、零猜测，行数=修订序；消除"ES 持久而内存血缘重启即失"的静默检索面回缩）；② dense 增量重建 `IKB_DENSE_AUTO_REBUILD`（opt-in；commit 时 embedding 扩展 dense 腿+原子续写缓存，重启后凭台账全序一致重载——实测闭环：commit→dense 可见→重启后仍 dense 可见）；dense 装载允许**精确前缀对齐**（确定性子集，非顺序猜测）；扩展失败/维度不符词法闭环不受影响（如实注记）；9 项新测试 **pytest 140 passed** | ✅（§20.4；152 在役未启用，均为默认安全态） |
| M10.2 | **自愈与幂等加固**：① dense `append` 幂等化（同 chunk 重复 commit 不再写入重复缓存条目——否则重启全序对齐 fail-closed 会被自身破坏）；② **启动对账自愈**：台账重放后对 ES 幂等覆盖重写增量 chunks（`_id=chunk_id`），运维误删/漂移后增量词法可见性自动修复；对账失败 boot 不死、health 如实注记（bm25 内存腿兜底不变）；2 项新测试 **pytest 142 passed** | ✅（§20.6；152 在役未启用） |

## 代码地图

```
src/ragcore/
  app/main.py            # FastAPI：/v1/health、/v1/retrieval/search、/v1/qa/answer、/v1/ingestion/jobs(+GET)；fail-closed 错误面；M10 commit 闭环 + 端点级遥测封装
  pipeline/chunker.py    # v1 para-280-40 / v2 para-280-40-v2-struct（fixtures 锚定 parity）
  pipeline/parse_gate.py # 策略 b 解析质量门禁（M6）
  pipeline/dyn_store.py  # 增量装订台账（M10.1）：commit 追加一行，启动确定性重放恢复血缘/修订序
  adapters/search/       # base / inproc_bm25 / rrf_fusion / dense（余弦缓存） / es_lex（ES 词法腿+M10 写路径）
  generative/gateway_client.py  # 内网模型网关客户端（allowlist ∩ 在线列表，服务端复验）
  security/scope.py      # 服务令牌 + scope HMAC 验签
  eval/                  # 语料快照加载 / metrics / run_sweep（固定口径评测驱动） / telemetry（运行遥测 JSONL，M10）
eval/fixtures/           # 演示语料快照 + chunk parity fixtures + golden-v1.yaml（seed 17 条，只锚定 run_sweep）
migrations/              # 0002 血缘审计 / 0003 chunk v2（已在 152 Apply）
tools/                   # pig_client（采集）、diag-api、export-corpus 等
```

## 运行与验证

依赖由系统 Python（D:\Python\Python312：fastapi/jieba/pydantic/pyyaml/pytest/httpx）提供；
`pyproject.toml` 已声明目标依赖（pyvenv 网络恢复后 `pip install -e .[test]`，bm25s 对照排位一致验证后才切换登记）。

```bash
# 仓库根
$env:PYTHONPATH='D:\...\services\rag-core\src'; $env:PYTHONIOENCODING='utf-8'
python -m pytest services/rag-core/tests -q     # 94 passed @ bbac08b
python -m ragcore.eval.run_sweep --strategy bm25  # 评测驱动写入 artifacts/eval/（gitignored 任务产物）
```

服务环境变量（全部经 env 注入，不入 Git/日志；API Key 无 `VITE_` 前缀）：

| 变量 | 用途 |
|---|---|
| `RAG_CORE_INTERNAL_TOKEN` | 服务身份令牌（未配置一律 401，fail-closed） |
| `RAG_CORE_HMAC_SECRET` | `authorized_scope` 验签密钥 |
| `RAG_CORE_ANSWER_MODE` | `llm`（默认）/ `evidence_only`（诚实降级：答复为证据汇编，明示未调用生成模型） |
| `IKB_MODEL_BASE_URL` / `INTERNAL_LLM_API_KEY` / `IKB_CHAT_MODELS` | 网关地址 / 生成密钥 / 模型允许列表（缺省模型按**配置序**取首个在线，非字典序） |
| `IKB_EMBED_MODELS` | embedding 模型允许列表（独立于 chat；dense 策略运行态必配） |
| `IKB_DENSE_VECTOR_CACHE` | dense 腿向量缓存路径（`.npy` float32 + 同位置 `.ids.json`；ids 与 chunker v1 重建序全等校验，不一致拒载 fail-closed） |
| `IKB_ES_URL` / `IKB_ES_INDEX` | ES 词法腿（hybrid 词法优先；health 提供腿状态；只读，写路径如实 unsupported） |
| `IKB_CHAT_EXTRA_PARAMS` | 生成请求顶层参数注入（JSON 对象；如 GLM 思考模型治理 `{"chat_template_kwargs":{"enable_thinking":false}}`；非法值 fail-closed 拒绝注入） |
| `IKB_RERANK_ENABLED` | QA 证据重排腿 opt-in 开关（默认**关闭**=M5 验收词法链路不变；候选池 lex60(ES-ik 优先，退 BM25 注记)∪dense60 → `/rerank` → top_k；fail-closed 503 `RERANK_UNAVAILABLE`，依赖腿缺失/网关异常不退词法冒充；受权过滤先于重排，重排不扩大受权范围） |
| `IKB_RERANK_MODELS` | rerank 模型允许列表（独立于 chat/embed；缺省模型按**配置序**取首个在线；152 实测仅 `bge-reranker-v2-m3` 可用，qwen3-reranker 崩坏如实不标称） |
| `IKB_INGEST_COMMIT` | ingestion commit 模式显式启用（缺省 off=只产计划；启用后 commit 结果如实二分：配置了 `IKB_ES_URL/IKB_ES_INDEX` 时写入索引并推进 IndexRevision（committed_indexed，词法可见）；未配置时仅内存台账（committed_unindexed，检索不可见）；ES 写失败 503 事务性回滚） |
| `IKB_EVAL_TELEMETRY` | 运行遥测目录 opt-in（缺省 off）：search/qa/ingestion 事件 JSONL 按日滚动；query/scope 只落 sha16 哈希不落原文；**在线数据不作质量声称**（离线 golden 才是质量依据） |
| `IKB_DENSE_AUTO_REBUILD` | dense 腿增量重建 opt-in（缺省 off=增量仅词法可见）：commit 时现算增量向量扩展 dense 腿并原子续写向量缓存；**多实例共享同一缓存文件时只允许单实例开启**（无锁）；embedding 不可用/维度不符 → 扩展跳过（词法闭环不受影响，如实注记） |
| `RAG_CORE_DYN_LEDGER` | 增量装订台账目录 opt-in（缺省 off）：每次成功 commit 追加一行（含正文与血缘）；重启重放恢复内存血缘与修订序（行数=序号），并对 ES **幂等覆盖重写**（对账自愈：修复索引漂移/误删后增量词法缺口；失败 boot 不死、health 如实注记）；**正文以台账持久副本落盘**（等价于服务端文档本体存储，调用方主动提交内容，不含 scope/token/网络信息）——未启用时保持 M7 内存语义并在 health 如实说明重启后果 |

评测结果一律写入 `artifacts/eval/`（gitignored 任务产物），指纹与含义以
[阶段成果索引](../../docs/acceptance/rag-core-stage-index.md)为准；快照语料为"固定快照演示语料"，
不得表述为生产数据。

## 诚实边界

- golden 标注：评审评测默认锚定 machine-draft；`golden-v1-agent-reviewed.yaml`（421 条 AI 代理复核、
  用户授权）仅作观察性口径，**非人工专家终审**，3 条 questionable 系语料缺口悬置。
- dense/hybrid：评测（§13，hybrid hit@1 0.8261 p=0.00011）与**运行态开通均已完成**（§14.3）：
  `strategy=dense/hybrid` 实机 200（152 systemd 双实例）；dense 缓存 ids 与 chunker v1 重建序全等
  校验 fail-closed；chunk 增删后缓存需按同序重建（未自动化，拒不匹配，不错序使用）。
- rerank：M6d 实测 bge-reranker-v2-m3 质量最优（hit@1 0.8841）；**运行态已具备红/蓝对照能力**
  （`IKB_RERANK_ENABLED`，QA 证据链路重排腿，commit `3f977a4`，pytest 107 passed），M6F 端到端
  红/蓝评测：red hit@1 0.8865 vs blue 0.7657，**12胜/1负 p=0.0034（显著）**、延迟 22→322ms（中位），
  **已开通 152 运行态**（§16.1 用户授权：冒烟 rr_notes=2/2 + llm 3 条回归核验，回退 = 删 `IKB_RERANK_ENABLED` 行 + restart）；qwen3-reranker 崩坏如实记录。
- chunker v1 vs v2 与 RRF 增益的**正式选型结论**已在 reviewed golden + 文档级口径下定论（§12）。
- 图谱/相关推荐底座（M6G/M6H）：三层抽取演示数据已备（L1 元数据 + L2 结构规则 + L3 LLM
  span 溯源 94.4%），合并图 646 唯一边；**演示数据、未进服务端/前端，无推荐质量声称**（§17）。
- 服务内存腿（快照 in-proc）已注册 ES 词法腿 + dense 向量缓存腿；**M10 起 ingestion commit
  （opt-in）可把增量文档写入 ES 词法腿并推进激活修订（`rev_<corpus>_i<n>`）**；**M10.1 起
  增量持久化两态 opt-in**：`RAG_CORE_DYN_LEDGER`（台账重放恢复重启后血缘/修订序）+
  `IKB_DENSE_AUTO_REBUILD`（commit 时向量扩展 dense 腿并原子续写缓存，解除"增量仅词法
  可见"快照锁定；多实例共享缓存文件的场合只允许单实例开启——无锁是如实红线）。
- 运行遥测（M10，`IKB_EVAL_TELEMETRY` opt-in）：JSONL 按日滚动；**query/scope 只落 sha16 哈希
  不落原文**；写入 best-effort（失败不影响主流程，health 如实标注 error）；**遥测是在线运营数据，
  不作质量声称**——检索/回答质量的唯一依据仍是离线 golden 评测（固定语料快照 + run_sweep 固定口径）。
- QA/answer 检索证据链路：**关闭=词法（与 M5 验收一致）**，**152 运行态已开通重排腿**
  （§16.1，回退 = 删 `IKB_RERANK_ENABLED` 行 + restart）；开启后为
  "lex60∪dense60 候选池 + 重排"（组合效应，红/蓝数据见阶段文档 §15）；生成超参可注入
  （`IKB_CHAT_EXTRA_PARAMS`）。
- 152 独立部署（systemd 双实例、迁移、密钥文件）状态以阶段记录为准，本机 `.venv` 仅为本地占位，未启用。
