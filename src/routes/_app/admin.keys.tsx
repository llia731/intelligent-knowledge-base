import { createFileRoute } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { Plus, X, AlertTriangle, KeyRound, ShieldCheck, Copy, Check } from "lucide-react";
import { create } from "zustand";
import { persist } from "zustand/middleware";
import { PageTitle, Panel, NeedPerm } from "@/components/app-shell";
import { useKb } from "@/lib/kb/store";
import type { ApiKey } from "@/lib/kb/types";
import { useCan } from "@/lib/kb/use-can";
import { uid } from "@/lib/utils";
export const Route = createFileRoute("/_app/admin/keys")({ component: KeysPage });
type KeyMeta = {
  quotas: Record<string, number>;
  revoked: ApiKey[];
  setQuota: (id: string, value: number) => void;
  archive: (key: ApiKey) => void;
  unarchive: (id: string) => void;
};
const useKeyMeta = create<KeyMeta>()(
  persist(
    (set) => ({
      quotas: {},
      revoked: [],
      setQuota: (id, value) => set((s) => ({ quotas: { ...s.quotas, [id]: value } })),
      archive: (key) =>
        set((s) => ({ revoked: [key, ...s.revoked.filter((r) => r.id !== key.id)] })),
      unarchive: (id) => set((s) => ({ revoked: s.revoked.filter((r) => r.id !== id) })),
    }),
    { name: "zhishi-key-metadata-v1", skipHydration: true },
  ),
);
function KeysPage() {
  const keys = useKb((s) => s.keys),
    freshSecret = useKb((s) => s.freshSecret),
    createKey = useKb((s) => s.createKey),
    revokeKey = useKb((s) => s.revokeKey),
    dismissSecret = useKb((s) => s.dismissSecret);
  const meta = useKeyMeta();
  const can = useCan();
  const [open, setOpen] = useState(false),
    [name, setName] = useState(""),
    [scopes, setScopes] = useState<string[]>(["搜索", "问答"]),
    [quota, setQuota] = useState("100000"),
    [detail, setDetail] = useState<ApiKey | null>(null),
    [confirm, setConfirm] = useState<ApiKey | null>(null),
    [copied, setCopied] = useState(false),
    [notice, setNotice] = useState("");
  useEffect(() => {
    void useKeyMeta.persist.rehydrate();
  }, []);
  if (!can("API密钥")) return <NeedPerm perm="API密钥">{null}</NeedPerm>;
  const all = [...keys, ...meta.revoked.filter((r) => !keys.some((k) => k.id === r.id))];
  const warnings = keys.filter((k) => meta.quotas[k.id] > 0 && k.calls / meta.quotas[k.id] >= 0.9);
  function restore(key: ApiKey) {
    useKb.setState((s) => ({
      keys: [key, ...s.keys.filter((k) => k.id !== key.id)],
      logs: [
        {
          id: uid("log"),
          actor: s.profile.name,
          action: "恢复演示密钥",
          target: key.name,
          result: "本地记录已恢复",
          createdAt: new Date().toISOString(),
        },
        ...s.logs,
      ],
    }));
    meta.unarchive(key.id);
  }
  return (
    <div>
      <PageTitle kicker="接入" title="API 密钥">
        <p className="text-sm text-muted">管理第三方接入密钥、权限范围与使用统计</p>
      </PageTitle>
      <Panel className="mb-5 flex flex-wrap items-center justify-between gap-3 p-5">
        <div>
          <h2 className="text-sm font-semibold">API 密钥列表</h2>
          <p className="mt-1 text-xs text-muted">
            当前为本地演示记录，尚未接入 API 网关；权限和配额不会限制真实接口。
          </p>
        </div>
        <button
          onClick={() => {
            setOpen(true);
            setNotice("");
          }}
          className="flex min-h-10 items-center gap-2 rounded-md bg-teal px-4 text-sm text-white"
        >
          <Plus className="size-4" />
          创建密钥
        </button>
      </Panel>
      <Panel className="overflow-x-auto">
        <table className="w-full min-w-[800px] text-left text-sm">
          <thead className="border-b border-line text-xs text-muted">
            <tr>
              {["密钥名称", "密钥", "权限范围", "调用量（本地示例）", "状态", "操作"].map((v) => (
                <th key={v} className="px-4 py-4 font-medium">
                  {v}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {all.map((key) => {
              const active = keys.some((k) => k.id === key.id),
                limit = meta.quotas[key.id],
                ratio = limit ? Math.min(100, (key.calls / limit) * 100) : 0;
              return (
                <tr key={key.id} className="border-b border-line last:border-0">
                  <td className="px-4 py-4">
                    <p className="font-medium">{key.name}</p>
                    <p className="mt-1 text-xs text-muted">创建于 {key.createdAt}</p>
                  </td>
                  <td className="px-4 py-4 font-mono text-xs">{key.secretPreview}</td>
                  <td className="px-4 py-4">{key.scopes.join(" / ")}</td>
                  <td className="px-4 py-4">
                    <div className="mb-2 h-1.5 w-28 overflow-hidden rounded-full bg-line">
                      <div
                        className={`h-full ${ratio >= 90 ? "bg-amber-500" : "bg-teal"}`}
                        style={{ width: `${ratio}%` }}
                      />
                    </div>
                    <p className="text-xs text-muted">
                      {key.calls.toLocaleString()} / {limit ? limit.toLocaleString() : "未设置配额"}
                    </p>
                  </td>
                  <td className="px-4 py-4">
                    <span
                      className={`rounded px-2 py-1 text-xs ${!active ? "bg-paper text-muted" : ratio >= 90 ? "bg-warn-bg text-copper" : "bg-ok-bg text-ok"}`}
                    >
                      {!active ? "已撤销" : ratio >= 90 ? "将超限" : "启用"}
                    </span>
                  </td>
                  <td className="px-4 py-4">
                    <div className="flex gap-3">
                      <button onClick={() => setDetail(key)} className="text-teal">
                        查看
                      </button>
                      {active ? (
                        <button onClick={() => setConfirm(key)} className="text-muted">
                          撤销
                        </button>
                      ) : (
                        <button onClick={() => restore(key)} className="text-teal">
                          恢复
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {!all.length && (
          <p className="p-10 text-center text-sm text-muted">暂无密钥，点击创建密钥开始演示。</p>
        )}
      </Panel>
      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <Panel className="p-5">
          <h2 className="text-sm font-semibold">接口调用分布</h2>
          <div className="mt-5 space-y-4">
            {["POST /v1/search", "POST /v1/chat", "GET /v1/documents"].map((api) => (
              <div key={api}>
                <div className="flex justify-between text-xs">
                  <span>{api}</span>
                  <span className="text-muted">暂无统计</span>
                </div>
                <div className="mt-2 h-1.5 rounded-full bg-line" />
              </div>
            ))}
          </div>
          <p className="mt-4 text-xs text-muted">
            尚未连接真实接口统计，不以密钥示例调用量推算接口占比。
          </p>
        </Panel>
        <Panel className="p-5">
          <h2 className="text-sm font-semibold">配额提醒</h2>
          <div className="mt-4 space-y-3">
            {warnings.length ? (
              warnings.map((key) => (
                <div key={key.id} className="flex gap-2 rounded-lg border border-line p-3">
                  <AlertTriangle className="size-4 shrink-0 text-copper" />
                  <p className="text-xs leading-5">
                    {key.name} 的本地示例调用量达到设置配额的{" "}
                    {Math.round((key.calls / meta.quotas[key.id]) * 100)}%。
                  </p>
                </div>
              ))
            ) : (
              <p className="rounded-lg border border-line bg-paper p-3 text-xs text-muted">
                当前没有达到提醒阈值的本地记录。
              </p>
            )}
            <div className="flex gap-2 rounded-lg border border-line bg-paper p-3">
              <ShieldCheck className="size-4 shrink-0 text-muted" />
              <p className="text-xs leading-5 text-muted">
                安全告警未接通。密钥泄露时应在实际服务中撤销并重新生成。
              </p>
            </div>
          </div>
        </Panel>
      </div>
      {(open || freshSecret) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="create-key-title"
            className="w-full max-w-lg rounded-lg bg-card p-6"
          >
            <div className="flex justify-between">
              <h2 id="create-key-title" className="text-lg font-semibold">
                {freshSecret ? "请保存演示密钥" : "创建密钥"}
              </h2>
              <button
                aria-label="关闭密钥窗口"
                onClick={() => {
                  setOpen(false);
                  dismissSecret();
                }}
              >
                <X className="size-5" />
              </button>
            </div>
            {freshSecret ? (
              <>
                <p className="mt-3 text-sm text-muted">
                  完整内容只显示一次。此密钥仅用于本地界面演示，不能用于实际 API 认证。
                </p>
                <p className="mt-4 break-all rounded-lg bg-paper p-4 font-mono text-sm">
                  {freshSecret}
                </p>
                <button
                  className="mt-3 flex items-center gap-2 text-sm text-teal"
                  onClick={() => {
                    void navigator.clipboard
                      .writeText(freshSecret)
                      .then(() => setCopied(true))
                      .catch(() => setNotice("复制不可用，请手动选择保存。"));
                  }}
                >
                  {copied ? <Check className="size-4" /> : <Copy className="size-4" />}
                  {copied ? "已复制" : "复制密钥"}
                </button>
                {notice && <p className="mt-2 text-xs text-muted">{notice}</p>}
                <button
                  onClick={() => {
                    dismissSecret();
                    setOpen(false);
                    setCopied(false);
                  }}
                  className="mt-5 rounded-md bg-teal px-4 py-2 text-sm text-white"
                >
                  我已保存
                </button>
              </>
            ) : (
              <form
                className="mt-5 space-y-4"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!name.trim() || !scopes.length) return;
                  createKey(name, scopes);
                  const key = useKb.getState().keys[0];
                  meta.setQuota(key.id, Number(quota));
                  setName("");
                  setCopied(false);
                }}
              >
                <label className="block text-sm">
                  密钥名称
                  <input
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="例如：官网搜索组件"
                    className="mt-2 min-h-10 w-full rounded-md border border-line px-3"
                  />
                </label>
                <fieldset>
                  <legend className="mb-2 text-sm">权限范围</legend>
                  <div className="flex gap-4">
                    {["搜索", "问答", "文档读取"].map((s) => (
                      <label key={s} className="flex items-center gap-2 text-sm">
                        <input
                          type="checkbox"
                          checked={scopes.includes(s)}
                          onChange={(e) =>
                            setScopes(
                              e.target.checked ? [...scopes, s] : scopes.filter((x) => x !== s),
                            )
                          }
                        />
                        {s}
                      </label>
                    ))}
                  </div>
                </fieldset>
                <label className="block text-sm">
                  演示月配额
                  <input
                    type="number"
                    required
                    min={1}
                    max={1000000000}
                    value={quota}
                    onChange={(e) => setQuota(e.target.value)}
                    className="mt-2 min-h-10 w-full rounded-md border border-line px-3"
                  />
                </label>
                <button
                  disabled={!name.trim() || !scopes.length}
                  className="min-h-10 rounded-md bg-teal px-4 text-sm text-white disabled:opacity-40"
                >
                  创建
                </button>
              </form>
            )}
          </section>
        </div>
      )}
      {detail && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="key-detail-title"
            className="w-full max-w-lg rounded-lg bg-card p-6"
          >
            <div className="flex justify-between">
              <h2 id="key-detail-title" className="flex items-center gap-2 text-lg font-semibold">
                <KeyRound className="size-5 text-teal" />
                {detail.name}
              </h2>
              <button aria-label="关闭密钥详情" onClick={() => setDetail(null)}>
                <X className="size-5" />
              </button>
            </div>
            <dl className="mt-5 space-y-3 text-sm">
              <div>
                <dt className="text-muted">密钥预览</dt>
                <dd className="mt-1 font-mono">{detail.secretPreview}</dd>
              </div>
              <div>
                <dt className="text-muted">权限</dt>
                <dd className="mt-1">{detail.scopes.join(" / ")}</dd>
              </div>
              <div>
                <dt className="text-muted">创建日期</dt>
                <dd className="mt-1">{detail.createdAt}</dd>
              </div>
            </dl>
            <p className="mt-5 text-xs text-muted">完整密钥仅在创建时展示。这里是本地演示记录。</p>
          </section>
        </div>
      )}
      {confirm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4">
          <section
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="revoke-title"
            className="w-full max-w-md rounded-lg bg-card p-6"
          >
            <h2 id="revoke-title" className="font-semibold">
              撤销「{confirm.name}」？
            </h2>
            <p className="mt-3 text-sm text-muted">
              该演示记录会移入已撤销列表，可以恢复。不会修改外部服务。
            </p>
            <div className="mt-5 flex justify-end gap-3">
              <button
                onClick={() => setConfirm(null)}
                className="rounded-md border border-line px-4 py-2 text-sm"
              >
                取消
              </button>
              <button
                onClick={() => {
                  meta.archive(confirm);
                  revokeKey(confirm.id);
                  setConfirm(null);
                }}
                className="rounded-md bg-teal px-4 py-2 text-sm text-white"
              >
                确认撤销
              </button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
