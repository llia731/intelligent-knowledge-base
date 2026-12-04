# InsightPro 形态 A 在役开通·变更窗工作单（P0 预备件，未授权零执行）

日期：2026-12-04（周末预备）。状态：**零在役操作**——本档只是把上线闸通过后的
P0 步骤做成可执行工单，等待业主变更窗授权。对照：上线闸四阈值全部 PASS
（[stage-index §9](../acceptance/rag-core-stage-index.md)）。

## 一、授权边界（什么时候才能动）

- 本工单任一步骤执行前**必须**有业主当次明示变更窗授权（2026-12-04 晚间放行令
  的"自主推进"边界是**评测侧不接触在役**，本工单属在役变更，需专项授权）。
- 红线对照：不影响 152 上其他项目与用户使用；变更全程可回滚；回退路径先验证。

## 二、变更内容（两件，可独立回滚）

1. **制度语料快照装载**（P0 主件）：在役 8900 通过 M10 ingestion commit 链装载
   制度语料快照（箱侧 `/tmp/insightpro-e2e/snapshot.json`+manifest，sha256 前缀
   `2bb7997b6eb6e3d9`，89 文档 / kb `kb_bimgis_zhidu_v1`）——commit → ES 写入 →
   台账推进（`_i<n>`）→ dense 增量重建（`IKB_DENSE_AUTO_REBUILD=1` 已开通）。
   - 风险点：8900 在役现台账 3 行（i3）；新装载为 i4+；dense 缓存将原子续写
     （`IKB_DENSE_VECTOR_CACHE=/data/ikb/app/eval/dense-v1-bge-m3.npy`）。
2. **卡片证据腿开通**（形态 A opt-in）：8900 派生并配置 `IKB_CARD_INDEX`
   （从装载后语料重新派生卡片索引——**2026-12-04 晚演练更新**：闸内
   cardindex `81F4F569E0F54224` 当下与「装载语料口径限制派生」**逐位等价**
   （总档 2030 卡 doc 集 ⊆ 装载快照 doc 集，`doc_not_in_scope=0`，详见 §五
   更新块）；在役开通时仍按 `--restrict-doc-ids` 重跑派生命令、产物 sha16
   入台账，属例行刷新），`card_augment` 请求级参数
   对外渐进：先仅控制组带参，再全量。
   - 缺省时行为逐位不变（单测锚定）；不会"自动打开"。

## 三、执行序（授权后）

| # | 步骤 | 验证 |
|---|---|---|
| 0 | 基线留存：8900/8901 health 全文 + telemetry 当前偏移 + 台账行数（3）+ dense 缓存 sha | 快照留档 |
| 1 | 装载制度语料快照（单 commit、单写者） | commit 响应 indexed/revision 推进、ES 命中新语料控制探针 |
| 2 | 密语料控制问题验收（`预研 runner` 同款 6-10 题 A/B/C 混排限流重跑） | 与评测基线方向一致（触锚、拒答语义无回归） |
| 3 | 派生在役卡片索引 + `IKB_CARD_INDEX` 单实例配置 + health 注记核（ready+count+sha） | 8901 不配置（双形态对照保留） |
| 4 | 卡片腿实弹：`card_augment=true` 6 题小样（A3/B2/C1）| 装配语义=基线原序保留 + CARD 追加；notes 呈现 |
| 5 | 回滚演练确认：删 env 行 + restart → 缺省逐位回归；台账回退路径（备份 ledger + ES 快照） | 回滚快照留存 |
| 6 | 台账入 stage-index（含 sha16 链与哨兵记录） | —— |

## 四、回滚

- 语言快照级：台账 `dyn-ledger.jsonl` 行前备份 + 删除行重放不适用于 ES 回写——
  ES 侧以 alias/索引 snapshot（若 ES 未配快照仓则按 commit 时间维度的 `_i<n>` 排序
  另行设计，**装载前先落 ES 快照方案**——步骤 0 加做）；卡片腿：摘 env 即回缺省。
- 每步失败即停：fail-closed 契约（commit 事务性回滚/503）已由 M10 负例锚定。

## 五、未决项（需业主勾选后进入准备→执行）

> 2026-12-04 晚更新：**未决项 2 已由评测侧演练实证解决**（零在役动作）——
> `tools/build_card_index.py` 增加 `--restrict-doc-ids` 白名单参数（含 4 项
> 单测：restrict 收窄语义/空派生 fail-closed/sha16 绑定/跳过分支守恒），
> 用装载快照 89 doc id 清单实测：**总档 2030 卡全部落在装载语料 doc 集内
> （doc_not_in_scope=0）**，限制派生卡集与闸内索引（`81F4F569E0F54224`，1886 卡）
> **逐位一致**——即"装载语料口径"与"总档口径"当下无差，工单二-2 建议口径
> 与现成索引等价；语料再扩容后重跑同命令即为例行刷新。演练件：
> `artifacts/eval/insightpro-cards-20261203/rollout-doc-ids-20261204.json`
> （快照 89 doc id，箱侧 snapshot sha256 前缀 `2bb7997b`）+
> `ragcore-card-index-rollout-drill-20261204.json`（sha16 `9B677538B4110D39`，
> 卡集与 `81F4F569E0F54224` 逐位同，仅 meta 时间戳不同——建议在役派生时
> 以重跑命令输出为准）。

1. 授权窗口与执行时刻（建议低峰）。
2. ~~卡片索引用"总档口径（1886 卡）"还是"在役装载语料口径"？~~ **已实测等价**
   （本文 2026-12-04 晚更新；总档 doc 集当前与装载快照 doc 集逐一同域，
   `doc_not_in_scope=0`；后续语料扩容按 `--restrict-doc-ids=装载 doc 清单`
   重跑保持口径纪律）。
3. `card_augment` 对外开放策略（先内测带参还是直接缺省 true——**建议默认仍 false**，
   由前端显式启用，保持回滚面最小）。
4. ES 快照能力确认（回滚方案前置依赖）。
