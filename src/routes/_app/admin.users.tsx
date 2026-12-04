import { createFileRoute } from "@tanstack/react-router";
import { useRef, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { NeedPerm } from "@/components/app-shell";
import { useKb } from "@/lib/kb/store";
import { RealAccountsPanel } from "@/components/admin/real-rbac-panels";
import "./users-visual.css";
export const Route = createFileRoute("/_app/admin/users")({
  component: () => (
    <>
      <NeedPerm perm="用户管理">
        <UsersPage />
      </NeedPerm>
      {/* Real panel sits OUTSIDE the demo permission gate: the server-side
          verdict (ikb_user_role) — including its honest refusal for demo-role
          gaps — is authoritative and must be visible to every signed-in user. */}
      <RealAccountsPanel />
    </>
  ),
});
function statusOf(user: { enabled: boolean; lastLogin: string }) {
  return user.enabled ? "启用" : user.lastLogin === "—" ? "待验证" : "禁用";
}
function UsersPage() {
  const users = useKb((s) => s.users),
    addUser = useKb((s) => s.addUser),
    toggleUser = useKb((s) => s.toggleUser);
  const [q, setQ] = useState(""),
    [role, setRole] = useState("全部角色"),
    [status, setStatus] = useState("全部状态"),
    [page, setPage] = useState(1),
    [open, setOpen] = useState(false),
    [name, setName] = useState(""),
    [email, setEmail] = useState(""),
    [dept, setDept] = useState("产品部"),
    [editing, setEditing] = useState<string | null>(null);
  const editTrigger = useRef<HTMLButtonElement | null>(null);
  const roles = ["全部角色", ...new Set(users.map((u) => u.roleLabel))];
  const rows = users.filter(
    (u) =>
      `${u.name}${u.email}${u.dept}${u.roleLabel}`.toLowerCase().includes(q.trim().toLowerCase()) &&
      (role === "全部角色" || u.roleLabel === role) &&
      (status === "全部状态" || statusOf(u) === status),
  );
  const pages = Math.max(1, Math.ceil(rows.length / 5)),
    safePage = Math.min(page, pages),
    visible = rows.slice((safePage - 1) * 5, safePage * 5);
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <div className="users-page">
        <h1 className="page-h">用户管理</h1>
        <p className="page-sub">管理系统用户账号、角色分配与启用状态</p>
        <section className="card users-filters">
          <label className="users-search">
            <i aria-hidden="true" className="users-icon users-search-icon" />
            <input
              aria-label="搜索用户"
              placeholder="搜索用户名、邮箱、部门..."
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setPage(1);
              }}
            />
          </label>
          <select
            className="select"
            aria-label="全部角色"
            value={role}
            onChange={(e) => {
              setRole(e.target.value);
              setPage(1);
            }}
          >
            {roles.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
          <select
            className="select"
            aria-label="全部状态"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setPage(1);
            }}
          >
            {["全部状态", "启用", "待验证", "禁用"].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
          <Dialog.Trigger asChild>
            <button className="btn" type="button">
              <i aria-hidden="true" className="users-icon users-add-icon" />
              新增用户
            </button>
          </Dialog.Trigger>
        </section>
        <section className="card users-table">
          <div className="users-table-scroll">
            <table className="table">
              <colgroup>
                {[31, 15, 13, 19, 10, 12].map((x, i) => (
                  <col key={i} style={{ width: x + "%" }} />
                ))}
              </colgroup>
              <thead>
                <tr>
                  <th>用户</th>
                  <th>角色</th>
                  <th>部门</th>
                  <th>最近登录</th>
                  <th>状态</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((u, i) => (
                  <tr key={u.id}>
                    <td>
                      <div className="users-identity">
                        <span className={`avatar users-avatar-${i}`}>{u.name.slice(0, 1)}</span>
                        <span>
                          <span className="block font-medium">{u.name}</span>
                          <span className="block text-xs text-[var(--m-sub)]">{u.email}</span>
                        </span>
                      </div>
                    </td>
                    <td>{u.roleLabel}</td>
                    <td>{u.dept}</td>
                    <td>{u.lastLogin}</td>
                    <td>{statusOf(u)}</td>
                    <td>
                      <button
                        type="button"
                        className="users-action"
                        onClick={(e) => {
                          editTrigger.current = e.currentTarget;
                          setEditing(u.id);
                        }}
                      >
                        编辑
                      </button>
                      <button
                        type="button"
                        className="users-action"
                        onClick={() => toggleUser(u.id)}
                      >
                        {u.enabled ? "禁用" : "启用"}
                      </button>
                    </td>
                  </tr>
                ))}
                {!visible.length ? (
                  <tr>
                    <td colSpan={6} className="users-empty">
                      没有匹配的本地用户
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
          <div className="pager users-pager">
            <span>
              共 {rows.length} 条，第 {safePage}/{pages} 页
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                className="btn ghost"
                disabled={safePage === 1}
                onClick={() => setPage(safePage - 1)}
              >
                上一页
              </button>
              <button
                type="button"
                className="btn ghost"
                disabled={safePage === pages}
                onClick={() => setPage(safePage + 1)}
              >
                下一页
              </button>
            </div>
          </div>
        </section>
        <p className="note mt-2">
          这些账号只存在于本地演示数据，不能登录，也不代替服务端鉴权。启停仅改变本地账号记录，不更改当前角色与页面授权。
        </p>
        <Dialog.Portal>
          <Dialog.Overlay className="users-backdrop" />
          <Dialog.Content className="users-modal">
            <Dialog.Title className="text-lg font-semibold">新增用户</Dialog.Title>
            <Dialog.Description className="note">
              创建本地演示记录，不创建真实可登录账号。
            </Dialog.Description>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!name.trim()) return;
                addUser({ name: name.trim(), email: email.trim(), dept: dept.trim() || "产品部" });
                setName("");
                setEmail("");
                setDept("产品部");
                setPage(1);
                setOpen(false);
              }}
            >
              <label>
                姓名
                <input
                  required
                  maxLength={120}
                  className="field"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
              <label>
                邮箱
                <input
                  type="email"
                  className="field"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@company.com"
                />
              </label>
              <label>
                部门
                <input
                  className="field"
                  maxLength={120}
                  value={dept}
                  onChange={(e) => setDept(e.target.value)}
                />
              </label>
              <p className="note">新用户角色标签固定为普通用户；不修改任何授权。</p>
              <div className="flex gap-2 mt-4">
                <button className="btn" type="submit" disabled={!name.trim()}>
                  创建
                </button>
                <Dialog.Close className="btn ghost" type="button">
                  取消
                </Dialog.Close>
              </div>
            </form>
          </Dialog.Content>
        </Dialog.Portal>
        <Dialog.Root
          open={!!editing}
          onOpenChange={(v) => {
            if (!v) setEditing(null);
          }}
        >
          <Dialog.Portal>
            <Dialog.Overlay className="users-backdrop" />
            <Dialog.Content
              className="users-modal"
              onCloseAutoFocus={(e) => {
                e.preventDefault();
                editTrigger.current?.focus();
              }}
            >
              <Dialog.Title className="text-lg font-semibold">编辑用户</Dialog.Title>
              <Dialog.Description className="note">
                当前演示数据没有单独的资料编辑接口。仅可切换此本地记录的启用状态，不修改权限。
              </Dialog.Description>
              <div className="flex gap-2 mt-4">
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    if (editing) toggleUser(editing);
                    setEditing(null);
                  }}
                >
                  切换启用状态
                </button>
                <Dialog.Close className="btn ghost">关闭</Dialog.Close>
              </div>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
      </div>
    </Dialog.Root>
  );
}
