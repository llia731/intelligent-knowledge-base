import { createServerFn } from "@tanstack/react-start";
import { authMiddleware } from "./middleware";
import { rbacPool, userRbac } from "./rbac.server.ts";

/**
 * Real account/role authorization management (server-side authority).
 * EVERY admin function gates on the CALLER having `system_admin` in
 * ikb_user_role — the real permission system, not the demo matrix. Every
 * change writes an ikb_audit_log row with the acting admin as actor.
 */
export type AccountRow = {
  id: string;
  name: string;
  email: string;
  emailVerified: boolean;
  registeredAt: string;
  /** granted role codes (empty = default civilian_user at enforcement) */
  roles: string[];
};
export type RoleRef = { code: string; label: string };
export type KbGrantRow = { id: string; title: string; granted: boolean };
export type AuditRow = {
  actor: string;
  action: string;
  subject: string;
  role: string;
  ts: string;
};

const ALL_ROLE_CODES = ["system_admin", "content_reviewer", "civilian_user"];

async function requireSystemAdmin(userId: string): Promise<void> {
  const rbac = await userRbac(userId);
  if (!rbac.roles.some((r) => r.code === "system_admin")) {
    throw new Error("仅系统管理员可执行该操作（真权限系统裁决）");
  }
}

async function emailOf(pool: import("pg").Pool, userId: string) {
  const r = await pool.query('select "email" from "user" where id = $1', [userId]);
  return r.rows.length ? String(r.rows[0].email) : "unknown";
}

export const listRoles = createServerFn({ method: "GET" })
  .handler(async () => {
    const pool = await rbacPool();
    const res = await pool.query(
      'select "code", "label" from ikb_role order by "code"',
    );
    return res.rows.map((r) => ({
      code: String(r.code),
      label: String(r.label),
    })) as RoleRef[];
  });

export const listKbGrants = createServerFn({ method: "POST" })
  .middleware([authMiddleware])
  .validator((input: { roleCode: string }) => ({
    roleCode: String(input?.roleCode ?? ""),
  }))
  .handler(async ({ data, context }) => {
    await requireSystemAdmin(context.userId);
    const pool = await rbacPool();
    const res = await pool.query(
      "select reg.\"kbId\" as id, reg.\"title\" as title, (rk.\"roleCode\" is not null) as granted " +
        'from ikb_kb_registry reg ' +
        'left join ikb_role_kb rk on rk."kbId" = reg."kbId" and rk."roleCode" = $1 ' +
        'where reg."enabled" = true order by reg."kbId"',
      [data.roleCode],
    );
    return res.rows.map((r) => ({
      id: String(r.id),
      title: String(r.title),
      granted: Boolean(r.granted),
    })) as KbGrantRow[];
  });

export const grantKbToRole = createServerFn({ method: "POST" })
  .middleware([authMiddleware])
  .validator((input: { roleCode: string; kbId: string }) => ({
    roleCode: String(input?.roleCode ?? ""),
    kbId: String(input?.kbId ?? "").trim(),
  }))
  .handler(async ({ data, context }) => {
    await requireSystemAdmin(context.userId);
    if (!ALL_ROLE_CODES.includes(data.roleCode)) throw new Error("未知角色");
    const pool = await rbacPool();
    const actor = await emailOf(pool, context.userId);
    await pool.query(
      'insert into ikb_role_kb ("roleCode", "kbId") values ($1, $2) on conflict do nothing',
      [data.roleCode, data.kbId],
    );
    await pool.query(
      "insert into ikb_audit_log (actor, action, subject, detail) values ($1, $2, $3, $4)",
      [actor, "grant_kb", data.kbId, JSON.stringify({ role: data.roleCode })],
    );
    return { ok: true };
  });

export const revokeKbFromRole = createServerFn({ method: "POST" })
  .middleware([authMiddleware])
  .validator((input: { roleCode: string; kbId: string }) => ({
    roleCode: String(input?.roleCode ?? ""),
    kbId: String(input?.kbId ?? "").trim(),
  }))
  .handler(async ({ data, context }) => {
    await requireSystemAdmin(context.userId);
    const pool = await rbacPool();
    const actor = await emailOf(pool, context.userId);
    const res = await pool.query(
      'delete from ikb_role_kb where "roleCode" = $1 and "kbId" = $2',
      [data.roleCode, data.kbId],
    );
    await auditLog(
      pool,
      actor,
      "revoke_kb",
      data.kbId,
      { role: data.roleCode, removed: res.rowCount },
    );
    return { ok: true };
  });

export const grantRoleToAccount = createServerFn({ method: "POST" })
  .middleware([authMiddleware])
  .validator((input: { email: string; roleCode: string }) => ({
    email: String(input?.email ?? "").trim().toLowerCase(),
    roleCode: String(input?.roleCode ?? ""),
  }))
  .handler(async ({ data, context }) => {
    await requireSystemAdmin(context.userId);
    if (!ALL_ROLE_CODES.includes(data.roleCode)) throw new Error("未知角色");
    const pool = await rbacPool();
    const target = await pool.query('select id from "user" where "email" = $1', [
      data.email,
    ]);
    if (target.rows.length === 0) {
      throw new Error("账号不存在（真实账号须先在页面注册）");
    }
    const actor = await emailOf(pool, context.userId);
    await pool.query(
      'insert into ikb_user_role ("userId", "roleCode", "grantedBy") values ($1, $2, $3) on conflict do nothing',
      [target.rows[0].id, data.roleCode, actor],
    );
    await auditLog(pool, actor, "grant_role", data.email, { role: data.roleCode });
    return { ok: true };
  });

export const revokeRoleFromAccount = createServerFn({ method: "POST" })
  .middleware([authMiddleware])
  .validator((input: { email: string; roleCode: string }) => ({
    email: String(input?.email ?? "").trim().toLowerCase(),
    roleCode: String(input?.roleCode ?? ""),
  }))
  .handler(async ({ data, context }) => {
    await requireSystemAdmin(context.userId);
    const pool = await rbacPool();
    const target = await pool.query('select id from "user" where "email" = $1', [
      data.email,
    ]);
    if (target.rows.length === 0) throw new Error("账号不存在");
    const actor = await emailOf(pool, context.userId);
    const res = await pool.query(
      'delete from ikb_user_role where "userId" = $1 and "roleCode" = $2',
      [target.rows[0].id, data.roleCode],
    );
    await auditLog(pool, actor, "revoke_role", data.email, {
      role: data.roleCode,
      removed: res.rowCount,
    });
    return { ok: true };
  });

export const listAuditTrail = createServerFn({ method: "GET" })
  .middleware([authMiddleware])
  .handler(async ({ context }) => {
    await requireSystemAdmin(context.userId);
    const pool = await rbacPool();
    const res = await pool.query(
      "select actor, action, subject, detail, ts from ikb_audit_log " +
        "where action in ('grant_role','revoke_role','grant_kb','revoke_kb') " +
        "order by ts desc limit 20",
    );
    return res.rows.map((r) => ({
      actor: String(r.actor),
      action: String(r.action),
      subject: String(r.subject),
      role: String((r.detail as { role?: string })?.role ?? ""),
      ts: new Date(r.ts).toISOString(),
    })) as AuditRow[];
  });

export const listRealAccounts = createServerFn({ method: "GET" })
  .middleware([authMiddleware])
  .handler(async ({ context }) => {
    await requireSystemAdmin(context.userId);
    const pool = await rbacPool();
    const users = await pool.query(
      'select u.id, u.name, u.email, u."emailVerified", u."createdAt", ' +
        "coalesce(json_agg(ur.\"roleCode\" order by ur.\"roleCode\") filter (where ur.\"roleCode\" is not null), '[]'::json) as roles " +
        'from "user" u left join ikb_user_role ur on ur."userId" = u.id ' +
        'group by u.id order by u."createdAt" desc limit 200',
    );
    return users.rows.map((r) => ({
      id: String(r.id),
      name: String(r.name),
      email: String(r.email),
      emailVerified: Boolean(r.emailVerified),
      registeredAt: new Date(r.createdAt).toISOString(),
      roles: (r.roles ?? []).map((x: string) => String(x)),
    })) as AccountRow[];
  });

/** action + audit row in the real lineage table. */
async function auditLog(
  pool: import("pg").Pool,
  actor: string,
  action: string,
  subject: string,
  detail: Record<string, unknown>,
): Promise<void> {
  await pool.query(
    "insert into ikb_audit_log (actor, action, subject, detail) values ($1, $2, $3, $4)",
    [actor, action, subject, JSON.stringify(detail)],
  );
}
