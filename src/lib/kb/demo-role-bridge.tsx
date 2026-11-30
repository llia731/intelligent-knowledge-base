import { useEffect } from "react";
import { useCurrentUser } from "@/lib/auth/use-current-user";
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
 * The binding runs after the persisted demo state rehydrates, since the slots
 * live in the persisted store. Mount once inside the signed-in shell.
 */
export function DemoRoleBridge() {
  const user = useCurrentUser();
  useEffect(() => {
    if (!user) return;
    const bind = () =>
      useKb.getState().bindRealUser(user.id, user.displayName ?? user.primaryEmail);
    if (useKb.persist.hasHydrated()) {
      bind();
      return;
    }
    // Store hydration runs in AppShell — bind once it lands.
    const off = useKb.persist.onFinishHydration(() => {
      off();
      bind();
    });
    return off;
  }, [user]);
  return null;
}
