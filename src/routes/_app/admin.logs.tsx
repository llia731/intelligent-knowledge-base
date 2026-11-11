import { createFileRoute } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { NeedPerm } from "@/components/app-shell";
import { useKb } from "@/lib/kb/store";
import "./logs-visual.css";
export const Route = createFileRoute("/_app/admin/logs")({
  component: () => (
    <NeedPerm perm="系统日志">
      <LogsPage />
    </NeedPerm>
  ),
});
const SAMPLE = [
  ["2026-09-15 10:23:18", "INFO", "auth", "用户 李建国 登录成功", "li.jianguo@company.com"],
  ["2026-09-15 10:21:05", "WARN", "api-gateway", "API 密钥 ak-7f3a... 触发速率限制", "10.0.4.21"],
  ["2026-09-15 10:18:42", "ERROR", "kb-index", "Confluence 同步失败：连接超时", "scheduler"],
  ["2026-09-15 10:15:30", "INFO", "review", "内容审核通过：id=rv-9821", "王雅婷"],
  ["2026-09-15 10:12:09", "DEBUG", "api-gateway", "/v1/search 响应耗时 124ms", "10.0.4.21"],
  ["2026-09-15 10:08:55", "INFO", "auth", "角色权限矩阵已更新", "李建国"],
  ["2026-09-15 09:56:22", "WARN", "kb-index", "文档重复率超过阈值：doc-7782", "scheduler"],
  ["2026-09-15 09:44:10", "INFO", "api-gateway", "新 API 密钥创建成功：ak-9d2c...", "赵晓东"],
];

// Current-page local export only; preserve the data-source marker and quote tabular cells.
function tsvCell(value: string) {
  const text = /^[=+@-]/.test(value.trimStart()) ? "'" + value : value;
  return /[\t\r\n"]/.test(text) ? '"' + text.replaceAll('"', '""') + '"' : text;
}
function LogsPage() {
  const logs = useKb((s) => s.logs);
  const [level, setLevel] = useState("全部级别");
  const [moduleName, setModuleName] = useState("全部模块");
  const [q, setQ] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [page, setPage] = useState(1);
  const [exportStatus, setExportStatus] = useState("");
  const invalid = Boolean(start && end && start > end);
  const resetPage = () => {
    setPage(1);
    setExportStatus("");
  };
  const rows = useMemo(() => {
    if (invalid) return [];
    const live = logs.map((item) => [
      item.createdAt.replace("T", " ").slice(0, 19),
      "INFO",
      "app",
      `${item.action}：${item.target}`,
      item.actor,
      "本地演示记录",
    ]);
    return [...live, ...SAMPLE.map((row) => [...row, "原型示例"])].filter((row) => {
      const t = row[0].replace(" ", "T").slice(0, 16);
      return (
        (level === "全部级别" || row[1] === level) &&
        (moduleName === "全部模块" || row[2] === moduleName) &&
        (!q.trim() || row.join(" ").toLowerCase().includes(q.trim().toLowerCase())) &&
        (!start || t >= start) &&
        (!end || t <= end)
      );
    });
  }, [logs, level, moduleName, q, start, end, invalid]);
  const pageSize = 8,
    pageCount = Math.max(1, Math.ceil(rows.length / pageSize)),
    safePage = Math.min(page, pageCount),
    slice = rows.slice((safePage - 1) * pageSize, safePage * pageSize);
  function download() {
    let url: string | undefined;
    try {
      const text =
        "\uFEFF" +
        [["时间", "级别", "模块", "事件", "操作人 / 来源", "数据来源"], ...slice]
          .map((row) => row.map(tsvCell).join("\t"))
          .join("\r\n");
      url = URL.createObjectURL(
        new Blob([text], { type: "text/tab-separated-values;charset=utf-8" }),
      );
      const a = document.createElement("a");
      a.href = url;
      a.download = `本地系统日志-第${safePage}页.tsv`;
      a.hidden = true;
      document.body.append(a);
      a.click();
      a.remove();
      setExportStatus("已请求浏览器下载当前页 TSV（含数据来源）；不是服务端日志导出。");
    } catch {
      setExportStatus("导出失败，未生成下载。");
    } finally {
      if (url) {
        const pending = url;
        window.setTimeout(() => URL.revokeObjectURL(pending), 1000);
      }
    }
  }
  return (
    <div className="logs-page">
      <h1 className="page-h">系统日志</h1>
      <p className="page-sub">查看系统运行日志、审计记录与安全事件</p>
      <div className="card logs-filters">
        <label className="logs-search">
          <span className="logs-icon logs-icon-search" aria-hidden="true" />
          <input
            aria-label="日志搜索"
            placeholder="搜索日志内容、操作人..."
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              resetPage();
            }}
          />
        </label>
        <select
          className="select"
          aria-label="级别"
          value={level}
          onChange={(e) => {
            setLevel(e.target.value);
            resetPage();
          }}
        >
          {["全部级别", "INFO", "WARN", "ERROR", "DEBUG"].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
        <select
          className="select"
          aria-label="模块"
          value={moduleName}
          onChange={(e) => {
            setModuleName(e.target.value);
            resetPage();
          }}
        >
          {["全部模块", "app", "auth", "api-gateway", "kb-index", "review"].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
        <div className="logs-dates">
          <input
            className="field"
            type="datetime-local"
            aria-label="开始时间"
            title="按日志中已记录的时间字段筛选"
            value={start}
            onChange={(e) => {
              setStart(e.target.value);
              resetPage();
            }}
          />
          <span>–</span>
          <input
            className="field"
            type="datetime-local"
            aria-label="结束时间"
            title="按日志中已记录的时间字段筛选"
            value={end}
            onChange={(e) => {
              setEnd(e.target.value);
              resetPage();
            }}
          />
        </div>
        <button
          type="button"
          className="btn ghost logs-export"
          aria-label="导出当前页"
          disabled={!slice.length || invalid}
          onClick={download}
        >
          <span className="logs-icon logs-icon-export" aria-hidden="true" />
          导出
        </button>
      </div>
      {invalid ? (
        <p className="note logs-invalid" role="alert">
          开始时间不能晚于结束时间，请调整时间范围。
        </p>
      ) : null}
      <section className="card logs-table-card">
        <div className="logs-table-scroll">
          <table className="table">
            <colgroup>
              {[21.875, 11.71875, 14.0625, 29.140625, 23.203125].map((w) => (
                <col key={w} style={{ width: w + "%" }} />
              ))}
            </colgroup>
            <thead>
              <tr>
                {["时间", "级别", "模块", "事件", "操作人 / 来源"].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {slice.map((row, i) => (
                <tr key={row.join("-") + i} data-source={row[5]}>
                  <td>{row[0]}</td>
                  <td>
                    <span className="logs-level">{row[1]}</span>
                  </td>
                  <td>{row[2]}</td>
                  <td title={row[3]}>
                    {row[3]}
                    <small className="logs-source-label">
                      {row[5] === "原型示例" ? "示例" : "本地"}
                    </small>
                  </td>
                  <td title={row[4]}>{row[4]}</td>
                </tr>
              ))}
              {!slice.length ? (
                <tr>
                  <td colSpan={5}>没有匹配的本地或示例日志</td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
        <div className="pager logs-pager">
          <span>
            共 {rows.length} 条，第 {safePage}/{pageCount} 页
          </span>
          <span className="flex gap-2">
            <button
              type="button"
              className="btn ghost"
              disabled={safePage <= 1}
              onClick={() => setPage(safePage - 1)}
            >
              上一页
            </button>
            <button
              type="button"
              className="btn ghost"
              disabled={safePage >= pageCount}
              onClick={() => setPage(safePage + 1)}
            >
              下一页
            </button>
          </span>
        </div>
      </section>
      <p className="note logs-boundary">
        INFO/app
        行来自本地操作记录；其他模块逐项标为原型示例，不是采集到的服务器日志。时间按已记录值筛选，导出只包含当前页及数据来源。
      </p>
      {exportStatus ? (
        <p
          className="logs-export-status"
          role={exportStatus.startsWith("导出失败") ? "alert" : "status"}
        >
          {exportStatus}
        </p>
      ) : null}
    </div>
  );
}
