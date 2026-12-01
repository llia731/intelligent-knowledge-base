import { useCallback, useEffect, useState } from "react";
import {
  grantKbToRole,
  grantRoleToAccount,
  listAuditTrail,
  listKbGrants,
  listRealAccounts,
  listRoles,
  revokeKbFromRole,
  revokeRoleFromAccount,
  type AccountRow,
  type KbGrantRow,
  type RoleRef,
} from "@/lib/auth/admin.functions";

const NOTE = "本次勾选是 ikb-pg 权限系统的真实变更（服务端执行），并写入审计日志。上方演示矩阵不因本面板改动。";

type AuditRow = {
  actor: string;
  action: string;
  subject: string;
  role: string;
  ts: string;
};

/** Roles page panel: real role→KB grants + audit trail. Admin-gated server-side. */
export function RealKbGrantsPanel() {
  const [state, setState] = useState<
    | { status: "loading" }
    | { status: "err"; note: string }
    | ({
        status: "on";
        roles: RoleRef[];
        roleCode: string;
        kbs: KbGrantRow[];
        audit: AuditRow[];
      })
  >({ status: "loading" });
  const [busy, setBusy] = useState("");

  const reload = useCallback(async (roleCode?: string) => {
    try {
      const roles = await listRoles();
      const chosen = roleCode ?? "civilian_user";
      const [kbs, audit] = await Promise.all([
        listKbGrants({ data: { roleCode: chosen } }),
        listAuditTrail(),
      ]);
      setState({ status: "on", roles, roleCode: chosen, kbs, audit });
    } catch (error) {
      setState({
        status: "err",
        note: error instanceof Error ? error.message : String(error),
      });
    }
  }, []);

  useEffect(() => {
    reload();
  }, [reload]);

  async function toggle(kbId: string, granted: boolean) {
    if (state.status !== "on") return;
    setBusy(kbId);
    try {
      if (granted) {
        await revokeKbFromRole({ data: { roleCode: state.roleCode, kbId } });
      } else {
        await grantKbToRole({ data: { roleCode: state.roleCode, kbId } });
      }
      await reload(state.roleCode);
    } catch (error) {
      setState({
        status: "err",
        note: error instanceof Error ? error.message : String(error),
      });
    } finally {
      setBusy("");
    }
  }

  if (state.status === "loading") {
    return (
      <section className="card mt-3">
        <h2 className="text-sm font-semibold">真实授权（数据库）：读取中…</h2>
      </section>
    );
  }
  if (state.status === "err") {
    return (
      <section className="card mt-3">
        <h2 className="text-sm font-semibold">真实授权（数据库）</h2>
        <p className="note mt-2">{state.note}</p>
      </section>
    );
  }
  return (
    <section className="card mt-3">
      <h2 className="text-sm font-semibold">真实授权（数据库，服务端执行）</h2>
      <p className="text-xs text-[var(--m-sub)] mt-1">
        {NOTE}
      </p>
      <div className="flex flex-wrap items-center gap-2 mt-2">
        {state.roles.map((r) => (
          <button
            key={r.code}
            type="button"
            className={`roles-item ${state.roleCode === r.code ? "selected" : ""}`}
            aria-pressed={state.roleCode === r.code}
            onClick={() => reload(r.code)}
          >
            {r.label}
          </button>
        ))}
      </div>
      <ul className="mt-2 space-y-1">
        {state.kbs.length === 0 ? (
          <li className="text-sm">
            登记表中暂无知识库（登记由部署侧受控初始化负责）。
          </li>
        ) : (
          state.kbs.map((kb) => (
            <li key={kb.id} className="flex items-center gap-2">
              <input
                type="checkbox"
                aria-label={`授予 ${state.roleCode} ${kb.id}`}
                checked={kb.granted}
                disabled={busy === kb.id}
                onChange={() => toggle(kb.id, kb.granted)}
              />
              <span className="text-sm">
                {kb.title}
                <span className="text-xs text-[var(--m-sub)]">（{kb.id}）</span>
              </span>
            </li>
          ))
        )}
      </ul>
      {state.audit.length > 0 && (
        <div className="mt-3">
          <h3 className="text-sm font-semibold">最近授权审计（ikb_audit_log）</h3>
          <ul className="mt-1 space-y-1">
            {state.audit.slice(0, 8).map((row, i) => (
              <li key={`${row.ts}-${i}`} className="text-xs text-[var(--m-sub)]">
                {new Date(row.ts).toLocaleString()} — {row.actor} {row.action}{" "}
                {row.subject}（{row.role}）
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

/** Users page panel: real accounts from the auth DB + role grant/revoke. */
export function RealAccountsPanel() {
  const [state, setState] = useState<
    | { status: "loading" }
    | { status: "err"; note: string }
    | { status: "on"; accounts: AccountRow[]; roles: RoleRef[] }
  >({ status: "loading" });
  const [busy, setBusy] = useState("");

  const reload = useCallback(async () => {
    try {
      const [accounts, roles] = await Promise.all([
        listRealAccounts(),
        listRoles(),
      ]);
      setState({ status: "on", accounts, roles });
    } catch (error) {
      setState({
        status: "err",
        note: error instanceof Error ? error.message : String(error),
      });
    }
  }, []);

  useEffect(() => {
    reload();
  }, [reload]);

  async function grant(email: string, roleCode: string) {
    setBusy(email);
    try {
      await grantRoleToAccount({ data: { email, roleCode } });
      await reload();
    } catch (error) {
      setState({
        status: "err",
        note: error instanceof Error ? error.message : String(error),
      });
    } finally {
      setBusy("");
    }
  }

  async function revoke(email: string, roleCode: string) {
    setBusy(email);
    try {
      await revokeRoleFromAccount({ data: { email, roleCode } });
      await reload();
    } catch (error) {
      setState({
        status: "err",
        note: error instanceof Error ? error.message : String(error),
      });
    } finally {
      setBusy("");
    }
  }

  if (state.status === "loading") {
    return (
      <section className="card mt-3">
        <h2 className="text-sm font-semibold">真实账号（认证库）：读取中…</h2>
      </section>
    );
  }
  if (state.status === "err") {
    return (
      <section className="card mt-3">
        <h2 className="text-sm font-semibold">真实账号（认证库）</h2>
        <p className="note mt-2">{state.note}</p>
      </section>
    );
  }
  return (
    <section className="card mt-3">
      <h2 className="text-sm font-semibold">真实账号（better-auth 认证库，服务端执行）</h2>
      <p className="text-xs text-[var(--m-sub)] mt-1">
        授权即写 ikb_user_role 并记审计；密码永不经由本页。上方演示用户表不受影响。
      </p>
      <div className="overflow-auto mt-2">
        <table className="table">
          <thead>
            <tr>
              <th>邮箱</th>
              <th>注册时间</th>
              <th>验证</th>
              <th>已授角色</th>
              <th>授予角色</th>
              <th>回收角色</th>
            </tr>
          </thead>
          <tbody>
            {state.accounts.map((acc) => (
              <tr key={acc.id}>
                <td>{acc.email}</td>
                <td>{new Date(acc.registeredAt).toLocaleDateString()}</td>
                <td>{acc.emailVerified ? "已验证" : "未验证"}</td>
                <td>
                  {acc.roles.length > 0
                    ? acc.roles.join("、")
                    : "（默认普通用户）"}
                </td>
                <td>
                  <select
                    aria-label={`授予角色 ${acc.email}`}
                    disabled={busy === acc.email}
                    value=""
                    onChange={(e) => {
                      if (e.target.value) grant(acc.email, e.target.value);
                    }}
                  >
                    <option value="">选择…</option>
                    {state.roles
                      .filter((r) => !acc.roles.includes(r.code))
                      .map((r) => (
                        <option key={r.code} value={r.code}>
                          {r.label}
                        </option>
                      ))}
                  </select>
                </td>
                <td>
                  <div className="flex flex-wrap gap-1">
                    {acc.roles.length === 0 ? (
                      <span className="text-xs text-[var(--m-sub)]">—</span>
                    ) : (
                      acc.roles.map((code) => (
                        <button
                          key={code}
                          type="button"
                          className="ps-secondary"
                          disabled={busy === acc.email}
                          onClick={() => revoke(acc.email, code)}
                        >
                          回收 {code}
                        </button>
                      ))
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
