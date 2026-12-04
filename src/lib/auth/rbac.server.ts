import { env } from "../env.server.ts";

/**
 * Real RBAC loader (server-only) — the server-side authority the demo RBAC
 * never had.
 *
 * Semantics (owner decisions 2026-12-01):
 *   - First system_admin is anchored to the owner's own registered email
 *     (controlled initialization, done as a separate DB step).
 *   - Knowledge-base authorization granularity = per ROLE (`ikb_role_kb`): a
 *     user's visible KB set is the union of grants over the user's roles,
 *     further narrowed by the deployment allowlist (IKB_RAG_SCOPE_KB_IDS) at
 *     the scope-issuing point — which is already fail-closed.
 *   - A user with zero granted roles falls back to `civilian_user` (the
 *     prototype's default for new accounts).
 *   - Zero KB grants -> the caller must DENY search/write (fail-closed, no
 *     pass-through): roles are the real door now, not the deployment list.
 */

export const DEFAULT_ROLE_CODE = "civilian_user";

export type RoleRef = { code: string; label: string };
export type KbRef = { id: string; title: string };

export type UserRbac = {
  roles: RoleRef[];
  /** granted KB ids across the user's roles (registry `enabled` rows only) */
  kbIds: string[];
  kbs: KbRef[];
};

/** DI seam for tests: the loader runs exactly these two parameterized queries. */
export type RbacQuery = (
  sql: string,
  params: unknown[],
) => Promise<{ rows: Record<string, unknown>[] }>;

const ROLE_SQL =
  'select ur."roleCode" as code, r."label" as label ' +
  'from ikb_user_role ur join ikb_role r on r."code" = ur."roleCode" ' +
  'where ur."userId" = $1 order by ur."roleCode"';

const KB_SQL_TEMPLATE = (placeholders: string) =>
  'select distinct rk."kbId" as id, reg."title" as title ' +
  'from ikb_role_kb rk join ikb_kb_registry reg on reg."kbId" = rk."kbId" ' +
  "where reg.\"enabled\" = true and rk.\"roleCode\" in (" +
  placeholders +
  ') order by rk."kbId"';

/**
 * Pure narrowing: granted KB ids ∩ deployment allowlist. The allowlist stays
 * the deployment-level trust boundary; grants narrow per user. Anything the
 * deployment never allowlisted cannot be re-opened by a grant row.
 */
export function narrowKbIds(allowList: string[], granted: string[]): string[] {
  return [...new Set(granted)].filter((id) => allowList.includes(id));
}

export function createRbacLoader(query: RbacQuery) {
  async function loadUncached(userId: string): Promise<UserRbac> {
    const rolesRes = await query(ROLE_SQL, [userId]);
    const roles: RoleRef[] = rolesRes.rows.map((r) => ({
      code: String(r.code),
      label: String(r.label),
    }));
    const codes =
      roles.length > 0 ? roles.map((r) => r.code) : [DEFAULT_ROLE_CODE];
    if (roles.length === 0) {
      const defRes = await query(
        'select "code", "label" from ikb_role where "code" = $1',
        [DEFAULT_ROLE_CODE],
      );
      roles.push(
        defRes.rows.length > 0
          ? { code: DEFAULT_ROLE_CODE, label: String(defRes.rows[0].label) }
          : { code: DEFAULT_ROLE_CODE, label: "普通用户" },
      );
    }
    const placeholders = codes.map((_, i) => `$${i + 1}`).join(", ");
    const kbRes = await query(KB_SQL_TEMPLATE(placeholders), codes);
    const kbs: KbRef[] = kbRes.rows.map((r) => ({
      id: String(r.id),
      title: String(r.title),
    }));
    return { roles, kbIds: kbs.map((k) => k.id), kbs };
  }

  const cache = new Map<string, { at: number; rbac: UserRbac }>();
  const TTL_MS = 20_000;

  return async function userRbac(userId: string): Promise<UserRbac> {
    const hit = cache.get(userId);
    if (hit && Date.now() - hit.at < TTL_MS) return hit.rbac;
    const rbac = await loadUncached(userId);
    cache.set(userId, { at: Date.now(), rbac });
    if (cache.size > 512) cache.clear(); // bounded, trivially recomputed
    return rbac;
  };
}

let singleton: ReturnType<typeof createRbacLoader> | null = null;
let poolSingleton: import("pg").Pool | null = null;

/** Shared DATABASE_URL pool (RBAC loader + admin functions); created lazily. */
export async function rbacPool(): Promise<import("pg").Pool> {
  if (!poolSingleton) {
    const { Pool } = await import("pg");
    const url = env("DATABASE_URL");
    if (!url) {
      throw new Error("RBAC 没有数据库连接（DATABASE_URL 未配置）");
    }
    poolSingleton = new Pool({ connectionString: url, max: 2 });
  }
  return poolSingleton;
}

/** The production loader (DATABASE_URL + pg Pool), created lazily. */
export async function userRbac(userId: string): Promise<UserRbac> {
  if (!singleton) {
    const pool = await rbacPool();
    const query: RbacQuery = (sql, params) => pool.query(sql, params);
    singleton = createRbacLoader(query);
  }
  return singleton(userId);
}
