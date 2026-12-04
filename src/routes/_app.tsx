import { createFileRoute, Outlet } from "@tanstack/react-router";
import { AppShell } from "@/components/app-shell";
import { RedirectToSignIn, SignInGate } from "@/lib/auth/gates";
import { DemoRoleBridge } from "@/lib/kb/demo-role-bridge";

export const Route = createFileRoute("/_app")({
  component: () => (
    <AppShell>
      {/* Auth off (VITE_AUTH_ENABLED=false): gates resolve the shared dev user
          and children always render (demo-instance behavior unchanged).
          Auth on: children render only once a session is verified; a definite
          signed-out state redirects to /login (see SIGN_IN_PATH). While the
          session is resolving nothing renders, so there's no signed-out flash
          on hard reload. DemoRoleBridge binds the signed-in account to its own
          demo-RBAC slot (per-account demo roles, local demo data only). */}
      <SignInGate fallback={<RedirectToSignIn />}>
        <DemoRoleBridge />
        <Outlet />
      </SignInGate>
    </AppShell>
  ),
});
