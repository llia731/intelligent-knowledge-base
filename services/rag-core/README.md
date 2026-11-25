# rag-core（M0 阶段，未完成项如实标注）

独立检索服务（FastAPI）。本阶段（M0）**仅实现**：

- 进程内 BM25 检索适配器（jieba 分词 + bm25s，参数与版本入 configuration_hash）
- 固定语料评测脚手架（`eval/`，语料快照来自 `src/lib/kb/seed.ts`@b8f9e20，快照哈希入结果）
- `POST /v1/retrieval/search`（仅 `strategy=bm25`）、`GET /v1/health`
- 服务身份令牌校验 + `authorized_scope` 验签（fail-closed：未配置密钥一律 401）
- chunker 与前端 `src/lib/kb/chunk.ts`语义对齐（断点用 TS 真实输出作 parity fixture）

**未实现**（设计见 `docs/architecture/rag-service-design-v1.0-executable.md`，接口细化见 v0.2）：
dense/hybrid 检索、Rerank、RRF 融合、入库管线、索引修订管理、QA/answer、debug 接口、
PostgreSQL 元数据、Qdrant/其他后端、MinerU 解析。评测结果一律写入
`artifacts/eval/`（任务产物目录，身份声明为"固定快照演示语料"，不得表述为生产数据）。

## 运行与验证

**当前形态（2026-11-25）**：本机 shell 出网 TLS 被拦截，PyPI 全镜像不可达；依赖由系统
Python（D:\Python\Python312，含 fastapi/jieba/pydantic/pyyaml/pytest/httpx）提供，
`sys.path` 指向 `src` 运行（bm25s 缺席，BM25 使用仓内 Okapi 实现并登记 `bm25_impl`）：

```bash
# 在仓库根
$env:PYTHONPATH='D:\...\services\rag-core\src'; $env:PYTHONIOENCODING='utf-8'
python -m pytest services/rag-core/tests -q
python -m ragcore.eval.run_sweep --strategy bm25
```

网络恢复后的目标形态（pyproject 已声明）：`python -m venv .venv` →
`pip install -e .[test]` → 锁定版本 → bm25s 对照实现排位一致验证后才切换登记。
评测驱动写入仓库根 `artifacts/eval/`。
