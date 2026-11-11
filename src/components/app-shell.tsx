import { Link, useRouterState, useNavigate } from "@tanstack/react-router";
import {
  BrainCircuit,
  Bell,
  CircleHelp,
  Menu,
  ArrowLeftRight,
  House,
  KeyRound,
  LayoutDashboard,
  Library,
  MessageSquare,
  Search,
  ScrollText,
  Settings2,
  Shield,
  ShieldCheck,
  Upload,
  Users,
  X,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { useKb } from "@/lib/kb/store";
import { ACCESS_ROLES } from "@/lib/kb/access";
import { useCan } from "@/lib/kb/use-can";
import { cn } from "@/lib/utils";

const USER_NAV = [
  { to: "/", label: "首页", icon: House },
  { to: "/upload", label: "知识上传", icon: Upload },
  { to: "/search", label: "智能检索", icon: Search },
  { to: "/ask", label: "AI问答", icon: MessageSquare },
  { to: "/library", label: "知识管理", icon: Library },
  { to: "/permissions", label: "权限设置", icon: Shield },
  { to: "/audit", label: "审计日志", icon: ScrollText },
] as const;

const ADMIN_NAV = [
  { to: "/admin", label: "总览仪表盘", icon: LayoutDashboard },
  { to: "/admin/users", label: "用户管理", icon: Users },
  { to: "/admin/roles", label: "角色权限", icon: ShieldCheck },
  { to: "/admin/config", label: "知识库配置", icon: Settings2 },
  { to: "/admin/review", label: "内容审核", icon: Shield },
  { to: "/admin/logs", label: "系统日志", icon: ScrollText },
  { to: "/admin/keys", label: "API密钥", icon: KeyRound },
] as const;

function NavLink({
  to,
  label,
  icon: Icon,
  onNavigate,
}: {
  to: string;
  label: string;
  icon: typeof Search;
  onNavigate?: () => void;
}) {
  const path = useRouterState({ select: (s) => s.location.pathname });
  const active = path.replace(/\/$/, "") === to.replace(/\/$/, "");
  return (
    <Link
      to={to}
      onClick={onNavigate}
      className={cn(
        "flex min-h-11 items-center gap-3 rounded-md px-3 text-sm font-medium transition-colors",
        active ? "bg-blue-50 text-teal" : "text-sidebar-fg hover:bg-paper hover:text-teal",
      )}
    >
      <Icon className="size-4 shrink-0" strokeWidth={1.75} />
      {label}
    </Link>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const path = useRouterState({ select: (s) => s.location.pathname });
  const admin = path.startsWith("/admin");
  const pagePermission = [...USER_NAV, ...ADMIN_NAV].find(
    (item) => item.to.replace(/\/$/, "") === path.replace(/\/$/, ""),
  )?.label;
  const navigate = useNavigate();
  const accessRole = useKb((s) => s.accessRole);
  const setAccessRole = useKb((s) => s.setAccessRole);
  const profile = useKb((s) => s.profile);
  const saveProfile = useKb((s) => s.saveProfile);
  const reviews = useKb((s) => s.reviews);
  const can = useCan();
  const [open, setOpen] = useState(false);
  const [dialog, setDialog] = useState<"profile" | "help" | "notifications" | null>(null);
  const [name, setName] = useState(profile.name);
  const [dept, setDept] = useState(profile.dept);
  const [query, setQuery] = useState("");
  const userNav = USER_NAV.filter((item) => can(item.label));
  const adminNav = ADMIN_NAV.filter((item) => can(item.label));
  useEffect(() => {
    void useKb.persist.rehydrate();
  }, []);
  useEffect(() => {
    setName(profile.name);
    setDept(profile.dept);
  }, [profile.name, profile.dept]);
  useEffect(() => {
    const show = () => setDialog("profile");
    const escape = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        setDialog(null);
      }
    };
    window.addEventListener("kb:profile", show);
    window.addEventListener("keydown", escape);
    return () => {
      window.removeEventListener("kb:profile", show);
      window.removeEventListener("keydown", escape);
    };
  }, []);
  useEffect(() => {
    setOpen(false);
  }, [path]);
  const nav = (
    <div className="flex h-full flex-col">
      <Link
        to={admin ? "/admin" : "/"}
        className="flex h-16 shrink-0 items-center gap-3 border-b border-line px-6"
      >
        <span className="grid size-9 place-items-center rounded-xl bg-teal text-white">
          <BrainCircuit className="size-6" />
        </span>
        <span className="font-semibold text-ink">
          {admin ? "智识库后台" : "智能知识库"}
          {admin && (
            <span className="block text-[10px] font-normal text-muted">AI 知识库管理系统</span>
          )}
        </span>
      </Link>
      <nav
        aria-label={admin ? "后台导航" : "用户导航"}
        className="flex-1 space-y-2 overflow-y-auto px-3 py-5"
      >
        {(admin ? adminNav : userNav).map((item) => (
          <NavLink key={item.to} {...item} />
        ))}
      </nav>
      {(admin || adminNav.length > 0) && (
        <Link
          className="mx-3 mb-3 flex min-h-10 items-center gap-3 rounded-md px-3 text-xs text-muted hover:bg-paper"
          to={admin ? "/" : adminNav[0].to}
        >
          <ArrowLeftRight className="size-4" />
          {admin ? "返回用户端" : "进入管理后台"}
        </Link>
      )}
      <button
        type="button"
        onClick={() => setDialog("profile")}
        className="flex min-h-20 items-center gap-3 border-t border-line px-6 text-left"
        aria-label="个人中心"
      >
        <span className="grid size-9 shrink-0 place-items-center rounded-full bg-blue-50 font-medium text-teal">
          {profile.name.slice(0, 1)}
        </span>
        <span className="min-w-0">
          <span className="block truncate text-sm font-medium">{profile.name}</span>
          <span className="block text-xs text-muted">
            {accessRole} · {profile.dept}
          </span>
        </span>
      </button>
    </div>
  );
  return (
    <div className="min-h-screen bg-paper text-ink">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 border-r border-line bg-sidebar lg:block">
        {nav}
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <button
            aria-label="关闭菜单"
            className="absolute inset-0 bg-ink/30"
            onClick={() => setOpen(false)}
          />
          <aside className="relative h-full w-64 bg-card">{nav}</aside>
        </div>
      )}
      <div className="lg:pl-60">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-2 border-b border-line bg-white px-4 sm:gap-4 sm:px-6">
          <button
            aria-label="打开菜单"
            className="grid size-10 shrink-0 place-items-center rounded-md hover:bg-paper lg:hidden"
            onClick={() => setOpen(true)}
          >
            <Menu className="size-5" />
          </button>
          <form
            className="relative w-full max-w-md"
            onSubmit={(e) => {
              e.preventDefault();
              if (query.trim()) void navigate({ to: "/search", search: { q: query.trim() } });
            }}
          >
            <Search className="pointer-events-none absolute left-3 top-3 size-4 text-muted" />
            <input
              aria-label="全局搜索"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="全局搜索知识、文档、问答…"
              className="h-10 w-full rounded-lg border border-line bg-paper pl-9 pr-3 text-sm"
            />
          </form>
          <div className="ml-auto flex shrink-0 items-center gap-1 text-muted">
            <button
              aria-label="通知"
              title="通知"
              onClick={() => setDialog("notifications")}
              className="grid size-10 place-items-center rounded-md hover:bg-paper"
            >
              <Bell className="size-4" />
            </button>
            <button
              aria-label="帮助"
              title="帮助"
              onClick={() => setDialog("help")}
              className="grid size-10 place-items-center rounded-md hover:bg-paper"
            >
              <CircleHelp className="size-4" />
            </button>
            <button
              aria-label="个人设置"
              title="个人设置"
              onClick={() => setDialog("profile")}
              className="grid size-10 place-items-center rounded-md hover:bg-paper"
            >
              <Settings2 className="size-4" />
            </button>
          </div>
        </header>
        <main className="mx-auto max-w-[1480px] px-4 py-7 sm:px-8 xl:px-12">
          {pagePermission ? <NeedPerm perm={pagePermission}>{children}</NeedPerm> : children}
        </main>
      </div>
      {dialog && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <button
            aria-label="关闭弹窗"
            className="absolute inset-0 bg-ink/30"
            onClick={() => setDialog(null)}
          />
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="shell-dialog-title"
            className="relative max-h-[90vh] w-full max-w-lg overflow-auto rounded-xl border border-line bg-white p-6 shadow-xl"
          >
            <div className="flex items-center justify-between">
              <h2 id="shell-dialog-title" className="text-lg font-semibold">
                {dialog === "profile" ? "个人中心" : dialog === "help" ? "使用帮助" : "通知中心"}
              </h2>
              <button
                aria-label="关闭"
                onClick={() => setDialog(null)}
                className="grid size-9 place-items-center rounded-md hover:bg-paper"
              >
                <X className="size-4" />
              </button>
            </div>
            {dialog === "profile" ? (
              <form
                className="mt-5 space-y-4"
                onSubmit={(e) => {
                  e.preventDefault();
                  saveProfile({ name: name.trim() || "当前用户", dept: dept.trim() || "未分配" });
                  setDialog(null);
                }}
              >
                <label className="block text-sm">
                  显示名称
                  <input
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="mt-2 h-10 w-full rounded-md border border-line px-3"
                  />
                </label>
                <label className="block text-sm">
                  所属部门
                  <input
                    value={dept}
                    onChange={(e) => setDept(e.target.value)}
                    className="mt-2 h-10 w-full rounded-md border border-line px-3"
                  />
                </label>
                <label className="block text-sm" htmlFor="role-switch">
                  当前角色（本地演示）
                </label>
                <select
                  id="role-switch"
                  value={accessRole}
                  onChange={(e) => setAccessRole(e.target.value as typeof accessRole)}
                  className="h-10 w-full rounded-md border border-line px-3"
                >
                  {ACCESS_ROLES.map((role) => (
                    <option key={role}>{role}</option>
                  ))}
                </select>
                <p className="text-xs leading-5 text-muted">
                  用于体验不同角色的页面与知识访问范围，尚未接入真实账号认证。
                </p>
                <button className="h-10 rounded-md bg-teal px-5 text-sm text-white">保存</button>
              </form>
            ) : dialog === "help" ? (
              <div className="mt-4 space-y-3 text-sm leading-7 text-muted">
                <p>
                  先上传 TXT、Markdown 或 CSV 文本，待索引后即可检索。在 AI
                  问答中提问，可打开来源核对原文。
                </p>
                <p>
                  受限或含敏感内容的文档需审核后才能进入检索。没有配置模型时，只提供原文召回。AI
                  生成内容仅供参考。
                </p>
                <p>本地演示数据保存在当前浏览器。可在个人中心切换演示角色，体验管理后台。</p>
              </div>
            ) : (
              <div className="mt-4 space-y-3 text-sm">
                {can("内容审核") ? (
                  <>
                    <p className="text-muted">
                      当前有 {reviews.filter((r) => r.status === "open").length}{" "}
                      项内容或反馈待审核。
                    </p>
                    <Link
                      to="/admin/review"
                      onClick={() => setDialog(null)}
                      className="inline-flex rounded-md bg-teal px-4 py-2 text-white"
                    >
                      前往内容审核
                    </Link>
                  </>
                ) : (
                  <p className="text-muted">暂无个人通知。上传处理结果请在知识上传页面查看。</p>
                )}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

export function NeedPerm({ perm, children }: { perm: string; children: ReactNode }) {
  const can = useCan();
  if (!can(perm)) {
    return (
      <Panel className="p-6 text-sm leading-6">
        当前角色没有「{perm}」权限。个人中心可以切换演示角色；系统管理员也可以在角色权限里调整。
      </Panel>
    );
  }
  return <>{children}</>;
}

export function PageTitle({
  kicker,
  title,
  children,
}: {
  kicker: string;
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <p className="sr-only">{kicker}</p>
        <h1 className="font-display text-2xl font-semibold text-ink">{title}</h1>
      </div>
      {children}
    </div>
  );
}

export function Panel({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <section className={cn("rounded-lg border border-line bg-card", className)}>{children}</section>
  );
}
