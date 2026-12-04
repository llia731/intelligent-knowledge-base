import { useState, type FormEvent } from "react";
import { createFileRoute, Navigate, useNavigate } from "@tanstack/react-router";
import { useRouter } from "@tanstack/react-router";
import { authClient, authEnabled } from "@/lib/auth/client";
import { useCurrentUserState } from "@/lib/auth/use-current-user";

/**
 * Sign-in / sign-up (email/password, this app's own Better Auth).
 *
 * Owner decision B (2026-11-30): enterprise local accounts only. The shared
 * auth broker is NOT reachable from the deployment network, so federated
 * provider buttons are intentionally NOT offered here — offering a control
 * that always fails would be dishonest. Accounts and sessions persist in this
 * deployment's database (PGLite in local dev; real Postgres via DATABASE_URL).
 *
 * Deliberately OUTSIDE the `_app` shell: no sidebar / demo-RBAC navigation
 * before a session exists. Signed-in visitors land on `/` immediately.
 */

type Mode = "signin" | "signup";

export const Route = createFileRoute("/login")({
  head: () => ({ meta: [{ title: "登录 · 智能知识库" }] }),
  component: LoginRoute,
});

function LoginRoute() {
  const { user, isPending } = useCurrentUserState();
  // Auth off (demo instance): the shared dev user is already active on every
  // page — there is nothing to sign into.
  if (!authEnabled) return <Navigate to="/" replace />;
  // Session settled and present -> enter the workspace.
  if (!isPending && user) return <Navigate to="/" replace />;
  return <LoginForm />;
}

function LoginForm() {
  const navigate = useNavigate();
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("signin");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const switchMode = (next: Mode) => {
    setMode(next);
    setMessage(null);
  };

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) return;
    if (mode === "signup" && password !== confirm) {
      setMessage("两次输入的密码不一致。");
      return;
    }

    setSubmitting(true);
    setMessage(null);
    try {
      const result =
        mode === "signin"
          ? await authClient.signIn.email({ email: email.trim(), password })
          : await authClient.signUp.email({ name: name.trim(), email: email.trim(), password });
      if (result.error) {
        // Honest: surface Better Auth's own message (e.g. wrong password /
        // email already registered), with a usable fallback when it is empty.
        setMessage(result.error.message ?? (mode === "signin" ? "登录失败：邮箱或密码不正确。" : "注册失败，请稍后重试。"));
        return;
      }
      // Success: session cookie is set. Refresh router data, then enter.
      await router.invalidate();
      await navigate({ to: "/" });
    } catch (err) {
      setMessage(
        err instanceof Error
          ? `登录请求失败：${err.message}`
          : "登录请求失败，请检查网络后重试。",
      );
    } finally {
      setSubmitting(false);
    }
  };

  const inputClass =
    "w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm text-neutral-900 outline-none focus:border-neutral-500 dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100";
  const labelClass = "mb-1 block text-sm text-neutral-600 dark:text-neutral-400";

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#f8f9fb] px-4 dark:bg-neutral-950">
      <div className="w-full max-w-sm rounded-xl border border-neutral-200 bg-white p-6 shadow-sm dark:border-neutral-800 dark:bg-neutral-900">
        <div className="mb-6 text-center">
          <p className="text-lg font-semibold text-neutral-900 dark:text-neutral-100">
            智能知识库
          </p>
          <p className="mt-1 text-sm text-neutral-500 dark:text-neutral-400">
            {mode === "signin" ? "使用企业本地账号登录工作区" : "注册企业本地账号"}
          </p>
        </div>

        <form
          onSubmit={(e) => {
            void onSubmit(e);
          }}
          className="flex flex-col gap-4"
        >
          {mode === "signup" && (
            <div>
              <label className={labelClass} htmlFor="auth-name">
                姓名
              </label>
              <input
                id="auth-name"
                type="text"
                required
                autoComplete="name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className={inputClass}
              />
            </div>
          )}
          <div>
            <label className={labelClass} htmlFor="auth-email">
              邮箱
            </label>
            <input
              id="auth-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={inputClass}
            />
          </div>
          <div>
            <label className={labelClass} htmlFor="auth-password">
              密码
            </label>
            <input
              id="auth-password"
              type="password"
              required
              minLength={8}
              autoComplete={mode === "signin" ? "current-password" : "new-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={inputClass}
            />
          </div>
          {mode === "signup" && (
            <div>
              <label className={labelClass} htmlFor="auth-confirm">
                确认密码
              </label>
              <input
                id="auth-confirm"
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                className={inputClass}
              />
            </div>
          )}

          {message && (
            <p
              role="alert"
              className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300"
            >
              {message}
            </p>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="cursor-pointer rounded-md bg-neutral-900 px-4 py-2 text-sm font-medium text-white hover:bg-neutral-800 disabled:cursor-wait disabled:opacity-60 dark:bg-neutral-100 dark:text-neutral-900 dark:hover:bg-white"
          >
            {submitting ? "提交中…" : mode === "signin" ? "登录" : "注册并登录"}
          </button>
        </form>

        <div className="mt-4 text-center text-sm text-neutral-500 dark:text-neutral-400">
          {mode === "signin" ? (
            <button
              type="button"
              className="cursor-pointer underline-offset-4 hover:underline"
              onClick={() => switchMode("signup")}
            >
              没有账号？注册新账号
            </button>
          ) : (
            <button
              type="button"
              className="cursor-pointer underline-offset-4 hover:underline"
              onClick={() => switchMode("signin")}
            >
              已有账号？返回登录
            </button>
          )}
        </div>

        <p className="mt-6 text-center text-xs leading-5 text-neutral-400 dark:text-neutral-500">
          本实例使用企业本地邮箱账号（Better Auth）。
          <br />
          账号与会话保存在本部署数据库；退出登录不影响知识库内容。
        </p>
      </div>
    </div>
  );
}
