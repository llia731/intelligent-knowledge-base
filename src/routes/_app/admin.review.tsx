import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";
import { ShieldCheck, FileCheck, ScanSearch, MessageSquareWarning, Search, X } from "lucide-react";
import { PageTitle, Panel, NeedPerm } from "@/components/app-shell";
import { useKb } from "@/lib/kb/store";
import { useCan } from "@/lib/kb/use-can";
import { formatTime } from "@/lib/utils";
import type { ReviewItem } from "@/lib/kb/types";
export const Route = createFileRoute("/_app/admin/review")({ component: ReviewPage });
const tabs = [
  { id: "open", label: "待审核" },
  { id: "passed", label: "已通过" },
  { id: "rejected", label: "已拒绝" },
] as const;
function risk(item: ReviewItem) {
  return item.docId ? "敏感文档" : item.reason.includes("不满意") ? "用户反馈" : "其他风险";
}
function ReviewPage() {
  const reviews = useKb((s) => s.reviews),
    resolveReview = useKb((s) => s.resolveReview),
    docs = useKb((s) => s.docs);
  const can = useCan();
  const [status, setStatus] = useState<ReviewItem["status"]>("open"),
    [query, setQuery] = useState(""),
    [category, setCategory] = useState("全部风险"),
    [picked, setPicked] = useState<string[]>([]),
    [openId, setOpenId] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  if (!can("内容审核")) return <NeedPerm perm="内容审核">{null}</NeedPerm>;
  const filtered = reviews.filter(
    (r) =>
      r.status === status &&
      (category === "全部风险" || risk(r) === category) &&
      `${r.title}${r.reason}`.includes(query.trim()),
  );
  const pages = Math.max(1, Math.ceil(filtered.length / 6)),
    currentPage = Math.min(page, pages),
    rows = filtered.slice((currentPage - 1) * 6, currentPage * 6);
  const selected = rows.filter((r) => picked.includes(r.id) && r.status === "open");
  const detail = reviews.find((r) => r.id === openId),
    doc = docs.find((d) => d.id === detail?.docId);
  function batch(pass: boolean) {
    selected.forEach((r) => resolveReview(r.id, pass));
    setPicked([]);
  }
  return (
    <div>
      <PageTitle kicker="治理" title="内容审核">
        <p className="text-sm text-muted">审查上传文档与问答反馈，审核通过后文档进入索引</p>
      </PageTitle>
      <Panel className="p-5">
        <div className="flex flex-wrap gap-2 border-b border-line pb-4">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => {
                setStatus(tab.id);
                setPicked([]);
                setPage(1);
              }}
              className={`rounded-md px-4 py-2 text-sm ${status === tab.id ? "bg-teal text-white" : "border border-line bg-paper text-muted"}`}
            >
              {tab.label}
              <span className="ml-2 text-xs">
                {reviews.filter((r) => r.status === tab.id).length}
              </span>
            </button>
          ))}
        </div>
        <div className="my-4 flex flex-wrap items-center gap-2">
          <div className="flex min-w-0 items-center gap-2 rounded-md border border-line bg-paper px-3">
            <Search className="size-4 text-muted" />
            <input
              aria-label="搜索审核内容"
              placeholder="搜索内容关键词…"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(1);
              }}
              className="min-h-10 min-w-0 bg-transparent text-sm outline-none"
            />
          </div>
          <select
            aria-label="风险类型"
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setPage(1);
            }}
            className="ml-auto min-h-10 rounded-md border border-line bg-paper px-3 text-sm"
          >
            {["全部风险", "敏感文档", "用户反馈", "其他风险"].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
          {status === "open" && (
            <>
              <button
                disabled={!selected.length}
                onClick={() => batch(true)}
                className="min-h-10 rounded-md border border-line px-3 text-sm disabled:opacity-40"
              >
                批量通过
              </button>
              <button
                disabled={!selected.length}
                onClick={() => batch(false)}
                className="min-h-10 rounded-md border border-line px-3 text-sm disabled:opacity-40"
              >
                批量拒绝
              </button>
            </>
          )}
        </div>
        {status === "open" && rows.length > 0 && (
          <label className="mb-3 flex items-center gap-2 text-xs text-muted">
            <input
              type="checkbox"
              checked={rows.every((r) => picked.includes(r.id))}
              onChange={(e) => setPicked(e.target.checked ? rows.map((r) => r.id) : [])}
            />
            选择本页（已选 {selected.length} 项）
          </label>
        )}
        <div className="space-y-3">
          {rows.map((item) => (
            <article
              key={item.id}
              className="flex gap-3 rounded-lg border border-line bg-paper p-4"
            >
              {status === "open" && (
                <input
                  aria-label={`选择 ${item.title}`}
                  type="checkbox"
                  className="mt-1 self-start"
                  checked={picked.includes(item.id)}
                  onChange={(e) =>
                    setPicked(
                      e.target.checked
                        ? [...picked, item.id]
                        : picked.filter((id) => id !== item.id),
                    )
                  }
                />
              )}
              <div className="min-w-0 flex-1">
                <p className="text-xs text-muted">
                  <span className="mr-3 rounded bg-blue-50 px-2 py-1 text-teal">{risk(item)}</span>
                  {formatTime(item.createdAt)}
                </p>
                <h2 className="mt-3 text-sm font-medium">{item.title}</h2>
                <p className="mt-2 text-xs leading-5 text-muted">{item.reason}</p>
                <button className="mt-2 text-xs text-teal" onClick={() => setOpenId(item.id)}>
                  查看原文与详情
                </button>
              </div>
              {item.status === "open" ? (
                <div className="flex shrink-0 flex-col gap-2">
                  <button
                    onClick={() => resolveReview(item.id, true)}
                    className="rounded-md bg-teal px-4 py-2 text-sm text-white"
                  >
                    通过
                  </button>
                  <button
                    onClick={() => resolveReview(item.id, false)}
                    className="rounded-md border border-line px-4 py-2 text-sm"
                  >
                    拒绝
                  </button>
                </div>
              ) : (
                <span className="text-xs text-muted">
                  {item.status === "passed" ? "已通过" : "已拒绝"}
                </span>
              )}
            </article>
          ))}
          {!rows.length && (
            <p className="py-12 text-center text-sm text-muted">没有符合条件的审核内容</p>
          )}
        </div>
        <div className="mt-5 flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
          <span>
            共 {filtered.length} 条，第 {currentPage}/{pages} 页
          </span>
          <div className="flex gap-2">
            <button
              disabled={currentPage === 1}
              onClick={() => {
                setPage(currentPage - 1);
                setPicked([]);
              }}
              className="rounded-md border border-line px-3 py-2 disabled:opacity-40"
            >
              上一页
            </button>
            <button
              disabled={currentPage === pages}
              onClick={() => {
                setPage(currentPage + 1);
                setPicked([]);
              }}
              className="rounded-md border border-line px-3 py-2 disabled:opacity-40"
            >
              下一页
            </button>
          </div>
        </div>
      </Panel>
      <Panel className="mt-5 p-5">
        <h2 className="text-sm font-semibold">自动审核规则</h2>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {[
            {
              title: "敏感词拦截",
              desc: "上传命中敏感内容后进入人工复核",
              icon: ShieldCheck,
              ready: true,
            },
            { title: "版权比对", desc: "尚未连接版权比对服务", icon: FileCheck, ready: false },
            { title: "事实核查", desc: "尚未连接事实核查服务", icon: ScanSearch, ready: false },
            {
              title: "低质过滤",
              desc: "当前由用户不满意反馈进入复核",
              icon: MessageSquareWarning,
              ready: true,
            },
          ].map(({ title, desc, icon: Icon, ready }) => (
            <div key={title} className="rounded-lg border border-line bg-paper p-3">
              <h3 className="flex items-center gap-2 text-sm">
                <Icon className="size-4" />
                {title}
              </h3>
              <p className="mt-2 text-xs leading-5 text-muted">{desc}</p>
              <span className={`mt-2 inline-block text-xs ${ready ? "text-ok" : "text-muted"}`}>
                {ready ? "已启用" : "未接通"}
              </span>
            </div>
          ))}
        </div>
      </Panel>
      {detail && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4"
          onClick={() => setOpenId(null)}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="review-detail-title"
            onClick={(e) => e.stopPropagation()}
            className="max-h-[85vh] w-full max-w-2xl overflow-y-auto rounded-lg bg-card p-6"
          >
            <div className="flex items-center justify-between">
              <h2 id="review-detail-title" className="text-lg font-semibold">
                {detail.title}
              </h2>
              <button aria-label="关闭审核详情" onClick={() => setOpenId(null)}>
                <X className="size-5" />
              </button>
            </div>
            <p className="mt-3 text-sm text-muted">{detail.reason}</p>
            <p className="mt-4 whitespace-pre-wrap text-sm leading-7">
              {doc?.content ?? "这条反馈没有关联原文，请根据反馈内容进行人工复核。"}
            </p>
          </section>
        </div>
      )}
    </div>
  );
}
