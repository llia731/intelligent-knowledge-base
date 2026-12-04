# 算法层架构：现状与规划（2026-12-03）

> **2026-12-04 增量**（原文不动，增量注记在此）：
> ① 问答链路新增**卡片证据增强**（形态 A opt-in：`card_augment` + `IKB_CARD_INDEX`
> 卡面索引，基线证据原序保留 + CARD 条目续位追加；缺省关闭=在役行为逐位一致）——
> 代码已入链（commit `1be5e7e`）、30 题预注册上线闸（同 §三方法论：固定候选集 +
> 双裁判 LLM 评审）**四阈值全 PASS**（引用触锚 A 组 +25pp、幻觉行零增量、C 负例
> grounded 83%→100%、检索腿时延 p95 +48ms；证据指针见
> [stage-index §9](../acceptance/rag-core-stage-index.md)）；
> ② 8900 在役**未启用**（未配置 `IKB_CARD_INDEX`/未装载制度语料快照），开通待业主
> 变更窗授权；③ 新增模块上线闸结论中以 §五-④口径入账时延归因（wall 全口径含
> 生成端方差，检索腿口径为准）。

> 面向非本项目算法人员：本页用通用检索/问答算法术语描述，括注代码出处。
> 现状节点全部经代码逐行核实；规划节点标【缺】并注明前置条件，不虚标。
> 指标口径统一为 external-2（评审集由 AI 代理复核，未经人工终审）。
> 方法总闸：任何新增算法模块上线前，须通过固定候选集单因素消融
> （McNemar 配对检验）+ 离线 LLM 评审打分复验，与历史基线可比。

## 一、现状（在役实态）

```mermaid
flowchart TB
    subgraph EL["入库链路"]
        G1["解析一致性校验 gate：行级缝合、同值×倍率守恒、控制建议项计数"] --> G2["分块 chunker：段落窗口 280 字、重叠 40 字，标题锚 + 确定性 chunk id"]
        G2 --> G3["稀疏检索索引：Elasticsearch ik 分词 + 进程内 BM25（快照+增量）"]
        G2 --> G4["稠密检索索引：bge-m3 单向量（1024 维），余弦相似度精确扫描（n=4073，无 ANN 近似）"]
        G2 --> G5["增量台账 jsonl：行数=修订序，单写者约束，重启重放"]
    end

    subgraph QL["问答链路（8900 在役）"]
        Q0[用户查询] --> Q1["查询向量：bge-m3 文本向量"]
        Q0 --> Q2["稀疏召回：ES-ik 词法 top60"]
        Q1 --> Q3["稠密检索：余弦 top60"]
        Q2 --> Q4["候选池合并：词法序在前、稠密补差去重（60+60）"]
        Q4 --> Q5["重排序：cross-encoder（bge-reranker-v2-m3），约 250ms/次"]
        Q5 --> Q6["证据装配：截断 top_k=8、关联 chunk 元数据、evidence_map"]
        CAR["卡面增量检索（形态 A·opt-in）：卡片库卡面 BM25 top3<br/>命中时向 Q6 续位追加 CARD 条目（基线证据原序原文本保留；<br/>缺省不开启=在役逐位一致）"] -.->|"card_augment=true"| Q6
        Q6 --> Q7["生成：系统词约束只依据证据作答；证据编号标注；证据不足拒答；英文元话语清理"]
        Q7 --> Q8["出口：答案 + 证据映射（doc/chunk/标题）"]
    end
```

以下为现状模块与通用算法名的对照（全部有代码实锚）：

| 链路位置 | 通用算法名 | 本项目实现 | 代码锚 | 状态 |
|---|---|---|---|---|
| 入库 | 文本分块 chunking | 段落窗口 280/重叠 40 + 版本号固化 | `pipeline/chunker.py:67-82` | 在役 |
| 入库 | 数值一致性校验 value-consistency gate | 自研规则（同值×倍率守恒） | `parse_gate.py:83+` | 在役 |
| 检索 | 稀疏检索 sparse retrieval（BM25/ik） | ES + 进程内 BM25 双实现 | `inproc_bm25.py`、`es_lex.py` | 在役 |
| 检索 | 稠密检索 dense retrieval | bge-m3 单向量，余弦精确扫描（**非 ANN/HNSW**） | `adapters/search/dense.py` | 在役 |
| 融合 | 混合检索 hybrid search **RRF 倒数排名融合** | `rrf_fuse_chunks`（检索 API 可选 hybrid 策略） | `adapters/search/rrf_fusion.py` | 在役 |
| 重排 | 交叉编码器重排 cross-encoder rerank | bge-reranker-v2-m3，池 60+60→top8 | `main.py:408-490` | 在役（常驻与否待业主拍板） |
| 重排 | 无重排序形态（纯 BM25 top-k） | 进程内 BM25 top_k | `main.py:390-393` | 可选形态 |
| 后置 | 证据装配 evidence assembly | top_k 截断 + chunk 关联 + 证据清单 | `main.py:803+` | 在役 |
| 后置 | 卡片证据增强 card evidence augmentation | 形态 A 进程内装配分支：卡面 BM25 top3 + 原序保留追加 | `adapters/cards/index.py`、`app/main.py:QA 装配分支` | 代码已入链；**8900 未配置 opt-in=在役行为逐位不变**；上线闸 30 题四阈值 PASS（2026-12-04，stage-index §9） |
| 检索 | 卡面索引 card-face BM25 index | `CardFaceIndex`（schema fail-closed 逐项校验 + master sha16 绑定；复用 inproc BM25 分词器） | `adapters/cards/index.py` | 代码已入链；开工条件同上（opt-in） |
| 生成 | 检索增强生成（RAG）+ 拒答问答 refusal | 提示词对 + fail-closed | `gateway_client.py:305-324` | 在役 |
| 入库 | 增量台账/幂等/单写者 write-ahead ledger | 自研 jsonl 台账 | `pipeline/dyn_store.py` | 在役 |
| 评测 | 配对统计检验（McNemar 精确检验） | 自研固定池消融 `g4_core.py` | `g4_core.py:57-87` | 方法层 |
| 评测 | LLM-as-Judge（双模型交叉评审） | `judge_protocol.py`（system 硬化+纠正重试） | `judge_protocol.py:25-189` | 离线评测 |
| 遥测 | 查询脱敏 logging | 只落哈希不落原文 | `main.py:158` | 在役 |

**明确缺失的通用模块（零代码，不虚标）**：

| 通用模块名 | 用途 | 现状 |
|---|---|---|
| 查询改写 query rewriting | 召回率前置提升 | 无。引入会使 G4/RERUN10 历史基线失效，须重跑消融 |
| 查询扩展 query expansion / HyDE | 稀疏腿 offset 增强 | 无代码 |
| 多轮对话 query rewriting（上下文消指代） | 多轮问答 | 无（无会话状态） |
| MMR 多样化 maximal marginal relevance | 去片段冗余 | 无代码 |
| 置信度估计 / 引用核验 groundedness check | 在线答案校验 | judge 协议仅在离线评测侧 |
| ANN 近邻索引（HNSW/IVF） | 稠密检索提速 | 无（4073 条精确扫描已够用） |
| 多路召回去重合并（MMR 前置形） | 多漏斗融合 | 现仅 2 路固定池合并（自研 build_pool） |
| 反馈闭环（点踩回流/在线学习） | 个性化与调优 | 无（遥测只落哈希，不可用） |

## 二、分模块的贪心图（供对照）

```mermaid
flowchart LR
    Q((查询)) --> AUTH["鉴权与权限裁剪（HMAC 验签 + scope 强制）"]
    AUTH --> READY{"密级就绪判定"}
    READY -- 未就绪 --> REJ[503 拒绝如实]
    READY -- 就绪 --> MEM[("检索共同池 60+60（词法序前、稠密补差）或 RRF 融序")]
```

> 分层时序：AUTH → READY → 检索（稀疏/稠密并行）→ 合并（固定池或 RRF）→ 重排（ 可选）→ 证据装配 → 生成 → 清洗 → 出口。

## 三、预想层（触发后插入现链路的模块，均挂 backlog）

```mermaid
flowchart LR
    Q0((查询)) --> PW["查询预处理：纠错归一、改写、<br/>发起多路改写/扩展（含 HyDE 类）"]:::dashed
    PW --> RET
    RET["现役检索双腿"] --> FUSE["合并/融合"]
    FUSE --> RR["可选重排"]
    RR --> EV["证据装配（现考点）"]
    EVL["MMR 多样化（去冗余）"]::dashed
    EV --> GEN["生成"]
    GEN --> MAPRED["Map-Reduce 归并（跨文档/长文档）"]::dashed
    GEN --> VERI["在线引用核验：judge 协议反哺在线"] ::dashed
    VER --> DISC["渐进式披露（三层下钻：摘要卡→条款→原文）"]::dashed
    GEN --> REC["推荐/个性化（三关未解）"]:::dashed
```

## 三、新增模块的统一上线闸（方法论）

1. 定义离线可重复判据：固定候选池、固定查询集、配对显著性检验
   （复用 `g4_core.py`：doc hit@k 配对 + McNemar 精确检验）；
2. 端到端质量走修复后的 LLM-as-Judge 协议（`judge_protocol.py`：主评 +
   交叉双评审，模型间分歧升级人工抽检）；
3. 延迟成本单独入账（参考已有重排腿 249/288ms p50/p95，M6f 单因子归因已定）。

## 四、预想层时间线（backlog 挂载，等待触发）

| 项 | 插入点 | 前置条件 |
|---|---|---|
| 查询改写（含 HyDE 型，按消融值取舍） | AUTH 后、双腿检索前 | 业主决定；须重跑全套消融 |
| MMR 去冗余 | 重排后、证据装配前 | 判据复用 G4 框架 |
| Map-Reduce 合成 | 跨文档提问/篇章摘要 | 财务线小试暴露此问法后启动 |
| 在线引用核验/置信度 | judge 协议反哺在线（先卡片小试验证） | 卡片小试结果：**预研已收口 +20pp 立项信号成立**（2026-12-04，[预研终档](../artifacts/eval/insightpro-cards-20261203/ask-prestudy-result-20261204.md)）；**实施方案已落地**（形态 A 装配分支 + 独立验收集 30 题上线闸，**2026-12-04 四阈值全 PASS**，见 [stage-index §9](../acceptance/rag-core-stage-index.md)）；**在役开通待业主变更窗**（8900 侧装载制度语料快照 + `IKB_CARD_INDEX` 配置——独立于代码面） |
| 渐进式披露 | 数据层已就绪，纯交互层 | 页面范围（V1.0 外）|
| LLM 推荐系统 | 行为信号留存（现仅哈希）、评测指标、页面范围三关 | 业主单独立项 |
