import { Link, useNavigate, useRouterState } from "@tanstack/react-router";
import {
  Bell,
  CircleHelp,
  House,
  KeyRound,
  LayoutDashboard,
  Library,
  Menu,
  MessageSquare,
  ScrollText,
  Search,
  Settings2,
  Shield,
  ShieldCheck,
  Upload,
  Users,
  X,
} from "lucide-react";
import * as Dialog from "@radix-ui/react-dialog";
import "@/shell-source-visual.css";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useKb } from "@/lib/kb/store";
import { useCan } from "@/lib/kb/use-can";
import { PersonalSettingsDialog } from "@/components/kb/personal-settings-dialog";
import { cn } from "@/lib/utils";

const USER_NAV = [
  { to: "/", perm: "首页", label: "首页", icon: House },
  { to: "/upload", perm: "知识上传", label: "知识上传", icon: Upload },
  { to: "/search", perm: "智能检索", label: "智能检索", icon: Search },
  { to: "/ask", perm: "AI问答", label: "AI 问答", icon: MessageSquare },
  { to: "/library", perm: "知识管理", label: "知识管理", icon: Library },
  { to: "/permissions", perm: "权限设置", label: "权限设置", icon: Shield },
  { to: "/audit", perm: "审计日志", label: "审计日志", icon: ScrollText },
] as const;

const ADMIN_NAV = [
  { to: "/admin", perm: "总览仪表盘", label: "总览仪表盘", icon: LayoutDashboard },
  { to: "/admin/users", perm: "用户管理", label: "用户管理", icon: Users },
  { to: "/admin/roles", perm: "角色权限", label: "角色权限", icon: ShieldCheck },
  { to: "/admin/config", perm: "知识库配置", label: "知识库配置", icon: Settings2 },
  { to: "/admin/review", perm: "内容审核", label: "内容审核", icon: Shield },
  { to: "/admin/logs", perm: "系统日志", label: "系统日志", icon: ScrollText },
  { to: "/admin/keys", perm: "API密钥", label: "API 密钥", icon: KeyRound },
] as const;

function Logo() {
  return <i aria-hidden="true" className="shell-icon shell-logo" />;
}

export function AppShell({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const path = useRouterState({ select: (s) => s.location.pathname });
  const adminMode = path === "/admin" || path.startsWith("/admin/");
  const [globalQuery, setGlobalQuery] = useState("");
  const accessRole = useKb((s) => s.accessRole);
  const profile = useKb((s) => s.profile);
  const logs = useKb((s) => s.logs);
  const can = useCan();
  const [open, setOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [bell, setBell] = useState(false);
  const [help, setHelp] = useState(false);
  const helpTrigger = useRef<HTMLButtonElement>(null);
  const bellTrigger = useRef<HTMLButtonElement>(null);
  const bellArea = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!bell) return;
    const key = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setBell(false);
        bellTrigger.current?.focus();
      }
    };
    const outside = (event: PointerEvent) => {
      if (!bellArea.current?.contains(event.target as Node)) setBell(false);
    };
    document.addEventListener("keydown", key);
    document.addEventListener("pointerdown", outside);
    return () => {
      document.removeEventListener("keydown", key);
      document.removeEventListener("pointerdown", outside);
    };
  }, [bell]);

  const [clientReady, setClientReady] = useState(false);
  useEffect(() => {
    const finish = () => setClientReady(true);
    const unsubscribe = useKb.persist.onFinishHydration(finish);
    void useKb.persist.rehydrate();
    if (useKb.persist.hasHydrated()) finish();
    return unsubscribe;
  }, []);

  const items = (adminMode ? ADMIN_NAV : USER_NAV).filter((item) => can(item.perm));
  const canAdmin = ADMIN_NAV.some((item) => can(item.perm));

  const nav = (
    <>
      <Link to={adminMode ? "/admin" : "/"} className="brand" onClick={() => setOpen(false)}>
        <span className="logo-mark">
          <Logo />
        </span>
        <span>
          <b>{adminMode ? "智识库后台" : "智能知识库"}</b>
          {adminMode ? <small>AI 知识库管理系统</small> : null}
        </span>
      </Link>
      <nav>
        {items.map((item) => {
          const active = item.to === "/admin" ? path === "/admin" : path === item.to;
          const iconId = (adminMode ? ADMIN_NAV : USER_NAV).findIndex(
            (entry) => entry.to === item.to,
          );
          return (
            <Link
              activeOptions={{ exact: true }}
              key={item.to}
              to={item.to}
              onClick={() => setOpen(false)}
              className={cn("nav-link", active && "active")}
            >
              <i
                aria-hidden="true"
                className={`shell-icon ${adminMode ? "shell-admin" : "shell-user"}-${iconId}`}
              />
              {item.label}
            </Link>
          );
        })}
        {!adminMode && canAdmin ? (
          <Link
            to="/admin"
            className="nav-link"
            onClick={() => setOpen(false)}
            style={{ marginTop: 8, color: "var(--m-blue)" }}
          >
            <LayoutDashboard />
            进入后台
          </Link>
        ) : null}
        {adminMode ? (
          <Link to="/" className="nav-link" onClick={() => setOpen(false)} style={{ marginTop: 8 }}>
            <House />
            返回用户端
          </Link>
        ) : null}
      </nav>
      <div className="side-foot">
        <button
          id="modao-personal-center"
          type="button"
          className="who"
          onClick={() => {
            setProfileOpen(true);
            setOpen(false);
          }}
        >
          <span className="avatar">
            {profile.name.trim().slice(0, 1) || accessRole.slice(0, 1)}
          </span>
          <span>
            <strong>{accessRole}</strong>
            <span>admin@example.com</span>
          </span>
        </button>
      </div>
    </>
  );

  return (
    <div
      className="shell"
      inert={!clientReady}
      aria-busy={!clientReady}
      data-app-ready={clientReady ? "true" : "false"}
      data-mode={adminMode ? "admin" : "user"}
    >
      <aside className="side">{nav}</aside>
      {open ? (
        <div className="mobile-scrim lg:hidden">
          <button
            type="button"
            aria-label="关闭菜单"
            className="absolute inset-0"
            onClick={() => setOpen(false)}
          />
          <aside className="mobile-side">{nav}</aside>
        </div>
      ) : null}
      <div className="main-col">
        <header className="topbar">
          <button
            type="button"
            className="menu-btn"
            aria-label="打开菜单"
            onClick={() => setOpen(true)}
          >
            {open ? <X size={16} /> : <Menu size={16} />}
          </button>
          <form
            role="search"
            className="search-form"
            title={adminMode ? "跨资源检索未接入；当前提交仅打开用户管理" : undefined}
            onSubmit={(event) => {
              event.preventDefault();
              const q = globalQuery.trim();
              if (adminMode) {
                void navigate({ to: "/admin/users" });
                return;
              }
              void navigate({ to: "/search", search: { q } });
            }}
          >
            <i aria-hidden="true" className="shell-icon shell-search" />
            <input
              aria-label={
                adminMode ? "搜索用户、知识库、日志、API 密钥" : "全局搜索知识、文档、问答"
              }
              placeholder={
                adminMode ? "搜索用户、知识库、日志、API 密钥…" : "全局搜索知识、文档、问答…"
              }
              value={globalQuery}
              onChange={(event) => setGlobalQuery(event.target.value)}
            />
          </form>
          <span ref={bellArea} className="ml-auto flex items-center gap-1 relative shell-actions">
            {adminMode ? (
              <button
                type="button"
                className="icon-btn"
                disabled
                aria-label="公告（未接入）"
                title="公告服务未接入"
              >
                <i aria-hidden="true" className="shell-icon shell-announcement" />
              </button>
            ) : null}
            <button
              type="button"
              className="icon-btn"
              ref={bellTrigger}
              aria-label="通知"
              onClick={() => {
                setBell((v) => !v);
                setHelp(false);
              }}
            >
              <i aria-hidden="true" className="shell-icon shell-bell" />
            </button>
            <button
              type="button"
              className="icon-btn"
              ref={helpTrigger}
              aria-label="帮助"
              onClick={() => {
                setHelp(true);
                setBell(false);
              }}
            >
              <i aria-hidden="true" className="shell-icon shell-help" />
            </button>
            <button
              type="button"
              className="icon-btn"
              aria-label="设置"
              onClick={() => void navigate({ to: can("知识库配置") ? "/admin/config" : "/" })}
            >
              <i aria-hidden="true" className="shell-icon shell-settings" />
            </button>
            {bell ? (
              <div className="pop">
                <p className="px-2 py-1 text-xs text-[var(--m-faint)]">
                  最近动态（本地记录，不是推送服务）
                </p>
                {logs.slice(0, 6).map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      setBell(false);
                      void navigate({ to: "/audit" });
                    }}
                  >
                    <b className="font-medium">{item.action}</b>
                    <span className="block text-xs text-[var(--m-sub)]">
                      {item.actor} · {item.target}
                    </span>
                  </button>
                ))}
                {logs.length === 0 ? <p className="px-2 py-2 text-sm">暂无记录</p> : null}
              </div>
            ) : null}
          </span>
        </header>
        <main className="stage">
          <div className="stage-inner">{children}</div>
        </main>
      </div>

      <Dialog.Root open={help} onOpenChange={setHelp}>
        <Dialog.Portal>
          <Dialog.Overlay className="shell-backdrop" />
          <Dialog.Content
            className="modal shell-modal"
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              helpTrigger.current?.focus();
            }}
          >
            <Dialog.Title className="text-lg font-semibold">使用说明</Dialog.Title>
            <Dialog.Description className="page-sub">
              这是按墨刀 V1.0
              复刻的产品界面。检索、上传、权限和审核会写入本地演示数据；模型列表只来自服务端目录，未配置时不能发送。
            </Dialog.Description>
            <ul className="mt-3 space-y-1 text-sm text-[var(--m-sub)]">
              <li>顶部搜索进入智能检索。</li>
              <li>
                左下角头像打开个人中心，可切换演示角色（每个登录账号有独立的演示视角）。
              </li>
              <li>后台与用户端侧栏分开，有权限时可从底部进入。</li>
            </ul>
            <Dialog.Close className="btn mt-4">知道了</Dialog.Close>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <PersonalSettingsDialog open={profileOpen} onOpenChange={setProfileOpen} />
    </div>
  );
}

export function NeedPerm({ perm, children }: { perm: string; children: ReactNode }) {
  const can = useCan();
  if (!can(perm)) {
    return (
      <section className="card p-6 text-sm leading-6">
        当前角色没有「{perm}
        」权限。打开左下角个人中心可以切换演示角色；系统管理员也可以在角色权限里调整「查看」开关。
      </section>
    );
  }
  return <>{children}</>;
}

export function PageTitle({
  kicker,
  title,
  children,
}: {
  kicker?: string;
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="head-row">
      <div>
        {kicker ? <p className="text-xs text-[var(--m-blue)]">{kicker}</p> : null}
        <h1 className="page-h">{title}</h1>
      </div>
      {children}
    </div>
  );
}

export function Panel({ className, children }: { className?: string; children: ReactNode }) {
  return <section className={cn("card", className)}>{children}</section>;
}
