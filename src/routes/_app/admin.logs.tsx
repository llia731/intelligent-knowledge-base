import { createFileRoute } from "@tanstack/react-router";
import { Download, Search } from "lucide-react";
import { useState } from "react";
import { PageTitle, Panel, NeedPerm } from "@/components/app-shell";
import { useKb } from "@/lib/kb/store";
import { useCan } from "@/lib/kb/use-can";

export const Route = createFileRoute("/_app/admin/logs")({ component: LogsPage });
const control =
  "min-h-10 rounded-md border border-line bg-paper px-3 text-sm outline-none focus:border-teal";
function csvCell(value: string) {
  const safe = /^[\s]*[=+@-]/.test(value) ? `'${value}` : value;
  return `"${safe.replaceAll('"', '""')}"`;
}

function LogsPage() {
  const logs = useKb((s) => s.logs);
  const can = useCan();
  const [query, setQuery] = useState("");
  const [action, setAction] = useState("");
  const [result, setResult] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [page, setPage] = useState(1);
  const invalidDates = Boolean(start && end && start > end);
  const rows = logs.filter((log) => {
    const date = new Date(log.createdAt).getTime();
    return (
      !invalidDates &&
      `${log.actor} ${log.action} ${log.target} ${log.result}`
        .toLowerCase()
        .includes(query.trim().toLowerCase()) &&
      (!action || log.action === action) &&
      (!result || log.result === result) &&
      (!start || date >= new Date(`${start}T00:00:00`).getTime()) &&
      (!end || date <= new Date(`${end}T23:59:59.999`).getTime())
    );
  });
  const pages = Math.max(1, Math.ceil(rows.length / 10));
  const current = Math.min(page, pages);
  function exportRows() {
    const data = [
      ["时间", "操作类型", "结果", "事件对象", "操作人"],
      ...rows.map((log) => [log.createdAt, log.action, log.result, log.target, log.actor]),
    ];
    const blob = new Blob(["\uFEFF" + data.map((row) => row.map(csvCell).join(",")).join("\r\n")], {
      type: "text/csv;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "系统日志.csv";
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  if (!can("系统日志")) return <NeedPerm perm="系统日志">{null}</NeedPerm>;
  return (
    <div>
      <PageTitle kicker="审计" title="系统日志">
        <p className="text-sm text-muted">查询用户操作、配置变更与审核记录</p>
      </PageTitle>
      <Panel className="mb-5 flex flex-wrap items-center gap-3 p-4">
        <label className="relative min-w-44 flex-1">
          <Search className="absolute left-3 top-3 size-4 text-muted" />
          <input
            aria-label="搜索日志"
            placeholder="搜索日志内容、操作人..."
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setPage(1);
            }}
            className={`${control} w-full pl-9`}
          />
        </label>
        <select
          aria-label="日志操作类型"
          value={action}
          onChange={(e) => {
            setAction(e.target.value);
            setPage(1);
          }}
          className={`${control} max-w-44`}
        >
          <option value="">全部操作</option>
          {[...new Set(logs.map((log) => log.action))].map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        <select
          aria-label="日志结果"
          value={result}
          onChange={(e) => {
            setResult(e.target.value);
            setPage(1);
          }}
          className={`${control} max-w-44`}
        >
          <option value="">全部结果</option>
          {[...new Set(logs.map((log) => log.result))].map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        <input
          aria-label="日志开始日期"
          type="date"
          value={start}
          onChange={(e) => {
            setStart(e.target.value);
            setPage(1);
          }}
          className={control}
        />
        <span className="text-muted">至</span>
        <input
          aria-label="日志结束日期"
          type="date"
          min={start || undefined}
          value={end}
          onChange={(e) => {
            setEnd(e.target.value);
            setPage(1);
          }}
          className={control}
        />
        <button
          type="button"
          onClick={() => {
            setQuery("");
            setAction("");
            setResult("");
            setStart("");
            setEnd("");
            setPage(1);
          }}
          className="min-h-10 px-2 text-sm text-muted"
        >
          重置
        </button>
        <button
          type="button"
          disabled={!rows.length}
          onClick={exportRows}
          className="flex min-h-10 items-center gap-2 rounded-md border border-line px-3 text-sm disabled:opacity-40"
        >
          <Download className="size-4" />
          导出
        </button>
      </Panel>
      {invalidDates && (
        <p role="alert" className="mb-4 text-sm text-red-600">
          结束日期不能早于开始日期。
        </p>
      )}
      <Panel className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[800px] text-left text-sm">
            <thead className="border-b border-line bg-paper text-xs text-muted">
              <tr>
                {["时间", "操作类型", "结果", "事件对象", "操作人 / 来源"].map((title) => (
                  <th key={title} className="px-4 py-3 font-medium">
                    {title}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.slice((current - 1) * 10, current * 10).map((log) => (
                <tr key={log.id} className="border-b border-line last:border-0 hover:bg-paper/50">
                  <td className="whitespace-nowrap px-4 py-4 text-xs tabular-nums text-muted">
                    {new Date(log.createdAt).toLocaleString("zh-CN", { hour12: false })}
                  </td>
                  <td className="px-4 py-4">{log.action}</td>
                  <td className="max-w-56 break-words px-4 py-4">
                    <span className="rounded bg-paper px-2 py-1 text-xs">{log.result}</span>
                  </td>
                  <td className="max-w-sm break-words px-4 py-4">{log.target}</td>
                  <td className="px-4 py-4 text-muted">{log.actor}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!rows.length && (
          <p className="p-10 text-center text-sm text-muted">没有符合条件的日志。</p>
        )}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-3 text-xs text-muted">
          <span>
            共 {rows.length} 条，第 {current}/{pages} 页
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={current === 1}
              onClick={() => setPage(current - 1)}
              className="min-h-9 rounded-md border border-line px-3 disabled:opacity-40"
            >
              上一页
            </button>
            <button
              type="button"
              disabled={current === pages}
              onClick={() => setPage(current + 1)}
              className="min-h-9 rounded-md border border-line px-3 disabled:opacity-40"
            >
              下一页
            </button>
          </div>
        </div>
      </Panel>
      <p className="mt-4 text-xs text-muted">
        展示浏览器保存的操作记录，导出包含当前筛选的全部结果。服务端运行级别、模块及 IP
        日志尚未接入。
      </p>
    </div>
  );
}
