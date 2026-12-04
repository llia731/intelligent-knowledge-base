# InsightPro 条款卡片小试·业主审核包（2026-12-04）

> 交付物说明与审核操作指引。对应开工单 `insightpro-cards-finance-plan-20261203.md`
> （业主三拍板：财务线 / 初提清单 / 外部 LLM 审核）。本页通篇不含任何"生产数据"
> 声称——全部为 **AI 生成初稿 + LLM 交叉审核** 形态，等待人工审核确认。

## 一、交付内容与文件索引

| 文件 | 说明 | 校验 |
|---|---|---|
| `artifacts/eval/insightpro-cards-20261203/insightpro-cards-master-v2.csv` | **人审主表**（Excel 可开，utf-8-sig）：379 行 × 五字段 + 摘录 + 裁判判值 + 旗标列，含来源轮次列 | 派生自下方 json |
| `INSIGHTPRO-CARDS-MASTER-20261204V2.json` | 机读全量（三段归并 + self_check/judges/needs_reasons/experiment_b 全留痕） | 派生档（源五件 sha 见下） |
| `INSIGHTPRO-CARDS-20261204T010111Z.json` | 批001 原档（152 同 sha） | sha16 `CA82B828FAE9A6F3` |
| `INSIGHTPRO-CARDS-20261204T012802Z.json` | 修复批002（47 长难条款重跑，3000 token） | sha16 `1BEE5DAF0EC4857A` |
| `INSIGHTPRO-CARDS-20261204T013206Z.json` | bad5 变体（禁思考链硬化 system） | sha16 `B10B006D1BD61328` |
| `INSIGHTPRO-CARDS-20261203T093631Z.json` | 冒烟 3 卡原档 | sha16 `D435AED0B24C1838` |
| `INSIGHTPRO-CARDS-NOSELFCHECK-20261204T010844Z.json` | 实验 B（自检扣件增量对照） | sha16 `2DBD02FEDE35777E` |
| `ckpt-judge.jsonl` | 判值重建源（run1 中断前排空 raw 的行如实无 raw） | 行存判值 |
| `ANALYSIS-batch001.md` | 全量分析页（四轮数字 + 工装事故链 + 诚实边界） |

**终账（三段归并，全部 152 原档+本仓双 sha 逐位一致）**：
379 目标 → **378 机提成功（llm_reviewed）+ 1 张 not_machine**（
`bimgis_2047576672800129026:1`，制定目的条款，机提不适格）；needs_human 终值
**6**（并集口径，带来源前缀）；幻觉行（主审全程）**1**（…608131:19，
修复批002 分歧闸拦下，卡面如实保留待人工）。

溯源锚：每卡 `doc_id` + `clause_seq`（12 份行首锚切分的行序）+ `char_start/end`
偏移；页码如实 **null**（解析层无页锚）。原文回查=语料快照
`artifacts/corpus/bimgis-zhidu-2026-11/snapshot.json`（与在役同源已核
`2BB7997B6EB6E3D9`）。

## 二、过滤旗标（v2.csv 列，直接筛）

| 旗标列 | 语义 | 终值 | 建议动作 |
|---|---|---|---|
| `gen_ok=0` | 未产出机卡 | **1 张**（…9026:1 制定目的条款，机提不适格） | 人工补录该卡 |
| `needs_human=1` | 多轮中任一轮双裁判分歧（带来源前缀） | **6 张**（batch001×4 + repair47×2） | **优先人审** |
| `halluc_primary>0` | 主审判有字段级幻觉断言 | **1 张**（…608131:19："例外"字段误标执行依据） | 有值即优先审 |
| `self_demoted_count>0` | 自检降级留人工字段 | 0 | 覆盖人工核字段 |

## 三、抽样建议（成本-置信最优点）

- **总样**：按 doc 分层抽 **38 卡（10%）**，每份 doc 至少 2 张（卡数最少的
  两份合计 9 张也覆盖）。
- 加取：`needs_human=1` 全部 6 张 + not_machine 1 张 + 幻觉卡 1 张 ≈
  全量人审 46 左右，对齐开工单工时口径（350-500 目标下的专家确认 20-40 人时
  的前段取样）。源头轮次（`source_artifact` 列）一并看：repair47/bad5 卡出自
  长难条款组，建议在其内再抽 5。
- 判读锚：卡片字段逐条回原文（`quote` 供快速比对；char offset 供程序跳转）。
  裁判判值（faith=4/5 以下或 needs_human=1）优先。

## 四、升格规则（需要业主拍板的选项）

1. **维持 external-2**：audit_status 停在 `llm_reviewed`，卡片以
   "AI 初稿 + LLM 交叉审核，待人工抽检"态交付；后续按抽样协议逐步升
   human-confirmed。
2. **升格规则制定后批量升格**：业主给出抽样协议（如：每 doc 抽 N 张 +
   needs_human 全量+gen 修复批全量），人审通过后写 human_confirmed 标。
3. **卡片不入生产库**：仅作内部初提清单（与提请案口径一致），等正式
   InsightPro 立项时再定入库链路。

## 五、字段的机器口径（审卡须知）

- 五字段（适用对象/条件/责任主体/时限或限值/例外）：机提自该条原文，**原文
  没有的一律留空**——空≠漏，填而原文无=违规（双裁判 hallucination=0）。
- `原文摘录`=条款原文逐字摘 ≤120 字，可作快速人工对核锚。
- `wenhao` 从标题正则提取（〔年〕号文档名内嵌）；空=标题无文号。
- 自检语义：空字段的 supported=无违规（不适用降级）；demoted=填了但原文
  没有（本批 0 张，如实）。
- gen 失败 47 张已两轮修复（3000 token + 禁思考链硬化 system）终账仅 1 张
  not_machine；`source_artifact` 列=该卡出自哪轮产物（batch001 / repair47 /
  bad5），判值全留痕可回溯。
- 本批全部材料由 AI 生成、LLM 审核，**无任何在役服务触碰**；judge/生成
  全部走内容网关（172.16.12.3:4000），凭据 root:600 env 走内存零打印。

## 六、待业主拍板清单（递延自开工单，实验部分已收口）

1. **升格规则**（§四的三选一或自定义）。
2. **自检扣件生产取舍**：判值面增量≈0（faith +0.045，幻觉行 0=0）、机制面
   自检抓到双裁判未点的 2 处字段越界——三类高风险字段（计费额度/时限/
   例外）保留 vs 全保留 vs 全免。
3. **是否补批**（党群/行政线的三步走第②段）。
4. **推送放行**：本地 commit 栈在积压中，送达 GitHub 须业主当次明示确认。
