import { createFileRoute } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import {
  ArrowDownToLine,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Database,
  FileText,
  Search,
  SlidersHorizontal,
  Sparkles,
  UserRound,
  X,
} from "lucide-react";
import { PageTitle, Panel } from "@/components/app-shell";
import { expandQuery } from "@/lib/kb/access";
import { canReadDoc } from "@/lib/kb/query";
import { useKb } from "@/lib/kb/store";
import type { KbDoc, Sensitivity } from "@/lib/kb/types";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_app/search")({
  validateSearch: (search: Record<string, unknown>) => ({
    q: typeof search.q === "string" ? search.q : "",
  }),
  component: SearchPage,
});

const MODES = ["语义检索", "关键词检索", "混合模式"] as const;
const LEVELS: Record<Sensitivity, string> = {
  public: "公开",
  internal: "内部",
  restricted: "受限",
};
const PAGE_SIZE = 4;
type Hit = { doc: KbDoc; text: string; score: number };

/** These field expressions are filtered locally; unsupported Boolean syntax is never advertised. */
function parseQuery(value: string) {
  const fields: Record<string, string> = {};
  const query = value
    .replace(
      /(title|author|标题|作者|密级):(?:"([^"]+)"|([^\s]+))/gi,
      (_match, key: string, quoted: string, plain: string) => {
        fields[key.toLowerCase()] = quoted ?? plain;
        return " ";
      },
    )
    .trim();
  return {
    query,
    title: fields.title ?? fields.标题 ?? "",
    author: fields.author ?? fields.作者 ?? "",
    sensitivity: fields.密级 ?? "",
  };
}

function saveFile(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function SearchPage() {
  const docs = useKb((s) => s.docs);
  const hits = useKb((s) => s.hits);
  const bumpSearch = useKb((s) => s.bumpSearch);
  const recordTrace = useKb((s) => s.recordTrace);
  const accessRole = useKb((s) => s.accessRole);
  const acl = useKb((s) => s.acl);
  const grants = useKb((s) => s.grants);
  const initial = Route.useSearch().q;
  const [query, setQuery] = useState(initial || "年假");
  const [submitted, setSubmitted] = useState(initial || "年假");
  const [mode, setMode] = useState<(typeof MODES)[number]>("混合模式");
  const [synonyms, setSynonyms] = useState(false);
  const [collections, setCollections] = useState<string[]>([]);
  const [levels, setLevels] = useState<string[]>([]);
  const [owner, setOwner] = useState("");
  const [from, setFrom] = useState("");
  const [until, setUntil] = useState("");
  const [sort, setSort] = useState("score");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string[]>([]);
  const [detailId, setDetailId] = useState<string | null>(null);
  const [elapsed, setElapsed] = useState<number | null>(null);
  const [exportType, setExportType] = useState("csv");
  const access = { accessRole, acl, grants };
  const accessibleDocs = docs.filter((doc) => doc.status === "indexed" && canReadDoc(doc, access));
  const scopes = [...new Set(accessibleDocs.map((doc) => doc.collection))];
  const owners = [...new Set(accessibleDocs.map((doc) => doc.owner))];
  const detail = accessibleDocs.find((doc) => doc.id === detailId);
  const invalidRange = Boolean(from && until && from > until);

  function resultsFor(value: string): Hit[] {
    const parsed = parseQuery(value);
    const asked = synonyms ? expandQuery(parsed.query, "同义词扩展") : parsed.query;
    const candidates = asked
      ? hits(asked, Number.MAX_SAFE_INTEGER)
      : accessibleDocs.map((doc) => ({ doc, text: doc.chunks[0]?.text ?? doc.content, score: 0 }));
    const unique = new Map<string, Hit>();
    for (const hit of candidates) {
      const doc = hit.doc;
      if (!canReadDoc(doc, access) || doc.status !== "indexed") continue;
      if (collections.length && !collections.includes(doc.collection)) continue;
      if (levels.length && !levels.includes(doc.sensitivity)) continue;
      if (owner && doc.owner !== owner) continue;
      const date = doc.updatedAt.slice(0, 10);
      if (invalidRange || (from && date < from) || (until && date > until)) continue;
      if (parsed.title && !doc.title.toLowerCase().includes(parsed.title.toLowerCase())) continue;
      if (parsed.author && !doc.owner.toLowerCase().includes(parsed.author.toLowerCase())) continue;
      if (parsed.sensitivity && LEVELS[doc.sensitivity] !== parsed.sensitivity) continue;
      if (!unique.has(doc.id)) unique.set(doc.id, hit);
    }
    return [...unique.values()].sort((a, b) =>
      sort === "newest"
        ? b.doc.updatedAt.localeCompare(a.doc.updatedAt)
        : sort === "title"
          ? a.doc.title.localeCompare(b.doc.title, "zh")
          : b.score - a.score,
    );
  }
  const results = resultsFor(submitted);
  const pages = Math.max(1, Math.ceil(results.length / PAGE_SIZE));
  const current = Math.min(page, pages);
  const visible = results.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE);
  const picked = results.filter((item) => selected.includes(item.doc.id));

  useEffect(() => {
    setQuery(initial || "年假");
    setSubmitted(initial || "年假");
    setPage(1);
    setSelected([]);
  }, [initial]);

  function submit(value = query) {
    const next = value.trim();
    if (!next) return;
    const started = performance.now();
    const found = resultsFor(next);
    setQuery(next);
    setSubmitted(next);
    setPage(1);
    setSelected([]);
    bumpSearch();
    const ms = Math.max(0, Math.round(performance.now() - started));
    setElapsed(ms);
    recordTrace({
      kind: "检索查询",
      collection: collections.join("、") || "全部知识库",
      query: next,
      hits: found
        .slice(0, 3)
        .map((item) => ({ title: item.doc.title, score: Number(item.score.toFixed(2)) })),
      answer: "",
      ms,
    });
  }
  function reset() {
    setCollections([]);
    setLevels([]);
    setOwner("");
    setFrom("");
    setUntil("");
    setPage(1);
    setSelected([]);
  }
  function toggle(value: string, list: string[], set: (items: string[]) => void) {
    set(list.includes(value) ? list.filter((item) => item !== value) : [...list, value]);
    setPage(1);
    setSelected([]);
  }
  function exportResults() {
    const rows = picked.length ? picked : results;
    if (exportType === "json") {
      saveFile(
        "检索结果.json",
        JSON.stringify(
          rows.map(({ doc, text, score }) => ({
            title: doc.title,
            collection: doc.collection,
            owner: doc.owner,
            sensitivity: LEVELS[doc.sensitivity],
            updatedAt: doc.updatedAt,
            keywordScore: score,
            excerpt: text,
          })),
          null,
          2,
        ),
        "application/json;charset=utf-8",
      );
    } else {
      const cell = (v: string | number) =>
        `"${String(v)
          .replace(/^[=+@-]/, "'$&")
          .replaceAll('"', '""')}"`;
      const table = [
        ["标题", "知识库", "作者", "密级", "更新时间", "关键词得分", "摘要"],
        ...rows.map(({ doc, text, score }) => [
          doc.title,
          doc.collection,
          doc.owner,
          LEVELS[doc.sensitivity],
          doc.updatedAt,
          score,
          text,
        ]),
      ];
      saveFile(
        "检索结果.csv",
        "\ufeff" + table.map((row) => row.map(cell).join(",")).join("\r\n"),
        "text/csv;charset=utf-8",
      );
    }
  }

  return (
    <div>
      <PageTitle kicker="检索" title="智能检索">
        <p className="text-sm text-muted">语义检索、关键词检索与多路召回融合</p>
      </PageTitle>
      <Panel className="mb-5 p-5">
        <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="检索模式">
          {MODES.map((item, index) => (
            <button
              key={item}
              type="button"
              aria-pressed={mode === item}
              onClick={() => setMode(item)}
              className={cn(
                "flex min-h-10 items-center gap-2 rounded-md px-4 text-sm",
                mode === item ? "bg-teal text-teal-fg" : "text-muted hover:bg-paper",
              )}
            >
              {index === 0 ? (
                <Sparkles size={16} />
              ) : index === 1 ? (
                <Search size={16} />
              ) : (
                <SlidersHorizontal size={16} />
              )}
              {item}
            </button>
          ))}
        </div>
        <form
          className="flex gap-2 rounded-md border border-line bg-paper p-1.5"
          onSubmit={(event) => {
            event.preventDefault();
            submit();
          }}
        >
          <Search className="ml-2 mt-2.5 shrink-0 text-muted" size={18} />
          <input
            id="q"
            aria-label="检索词"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="输入自然语言问题或关键词，例如：年假政策"
            className="min-h-10 min-w-0 flex-1 bg-transparent text-sm outline-none"
          />
          <button className="min-h-10 rounded-md bg-teal px-5 text-sm text-teal-fg" type="submit">
            检索
          </button>
        </form>
        <div className="my-3 flex flex-wrap items-center gap-2 text-xs">
          <span className="text-muted">搜索建议：</span>
          {["年假政策", "报销流程", "设备报修", "会议室预定"].map((item) => (
            <button
              type="button"
              key={item}
              onClick={() => submit(item)}
              className="rounded-full bg-paper px-3 py-1.5"
            >
              {item}
            </button>
          ))}
        </div>
        <div className="rounded-md border border-line bg-paper px-3 py-2.5 text-xs">
          <p className="mb-2 font-medium">高级检索语法</p>
          <div className="flex flex-wrap gap-2">
            {["title:年假", "author:人事部", "密级:内部"].map((item) => (
              <button
                type="button"
                key={item}
                className="rounded border border-line bg-card px-2 py-1"
                onClick={() => {
                  setQuery(item);
                  document.getElementById("q")?.focus();
                }}
              >
                {item}
              </button>
            ))}
            <label className="ml-auto flex items-center gap-2">
              <input
                type="checkbox"
                checked={synonyms}
                onChange={(e) => {
                  setSynonyms(e.target.checked);
                  setPage(1);
                }}
              />
              同义词扩展
            </label>
          </div>
        </div>
        <p className="mt-3 text-xs text-muted" role="status">
          {mode === "关键词检索"
            ? "按本地关键词匹配排序。"
            : "语义与混合检索服务尚未接通，本次使用本地关键词匹配。"}{" "}
          仅返回当前角色可读的已索引文档。
        </p>
      </Panel>
      <div className="grid items-start gap-5 lg:grid-cols-[230px_minmax(0,1fr)]">
        <Panel className="p-4">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold">筛选条件</h2>
            <button type="button" onClick={reset} className="text-xs text-teal">
              重置
            </button>
          </div>
          <fieldset className="space-y-2">
            <legend className="mb-2 text-xs text-muted">知识库来源</legend>
            {scopes.map((name) => (
              <label key={name} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={collections.includes(name)}
                  onChange={() => toggle(name, collections, setCollections)}
                />
                {name}
              </label>
            ))}
            {scopes.length === 0 ? <p className="text-xs text-muted">暂无可检索知识库</p> : null}
          </fieldset>
          <fieldset className="mt-5 space-y-2">
            <legend className="mb-2 text-xs text-muted">文档类型</legend>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked disabled />
              已索引文本
            </label>
            <p className="text-xs leading-5 text-muted">问答、表格、图谱独立索引尚未接入。</p>
          </fieldset>
          <label className="mt-5 block text-xs text-muted">
            作者
            <select
              value={owner}
              onChange={(e) => {
                setOwner(e.target.value);
                setPage(1);
                setSelected([]);
              }}
              className="mt-2 min-h-10 w-full rounded-md border border-line bg-paper px-2 text-sm text-ink"
            >
              <option value="">全部作者</option>
              {owners.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
          <fieldset className="mt-5 space-y-2">
            <legend className="mb-2 text-xs text-muted">更新时间范围</legend>
            <input
              aria-label="开始日期"
              type="date"
              value={from}
              onChange={(e) => {
                setFrom(e.target.value);
                setPage(1);
              }}
              className="min-h-10 w-full rounded-md border border-line bg-paper px-2 text-sm"
            />
            <input
              aria-label="结束日期"
              type="date"
              value={until}
              onChange={(e) => {
                setUntil(e.target.value);
                setPage(1);
              }}
              className="min-h-10 w-full rounded-md border border-line bg-paper px-2 text-sm"
            />
            {invalidRange ? (
              <p role="alert" className="text-xs text-red-600">
                结束日期不得早于开始日期。
              </p>
            ) : null}
          </fieldset>
          <fieldset className="mt-5 space-y-2">
            <legend className="mb-2 text-xs text-muted">密级</legend>
            {Object.entries(LEVELS).map(([key, label]) => (
              <label key={key} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={levels.includes(key)}
                  onChange={() => toggle(key, levels, setLevels)}
                />
                {label}
              </label>
            ))}
          </fieldset>
        </Panel>
        <div className="min-w-0">
          <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
            <p className="mr-auto text-muted">
              共找到 <strong className="text-ink">{results.length}</strong> 篇文档
              {elapsed !== null ? `（检索耗时 ${elapsed} ms）` : ""}
            </p>
            <select
              aria-label="排序"
              value={sort}
              onChange={(e) => {
                setSort(e.target.value);
                setPage(1);
              }}
              className="min-h-9 rounded-md border border-line bg-card px-2"
            >
              <option value="score">按相关度排序</option>
              <option value="newest">按更新时间排序</option>
              <option value="title">按标题排序</option>
            </select>
            <select
              aria-label="导出格式"
              value={exportType}
              onChange={(e) => setExportType(e.target.value)}
              className="min-h-9 rounded-md border border-line bg-card px-2"
            >
              <option value="csv">CSV</option>
              <option value="json">JSON</option>
            </select>
            <button
              disabled={!results.length}
              type="button"
              onClick={exportResults}
              className="flex min-h-9 items-center gap-1 rounded-md border border-line bg-card px-3 disabled:opacity-40"
            >
              <ArrowDownToLine size={14} />
              导出{picked.length ? ` (${picked.length})` : ""}
            </button>
            <button
              disabled={!picked.length}
              type="button"
              onClick={() =>
                saveFile(
                  "知识文档.txt",
                  picked
                    .map(({ doc }) => `# ${doc.title}\n知识库：${doc.collection}\n\n${doc.content}`)
                    .join("\n\n────────────────\n\n"),
                  "text/plain;charset=utf-8",
                )
              }
              className="min-h-9 rounded-md border border-line bg-card px-3 disabled:opacity-40"
            >
              批量下载 ({picked.length})
            </button>
          </div>
          <label className="mb-3 flex items-center gap-2 text-xs text-muted">
            <input
              type="checkbox"
              checked={
                visible.length > 0 && visible.every((item) => selected.includes(item.doc.id))
              }
              onChange={(e) =>
                setSelected(
                  e.target.checked
                    ? [...new Set([...selected, ...visible.map((item) => item.doc.id)])]
                    : selected.filter((id) => !visible.some((item) => item.doc.id === id)),
                )
              }
            />
            选择本页文档
          </label>
          <div className="space-y-3">
            {visible.length === 0 ? (
              <Panel className="p-10 text-center text-sm text-muted">
                <Search className="mx-auto mb-3" />
                没有符合条件的文档。请调整检索词或重置筛选条件。
              </Panel>
            ) : (
              visible.map(({ doc, text, score }) => (
                <Panel key={doc.id} className="p-5">
                  <div className="flex items-start gap-3">
                    <input
                      aria-label={`选择 ${doc.title}`}
                      type="checkbox"
                      checked={selected.includes(doc.id)}
                      onChange={() =>
                        setSelected(
                          selected.includes(doc.id)
                            ? selected.filter((id) => id !== doc.id)
                            : [...selected, doc.id],
                        )
                      }
                      className="mt-1"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap justify-between gap-2">
                        <button
                          type="button"
                          onClick={() => setDetailId(doc.id)}
                          className="text-left text-base font-semibold text-teal hover:underline"
                        >
                          {doc.title}
                        </button>
                        <span className="rounded-full bg-blue-50 px-2 py-1 text-xs text-teal">
                          关键词得分 {score.toFixed(1)}
                        </span>
                      </div>
                      <p className="mt-2 line-clamp-3 whitespace-pre-wrap text-sm leading-6 text-muted">
                        {text}
                      </p>
                      <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-muted">
                        <span className="flex items-center gap-1">
                          <Database size={13} />
                          {doc.collection}
                        </span>
                        <span className="flex items-center gap-1">
                          <CalendarDays size={13} />
                          {doc.updatedAt.slice(0, 10)}
                        </span>
                        <span className="flex items-center gap-1">
                          <UserRound size={13} />
                          {doc.owner}
                        </span>
                        <span className="rounded bg-paper px-2 py-1">
                          {LEVELS[doc.sensitivity]}
                        </span>
                        <span className="flex items-center gap-1">
                          <FileText size={13} />
                          {doc.chunks.length} 个切片
                        </span>
                      </div>
                    </div>
                  </div>
                </Panel>
              ))
            )}
          </div>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-xs text-muted">
            <p>
              显示 {results.length ? (current - 1) * PAGE_SIZE + 1 : 0}–
              {Math.min(current * PAGE_SIZE, results.length)} 条，共 {results.length} 条
            </p>
            <div className="flex items-center gap-2">
              <button
                aria-label="上一页"
                disabled={current === 1}
                onClick={() => setPage(current - 1)}
                className="rounded border border-line bg-card p-2 disabled:opacity-40"
              >
                <ChevronLeft size={16} />
              </button>
              <span>
                {current} / {pages}
              </span>
              <button
                aria-label="下一页"
                disabled={current === pages}
                onClick={() => setPage(current + 1)}
                className="rounded border border-line bg-card p-2 disabled:opacity-40"
              >
                <ChevronRight size={16} />
              </button>
            </div>
          </div>
        </div>
      </div>
      {detail ? (
        <div className="fixed inset-0 z-50 flex justify-end">
          <button
            type="button"
            aria-label="关闭文档预览"
            onClick={() => setDetailId(null)}
            className="absolute inset-0 bg-black/30"
          />
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="search-detail-title"
            className="relative h-full w-full max-w-2xl overflow-auto bg-card p-6 shadow-xl"
          >
            <button
              type="button"
              aria-label="关闭"
              onClick={() => setDetailId(null)}
              className="float-right p-2"
            >
              <X size={20} />
            </button>
            <p className="mb-2 text-xs text-muted">原文预览 · {detail.collection}</p>
            <h2 id="search-detail-title" className="text-xl font-semibold">
              {detail.title}
            </h2>
            <p className="mt-3 text-xs text-muted">
              {detail.owner} · {detail.updatedAt.slice(0, 10)} · {LEVELS[detail.sensitivity]}
            </p>
            <p className="mt-6 whitespace-pre-wrap text-sm leading-7">{detail.content}</p>
            <button
              type="button"
              className="mt-6 rounded-md bg-teal px-4 py-2 text-sm text-teal-fg"
              onClick={() =>
                saveFile(
                  `${detail.title.replace(/[\\/:*?"<>|]/g, "_")}.txt`,
                  detail.content,
                  "text/plain;charset=utf-8",
                )
              }
            >
              下载原文
            </button>
          </section>
        </div>
      ) : null}
    </div>
  );
}
