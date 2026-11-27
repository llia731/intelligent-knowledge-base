# rag-core（RAG 后端服务，当前阶段状态）

独立检索/问答服务（FastAPI，仓库内 `src/ragcore/`）。设计依据与接口定义见
[rag-service-design-v1.0-executable.md](../../docs/architecture/rag-service-design-v1.0-executable.md)
（设计）与 [rag-service-contract-v0.2.md](../../docs/architecture/rag-service-contract-v0.2.md)（接口细化）；
逐里程碑实测记录见 [阶段成果索引](../../docs/acceptance/rag-core-stage-index.md)。

## 实现进度（截至 2026-11-27，commit `7f53d77`，pytest 80 passed）

| 里程碑 | 内容 | 状态 |
|---|---|---|
| M0 | 进程内 BM25（jieba + 仓内 Okapi 实现，`bm25s` 缺席如实登记）、服务身份令牌 + `authorized_scope` 验签（fail-closed 全 401） | ✅ |
| M1-M2 | 血缘/审计迁移 0002（document_version / parse_job / audit_log / PG+ES baseline）、语料快照评测脚手架 `eval/` | ✅ |
| M3 | chunker v2 `para-280-40-v2-struct`（标题路径注入）、迁移 0003（`ikb_chunk_v2` + `ikb_index_revision`）、双通道对照评测 + RRF 融合适配器（M4 提前验证，152 实机 7470 chunks） | ✅（§12 选型定论：服务索引维持 chunker v1） |
| M4 | `adapters/search/rrf_fusion.py`（RRF k=60、缺腿 fail-safe 降级与登记）；文档级路径不作 ES 替代（§12），实证用于 dense hybrid 融合（§13） | ✅ |
| M5 | `generative/gateway_client.py`（允许列表∩网关在线、生成前复验、fail-closed）+ `EmbeddingClient`（独立允许列表 `IKB_EMBED_MODELS`，批量校验 fail-closed）+ `POST /v1/qa/answer`（无证据拒答不触网；真实网关正例已闭环）+ `evidence_only` 诚实降级模式 | ✅ |
| M6 | 解析质量门禁 `pipeline/parse_gate.py`（策略 b：MinerU 为主、文本层兜底；R1 覆盖率/R2 关键行；文本层空=`gate_skipped` 不视为通过），152 实机回归 fb=1 | ✅（生产阈值校准待做） |
| e2e | 单文档全链路真实跑通：PIG 采集 → MinerU 实时解析 → 血缘登记（pending_review）→ chunker v2 → PG+ES → 服务检索/QA，7/7 实机检查通过 | ✅（批量接入待范围确认） |

## 代码地图

```
src/ragcore/
  app/main.py            # FastAPI：/v1/health、/v1/retrieval/search、/v1/qa/answer；fail-closed 错误面
  pipeline/chunker.py    # v1 para-280-40 / v2 para-280-40-v2-struct（fixtures 锚定 parity）
  pipeline/parse_gate.py # 策略 b 解析质量门禁（M6）
  adapters/search/       # base / inproc_bm25 / rrf_fusion（dense 腿留位，未注册）
  generative/gateway_client.py  # 内网模型网关客户端（allowlist ∩ 在线列表，服务端复验）
  security/scope.py      # 服务令牌 + scope HMAC 验签
  eval/                  # 语料快照加载 / metrics / run_sweep（固定口径评测驱动）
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
python -m pytest services/rag-core/tests -q     # 80 passed @ 7f53d77
python -m ragcore.eval.run_sweep --strategy bm25  # 评测驱动写入 artifacts/eval/（gitignored 任务产物）
```

服务环境变量（全部经 env 注入，不入 Git/日志；API Key 无 `VITE_` 前缀）：

| 变量 | 用途 |
|---|---|
| `RAG_CORE_INTERNAL_TOKEN` | 服务身份令牌（未配置一律 401，fail-closed） |
| `RAG_CORE_HMAC_SECRET` | `authorized_scope` 验签密钥 |
| `RAG_CORE_ANSWER_MODE` | `llm`（默认）/ `evidence_only`（诚实降级：答复为证据汇编，明示未调用生成模型） |
| `IKB_MODEL_BASE_URL` / `INTERNAL_LLM_API_KEY` / `IKB_CHAT_MODELS` | 网关地址 / 生成密钥 / 模型允许列表 |
| `IKB_EMBED_MODELS` | embedding 模型允许列表（独立于 chat；`EmbeddingClient` 用，运行态未启用） |

评测结果一律写入 `artifacts/eval/`（gitignored 任务产物），指纹与含义以
[阶段成果索引](../../docs/acceptance/rag-core-stage-index.md)为准；快照语料为"固定快照演示语料"，
不得表述为生产数据。

## 诚实边界

- golden 标注：评审评测默认锚定 machine-draft；`golden-v1-agent-reviewed.yaml`（421 条 AI 代理复核、
  用户授权）仅作观察性口径，**非人工专家终审**，3 条 questionable 系语料缺口悬置。
- dense/hybrid：评测腿已实机闭环（152，hybrid(es+dense-bge-m3) hit@1 0.8261，p=0.00011，§13）；**服务运行态仍未注册 dense 腿 → 503 `EMBEDDING_UNAVAILABLE`(retriable) 如实**，开通需部署形态决断（向量常驻方式/`IKB_EMBED_MODELS` 服务端配置/向量失效策略）配合，不得表述为运行态 dense hybrid。
- chunker v1 vs v2 与 RRF 增益的**正式选型结论**需在 reviewed golden + 固定（文档级）口径下重跑后才有。
- 服务内存腿（快照 in-proc）与 PG/ES 存储腿并存未统一：运行态统一（ES adapter 注册 + IndexRevision 校验）待部署形态定稿。
- 152 独立部署（迁移、服务实例、密钥文件）状态以阶段记录为准，本机 `.venv` 仅为本地占位，未启用。
