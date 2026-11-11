import { createFileRoute } from "@tanstack/react-router";
import { Plus, Search, X } from "lucide-react";
import { useState } from "react";
import { PageTitle, Panel, NeedPerm } from "@/components/app-shell";
import { ACCESS_ROLES } from "@/lib/kb/access";
import { useKb } from "@/lib/kb/store";
import type { DemoUser } from "@/lib/kb/types";
import { useCan } from "@/lib/kb/use-can";
import { uid } from "@/lib/utils";

export const Route = createFileRoute("/_app/admin/users")({ component: UsersPage });
const inputClass =
  "min-h-10 rounded-md border border-line bg-paper px-3 text-sm outline-none focus:border-teal";
const emptyDraft = { name: "", email: "", dept: "", roleLabel: "普通用户" };

function UsersPage() {
  const users = useKb((s) => s.users);
  const toggleUser = useKb((s) => s.toggleUser);
  const can = useCan();
  const [keyword, setKeyword] = useState("");
  const [role, setRole] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState(emptyDraft);
  const roles = [...new Set([...ACCESS_ROLES, ...users.map((user) => user.roleLabel)])];
  const rows = users.filter(
    (user) =>
      `${user.name} ${user.email} ${user.dept}`
        .toLowerCase()
        .includes(keyword.trim().toLowerCase()) &&
      (!role || user.roleLabel === role) &&
      (!status || String(user.enabled) === status),
  );
  const pages = Math.max(1, Math.ceil(rows.length / 8));
  const currentPage = Math.min(page, pages);

  function edit(user?: DemoUser) {
    setEditing(user?.id ?? null);
    setDraft(
      user
        ? { name: user.name, email: user.email, dept: user.dept, roleLabel: user.roleLabel }
        : { ...emptyDraft },
    );
    setError("");
    setOpen(true);
  }
  function save() {
    if (!can("用户管理")) return;
    const values = {
      ...draft,
      name: draft.name.trim(),
      email: draft.email.trim(),
      dept: draft.dept.trim() || "未分配",
    };
    if (!values.name || !values.email) {
      setError("请填写姓名和邮箱。");
      return;
    }
    if (
      users.some(
        (user) => user.id !== editing && user.email.toLowerCase() === values.email.toLowerCase(),
      )
    ) {
      setError("该邮箱已存在，请使用其他邮箱。");
      return;
    }
    useKb.setState((state) => ({
      users: editing
        ? state.users.map((user) => (user.id === editing ? { ...user, ...values } : user))
        : [{ ...values, id: uid("user"), enabled: true, lastLogin: "—" }, ...state.users],
      logs: [
        {
          id: uid("log"),
          actor: state.profile.name || state.accessRole,
          action: editing ? "编辑用户" : "新增用户",
          target: values.name,
          result: `角色：${values.roleLabel}`,
          createdAt: new Date().toISOString(),
        },
        ...state.logs,
      ],
    }));
    setOpen(false);
    setPage(1);
  }
  if (!can("用户管理")) return <NeedPerm perm="用户管理">{null}</NeedPerm>;

  return (
    <div>
      <PageTitle kicker="账号" title="用户管理">
        <p className="text-sm text-muted">管理用户资料、角色分配与启用状态</p>
      </PageTitle>
      <Panel className="mb-5 flex flex-wrap items-center gap-3 p-4">
        <label className="relative min-w-52 flex-1">
          <Search className="absolute left-3 top-3 size-4 text-muted" />
          <input
            aria-label="搜索用户"
            value={keyword}
            onChange={(e) => {
              setKeyword(e.target.value);
              setPage(1);
            }}
            placeholder="搜索用户名、邮箱、部门..."
            className={`${inputClass} w-full pl-9`}
          />
        </label>
        <select
          aria-label="筛选角色"
          value={role}
          onChange={(e) => {
            setRole(e.target.value);
            setPage(1);
          }}
          className={inputClass}
        >
          <option value="">全部角色</option>
          {roles.map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        <select
          aria-label="筛选状态"
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setPage(1);
          }}
          className={inputClass}
        >
          <option value="">全部状态</option>
          <option value="true">启用</option>
          <option value="false">禁用</option>
        </select>
        <button
          type="button"
          onClick={() => edit()}
          className="flex min-h-10 items-center gap-2 rounded-md bg-teal px-4 text-sm text-teal-fg"
        >
          <Plus className="size-4" />
          新增用户
        </button>
      </Panel>
      <Panel className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="border-b border-line bg-paper text-xs text-muted">
              <tr>
                {["用户", "角色", "部门", "最后登录", "状态", "操作"].map((title) => (
                  <th key={title} className="px-4 py-3 font-medium">
                    {title}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.slice((currentPage - 1) * 8, currentPage * 8).map((user) => (
                <tr key={user.id} className="border-b border-line last:border-0 hover:bg-paper/50">
                  <td className="px-4 py-4">
                    <div className="flex items-center gap-3">
                      <span className="grid size-9 shrink-0 place-items-center rounded-full bg-teal/10 font-medium text-teal">
                        {user.name.slice(0, 1)}
                      </span>
                      <div>
                        <p className="font-medium">{user.name}</p>
                        <p className="mt-1 text-xs text-muted">{user.email}</p>
                      </div>
                    </div>
                  </td>
                  <td className="px-4 py-4">
                    <span className="rounded bg-teal/5 px-2 py-1 text-xs text-teal">
                      {user.roleLabel}
                    </span>
                  </td>
                  <td className="px-4 py-4 text-muted">{user.dept}</td>
                  <td className="px-4 py-4 text-xs tabular-nums text-muted">{user.lastLogin}</td>
                  <td className="px-4 py-4">
                    <span
                      className={`rounded-full px-2 py-1 text-xs ${user.enabled ? "bg-ok-bg text-ok" : "bg-paper text-muted"}`}
                    >
                      {user.enabled ? "启用" : "禁用"}
                    </span>
                  </td>
                  <td className="px-4 py-4">
                    <div className="flex gap-3">
                      <button
                        type="button"
                        onClick={() => edit(user)}
                        className="min-h-9 text-teal"
                      >
                        编辑
                      </button>
                      <button
                        type="button"
                        onClick={() => toggleUser(user.id)}
                        className="min-h-9 text-muted"
                      >
                        {user.enabled ? "禁用" : "启用"}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!rows.length && (
          <p className="p-10 text-center text-sm text-muted">没有匹配的用户，请调整筛选条件。</p>
        )}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-3 text-xs text-muted">
          <span>
            共 {rows.length} 条，第 {currentPage}/{pages} 页
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={currentPage === 1}
              onClick={() => setPage(currentPage - 1)}
              className="min-h-9 rounded-md border border-line px-3 disabled:opacity-40"
            >
              上一页
            </button>
            <button
              type="button"
              disabled={currentPage === pages}
              onClick={() => setPage(currentPage + 1)}
              className="min-h-9 rounded-md border border-line px-3 disabled:opacity-40"
            >
              下一页
            </button>
          </div>
        </div>
      </Panel>
      <p className="mt-4 text-xs text-muted">
        当前为本地用户管理演示，资料变更保存在浏览器中；尚未接通真实账号登录服务。
      </p>
      {open && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4"
          onKeyDown={(e) => {
            if (e.key === "Escape") setOpen(false);
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="user-dialog-title"
            className="w-full max-w-md rounded-lg border border-line bg-card p-6 shadow-xl"
          >
            <div className="flex items-center justify-between">
              <h2 id="user-dialog-title" className="text-lg font-semibold">
                {editing ? "编辑用户" : "新增用户"}
              </h2>
              <button
                type="button"
                aria-label="关闭用户表单"
                onClick={() => setOpen(false)}
                className="grid size-9 place-items-center"
              >
                <X className="size-4" />
              </button>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                save();
              }}
              className="mt-5 space-y-4"
            >
              <label className="block text-sm">
                姓名
                <input
                  autoFocus
                  required
                  maxLength={60}
                  value={draft.name}
                  onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                  className={`${inputClass} mt-1 w-full`}
                />
              </label>
              <label className="block text-sm">
                邮箱
                <input
                  required
                  type="email"
                  maxLength={254}
                  value={draft.email}
                  onChange={(e) => setDraft({ ...draft, email: e.target.value })}
                  className={`${inputClass} mt-1 w-full`}
                />
              </label>
              <label className="block text-sm">
                部门
                <input
                  maxLength={80}
                  value={draft.dept}
                  onChange={(e) => setDraft({ ...draft, dept: e.target.value })}
                  className={`${inputClass} mt-1 w-full`}
                />
              </label>
              <label className="block text-sm">
                角色
                <select
                  value={draft.roleLabel}
                  onChange={(e) => setDraft({ ...draft, roleLabel: e.target.value })}
                  className={`${inputClass} mt-1 w-full`}
                >
                  {roles.map((item) => (
                    <option key={item}>{item}</option>
                  ))}
                </select>
              </label>
              {error && (
                <p role="alert" className="text-sm text-red-600">
                  {error}
                </p>
              )}
              <div className="flex justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setOpen(false)}
                  className="min-h-10 rounded-md border border-line px-4 text-sm"
                >
                  取消
                </button>
                <button
                  type="submit"
                  className="min-h-10 rounded-md bg-teal px-4 text-sm text-teal-fg"
                >
                  保存用户
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
