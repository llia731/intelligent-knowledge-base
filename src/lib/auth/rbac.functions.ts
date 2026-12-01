import { createServerFn } from "@tanstack/react-start";
import { authMiddleware } from "./middleware";
import { userRbac, type UserRbac } from "./rbac.server.ts";

/**
 * Server-reported real RBAC for the calling user — the authoritative side the
 * demo role chips in the personal center are NOT (they stay local demo data,
 * honestly labeled). UI reads this to show the REAL role(s) and the really
 * granted knowledge bases alongside the demo preview.
 */
export type MyRbac = Pick<UserRbac, "roles" | "kbs">;

export const getMyRbac = createServerFn({ method: "GET" })
  .middleware([authMiddleware])
  .handler(async ({ context }): Promise<MyRbac> => {
    const rbac = await userRbac(context.userId);
    return { roles: rbac.roles, kbs: rbac.kbs };
  });
