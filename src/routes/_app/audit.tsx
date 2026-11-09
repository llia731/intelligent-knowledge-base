import { createFileRoute } from "@tanstack/react-router";
import { useMemo, useRef, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { NeedPerm } from "@/components/app-shell";
import { collectionNames } from "@/lib/kb/collections";
import { useKb } from "@/lib/kb/store";
import type { Trace } from "@/lib/kb/types";
import "./audit-visual.css";
export const Route = createFileRoute("/_app/audit")({
  component: () => (
    <NeedPerm perm="审计日志">
      <AuditBody />
    </NeedPerm>
  ),
});
const TYPES = ["全部操作", "检索查询", "AI 问答", "知识上传", "删除"] as const;
function AuditBody() {
  const traces = useKb((s) => s.traces),
    logs = useKb((s) => s.logs),
    reviews = useKb((s) => s.reviews),
    docs = useKb((s) => s.docs),
    collections = useKb((s) => s.collections);
  const [kind, setKind] = useState<(typeof TYPES)[number]>("全部操作"),
    [actor, setActor] = useState(""),
    [start, setStart] = useState(""),
    [scope, setScope] = useState("*"),
    [page, setPage] = useState(1),
    [expanded, setExpanded] = useState(false),
    [active, setActive] = useState<Trace | null>(null);
  const opener = useRef<HTMLElement | null>(null);
  const icon = (name: string) => (
    <span className={`audit-icon audit-icon-${name}`} aria-hidden="true" />
  );
  const filtered = useMemo(
    () =>
      traces.filter(
        (t) =>
          (kind === "全部操作" || t.kind === kind) &&
          (!actor.trim() ||
            `${t.actor} ${t.query}`.toLowerCase().includes(actor.trim().toLowerCase())) &&
          (!start || t.at.slice(0, 10) >= start) &&
          (scope === "*" || t.collection === scope),
      ),
    [traces, kind, actor, start, scope],
  );
  const pageSize = 4,
    pageCount = Math.max(1, Math.ceil(filtered.length / pageSize)),
    safePage = Math.min(page, pageCount),
    slice = filtered.slice((safePage - 1) * pageSize, safePage * pageSize);
  const pageNumbers = [
    ...new Set(
      pageCount <= 5
        ? Array.from({ length: pageCount }, (_, i) => i + 1)
        : [1, safePage - 1, safePage, safePage + 1, pageCount].filter(
            (n) => n >= 1 && n <= pageCount,
          ),
    ),
  ].sort((a, b) => a - b);
  const scopes = [
    ...new Set([...collectionNames(docs, collections), ...traces.map((t) => t.collection)]),
  ];
  const unhappy = reviews.filter((x) => x.reason.includes("不满意"));
  const stale = docs.filter(
    (d) => d.status === "indexed" && Date.now() - Date.parse(d.updatedAt) > 180 * 86400000,
  );
  const recent = traces.filter(
    (t) =>
      t.kind === "检索查询" &&
      Number.isFinite(Date.parse(t.at)) &&
      Date.parse(t.at) >= Date.now() - 7 * 86400000,
  );
  const timed = recent.filter((t) => Number.isFinite(t.ms));
  const average = timed.length
    ? Math.round(timed.reduce((sum, t) => sum + t.ms, 0) / timed.length)
    : null;
  const zero = recent.filter((t) => !t.hits.length);
  const plotted = [...timed].sort((a, b) => Date.parse(a.at) - Date.parse(b.at)).slice(-7);
  const first = Date.parse(plotted[0]?.at || "") || 0,
    last = Date.parse(plotted.at(-1)?.at || "") || 0,
    max = Math.max(1, ...plotted.map((t) => t.ms));
  const points = plotted
    .map(
      (t) =>
        `${20 + ((Date.parse(t.at) - first) / Math.max(1, last - first)) * 340},${180 - (t.ms / max) * 150}`,
    )
    .join(" ");
  const reset = () => {
    setKind("全部操作");
    setActor("");
    setStart("");
    setScope("*");
    setPage(1);
  };
  return (
    <div className="audit-page">
      <h1 className="page-h">审计日志</h1>
      <p className="page-sub">全链路操作记录与知识库运营分析</p>
      <section className="card audit-filters">
        <label>
          时间范围
          <input
            type="date"
            className="field"
            aria-label="起始日期"
            value={start}
            onChange={(e) => {
              setStart(e.target.value);
              setPage(1);
            }}
          />
        </label>
        <label>
          操作类型
          <select
            className="select"
            aria-label="操作类型"
            value={kind}
            onChange={(e) => {
              setKind(e.target.value as typeof kind);
              setPage(1);
            }}
          >
            {TYPES.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </label>
        <label>
          用户
          <input
            className="field"
            aria-label="用户"
            placeholder="按记录的用户 / 关键词"
            value={actor}
            onChange={(e) => {
              setActor(e.target.value);
              setPage(1);
            }}
          />
        </label>
        <label>
          知识库
          <select
            className="select"
            aria-label="轨迹知识库"
            value={scope}
            onChange={(e) => {
              setScope(e.target.value);
              setPage(1);
            }}
          >
            <option value="*">全部知识库</option>
            {scopes.map((n) => (
              <option key={n} value={n}>
                {n === "全部知识库" ? "全库检索（轨迹范围）" : n}
              </option>
            ))}
          </select>
        </label>
        <div className="audit-filter-actions">
          <button type="button" className="btn" onClick={() => setPage(1)}>
            {icon("query")}查询
          </button>
          <button type="button" className="btn ghost" onClick={reset}>
            {icon("reset")}重置
          </button>
          <button type="button" className="btn ghost" disabled title="审计导出接口未接入">
            {icon("export")}导出
          </button>
        </div>
      </section>
      <section className="card audit-operations">
        <header className="audit-operations-header">
          <h2>操作审计日志</h2>
          <span className="note">共 {filtered.length} 条本地轨迹</span>
        </header>
        <div className="audit-table-scroll">
          <table className="table">
            <colgroup>
              {[22.23, 7.55, 13.25, 26.76, 13.15, 9.32, 7.74].map((n) => (
                <col key={n} style={{ width: n + "%" }} />
              ))}
            </colgroup>
            <thead>
              <tr>
                {["时间", "用户", "操作", "对象", "IP", "状态", "详情"].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {slice.map((t) => (
                <tr key={t.id}>
                  <td>{t.at.replace("T", " ").slice(0, 19)}</td>
                  <td title={t.actor}>{t.actor}</td>
                  <td>{t.kind}</td>
                  <td title={`${t.collection} / ${t.query}`}>
                    {t.collection} / {t.query || "—"}
                  </td>
                  <td title="本地轨迹未采集 IP">—</td>
                  <td title="现有记录没有统一操作状态字段">未记录</td>
                  <td>
                    <button type="button" className="audit-detail" onClick={() => setActive(t)}>
                      展开
                    </button>
                  </td>
                </tr>
              ))}
              {!slice.length ? (
                <tr className="audit-empty">
                  <td colSpan={7}>
                    没有匹配的本地操作轨迹。去检索、问答或上传后再查看；不会填入原型虚构日志。
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
        <div className="pager audit-pager">
          <span>
            显示 {filtered.length ? (safePage - 1) * 4 + 1 : 0}–
            {Math.min(safePage * 4, filtered.length)} 条，共 {filtered.length} 条
          </span>
          <span className="audit-page-buttons">
            <button
              type="button"
              className="btn ghost"
              disabled={safePage === 1}
              onClick={() => setPage(safePage - 1)}
            >
              上一页
            </button>
            {pageNumbers.map((n, i) => (
              <span key={n}>
                {i > 0 && n > pageNumbers[i - 1] + 1 ? <span className="note">…</span> : null}
                <button
                  type="button"
                  className={n === safePage ? "btn" : "btn ghost"}
                  aria-label={`第${n}页`}
                  aria-current={n === safePage ? "page" : undefined}
                  disabled={n === safePage}
                  onClick={() => setPage(n)}
                >
                  {n}
                </button>
              </span>
            ))}
            <button
              type="button"
              className="btn ghost"
              disabled={safePage === pageCount}
              onClick={() => setPage(safePage + 1)}
            >
              下一页
            </button>
          </span>
        </div>
      </section>
      <section className="card audit-timeline">
        <header>
          <h2>全链路检索日志</h2>
          <button
            type="button"
            className="audit-detail"
            aria-expanded={expanded}
            disabled={filtered.length <= 2}
            onClick={() => setExpanded(!expanded)}
          >
            {expanded ? "收起" : "查看全部"}
          </button>
        </header>
        {!filtered.length ? (
          <p className="note audit-no-traces">
            暂无可展示轨迹，未调用或补造模型输出、召回率或 Tokens。
          </p>
        ) : (
          (expanded ? filtered : filtered.slice(0, 2)).map((t) => (
            <article className="audit-trace" key={t.id}>
              <div className="audit-trace-head">
                <b>{t.actor}</b>
                <small>{t.at.replace("T", " ").slice(0, 19)}</small>
                <span className="tag">{t.kind}</span>
              </div>
              <p>问题：{t.query || "—"}</p>
              <div className="audit-trace-body">
                <p>
                  本地片段：
                  {t.hits.length
                    ? t.hits.map((h, i) => (
                        <span key={h.title + i}>
                          {i ? "、" : ""}
                          {h.title}（词频匹配分 {h.score}）
                        </span>
                      ))
                    : "无命中"}
                </p>
                <p>记录的输出：{t.answer || "未记录"}</p>
                <p>本地耗时：{t.ms}ms · Tokens：未采集。词频分不是语义相关度。</p>
              </div>
            </article>
          ))
        )}
      </section>
      <div className="audit-monitor-grid">
        <section className="card audit-performance">
          <header>
            <h2>检索性能监控</h2>
            <span className="note">近7天本地检索轨迹</span>
          </header>
          <div className="audit-metrics">
            {[
              ["平均响应时间", average === null ? "—" : average + "ms"],
              ["平均召回率", "未采集"],
              ["答案点击率", "未采集"],
              [
                "零结果率",
                recent.length ? ((zero.length / recent.length) * 100).toFixed(1) + "%" : "—",
              ],
            ].map(([name, value]) => (
              <article key={name}>
                <p>{name}</p>
                <b data-audit-metric={name}>{value}</b>
              </article>
            ))}
          </div>
          <div className="audit-charts">
            <section>
              <h3>响应时间趋势（ms）</h3>
              <p className="note">最多最近7条实际本地记录；不是集群监控</p>
              {plotted.length >= 2 ? (
                <svg viewBox="0 0 400 200" role="img" aria-label="实际本地耗时折线">
                  <path d="M20 10V180H380" fill="none" stroke="#e2e6ec" />
                  <polyline points={points} fill="none" stroke="#1d6cff" strokeWidth="2" />
                </svg>
              ) : (
                <p className="audit-chart-empty">暂无足够的本地耗时记录</p>
              )}
            </section>
            <section>
              <h3>召回率 / 点击率 / 零结果率趋势</h3>
              <p className="audit-chart-empty">
                缺少评估真值、点击事件与指标协议，未生成示意曲线。
              </p>
            </section>
          </div>
        </section>
        <section className="card audit-badcases">
          <header>
            <h2>Bad Case 闭环</h2>
            <span className="note">{unhappy.filter((x) => x.status === "open").length} 待处理</span>
          </header>
          {!unhappy.length ? (
            <p className="note">暂无本地不满意反馈</p>
          ) : (
            unhappy.slice(0, 3).map((x) => (
              <article key={x.id}>
                <b>{x.title}</b>
                <p>{x.reason}</p>
                <span className="tag">
                  {x.status === "open" ? "待处理" : x.status === "passed" ? "已通过" : "已拒绝"}
                </span>
                <div>
                  <button
                    type="button"
                    className="btn ghost"
                    disabled
                    title="正式反馈闭环实体未接入"
                  >
                    补充知识
                  </button>
                  <button
                    type="button"
                    className="btn ghost"
                    disabled
                    title="不能把内容审核状态当成反馈忽略状态"
                  >
                    忽略
                  </button>
                </div>
              </article>
            ))
          )}
          <p className="note">现有 Review 状态仅如实展示；转交、忽略、补充与闭环服务未接入。</p>
          <button type="button" className="btn ghost" disabled>
            查看全部 Bad Case
          </button>
        </section>
      </div>
      <div className="audit-bottom-grid">
        <section className="card audit-evolution">
          <header>
            <h2>知识自进化</h2>
            <button type="button" className="btn ghost" disabled title="规则服务未接入">
              配置规则
            </button>
          </header>
          <div className="audit-evolution-card">
            <h3>过时内容提示</h3>
            <p>检测到 {stale.length} 篇文档超过 180 天未更新。</p>
            <p>
              {stale
                .slice(0, 2)
                .map((x) => x.title)
                .join("、") || "当前没有符合条件的本地文档"}
            </p>
            <button type="button" className="btn ghost" disabled>
              复核
            </button>
          </div>
          <div className="audit-evolution-card">
            <h3>热门检索建议入库</h3>
            <p>近7天出现 {zero.length} 次本地零结果检索；未生成 FAQ。</p>
            <button type="button" className="btn ghost" disabled title="FAQ 服务未接入">
              生成 FAQ
            </button>
          </div>
        </section>
        <section className="card audit-gaps">
          <header>
            <h2>知识缺口报告</h2>
            <button type="button" className="btn ghost" disabled title="覆盖度评估服务未接入">
              导出报告
            </button>
          </header>
          {collectionNames(docs, collections)
            .slice(0, 3)
            .map((name) => (
              <article key={name}>
                <b>{name}</b>
                <span className="note">覆盖度未采集</span>
                <p>缺口分析服务未接入，不展示原型百分比。</p>
              </article>
            ))}
        </section>
      </div>
      <section className="card audit-local-records">
        <h2>系统记录（独立本地列表）</h2>
        <p className="note">
          上方筛选仅作用于轨迹，以下原始本地操作列表独立保留。IP/统一状态/正式反馈/指标与业务时区仍待协议确认。
        </p>
        <div className="audit-table-scroll">
          <table className="table">
            <thead>
              <tr>
                <th>操作人</th>
                <th>动作</th>
                <th>对象</th>
                <th>结果</th>
              </tr>
            </thead>
            <tbody>
              {logs.slice(0, 8).map((x) => (
                <tr key={x.id}>
                  <td>{x.actor}</td>
                  <td>{x.action}</td>
                  <td>{x.target}</td>
                  <td>{x.result}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <Dialog.Root
        open={Boolean(active)}
        onOpenChange={(open) => {
          if (!open) setActive(null);
        }}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="audit-backdrop" />
          <Dialog.Content
            className="audit-dialog"
            onOpenAutoFocus={() => {
              opener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(e) => {
              e.preventDefault();
              opener.current?.focus();
            }}
          >
            <Dialog.Title>{active?.kind}</Dialog.Title>
            <Dialog.Description>
              {active?.actor} · {active?.collection} · {active?.ms}ms（本地记录）
            </Dialog.Description>
            <p>查询：{active?.query || "—"}</p>
            <p>{active?.answer || "无回答"}</p>
            <p className="note">本地词频匹配分（非语义相关度）</p>
            <ul>
              {active?.hits.map((h, i) => (
                <li key={h.title + i}>
                  {h.title} · {h.score}
                </li>
              ))}
            </ul>
            <Dialog.Close className="btn">关闭</Dialog.Close>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
