import { useEffect } from "react";
import { useCurrentUser } from "@/lib/auth/use-current-user";
import { getMyRbac } from "@/lib/auth/rbac.functions";
import { useKb } from "./store";

/**
 * Demo RBAC ↔ real account binding.
 *
 * The sidebar role nav, permission gates and audit-log actor are LOCAL demo
 * data (honest boundary: this is NOT a server permission system). With auth
 * on, each signed-in account gets its OWN demo slot: switching the demo role
 * from the personal center rewrites only this user's slot — other accounts are
 * never affected, and a returning account sees its previously chosen slot.
 * New real accounts start as 普通用户 (auth-off demo mode keeps the dev user at
 * 系统管理员 so the disabled-auth instance behaves exactly as before).
 *
 * Real-role convenience: when the server-side permission system (getMyRbac —
 * ikb-pg, authoritative) says the account is 系统管理员 and the account has
 * never explicitly chosen a demo slot, the demo VIEW defaults to 系统管理员 so
 * real admins land on the admin console. This elevates only the local view
 * (the server enforces real permissions on every call regardless of the
 * switch) and never overrides an explicit demo-role choice.
 *
 * The binding runs after the persisted demo state rehydrates, since the slots
 * live in the persisted store. Mount once inside the signed-in shell.
 */
export function DemoRoleBridge() {
  const user = useCurrentUser();
  useEffect(() => {
    if (!user) return;
    const bind = () =>
      useKb.getState().bindRealUser(user.id, user.displayName ?? user.primaryEmail);
    const elevate = async () => {
      try {
        // No explicit demo choice yet? Then the real permission system gets
        // to set the DEFAULT view for admins.
        if (useKb.getState().accessRolesByUser[user.id]) return;
        const rbac = await getMyRbac();
        const isAdmin = rbac.roles.some((r) => r.code === "system_admin");
        if (isAdmin && !useKb.getState().accessRolesByUser[user.id]) {
          useKb.getState().setAccessRole("系统管理员");
        }
      } catch {
        // auth-off instances / fail-closed refusals leave demo defaults intact
      }
    };
    if (useKb.persist.hasHydrated()) {
      bind();
      void elevate();
      return;
    }
    // Store hydration runs in AppShell — bind once it lands.
    const off = useKb.persist.onFinishHydration(() => {
      off();
      bind();
      void elevate();
    });
    return off;
  }, [user]);
  return null;
}
