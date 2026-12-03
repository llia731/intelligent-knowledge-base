# 算法层架构图：当前实态与预想路线（2026-12-03）

> 数据源=代码锚点逐行核实（`ragcore/app/main.py`、`adapters/`、`pipeline/`），
> 非设计愿望图；预想层（虚线）全部挂在 backlog 待批项上，标注触发条件。
> 指标口径统一为 external-2（golden AI 代理复核，非人工终审）。
> 方法论总闸：**任何新算法腿进生产前一律走 G4 式固定池单因子消融 +
> 修好的裁判协议判分，无例外。**

## 图一：当前算法层实态（在役 8900，rerank=on 形态 A）

```mermaid
flowchart TB
    subgraph ING["入库算法 lane（commit/plan）"]
        PG["parse_gate 解析门禁<br/>R1 行缝合 / R3 同值×倍率守恒<br/>+ advisory 计数<br/>(parse_gate.py:83↔2c75f0f)"] --> CH["chunker 分块<br/>CHUNK_VERSION para-280-40-v1<br/>heading 锚 + ck_doc:seq 序号"]
        CH --> ES1["ES-ik 词法索引<br/>ikb_chunks_v1"]
        CH --> BM25B["进程内 BM25<br/>(快照+台账增量, inproc_bm25.py)"]
        CH --> DC["dense 向量缓存<br/>bge-m3·1024维·n=4073<br/>append 原子续写<br/>对不齐 fail-closed 拒载"]
        CH --> LED["DYN 台账(jsonl)<br/>行数=修订序"]
    end

    subgraph QA["问答算法 lane（8900 在役实态）"]
        Q[query] --> EMB["Query Embedding<br/>bge-m3 温度0"]
        Q --> LEX["ES-ik 词法腿<br/>lex60"]
        QV[query 向量] --> DN["dense 余弦<br/>top60"]
        LEX60[ES lex top60] --> POOL
        DN --> POOL["固定池装配 60∪60<br/>(build_pool 镜像 _qa_retrieve_rerank)"]
        POOL --> RR["交叉编码器重排<br/>bge-reranker-v2-m3<br/>/rerank 网关 ~250ms"]
        POOL -.->|blue 池序前缀<br/>消融对照| POOL2["池序前缀 top_k"]
        RR --> TOPK["top_k=8 证据"]
        RR --> TOPK["top_k=8 证据"]
        TOPK --> GEN["生成(在役同源提示词)<br/>QA_SYSTEM_PROMPT<br/>【eN】引用语义 + sanitize<br/>answer_status=generated /<br/>refused_no_evidence(不编造)"]
        GEN --> OUT["evidence_map 回链<br/>doc/chunk/heading"]
    end
    TELE["遥测: query/scope 只落哈希<br/>在线数据不作质量声称"] -.约束.-> GEN
```

## 图二：预想层（虚线 = 待批，实线=已在代码）

```mermaid
flowchart TB
    subgraph NOW["当前（V1.0 在役）"]
        A1["词法腿: ES-ik + inproc BM25"]
        A2["dense 腿: bge-m3 inproc cos"]
        A3["RRF 融合(hybrid)"]
        A4["QA 证据重排(交叉编码器)"]
        A5["生成: 系统/证据双提示词+拒答+清洗"]
        A6["台账重放+单写者 commit 闭环"]
    end
    subgraph NEXT["预想层（backlog 待批, 非现design）"]
        F1["🟡P1 InsightPro 条款卡片<br/>条号锚切段→九字段机提<br/>LLM 交叉审核(audit=llm_reviewed)"] :: dashed
        F2["🟡P1 渐进式披露<br/>三层: 摘要卡→条款→原文<br/>数据层就绪, 卡在页面范围/交互"] :: dashed
        F3["🟠P2 Map-Reduce 合成<br/>跨文档对比/篇章摘要<br/>触发=财务线小试暴露此类问法<br/>reduce 证据链下传【eN】"] :: dashed
        F4["⚪LLM 推荐系统(占位)<br/>三卡点: 行为信号留存(现仅哈希)<br/>评测口径未立/页面范围外<br/>等业主要求再立项"] :: dotted
    end
    NOW --> NEXT
```

## 图三：完整算法链路（前置/检索/后置三段实态标注）

> 🟩=在役（代码+在役实测）｜🟡待批（backlog）｜❗缺失零代码（如实，不冒充）。

```mermaid
flowchart LR
    Q0((query)) --> P1
    subgraph PREL["前置层"]
        P1["🟩鉴权/scope 天花板强制<br/>(scope.py:47-71, main.py:382-388)"]
        P2["🟩策略就绪校验: dense 未就绪→503<br/>不冒充 (main.py:600-608)"]
        PIN["🟩入库前置 lane: parse_gate R1/R3 +<br/>commit 事务/幂等/单写者 (已实役)"]
    end
    PREM["❗查询预处理链<br/>(归一/纠错/改写/扩展/多轮指代)<br/>零代码——注记: 引入会使 G4/RERUN10<br/>历史基线失效须重跑消融"]:::missing
    subgraph RETL["检索/融合层"]
        RET1["🟩ES-ik lex60 + dense cos60"]
        RET2["🟩融合: QA 重排腿=固定池60∪60 (build_pool)<br/>hybrid=RRF (rrf_fuse_chunks)"]
    end
    subgraph POSTL["后置层"]
        POST2["🟩top_k 截断 + join_hits + evidence_map"]
        GEN["🟩生成护栏: 拒答fail-closed +<br/>low_evidence 注记 + sanitize_answer"]
        MMR["🟡多样化去冗余(MMR) 待批"]:::missing
        VER["🟡后置引用核验/置信度<br/>❗judge_protocol 仅评测侧, 在线零代码"]:::missing
    end
    subgraph FUT["预想段(触发后)"]
        F3["🟡Map-Reduce 合成"]:::dashed
        F4A["🟡推荐/个性化 占位(三关未解)"]:::dashed
    end
    Q0 --> P1
    P1 --> P2 --> RET1
    RET1 --> RET2
```

## 前置/后置模块逐项实态（先"有无"后"好坏"，不冒充）

**前置层**：
- 🟩 在役：HMAC/scope 验签与天花板强制（`security/scope.py:47-71`、
  `main.py:382-388`）；策略就绪校验（dense 未就绪→503 fail-closed，不冒充）；
- 🟩 入库前置（parse_gate R1/R3、commit 事务/幂等/单写者——属入库 lane，已实役）；
- ❗查询预处理链（归一化/纠错/改写/扩展/多轮指代）**零代码**——注记：当前
  检索双腿的 G4/RERUN10 历史基线都建立在"query 原样进双腿"上，任何改写腿
  进场都会使既有消融结论失效，须重跑对照——这正是方法闸存在的意义。

**后置层**：
- 🟩 在役：top_k 截断、join_hits 关联、evidence_map（doc/chunk/heading 回链）、
  拒答 fail-closed、generated_low_evidence 注记、sanitize_answer
  （英文元话语清理，refusal 路径不经过，`presentation.py:143`）；
- 🟡 虚线待批：MMR 多样性去冗余（无代码）；后置引用核验/置信度（❗
  judge_protocol 仅评测侧离线使用，在线校验零代码）；Map-Reduce 合成段
  （触发后插入证据装配与生成之间）；多轮对话（涉及 API 行为与状态管理，
  需业主单独立项，现全链路零代码）。

**本轮新增 backlog 三行（同轮 commit）**：MMR 去冗余（P2，判分复用 G4
固定池消融方法学）；后置引用核验实役化（评测侧协议反哺在线——先在卡片
小试验证成本与稳定性再议上线）；多轮对话规划（API 行为与状态管理，
未立项不冒充）。

## 组件清单与代码锚（全部实证）

| # | 组件 | 代码锚 | 状态 |
| 1 | chunker（para-280-40，含 CHUNK_VERSION） | `pipeline/chunker.py:67-82`，`main.py:57` | 在役 |
| 2 | in-proc BM25 词法腿 | `adapters/search/inproc_bm25.py`，`main.py:125` | 在役 |
| 3 | ES-ik 词法腿（hybrid 优先） | `main.py:209-211` | 在役 |
| 4 | dense 腿（bge-m3 1024d inproc cosine，n=4073） | `main.py:222-256`, `246` | 在役 |
| 5 | **RRF 融合**（hybrid 策略；rrf fail-safe 注记） | `rrf_fusion.py`，`main.py:665-673` | 在役 |
| 6 | QA 证据重排腿（bge-reranker-v2-m3，池60∪60→top8） | `_qa_retrieve_rerank` `main.py:408+` | 在役，**待拍板常驻** |
| 7 | 关重排生产形态（B 臂） | `retrieve_hits` → inproc BM25，`main.py:390-393` | B 侧通用 |
| 8 | 生成端（QA_SYSTEM_PROMPT + 证据 800 截断 + 拒答 + sanitize） | `gateway_client.py:305-324`，`main.py:809+` | 在役 |
| 9 | 解析门禁 R1/R3（行缝合/同值×倍率守恒 advisory） | `parse_gate.py:83+`，commit `2c75f0f` | 在役 |
| 10 | 台账重放/单写者/幂等（M10/M10.1/M11） | `main.py:176-220`，`pipeline/dyn_store.py` | 在役 |
| 11 | G4 固定池消融方法学 + 裁判协议 `judge_protocol.py` | `g4_core.py` + `judge_protocol.py:25-189` | 方法层（已验证） |
| 12 | telemetry 只落哈希 | `main.py:158`，health notes | 在役 |

**诚实边界**：全部指标=external-2（golden agent-reviewed / LLM 交叉裁判），
无 human-confirmed 层；生成端只有单轮 QA + 无多轮对话算法腿；
"推荐/个性化"类组件**一行代码都没有**（不冒充存在）。

## 闭括号：预想层三行正式挂 backlog（待业主圈定触发条件后实施）

1. Map-Reduce 合成链（P2，触发=财务线小试暴露跨文档对比问法；
   reduce 层必须证据链下传）；
2. 渐进式披露（P1，数据层已就绪，交互素材含卡片/条款树，先看小试评审结果）；
3. 基于 LLM 的推荐（占位：信号留存合规、评测指标、V1.0 页面范围三关未解）。
