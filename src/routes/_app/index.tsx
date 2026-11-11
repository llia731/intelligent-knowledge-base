import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { PageTitle, Panel } from "@/components/app-shell";
import { collectionNames } from "@/lib/kb/collections";
import {
  Database,
  FileText,
  FilePlus2,
  Search,
  MessageSquare,
  Upload,
  Library,
  Shield,
  ScrollText,
  Bot,
  UserRound,
  ArrowUpRight,
  Clock,
  CircleAlert,
} from "lucide-react";
import { canReadDoc } from "@/lib/kb/query";
import { useCan } from "@/lib/kb/use-can";
import { formatTime } from "@/lib/utils";
import { useKb } from "@/lib/kb/store";

export const Route = createFileRoute("/_app/")({
  component: HomePage,
});

function HomePage() {
  const navigate = useNavigate();
  const docs = useKb((s) => s.docs);
  const collections = useKb((s) => s.collections);
  const assistants = useKb((s) => s.assistants);
  const addAssistant = useKb((s) => s.addAssistant);
  const can = useCan();
  const accessRole = useKb((s) => s.accessRole);
  const acl = useKb((s) => s.acl);
  const grants = useKb((s) => s.grants);
  const traces = useKb((s) => s.traces);
  const logs = useKb((s) => s.logs);
  const searches = useKb((s) => s.searches);
  const asks = useKb((s) => s.asks);
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("制度问答助手");
  const [scope, setScope] = useState("全部知识库");
  const [style, setStyle] = useState("严谨引用");
  const live = docs.filter(
    (doc) => doc.status !== "trashed" && canReadDoc(doc, { accessRole, acl, grants }),
  );
  const accessibleCollections = collections.filter(
    (name) => !acl[name]?.length || acl[name].includes(accessRole),
  );
  const names = collectionNames(live, accessibleCollections, { seed: false });
  const safeLogs = can("系统日志")
    ? logs
    : logs.filter((entry) => live.some((doc) => doc.title === entry.target));

  const today = new Date().toLocaleDateString();
  const counts = new Map<string, number>();
  traces.forEach((trace) =>
    trace.hits.forEach((hit) => counts.set(hit.title, (counts.get(hit.title) || 0) + 1)),
  );
  const popular = live
    .filter((doc) => counts.has(doc.title))
    .sort((a, b) => (counts.get(b.title) || 0) - (counts.get(a.title) || 0))
    .slice(0, 5);
  const missing = (can("系统日志") ? traces : [])
    .filter((t) => t.kind === "检索查询" && !t.hits.length)
    .slice(0, 4);
  const metrics = [
    { label: "知识库数量", value: names.length, icon: Database, note: "当前可访问知识库" },
    { label: "文档总数", value: live.length, icon: FileText, note: "不含回收站" },
    {
      label: "今日新增",
      value: live.filter((d) => new Date(d.updatedAt).toLocaleDateString() === today).length,
      icon: FilePlus2,
      note: "按当前文档更新时间统计",
    },
    { label: "检索次数", value: searches, icon: Search, note: "当前浏览器累计" },
    { label: "问答次数", value: asks, icon: MessageSquare, note: "当前浏览器累计" },
  ];
  const shortcuts = [
    { label: "上传文档", perm: "知识上传", to: "/upload", icon: Upload },
    { label: "智能检索", perm: "智能检索", to: "/search", icon: Search },
    { label: "AI 问答", perm: "AI问答", to: "/ask", icon: MessageSquare },
    { label: "知识管理", perm: "知识管理", to: "/library", icon: Library },
    { label: "权限设置", perm: "权限设置", to: "/permissions", icon: Shield },
    { label: "审计日志", perm: "审计日志", to: "/audit", icon: ScrollText },
  ];
  return (
    <div>
      <PageTitle kicker="用户端" title="首页" />
      <p className="-mt-4 mb-6 text-sm text-muted">欢迎使用 AI 智能知识库</p>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {metrics.map(({ label, value, icon: Icon, note }) => (
          <Panel className="p-5" key={label}>
            <div className="flex items-center justify-between text-xs text-muted">
              <span>{label}</span>
              <span className="rounded-md bg-blue-50 p-1.5 text-teal">
                <Icon className="size-4" />
              </span>
            </div>
            <p className="mt-2 text-3xl font-semibold tabular-nums">{value.toLocaleString()}</p>
            <p className="mt-2 text-[11px] text-muted">{note}</p>
          </Panel>
        ))}
      </div>
      <Panel className="mt-5 p-5">
        <h2 className="mb-4 text-sm font-semibold">快捷入口</h2>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 xl:grid-cols-6">
          {shortcuts
            .filter((item) => can(item.perm))
            .map(({ label, to, icon: Icon }) => (
              <Link
                key={to}
                to={to}
                className="flex min-h-24 flex-col items-center justify-center gap-3 rounded-lg border border-line bg-paper text-sm transition hover:border-teal hover:bg-blue-50"
              >
                <span className="rounded-full bg-blue-100 p-2 text-teal">
                  <Icon className="size-5" />
                </span>
                {label}
              </Link>
            ))}
          <button
            onClick={() => setOpen(true)}
            className="flex min-h-24 flex-col items-center justify-center gap-3 rounded-lg border border-line bg-paper text-sm hover:border-teal"
          >
            <span className="rounded-full bg-blue-100 p-2 text-teal">
              <Bot className="size-5" />
            </span>
            创建助手
          </button>
          <button
            onClick={() => window.dispatchEvent(new Event("kb:profile"))}
            className="flex min-h-24 flex-col items-center justify-center gap-3 rounded-lg border border-line bg-paper text-sm hover:border-teal"
          >
            <span className="rounded-full bg-blue-100 p-2 text-teal">
              <UserRound className="size-5" />
            </span>
            个人中心
          </button>
        </div>
        {assistants.length > 0 && (
          <p className="mt-4 text-xs text-muted">
            已有助手：{assistants.map((item) => item.name).join("、")}。可在 AI 问答中选择。
          </p>
        )}
      </Panel>
      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <Panel className="p-5">
          <div className="mb-5 flex items-center justify-between">
            <h2 className="text-sm font-semibold">最近动态</h2>
            {can("审计日志") && (
              <Link to="/audit" className="text-xs text-teal">
                查看全部
              </Link>
            )}
          </div>
          <div className="space-y-5">
            {safeLogs.slice(0, 4).map((entry) => (
              <div className="flex gap-3" key={entry.id}>
                <span className="grid size-8 shrink-0 place-items-center rounded-full bg-blue-50 text-teal">
                  <Clock className="size-4" />
                </span>
                <div className="min-w-0">
                  <p className="text-sm font-medium">{entry.action}</p>
                  <p className="mt-1 truncate text-xs text-muted">
                    {entry.actor} · {entry.target}
                  </p>
                  <p className="mt-1 text-xs text-muted">{formatTime(entry.createdAt)}</p>
                </div>
              </div>
            ))}
            {!safeLogs.length && (
              <p className="py-8 text-center text-sm text-muted">
                暂无动态，上传或检索后会记录在这里。
              </p>
            )}
          </div>
        </Panel>
        <Panel className="p-5">
          <div className="mb-5 flex items-center justify-between">
            <h2 className="text-sm font-semibold">热门知识排行</h2>
            <Link to="/library" className="text-xs text-teal">
              查看全部
            </Link>
          </div>
          {popular.length ? (
            <ol className="space-y-5">
              {popular.map((doc, i) => (
                <li className="flex items-start gap-3" key={doc.id}>
                  <span className="grid size-6 shrink-0 place-items-center rounded bg-paper text-xs font-medium">
                    {i + 1}
                  </span>
                  <button
                    onClick={() => void navigate({ to: "/search", search: { q: doc.title } })}
                    className="flex-1 text-left"
                  >
                    <span className="block text-sm">{doc.title}</span>
                    <span className="mt-1 block text-xs text-muted">
                      召回 {counts.get(doc.title)} 次 · {doc.collection}
                    </span>
                  </button>
                  <ArrowUpRight className="size-4 text-muted" />
                </li>
              ))}
            </ol>
          ) : (
            <>
              <p className="mb-4 rounded-lg bg-paper p-3 text-xs leading-5 text-muted">
                尚无检索统计。完成检索后将按召回次数排序，以下为近期知识。
              </p>
              {live.slice(0, 4).map((doc) => (
                <button
                  key={doc.id}
                  onClick={() => void navigate({ to: "/search", search: { q: doc.title } })}
                  className="flex w-full items-center gap-2 py-3 text-left text-sm hover:text-teal"
                >
                  <FileText className="size-4 text-muted" />
                  {doc.title}
                </button>
              ))}
            </>
          )}
        </Panel>
      </div>
      <Panel className="mt-5 p-5">
        <div className="flex items-center gap-2">
          <CircleAlert className="size-4 text-amber-500" />
          <h2 className="text-sm font-semibold">知识缺口提醒</h2>
          <span className="ml-auto rounded-full bg-amber-50 px-2 py-1 text-xs text-copper">
            {missing.length} 条近期零结果检索
          </span>
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          {missing.map((item) => (
            <div key={item.id} className="rounded-lg border border-line p-3 text-sm">
              <p>{item.query}</p>
              <p className="mt-1 text-xs text-muted">暂无匹配知识，可补充文档后重试。</p>
            </div>
          ))}
        </div>
        {!missing.length && (
          <p className="text-sm text-muted">暂无零结果记录。此处会展示实际检索未命中的问题。</p>
        )}
      </Panel>
      {open ? (
        <div className="fixed inset-0 z-50 flex items-end justify-center sm:items-center">
          <button
            type="button"
            aria-label="关闭"
            className="absolute inset-0 bg-ink/40"
            onClick={() => setOpen(false)}
          />
          <Panel className="relative z-10 m-4 w-full max-w-lg p-5">
            <h2 className="font-display text-2xl">创建 AI 助手</h2>
            <label className="mt-3 block text-sm">
              助手名称
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                className="mt-1 min-h-11 w-full rounded-md border border-line px-3"
              />
            </label>
            <label className="mt-3 block text-sm">
              知识库范围
              <select
                value={scope}
                onChange={(event) => setScope(event.target.value)}
                className="mt-1 min-h-11 w-full rounded-md border border-line px-3"
              >
                <option>全部知识库</option>
                {names.map((item) => (
                  <option key={item}>{item}</option>
                ))}
              </select>
            </label>
            <label className="mt-3 block text-sm">
              回答风格
              <select
                value={style}
                onChange={(event) => setStyle(event.target.value)}
                className="mt-1 min-h-11 w-full rounded-md border border-line px-3"
              >
                <option>严谨引用</option>
                <option>客服话术</option>
                <option>简短结论</option>
              </select>
            </label>
            <p className="mt-3 text-sm text-muted">
              助手只影响检索范围和回答风格，不会另接外部模型。
            </p>
            <button
              type="button"
              className="mt-4 min-h-11 rounded-md bg-teal px-4 text-sm text-teal-fg"
              onClick={() => {
                addAssistant({ name, collection: scope, style });
                setOpen(false);
              }}
            >
              保存
            </button>
          </Panel>
        </div>
      ) : null}
    </div>
  );
}
