import { createFileRoute, Outlet } from "@tanstack/react-router";
import { AppShell } from "@/components/app-shell";
import { RedirectToSignIn, SignInGate } from "@/lib/auth/gates";

export const Route = createFileRoute("/_app")({
  component: () => (
    <AppShell>
      {/* Auth off (VITE_AUTH_ENABLED=false): gates resolve the shared dev user
          and children always render (demo-instance behavior unchanged).
          Auth on: children render only once a session is verified; a definite
          signed-out state redirects to /login (see SIGN_IN_PATH). While the
          session is resolving nothing renders, so there's no signed-out flash
          on hard reload. */}
      <SignInGate fallback={<RedirectToSignIn />}>
        <Outlet />
      </SignInGate>
    </AppShell>
  ),
});
