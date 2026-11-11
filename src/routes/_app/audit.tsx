import { createFileRoute, Link } from "@tanstack/react-router";
import { useState } from "react";
import { Download, Search, Activity, AlertCircle } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { PageTitle, Panel, NeedPerm } from "@/components/app-shell";
import { useKb } from "@/lib/kb/store";
import { useCan } from "@/lib/kb/use-can";
import { formatTime } from "@/lib/utils";

export const Route = createFileRoute("/_app/audit")({ component: AuditPage });
const TYPES = ["全部操作", "检索查询", "AI 问答", "知识上传", "删除"];
const field = "min-h-10 rounded-md border border-line bg-card px-3 text-sm";
function downloadCsv(filename: string, rows: unknown[][]) {
  const data = rows
    .map((row) =>
      row
        .map(
          (value) =>
            `"${String(value ?? "")
              .replace(/^[=+@-]/, "'$&")
              .replaceAll('"', '""')}"`,
        )
        .join(","),
    )
    .join("\r\n");
  const url = URL.createObjectURL(new Blob(["\uFEFF", data], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function AuditPage() {
  const traces = useKb((s) => s.traces),
    reviews = useKb((s) => s.reviews),
    docs = useKb((s) => s.docs);
  const can = useCan();
  const [type, setType] = useState(TYPES[0]),
    [actor, setActor] = useState(""),
    [collection, setCollection] = useState("全部知识库"),
    [from, setFrom] = useState(""),
    [to, setTo] = useState("");
  const [page, setPage] = useState(1),
    [open, setOpen] = useState<string | null>(null);
  const rows = traces.filter(
    (row) =>
      (type === TYPES[0] || row.kind === type) &&
      (!actor || row.actor.includes(actor)) &&
      (collection === "全部知识库" || row.collection === collection) &&
      (!from || row.at >= new Date(`${from}T00:00:00`).toISOString()) &&
      (!to || row.at <= new Date(`${to}T23:59:59.999`).toISOString()),
  );
  const current = traces.find((row) => row.id === open);
  const pages = Math.max(1, Math.ceil(rows.length / 8)),
    currentPage = Math.min(page, pages);
  const searchRows = rows.filter((row) => row.kind === "检索查询");
  const zero = searchRows.filter((row) => row.hits.length === 0);
  const timed = rows.filter((row) => row.ms > 0);
  const avg = timed.length
    ? Math.round(timed.reduce((sum, row) => sum + row.ms, 0) / timed.length)
    : null;
  const bad = reviews.filter((item) => item.reason.includes("不满意"));
  const stale = docs.filter(
    (doc) =>
      doc.status === "indexed" && Date.now() - new Date(doc.updatedAt).getTime() > 180 * 86400000,
  );
  const days = Array.from({ length: 7 }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() - 6 + i);
    const day = d.toLocaleDateString();
    const list = rows.filter((row) => new Date(row.at).toLocaleDateString() === day);
    return {
      day: `${d.getMonth() + 1}/${d.getDate()}`,
      平均耗时: list.length ? Math.round(list.reduce((s, r) => s + r.ms, 0) / list.length) : null,
      操作次数: list.length,
    };
  });
  if (!can("审计日志")) return <NeedPerm perm="审计日志">{null}</NeedPerm>;
  function exportRows() {
    downloadCsv("审计日志.csv", [
      ["时间", "用户", "类型", "知识库", "问题 / 对象", "召回数", "耗时ms"],
      ...rows.map((r) => [r.at, r.actor, r.kind, r.collection, r.query, r.hits.length, r.ms]),
    ]);
  }
  return (
    <div>
      <PageTitle kicker="知识运营" title="审计日志">
        <p className="text-sm text-muted">全链路操作记录与知识库运营分析</p>
      </PageTitle>
      <Panel className="p-5">
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
          <label className="text-xs text-muted">
            开始日期
            <input
              type="date"
              aria-label="开始日期"
              value={from}
              onChange={(e) => {
                setFrom(e.target.value);
                setPage(1);
              }}
              className={`${field} mt-2 w-full`}
            />
          </label>
          <label className="text-xs text-muted">
            结束日期
            <input
              type="date"
              aria-label="结束日期"
              value={to}
              onChange={(e) => {
                setTo(e.target.value);
                setPage(1);
              }}
              className={`${field} mt-2 w-full`}
            />
          </label>
          <label className="text-xs text-muted">
            操作类型
            <select
              aria-label="操作类型"
              value={type}
              onChange={(e) => {
                setType(e.target.value);
                setPage(1);
              }}
              className={`${field} mt-2 w-full`}
            >
              {TYPES.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
          </label>
          <label className="text-xs text-muted">
            用户
            <input
              aria-label="用户"
              placeholder="搜索操作人"
              value={actor}
              onChange={(e) => {
                setActor(e.target.value);
                setPage(1);
              }}
              className={`${field} mt-2 w-full`}
            />
          </label>
          <label className="text-xs text-muted">
            知识库
            <select
              aria-label="知识库"
              value={collection}
              onChange={(e) => {
                setCollection(e.target.value);
                setPage(1);
              }}
              className={`${field} mt-2 w-full`}
            >
              {[
                "全部知识库",
                ...new Set(traces.map((t) => t.collection).filter((c) => c !== "全部知识库")),
              ].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
        </div>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-muted">筛选即时生效 · 记录当前浏览器内的实际操作</p>
          <div className="flex gap-2">
            <button
              className={field}
              onClick={() => {
                setType(TYPES[0]);
                setActor("");
                setCollection("全部知识库");
                setFrom("");
                setTo("");
                setPage(1);
              }}
            >
              重置
            </button>
            <button className={`${field} flex items-center gap-2`} onClick={exportRows}>
              <Download className="size-4" />
              导出
            </button>
          </div>
        </div>
      </Panel>
      <Panel className="mt-5 overflow-hidden">
        <div className="flex justify-between border-b border-line p-5">
          <h2 className="font-semibold">操作审计日志</h2>
          <span className="text-xs text-muted">共 {rows.length} 条记录</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[740px] text-left text-sm">
            <thead className="bg-paper text-xs text-muted">
              <tr>
                {["时间", "用户", "操作", "对象", "召回切片", "耗时", "详情"].map((t) => (
                  <th className="px-4 py-3 font-medium" key={t}>
                    {t}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.slice((currentPage - 1) * 8, currentPage * 8).map((r) => (
                <tr key={r.id} className="border-t border-line">
                  <td className="px-4 py-3">{formatTime(r.at)}</td>
                  <td className="px-4 py-3">{r.actor}</td>
                  <td className="px-4 py-3">{r.kind}</td>
                  <td className="max-w-64 truncate px-4 py-3">{r.query}</td>
                  <td className="px-4 py-3">{r.hits.length}</td>
                  <td className="px-4 py-3">{r.ms} ms</td>
                  <td className="px-4 py-3">
                    <button className="text-teal" onClick={() => setOpen(r.id)}>
                      展开
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!rows.length && (
          <div className="p-10 text-center text-sm text-muted">
            <Search className="mx-auto mb-3 size-7" />
            暂无符合条件的操作记录。检索、提问或上传后会记录在这里。
          </div>
        )}
        <div className="flex items-center justify-between border-t border-line px-5 py-3 text-xs text-muted">
          <span>
            第 {currentPage} / {pages} 页
          </span>
          <div className="flex gap-2">
            <button
              className={`${field} disabled:opacity-40`}
              disabled={currentPage <= 1}
              onClick={() => setPage(currentPage - 1)}
            >
              上一页
            </button>
            <button
              className={`${field} disabled:opacity-40`}
              disabled={currentPage >= pages}
              onClick={() => setPage(currentPage + 1)}
            >
              下一页
            </button>
          </div>
        </div>
      </Panel>
      <h2 className="mb-4 mt-6 flex items-center gap-2 font-semibold">
        <Activity className="size-4" />
        检索性能监控
      </h2>
      <div className="grid gap-4 sm:grid-cols-4">
        {[
          ["平均响应时间", avg === null ? "—" : `${avg} ms`],
          ["有结果的检索", String(searchRows.length - zero.length)],
          [
            "零结果率",
            searchRows.length ? `${((zero.length / searchRows.length) * 100).toFixed(1)}%` : "—",
          ],
          ["不满意反馈", String(bad.length)],
        ].map(([label, value]) => (
          <Panel className="p-5" key={label}>
            <p className="text-xs text-muted">{label}</p>
            <p className="mt-3 text-2xl font-semibold tabular-nums">{value}</p>
          </Panel>
        ))}
      </div>
      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        {(
          [
            ["平均耗时", "响应时间趋势（ms）"],
            ["操作次数", "近 7 天操作次数"],
          ] as const
        ).map(([key, title]) => (
          <Panel className="p-5" key={key}>
            <h3 className="text-sm font-semibold">{title}</h3>
            <p className="mt-1 text-xs text-muted">按当前筛选条件汇总；未发生的响应耗时留空</p>
            <div className="mt-4 h-52">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={days}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="day" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} width={42} />
                  <Tooltip />
                  <Line dataKey={key} stroke="#246bff" strokeWidth={2} connectNulls={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Panel>
        ))}
      </div>
      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <Panel className="p-5">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold">Bad Case 闭环</h2>
            {can("内容审核") && (
              <Link className="text-sm text-teal" to="/admin/review">
                处理反馈 →
              </Link>
            )}
          </div>
          <div className="mt-4 space-y-3">
            {bad.length ? (
              bad.slice(0, 5).map((item) => (
                <div key={item.id} className="rounded-lg border border-line p-4">
                  <p className="text-sm font-medium">
                    {item.title}
                    <span className="float-right text-xs text-copper">
                      {item.status === "open"
                        ? "待审核"
                        : item.status === "passed"
                          ? "已通过"
                          : "已驳回"}
                    </span>
                  </p>
                  <p className="mt-2 text-xs leading-5 text-muted">{item.reason}</p>
                </div>
              ))
            ) : (
              <p className="py-8 text-center text-sm text-muted">暂无不满意反馈</p>
            )}
          </div>
        </Panel>
        <Panel className="p-5">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold">知识缺口报告</h2>
            <button
              className="text-sm text-teal"
              onClick={() =>
                downloadCsv("知识缺口报告.csv", [
                  ["类型", "内容"],
                  ...zero.map((r) => ["零结果检索", r.query]),
                  ...stale.map((d) => ["超过180天未更新", d.title]),
                ])
              }
            >
              导出报告
            </button>
          </div>
          <p className="mt-2 text-xs text-muted">基于零结果检索和超过 180 天未更新的文档</p>
          <div className="mt-4 space-y-3">
            {zero.length ? (
              zero.slice(0, 5).map((r) => (
                <div key={r.id} className="flex gap-2 rounded-md bg-paper p-3 text-sm">
                  <AlertCircle className="size-4 shrink-0 text-copper" />「{r.query}」没有召回结果
                </div>
              ))
            ) : (
              <p className="text-sm text-muted">暂无零结果检索</p>
            )}
            <p className="border-t border-line pt-3 text-sm">
              过时内容：{stale.length} 篇
              {stale.length > 0 && (
                <Link className="ml-3 text-teal" to="/library">
                  查看知识管理 →
                </Link>
              )}
            </p>
          </div>
        </Panel>
      </div>
      {current && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4">
          <button
            aria-label="关闭详情"
            className="absolute inset-0"
            onClick={() => setOpen(null)}
          />
          <Panel className="relative max-h-[85vh] w-full max-w-2xl overflow-auto p-6">
            <div className="flex justify-between">
              <h2 className="font-semibold">全链路检索日志</h2>
              <button className="text-sm text-teal" onClick={() => setOpen(null)}>
                关闭
              </button>
            </div>
            <p className="mt-2 text-xs text-muted">
              {formatTime(current.at)} · {current.actor} · {current.kind} · {current.ms} ms
            </p>
            <h3 className="mt-5 text-sm font-semibold">问题 / 对象</h3>
            <p className="mt-2 text-sm">{current.query}</p>
            <h3 className="mt-5 text-sm font-semibold">召回切片</h3>
            {current.hits.length ? (
              current.hits.map((hit, i) => (
                <p key={i} className="mt-2 rounded-md bg-paper p-3 text-sm">
                  {hit.title} · 排序分数 {hit.score}
                </p>
              ))
            ) : (
              <p className="mt-2 text-sm text-muted">无召回结果</p>
            )}
            {current.answer && (
              <>
                <h3 className="mt-5 text-sm font-semibold">输出摘要</h3>
                <p className="mt-2 whitespace-pre-wrap text-sm leading-6">{current.answer}</p>
              </>
            )}
          </Panel>
        </div>
      )}
    </div>
  );
}
