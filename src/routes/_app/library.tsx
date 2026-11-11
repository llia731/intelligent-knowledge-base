import { createFileRoute } from "@tanstack/react-router";
import {
  Database,
  Download,
  FileText,
  FolderTree,
  Grid2X2,
  History,
  List,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { useState } from "react";
import { PageTitle, Panel } from "@/components/app-shell";
import { collectionNames } from "@/lib/kb/collections";
import { canReadDoc } from "@/lib/kb/query";
import { useKb } from "@/lib/kb/store";
import { useCan } from "@/lib/kb/use-can";
import type { KbDoc } from "@/lib/kb/types";
import { cn, formatTime } from "@/lib/utils";

export const Route = createFileRoute("/_app/library")({ component: LibraryPage });
const STATUS: Record<KbDoc["status"], string> = {
  indexed: "已索引",
  pending: "待审核",
  rejected: "已驳回",
  trashed: "回收站",
};
const LEVEL = { public: "公开", internal: "内部", restricted: "受限" };
const PAGE_SIZE = 8;
const actionClass =
  "inline-flex min-h-9 items-center justify-center gap-1.5 rounded-md border border-line bg-card px-3 text-xs disabled:cursor-not-allowed disabled:opacity-40";

function LibraryPage() {
  const docs = useKb((s) => s.docs);
  const collections = useKb((s) => s.collections);
  const addCollection = useKb((s) => s.addCollection);
  const removeDoc = useKb((s) => s.trashDocs);
  const restoreDocs = useKb((s) => s.restoreDocs);
  const shareDoc = useKb((s) => s.shareDoc);
  const accessRole = useKb((s) => s.accessRole);
  const acl = useKb((s) => s.acl);
  const grants = useKb((s) => s.grants);
  const can = useCan();
  const [query, setQuery] = useState("");
  const [collection, setCollection] = useState("全部知识库");
  const [level, setLevel] = useState("");
  const [status, setStatus] = useState("");
  const [activeId, setActiveId] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [trash, setTrash] = useState(false);
  const [view, setView] = useState<"list" | "cards">("list");
  const [page, setPage] = useState(1);
  const [newCollection, setNewCollection] = useState(false);
  const [name, setName] = useState("");
  const [notice, setNotice] = useState("");
  const [versions, setVersions] = useState(false);
  const readable = docs.filter((doc) => canReadDoc(doc, { accessRole, acl, grants }));
  const names = collectionNames(
    readable,
    collections.filter((n) => !acl[n]?.length || acl[n].includes(accessRole)),
    { seed: false, trashed: true },
  );
  const live = readable.filter((doc) => doc.status !== "trashed");
  const active = readable.find((doc) => doc.id === activeId);
  const visible = readable.filter(
    (doc) =>
      (doc.status === "trashed") === trash &&
      (collection === "全部知识库" || doc.collection === collection) &&
      (!level || doc.sensitivity === level) &&
      (!status || doc.status === status) &&
      (!query.trim() ||
        `${doc.title}${doc.collection}${doc.content}${doc.owner}`
          .toLowerCase()
          .includes(query.trim().toLowerCase())),
  );
  const selected = visible.filter((doc) => picked.includes(doc.id));
  const totalPages = Math.max(1, Math.ceil(visible.length / PAGE_SIZE));
  const currentPage = Math.min(page, totalPages);
  const rows = visible.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE);
  const select = (id: string) =>
    setPicked((ids) => (ids.includes(id) ? ids.filter((item) => item !== id) : [...ids, id]));
  function changeScope(value: string) {
    setCollection(value);
    setPage(1);
    setPicked([]);
  }
  function exportDocs() {
    if (!selected.length) return;
    const blob = new Blob(
      [
        JSON.stringify(
          selected.map(({ title, collection, sensitivity, content, updatedAt }) => ({
            title,
            collection,
            sensitivity,
            content,
            updatedAt,
          })),
          null,
          2,
        ),
      ],
      { type: "application/json;charset=utf-8" },
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "知识文档导出.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setNotice(`已导出 ${selected.length} 篇文档的正文与元数据。`);
  }
  function openDoc(doc: KbDoc) {
    setActiveId(doc.id);
    setNote(doc.shareNote);
  }
  const rowActions = (doc: KbDoc) => (
    <div className="flex gap-3 whitespace-nowrap">
      <button type="button" className="min-h-9 text-teal" onClick={() => openDoc(doc)}>
        查看
      </button>
      <button
        type="button"
        className="min-h-9 text-muted"
        onClick={() => (trash ? restoreDocs([doc.id]) : removeDoc([doc.id]))}
      >
        {trash ? "恢复" : "删除"}
      </button>
    </div>
  );

  return (
    <div>
      <PageTitle kicker="知识库、文档、分类与版本管理" title="知识管理">
        {can("知识库配置") && (
          <button
            type="button"
            onClick={() => setNewCollection(true)}
            className="inline-flex min-h-10 items-center gap-2 rounded-md bg-teal px-4 text-sm text-teal-fg"
          >
            <Plus className="size-4" />
            新建知识库
          </button>
        )}
      </PageTitle>
      <div className="grid items-start gap-5 xl:grid-cols-[220px_minmax(0,1fr)]">
        <div className="space-y-4">
          <Panel className="p-4">
            <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold">
              <FolderTree className="size-4 text-teal" />
              分类导航
            </h2>
            <p className="mb-2 text-xs text-muted">知识库</p>
            {["全部知识库", ...names].map((item) => (
              <button
                key={item}
                type="button"
                onClick={() => changeScope(item)}
                className={cn(
                  "flex min-h-10 w-full items-center justify-between gap-2 rounded-md px-2 text-left text-sm",
                  collection === item ? "bg-teal/10 text-teal" : "hover:bg-paper",
                )}
              >
                <span className="truncate">{item}</span>
                <span className="text-xs text-muted">
                  {live.filter((d) => item === "全部知识库" || d.collection === item).length}
                </span>
              </button>
            ))}
            <h3 className="mb-2 mt-5 text-xs text-muted">密级</h3>
            <select
              aria-label="密级筛选"
              value={level}
              onChange={(e) => {
                setLevel(e.target.value);
                setPage(1);
              }}
              className="min-h-10 w-full rounded-md border border-line bg-card px-2 text-sm"
            >
              <option value="">全部密级</option>
              {Object.entries(LEVEL).map(([value, text]) => (
                <option key={value} value={value}>
                  {text}
                </option>
              ))}
            </select>
            <h3 className="mb-2 mt-5 text-xs text-muted">处理状态</h3>
            <select
              aria-label="文档状态"
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setPage(1);
              }}
              className="min-h-10 w-full rounded-md border border-line bg-card px-2 text-sm"
            >
              <option value="">全部状态</option>
              {Object.entries(STATUS).map(([value, text]) => (
                <option key={value} value={value}>
                  {text}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => {
                changeScope("全部知识库");
                setLevel("");
                setStatus("");
                setQuery("");
              }}
              className="mt-4 min-h-9 text-xs text-teal"
            >
              重置筛选
            </button>
          </Panel>
          <Panel className="p-4">
            <h3 className="text-sm font-medium">文档类型</h3>
            <p className="mt-2 flex items-center justify-between text-sm text-muted">
              <span>文本知识</span>
              {live.length}
            </p>
            <p className="mt-3 text-xs leading-5 text-muted">
              当前入库内容为文本正文。文件原始格式与标签尚未记录。
            </p>
          </Panel>
        </div>
        <div className="min-w-0 space-y-5">
          {!trash && (
            <section>
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold">知识库列表</h2>
                <button
                  type="button"
                  className="min-h-9 text-xs text-teal"
                  onClick={() => changeScope("全部知识库")}
                >
                  查看全部
                </button>
              </div>
              <div className="grid gap-3 md:grid-cols-3">
                {names.slice(0, 3).map((item, index) => {
                  const items = live.filter((d) => d.collection === item);
                  return (
                    <button
                      type="button"
                      onClick={() => changeScope(item)}
                      key={item}
                      className={cn(
                        "overflow-hidden rounded-lg border bg-card text-left",
                        collection === item ? "border-teal" : "border-line",
                      )}
                    >
                      <div
                        className={cn(
                          "grid h-24 place-items-center text-white",
                          ["bg-blue-600", "bg-violet-500", "bg-emerald-500"][index],
                        )}
                      >
                        <Database className="size-8" />
                      </div>
                      <div className="p-4">
                        <h3 className="truncate text-sm font-semibold">{item}</h3>
                        <p className="mt-2 text-xs text-muted">
                          {items.filter((d) => d.status === "indexed").length} 篇已索引 ·{" "}
                          {items.length} 篇文档
                        </p>
                        <p className="mt-3 text-xs text-muted">
                          正文{" "}
                          {(
                            items.reduce(
                              (n, d) => n + new TextEncoder().encode(d.content).length,
                              0,
                            ) / 1024
                          ).toFixed(1)}{" "}
                          KB
                        </p>
                      </div>
                    </button>
                  );
                })}
              </div>
              {!names.length && (
                <Panel className="p-6 text-sm text-muted">暂无可访问的知识库。</Panel>
              )}
            </section>
          )}
          <Panel className="overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-4">
              <h2 className="text-sm font-semibold">{trash ? "回收站" : "文档管理"}</h2>
              <div className="flex rounded-md border border-line p-1">
                {[
                  ["list", List, "列表"],
                  ["cards", Grid2X2, "卡片"],
                ].map(([value, Icon, label]) => {
                  const I = Icon as typeof List;
                  return (
                    <button
                      key={String(value)}
                      type="button"
                      onClick={() => setView(value as "list" | "cards")}
                      className={cn(
                        "flex min-h-8 items-center gap-1 rounded px-2 text-xs",
                        view === value ? "bg-paper text-teal" : "text-muted",
                      )}
                    >
                      <I className="size-3.5" />
                      {String(label)}
                    </button>
                  );
                })}
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3">
              <label className="flex items-center gap-2 text-xs">
                <input
                  type="checkbox"
                  checked={!!rows.length && rows.every((d) => picked.includes(d.id))}
                  onChange={() =>
                    setPicked(
                      rows.every((d) => picked.includes(d.id))
                        ? picked.filter((id) => !rows.some((d) => d.id === id))
                        : [...new Set([...picked, ...rows.map((d) => d.id)])],
                    )
                  }
                />
                全选本页
              </label>
              <span className="text-xs text-muted">已选 {selected.length} 项</span>
              <div className="ml-auto flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={!selected.length}
                  className={actionClass}
                  onClick={() => {
                    (trash ? restoreDocs : removeDoc)(selected.map((d) => d.id));
                    setPicked([]);
                  }}
                >
                  <Trash2 className="size-3.5" />
                  {trash ? "恢复" : "移入回收站"}
                </button>
                <button
                  type="button"
                  disabled={!selected.length}
                  className={actionClass}
                  onClick={exportDocs}
                >
                  <Download className="size-3.5" />
                  导出
                </button>
              </div>
            </div>
            <div className="relative m-4">
              <Search className="absolute left-3 top-3 size-4 text-muted" />
              <input
                aria-label="搜索文档"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setPage(1);
                }}
                placeholder="搜索标题、正文、知识库或作者"
                className="min-h-10 w-full rounded-md border border-line bg-paper pl-9 pr-3 text-sm"
              />
            </div>
            {view === "list" ? (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[650px] text-left text-xs">
                  <thead className="border-y border-line bg-paper/50 text-muted">
                    <tr>
                      {["选择", "标题", "类型 / 密级", "知识库", "状态", "更新时间", "操作"].map(
                        (h) => (
                          <th key={h} className="px-4 py-3 font-medium">
                            {h}
                          </th>
                        ),
                      )}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((doc) => (
                      <tr key={doc.id} className="border-b border-line last:border-0">
                        <td className="px-4 py-3">
                          <input
                            type="checkbox"
                            aria-label={`选择${doc.title}`}
                            checked={picked.includes(doc.id)}
                            onChange={() => select(doc.id)}
                          />
                        </td>
                        <td className="max-w-52 px-4 py-3">
                          <button
                            type="button"
                            onClick={() => openDoc(doc)}
                            className="text-left text-sm text-teal"
                          >
                            {doc.title}
                          </button>
                        </td>
                        <td className="px-4 py-3 text-muted">文本 · {LEVEL[doc.sensitivity]}</td>
                        <td className="px-4 py-3 text-muted">{doc.collection}</td>
                        <td className="px-4 py-3">
                          <span
                            className={cn(
                              "whitespace-nowrap rounded px-2 py-1",
                              doc.status === "indexed" ? "bg-ok-bg text-ok" : "bg-paper text-muted",
                            )}
                          >
                            {STATUS[doc.status]}
                          </span>
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-muted">
                          {formatTime(doc.updatedAt)}
                        </td>
                        <td className="px-4 py-3">{rowActions(doc)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="grid gap-3 p-4 md:grid-cols-2">
                {rows.map((doc) => (
                  <article key={doc.id} className="rounded-md border border-line p-4">
                    <div className="flex items-start gap-2">
                      <input
                        type="checkbox"
                        aria-label={`选择${doc.title}`}
                        checked={picked.includes(doc.id)}
                        onChange={() => select(doc.id)}
                        className="mt-1"
                      />
                      <FileText className="size-5 shrink-0 text-teal" />
                      <h3 className="text-sm font-medium">{doc.title}</h3>
                    </div>
                    <p className="mt-3 line-clamp-2 text-xs leading-5 text-muted">{doc.content}</p>
                    <p className="mt-3 text-xs text-muted">
                      {doc.collection} · {LEVEL[doc.sensitivity]} · {STATUS[doc.status]}
                    </p>
                    <div className="mt-2">{rowActions(doc)}</div>
                  </article>
                ))}
              </div>
            )}
            {!visible.length && (
              <p className="p-8 text-center text-sm text-muted">
                {trash ? "回收站没有匹配的文档。" : "没有匹配的文档。"}
              </p>
            )}
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-4 py-3 text-xs text-muted">
              <span>
                共 {visible.length} 条，第 {currentPage}/{totalPages} 页
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  className={actionClass}
                  disabled={currentPage === 1}
                  onClick={() => setPage(currentPage - 1)}
                >
                  上一页
                </button>
                <span className="grid size-7 place-items-center rounded-full bg-teal text-teal-fg">
                  {currentPage}
                </span>
                <button
                  type="button"
                  className={actionClass}
                  disabled={currentPage === totalPages}
                  onClick={() => setPage(currentPage + 1)}
                >
                  下一页
                </button>
              </div>
            </div>
          </Panel>
          <div className="grid gap-3 sm:grid-cols-2">
            <button
              type="button"
              onClick={() => {
                setTrash(!trash);
                setStatus("");
                setPicked([]);
                setPage(1);
              }}
              className="flex items-center gap-3 rounded-lg border border-line bg-card p-4 text-left"
            >
              <Trash2 className="size-5 text-muted" />
              <span>
                <strong className="block text-sm font-semibold">
                  {trash ? "返回知识库" : "回收站"}
                </strong>
                <span className="text-xs text-muted">查看已删除文档，支持恢复</span>
              </span>
            </button>
            <button
              type="button"
              onClick={() => setVersions(true)}
              className="flex items-center gap-3 rounded-lg border border-line bg-card p-4 text-left"
            >
              <History className="size-5 text-muted" />
              <span>
                <strong className="block text-sm font-semibold">版本管理</strong>
                <span className="text-xs text-muted">历史版本与回滚服务待接入</span>
              </span>
            </button>
          </div>
          {notice && (
            <p role="status" className="text-sm text-ok">
              {notice}
            </p>
          )}
        </div>
      </div>
      {active && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4"
          role="dialog"
          aria-modal="true"
          aria-label="文档详情"
        >
          <Panel className="max-h-[85vh] w-full max-w-2xl overflow-auto p-6">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-xs text-muted">
                  {active.collection} · {LEVEL[active.sensitivity]}
                </p>
                <h2 className="mt-2 text-xl font-semibold">{active.title}</h2>
              </div>
              <button
                type="button"
                aria-label="关闭文档"
                onClick={() => setActiveId(null)}
                className={actionClass}
              >
                <X className="size-4" />
              </button>
            </div>
            <p className="mt-5 whitespace-pre-wrap text-sm leading-7">{active.content}</p>
            {active.status !== "trashed" && (
              <form
                className="mt-5 border-t border-line pt-4"
                onSubmit={(e) => {
                  e.preventDefault();
                  shareDoc(active.id, note.trim());
                  setActiveId(null);
                  setNotice("分享附言已保存；未向外部发送内容。");
                }}
              >
                <label className="text-sm">
                  分享附言
                  <textarea
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    rows={2}
                    className="mt-2 w-full rounded-md border border-line px-3 py-2"
                  />
                </label>
                <button
                  type="submit"
                  className="mt-3 min-h-10 rounded-md bg-teal px-4 text-sm text-teal-fg"
                >
                  保存分享设置
                </button>
              </form>
            )}
          </Panel>
        </div>
      )}
      {(newCollection || versions) && (
        <div
          className="fixed inset-0 z-50 grid place-items-center bg-ink/30 p-4"
          role="dialog"
          aria-modal="true"
          aria-label={versions ? "版本管理" : "新建知识库"}
        >
          <Panel className="w-full max-w-md p-6">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold">{versions ? "版本管理" : "新建知识库"}</h2>
              <button
                type="button"
                aria-label="关闭"
                className={actionClass}
                onClick={() => {
                  setNewCollection(false);
                  setVersions(false);
                }}
              >
                <X className="size-4" />
              </button>
            </div>
            {versions ? (
              <p className="mt-4 text-sm leading-6 text-muted">
                当前仅保存文档的最新正文，尚未记录历史版本，暂不支持版本对比与回滚。
              </p>
            ) : (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!name.trim() || !can("知识库配置")) return;
                  addCollection(name.trim());
                  setName("");
                  setNewCollection(false);
                }}
              >
                <label className="mt-4 block text-sm">
                  知识库名称
                  <input
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="mt-2 min-h-10 w-full rounded-md border border-line px-3"
                  />
                </label>
                <button
                  type="submit"
                  className="mt-4 min-h-10 rounded-md bg-teal px-4 text-sm text-teal-fg"
                >
                  创建知识库
                </button>
              </form>
            )}
          </Panel>
        </div>
      )}
    </div>
  );
}
