# 算法层目标态架构图（预想版，2026-12-03）

> 阅读 30 秒版：**绿色 = 已上在役的算法模块；橙色 = 已挂 backlog、有触发条件的规划模块；灰色 = 占位（前置条件未解，不启动）**。
> 现状逐模块代码锚见 `algorithm-layer-architecture-20261203.md`；本页只回答"整条链最终长什么样、还缺哪几块"。
> 统一上线闸：任何橙色模块上线前，须过固定候选集单因素消融（McNemar 配对）+ 离线双裁判评审（G4 方法闸），无例外。

## 目标态全景

```mermaid
flowchart LR
    Q([用户查询]) --> AUTH
    subgraph PRE["① 前置层"]
        AUTH["鉴权与权限裁剪<br/>HMAC 验签 + scope 天花板"]:::ok
        READY["策略就绪校验<br/>未就绪一律 503 拒答"]:::ok
        QP["查询预处理<br/>纠错归一 / 改写 / 扩展 HyDE<br/>多轮指代消解"]:::todo
    end
    subgraph RET["② 检索与融合"]
        SR["稀疏检索<br/>BM25（ES-ik / 进程内）"]:::ok
        DR["稠密检索<br/>bge-m3 余弦（精确扫描）"]:::ok
        FU["融合<br/>RRF 倒数排名融合 / 固定池合并"]:::ok
    end
    subgraph POST["③ 重排与后置"]
        RR["交叉编码器重排<br/>bge-reranker-v2-m3"]:::ok
        MMR["MMR 去冗余<br/>（证据片段多样化）"]:::todo
        EV["证据装配<br/>top-k 截断 + 证据清单（doc/chunk/标题）"]:::ok
        VER["在线引用核验与置信度<br/>groundedness check（离线评审协议反哺）"]:::todo
    end
    subgraph GENL["④ 生成与呈现"]
        GEN["检索增强生成（RAG）<br/>只依据证据作答 / 证据不足拒答"]:::ok
        MRED["Map-Reduce 跨文档合成<br/>（归并时证据编号必须下传）"]:::todo
        OUT["答案 + 证据回链"]:::ok
        DISC["渐进式披露<br/>摘要卡 → 条款 → 原文 三层下钻"]:::todo
        REC["推荐 / 个性化（占位）"]:::parked
    end
    Q --> AUTH --> READY --> QP
    QP --> SR
    QP --> DR
    SR --> FU
    DR --> FU
    FU --> RR --> MMR --> EV
    EV --> GEN
    EV -.跨文档问法触发.-> MRED --> GEN
    GEN --> OUT
    GEN --> VER --> OUT
    OUT --> DISC
    REC -.-> OUT
    classDef ok fill:#e8f5e9,stroke:#1b5e20,stroke-width:2px,color:#1b5e20;
    classDef todo fill:#fff3e0,stroke:#e65100,stroke-width:2px,stroke-dasharray:6 4,color:#e65100;
    classDef parked fill:#eceff1,stroke:#78909c,stroke-dasharray:3 4,color:#455a64;
```

## 三种颜色的含义（逐条）

| 颜色 | 含义 | 本图上的节点 |
|---|---|---|
| 🟩 绿·实线 | **已在役**：有代码、在 8900 实跑、经消融/回归验证 | 鉴权裁剪、策略校验、稀疏/稠密检索、融合、交叉编码器重排、证据装配、RAG 生成+拒答、答案回链 |
| 🟧 橙·虚线 | **规划已挂载**（backlog 有行、有触发条件，未写一行代码） | 查询预处理、MMR 去冗余、Map-Reduce 跨文档合成、在线引用核验、渐进式披露 |
| ⬜ 灰·虚线 | **占位不启动**：前置硬关未解 | 推荐/个性化（行为信号留存/评测口径/页面范围三关） |

## 各橙色模块的一句话说明（为什么缺、什么时候补）

1. **查询预处理**：当前 query 原样进双腿，历史基线都建立在这上面——改写腿进场即须全套消融重跑，属"能用但不能随手加"；
2. **MMR 去冗余**：top-8 证据偶有同文档重复占位，去冗余可提证据利用率；插入点在重排后、装配前，判分复用 G4 框架；
3. **Map-Reduce 跨文档合成**："A 办法和 B 细则审批权限差异"这类跨文档问法目前单池作答会偏；等财务线卡片小试暴露真实此类问法后启动；
4. **在线引用核验**：离线评审（LLM-as-Judge 双裁判）已在用，反哺到线上做答案出机前核验，先在条款卡片小试验证成本；
5. **渐进式披露**：数据三层（快照→chunk→条款）已天然就绪，卡的是产品页面范围（V1.0 原型未定义下钻交互）。

## 边界备注

- **入库链路（解析门禁 → 分块 → 双索引 → 增量台账）本图省略**：预想层不改动入库 lane，只在问答侧插装；
- 图上没有的通用模块（ANN 索引/HNSW、反馈闭环在线学习、多路召回去重合并的更激进形态）**目前不规划**，原因：语料规模 n=4073 精确扫描已够用、遥测只落哈希无反馈信号——如实记录，不画"想象组件"。
