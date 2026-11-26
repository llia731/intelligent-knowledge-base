# RAG 服务可执行设计 v1.0（自建管线）

> 状态：研发契约文件（2026-11-26 起）。上游接口草案见
> [rag-service-contract-v0.2](rag-service-contract-v0.2.md)；总体契约 v0.1 仍然有效。
> 本文回答"系统由哪些模块组成、按什么里程碑交付、每个模块验收标准是什么"。

## 0. 定位与边界

- **自建管线**：解析、分块、索引、融合、重排全部自主可控；不部署、不依赖任何开源 RAG 成品（RAGFlow、Dify 等），
  保证不受上游项目演进影响。标准基础组件（jieba、pydantic、FastAPI、Qdrant/ES 容器镜像、BGE 系模型权重）按
  版本锁定引入，属依赖而非产品。
- **语料来源**：文档源管理端（PIG/RAGFlow 上层平台）仅作为**存量语料采集入口**。其解析结果、索引、
  QA 链路一律不进入我们的运行时；只采集原文件与最小元数据。
- 本机（Windows 工作区）承担开发与回归；**长期服务与重计算部署在 10.150.150.152**
  （32C/249G/RTX 5090/1.9T 盘/Ubuntu 24.04/Docker 29.6）。
- 能力真实性原则贯穿：评测语料、检索分数、任务状态均不可伪造；不可用即 503/401 如实返回。

## 1. 系统组成

```text
services/rag-core/                 # 检索核心（FastAPI）
  src/ragcore/
    adapters/search/               # 检索后端适配器：inproc_bm25(M0) / es / os / qdrant / pgmeta
    pipeline/                      # 解析客户端、结构感知分块、索引调度
    security/                      # 服务令牌 + authorized_scope HMAC（M0 已有）
    eval/                          # 语料快照、golden 集、run_sweep 评测驱动（M0 已有）
  tools/
    pig_client.py                  # 管理端客户端：登录/树/文档列表/下载（采集专用）
    sync_public_standards.py       # 公共-技术规范子树同步：dry-run 列清单；--apply 下载+登记
  eval/fixtures/                   # golden 查询集、chunk-parity、语料快照
artifacts/corpus/                  # 语料采集产物（.gitignore；manifest 内含 sha256）
services/rag-core/data/            # 152 上的长期存储（原文件+解析产物），不进 Git
```

### 数据契约（继承 v0.1，此处只列实施要点）

| 对象 | 落地位置 | 里程碑 |
|---|---|---|
| Document / DocumentVersion | PostgreSQL（152）| M2 |
| ParseJob / StructureBlock | MinerU 回调 → PG；解析产物 JSON 在对象存储 | M2/M3 |
| Chunk + chunk_version | PG 元数据 + ES/Qdrant 索引 | M3 |
| IndexRevision | PG；防维度/分块策略污染 | M3 |
| RetrievalHit / Evidence | rag-core 运行时构建 | M4/M5 |

## 2. 语料采集协议（M1）

数据源只能是**公共知识库子树**（`getKnowledgeBaseTree`），叶子为 RAGFlow dataset。采集流程：

1. 只取叶子 `datasetId`；对每个 dataset 调 `local/document/page` 过滤 `state=DONE`
   （RAGFlow 解析完成是"该文件值得采集"的代理信号；业务审核状态以本仓库产品规则自评，不信任管理端展示）。
2. 按 `sourceFileMd5` / `sourceFileUrl` 增量；拉取 `local/document/download` 原文件字节流。
3. 产物：原文件 + `manifest.json`（路径、大小、md5、采集时间、源 dataset/知识库名、**PII 字段剔除**）。
4. 断续安全：幂等写（tmp+rename）、失败重试登记、不重复请求；采集器不得调用 upload/parse/enabled/delete。
5. 隐私：`records` 内的姓名/手机/邮箱/username 一律不落盘；日志不含 token/密码。

## 3. 里程碑

| 里程碑 | 内容 | 完成判据 |
|---|---|---|
| M0 ✅ | BM25 基线 + 评测脚手架 + fail-closed 鉴权 | pytest 27/27（已提交 cea2c91） |
| M1 | 语料采集器 + 公共-技术规范子树索引清单 | dry-run 清单 + 全量文档清单/哈希；≥N 份原文件可下载 |
| M2 | 存储与元数据：152 PG 表（Document/Version/ParseJob/Ext）+ MinIO/本地对象存储 + MinerU 联调 | 真实 MinerU 调用负例与正例各 1 |
| M3 | 结构感知分块 + 检索后端选型评测（ES vs OpenSearch vs Qdrant，同语料同 embedding） | run_sweep 报告含候选后端排名与 config_hash |
| M4 | 融合检索 API：BM25+Dense+RRF（+rerank 内网服务），`/v1/retrieval/search` dense/hybrid 开通 | golden 集 recall/nDCG 报告（人工复核后） |
| M5 | QA/answer 证据链（citation_map 可溯源到 StructureBlock/页码）+ debug 接口 | 端到端负例（越权/未审核/无证据）通过 |
| M6 | 增量同步与运维：定时同步、阶段监控、磁盘水位告警 | 运维手册上线 |

## 4. 部署与安全基线

- 152：服务与容器（PG、Qdrant/ES、MinerU 客户端、rag-core）+ systemd 托管；磁盘水位 ≥30% 告警。
- 凭据全部走环境变量/152 本地 secret 文件；任何源文件、日志、采集产物不得含 PII/密钥。
- 检索 API 对外仅暴露 `authorized_scope` 验签后的视图；scope 变更即时生效（撤权即不可检索，负例测试覆盖）。
- 真实联调顺序：先 mock 契约与负例测试（本机），再在 152 联通实测（契约 v0.1 第七条的既定顺序）。
