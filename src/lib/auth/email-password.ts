/**
 * Local email/password sign-in (this app's Better Auth DB — not the broker).
 *
 * ENABLED per owner decision 2026-11-30 (B mode: email/password + real DB via
 * `DATABASE_URL`; see docs/architecture/ikb-app-auth-mode-decision.md). The
 * sign-up / sign-in UI is the /login route (src/routes/login.tsx), which calls
 * `authClient.signUp.email` / `authClient.signIn.email` from
 * `@/lib/auth/client`.
 *
 * Do NOT edit `server.ts` for this — that file is frozen pre-wired config.
 */
export const emailAndPasswordEnabled = true;
