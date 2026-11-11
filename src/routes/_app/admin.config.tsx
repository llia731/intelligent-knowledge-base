import { createFileRoute } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { CalendarClock, Database, FileText, Plus, Settings2 } from "lucide-react";
import { PageTitle, Panel, NeedPerm } from "@/components/app-shell";
import type { ResourceLink } from "@/lib/kb/types";
import { useKb } from "@/lib/kb/store";
import { useCan } from "@/lib/kb/use-can";
import { uid } from "@/lib/utils";

export const Route = createFileRoute("/_app/admin/config")({ component: ConfigPage });
const field = "min-h-10 w-full rounded-md border border-line bg-card px-3 text-sm";
const MODELS = [
  ["BGE-large-zh-v1.5", "向量维度 1024，中文语义模型"],
  ["text-embedding-3-small", "向量维度 1536，多语言模型"],
  ["M3E-base", "向量维度 768，轻量模型"],
];
function ConfigPage() {
  const can = useCan(),
    settings = useKb((s) => s.settings),
    saveSettings = useKb((s) => s.saveSettings),
    connections = useKb((s) => s.connections),
    saveConnections = useKb((s) => s.saveConnections),
    addCollection = useKb((s) => s.addCollection),
    collections = useKb((s) => s.collections);
  const [chunkSize, setChunkSize] = useState(settings.chunkSize),
    [overlap, setOverlap] = useState(settings.overlap),
    [strict, setStrict] = useState(settings.strict);
  const [links, setLinks] = useState<ResourceLink[]>(connections),
    [editing, setEditing] = useState<ResourceLink | null>(null),
    [name, setName] = useState(""),
    [createOpen, setCreateOpen] = useState(false),
    [notice, setNotice] = useState("");
  useEffect(() => {
    setLinks(connections);
  }, [connections]);
  useEffect(() => {
    setChunkSize(settings.chunkSize);
    setOverlap(settings.overlap);
    setStrict(settings.strict);
  }, [settings]);
  const sources = links.filter(
    (link) => !["生成模型", "嵌入模型", "向量数据库"].includes(link.kind),
  );
  const embedding = links.find((link) => link.kind === "嵌入模型");
  if (!can("知识库配置")) return <NeedPerm perm="知识库配置">{null}</NeedPerm>;
  function updateLink(link: ResourceLink) {
    const next = links.some((item) => item.id === link.id)
      ? links.map((item) => (item.id === link.id ? link : item))
      : [...links, link];
    setLinks(next);
    saveConnections(next);
    setNotice("配置已保存到本机。外部服务尚未连接。");
  }
  return (
    <div>
      <PageTitle kicker="后台管理" title="知识库配置">
        <p className="text-sm text-muted">管理数据来源、索引策略与同步计划</p>
      </PageTitle>
      {notice && (
        <p
          role="status"
          className="mb-4 rounded-md border border-line bg-card px-4 py-3 text-sm text-teal"
        >
          {notice}
        </p>
      )}
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(280px,1fr)]">
        <Panel className="overflow-hidden p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="flex items-center gap-2 font-semibold">
              <Database className="size-4" />
              数据来源列表
            </h2>
            <button
              className="flex min-h-10 items-center gap-2 rounded-md bg-teal px-4 text-sm text-white"
              onClick={() =>
                setEditing({
                  id: uid("source"),
                  kind: "在线文档",
                  label: "",
                  endpoint: "",
                  identifier: "",
                  secretRef: "",
                  extra: "",
                })
              }
            >
              <Plus className="size-4" />
              新增来源
            </button>
          </div>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[540px] text-left text-sm">
              <thead className="text-xs text-muted">
                <tr>
                  {["来源名称", "类型", "状态", "上次同步", "操作"].map((t) => (
                    <th key={t} className="py-3 font-medium">
                      {t}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {sources.map((link) => (
                  <tr className="border-t border-line" key={link.id}>
                    <td className="py-4">
                      <span className="flex items-center gap-2">
                        <FileText className="size-4 text-teal" />
                        {link.label}
                      </span>
                    </td>
                    <td className="py-4 text-muted">{link.kind}</td>
                    <td>
                      <span className="rounded bg-warn-bg px-2 py-1 text-xs text-copper">
                        未接通
                      </span>
                    </td>
                    <td className="text-muted">—</td>
                    <td>
                      <button className="text-teal" onClick={() => setEditing({ ...link })}>
                        编辑
                      </button>
                      <button
                        title="需要接入来源同步服务"
                        disabled
                        className="ml-3 text-muted opacity-50"
                      >
                        立即同步
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!sources.length && (
            <div className="rounded-lg bg-paper px-4 py-10 text-center">
              <Database className="mx-auto size-8 text-muted" />
              <p className="mt-3 text-sm font-medium">尚未配置外部知识源</p>
              <p className="mt-2 text-xs leading-5 text-muted">
                可登记在线文档、网页、数据库或 Wiki 的连接信息。
                <br />
                自动采集与同步需接入对应服务。
              </p>
            </div>
          )}
          <div className="mt-5 flex items-center justify-between border-t border-line pt-4">
            <p className="text-xs text-muted">
              本地知识库：{collections.length ? collections.join("、") : "可在上传时选择已有知识库"}
            </p>
            <button className="shrink-0 text-sm text-teal" onClick={() => setCreateOpen(true)}>
              新建知识库
            </button>
          </div>
        </Panel>
        <Panel className="p-5">
          <h2 className="flex items-center gap-2 font-semibold">
            <Settings2 className="size-4" />
            索引设置
          </h2>
          <label className="mt-4 block text-xs text-muted">
            分块策略
            <select className={`${field} mt-2`} aria-label="分块策略" value="text" disabled>
              <option value="text">文本长度切分</option>
            </select>
          </label>
          <label className="mt-5 block text-sm">
            最大块长度 <span className="float-right tabular-nums">{chunkSize}</span>
            <input
              aria-label="最大块长度"
              type="range"
              min={160}
              max={520}
              step={20}
              value={chunkSize}
              onChange={(e) => setChunkSize(Number(e.target.value))}
              className="mt-3 w-full accent-teal"
            />
          </label>
          <label className="mt-5 block text-sm">
            重叠长度 <span className="float-right tabular-nums">{overlap}</span>
            <input
              aria-label="重叠长度"
              type="range"
              min={0}
              max={120}
              step={10}
              value={overlap}
              onChange={(e) => setOverlap(Number(e.target.value))}
              className="mt-3 w-full accent-teal"
            />
          </label>
          <label className="mt-5 flex items-center justify-between gap-3 text-sm">
            仅知识库作答
            <input
              type="checkbox"
              checked={strict}
              onChange={(e) => setStrict(e.target.checked)}
              className="size-4 accent-teal"
            />
          </label>
          <p className="mt-4 text-xs leading-5 text-muted">
            新上传的文本自动切片；语义去重尚未接入。保存将对已索引文档重新切片。
          </p>
          <button
            className="mt-4 min-h-10 w-full rounded-md bg-teal px-3 text-sm text-white"
            onClick={() => {
              saveSettings({ chunkSize, overlap, strict });
              setNotice("分块策略已保存，已索引文档已重新切片。");
            }}
          >
            保存并重新索引
          </button>
        </Panel>
      </div>
      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <Panel className="p-5">
          <h2 className="flex items-center gap-2 font-semibold">
            <CalendarClock className="size-4" />
            同步计划
          </h2>
          <div className="mt-4 space-y-3">
            {[
              ["每日全量同步", "定时拉取全部来源"],
              ["实时增量同步", "通过 Webhook 触发"],
              ["每周深度重建索引", "定期整理索引"],
            ].map(([title, detail]) => (
              <div
                key={title}
                className="flex items-center justify-between rounded-md bg-paper p-4"
              >
                <div>
                  <h3 className="text-sm font-medium">{title}</h3>
                  <p className="mt-1 text-xs text-muted">{detail}</p>
                </div>
                <span className="text-xs text-muted">未接通</span>
              </div>
            ))}
          </div>
          <p className="mt-4 text-xs leading-5 text-muted">
            当前无后台调度服务，不会启动定时或自动同步。
          </p>
        </Panel>
        <Panel className="p-5">
          <div className="flex justify-between">
            <h2 className="font-semibold">Embedding 模型</h2>
            {embedding && (
              <button className="text-sm text-teal" onClick={() => setEditing({ ...embedding })}>
                配置
              </button>
            )}
          </div>
          <p className="mt-2 text-xs text-muted">选择并保存模型标识，接通服务后使用</p>
          <div className="mt-4 space-y-3">
            {MODELS.map(([id, detail]) => (
              <label
                key={id}
                className={`flex cursor-pointer items-center gap-3 rounded-lg border p-4 ${embedding?.identifier === id ? "border-teal bg-teal/5" : "border-line"}`}
              >
                <input
                  name="embedding"
                  type="radio"
                  className="accent-teal"
                  checked={embedding?.identifier === id}
                  onChange={() => {
                    if (embedding) updateLink({ ...embedding, identifier: id });
                  }}
                />
                <span>
                  <span className="block text-sm font-medium">{id}</span>
                  <span className="mt-1 block text-xs text-muted">{detail}</span>
                </span>
              </label>
            ))}
          </div>
          <p className="mt-4 text-xs leading-5 text-muted">
            嵌入服务未接通。当前不会生成向量或触发向量索引重建，检索仍使用本地关键词召回。
          </p>
        </Panel>
      </div>
      <Panel className="mt-5 p-5">
        <h2 className="font-semibold">外部资源连接</h2>
        <p className="mt-2 text-xs text-muted">
          保存地址和密钥引用，不保存明文密钥；配置不会自动发起连接。
        </p>
        <div className="mt-4 grid gap-4 md:grid-cols-3">
          {links
            .filter((l) => ["生成模型", "嵌入模型", "向量数据库"].includes(l.kind))
            .map((link) => (
              <div key={link.id} className="rounded-lg border border-line p-4">
                <div className="flex justify-between">
                  <h3 className="text-sm font-medium">{link.kind}</h3>
                  <span className="text-xs text-copper">未连接</span>
                </div>
                <p className="mt-2 truncate text-xs text-muted">{link.label}</p>
                <p className="mt-2 truncate text-xs text-muted">
                  {link.endpoint || "尚未填写接口地址"}
                </p>
                <button className="mt-4 text-sm text-teal" onClick={() => setEditing({ ...link })}>
                  编辑配置
                </button>
              </div>
            ))}
        </div>
      </Panel>
      {createOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4">
          <button
            className="absolute inset-0"
            aria-label="关闭新建知识库"
            onClick={() => setCreateOpen(false)}
          />
          <Panel className="relative w-full max-w-md p-6">
            <h2 className="font-semibold">新建知识库</h2>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (name.trim()) {
                  addCollection(name.trim());
                  setNotice(`知识库「${name.trim()}」已创建，可在知识上传中选用。`);
                  setName("");
                  setCreateOpen(false);
                }
              }}
            >
              <label className="mt-4 block text-sm">
                知识库名称
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="例如：算法规范库"
                  className={`${field} mt-2`}
                />
              </label>
              <div className="mt-5 flex justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setCreateOpen(false)}
                  className="text-sm text-muted"
                >
                  取消
                </button>
                <button className="min-h-10 rounded-md bg-teal px-4 text-sm text-white">
                  创建知识库
                </button>
              </div>
            </form>
          </Panel>
        </div>
      )}
      {editing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4">
          <button
            className="absolute inset-0"
            aria-label="关闭连接配置"
            onClick={() => setEditing(null)}
          />
          <Panel className="relative max-h-[90vh] w-full max-w-lg overflow-auto p-6">
            <h2 className="font-semibold">{editing.label ? "编辑连接配置" : "新增来源"}</h2>
            <p className="mt-2 text-xs text-muted">仅保存配置，当前外部服务尚未接通。</p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                updateLink(editing);
                setEditing(null);
              }}
            >
              {!["生成模型", "嵌入模型", "向量数据库"].includes(editing.kind) && (
                <label className="mt-4 block text-sm">
                  来源类型
                  <select
                    className={`${field} mt-2`}
                    value={editing.kind}
                    onChange={(e) => setEditing({ ...editing, kind: e.target.value })}
                  >
                    {["在线文档", "网页抓取", "数据库", "第三方 Wiki"].map((v) => (
                      <option key={v}>{v}</option>
                    ))}
                  </select>
                </label>
              )}
              {(
                [
                  ["label", "显示名称"],
                  ["endpoint", "接口地址"],
                  ["identifier", "资源标识"],
                  ["secretRef", "密钥引用"],
                  ["extra", "附加参数"],
                ] as const
              ).map(([key, label]) => (
                <label key={key} className="mt-4 block text-sm">
                  {label}
                  <input
                    required={key === "label"}
                    type={key === "endpoint" ? "url" : "text"}
                    value={editing[key]}
                    onChange={(e) => setEditing({ ...editing, [key]: e.target.value })}
                    placeholder={
                      key === "endpoint" ? "https://" : key === "secretRef" ? "不填写明文密钥" : ""
                    }
                    className={`${field} mt-2`}
                  />
                </label>
              ))}
              <div className="mt-5 flex justify-end gap-3">
                <button
                  type="button"
                  className="text-sm text-muted"
                  onClick={() => setEditing(null)}
                >
                  取消
                </button>
                <button className="min-h-10 rounded-md bg-teal px-4 text-sm text-white">
                  保存连接配置
                </button>
              </div>
            </form>
          </Panel>
        </div>
      )}
    </div>
  );
}
