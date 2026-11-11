import { createFileRoute, Link } from "@tanstack/react-router";
import { useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  Database,
  KeyRound,
  ShieldCheck,
  UserPlus,
  Users,
  PlusCircle,
  Clock,
} from "lucide-react";
import { PageTitle, Panel, NeedPerm } from "@/components/app-shell";
import { useKb } from "@/lib/kb/store";
import { useCan } from "@/lib/kb/use-can";
import { formatTime } from "@/lib/utils";

export const Route = createFileRoute("/_app/admin/")({ component: AdminHome });
function AdminHome() {
  const docs = useKb((s) => s.docs);
  const users = useKb((s) => s.users);
  const reviews = useKb((s) => s.reviews);
  const logs = useKb((s) => s.logs);
  const traces = useKb((s) => s.traces);
  const can = useCan();
  const [days, setDays] = useState(7);
  if (!can("总览仪表盘")) return <NeedPerm perm="总览仪表盘">{null}</NeedPerm>;
  const pending = reviews.filter((r) => r.status === "open").length;
  const live = docs.filter((d) => d.status !== "trashed");
  const trend = Array.from({ length: days }, (_, i) => {
    const date = new Date();
    date.setHours(0, 0, 0, 0);
    date.setDate(date.getDate() - days + 1 + i);
    const end = new Date(date);
    end.setDate(end.getDate() + 1);
    const rows = traces.filter((t) => new Date(t.at) >= date && new Date(t.at) < end);
    return {
      day: `${date.getMonth() + 1}/${date.getDate()}`,
      检索: rows.filter((t) => t.kind === "检索查询").length,
      问答: rows.filter((t) => t.kind === "AI 问答").length,
    };
  });
  const cards = [
    { label: "用户账号", value: users.length, note: "当前浏览器的演示账号", icon: Users },
    {
      label: "知识库文档",
      value: live.length,
      note: `${new Set(live.map((d) => d.collection)).size} 个知识库 · 不含回收站`,
      icon: Database,
    },
    { label: "API 调用", value: "—", note: "尚未连接网关统计", icon: Activity },
    {
      label: "待审核内容",
      value: pending,
      note: pending ? "需要尽快处理" : "当前没有待审核内容",
      icon: ShieldCheck,
    },
  ];
  const actions = [
    {
      title: "新增用户",
      desc: "管理账号资料与角色",
      to: "/admin/users",
      perm: "用户管理",
      icon: UserPlus,
    },
    {
      title: "新增知识源",
      desc: "管理知识库与连接配置",
      to: "/admin/config",
      perm: "知识库配置",
      icon: PlusCircle,
    },
    {
      title: "内容审核",
      desc: "处理待审内容与用户反馈",
      to: "/admin/review",
      perm: "内容审核",
      icon: ShieldCheck,
    },
    {
      title: "创建 API 密钥",
      desc: "配置第三方接入的演示权限",
      to: "/admin/keys",
      perm: "API密钥",
      icon: KeyRound,
    },
  ];
  return (
    <div>
      <PageTitle kicker="后台" title="总览仪表盘">
        <p className="text-sm text-muted">掌握知识库内容与本地使用情况</p>
      </PageTitle>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map(({ label, value, note, icon: Icon }) => (
          <Panel key={label} className="p-5">
            <div className="flex items-center justify-between text-sm text-muted">
              {label}
              <Icon className="size-4 text-teal" />
            </div>
            <p className="mt-3 text-3xl font-semibold tabular-nums">{value}</p>
            <p className="mt-2 text-xs text-muted">{note}</p>
          </Panel>
        ))}
      </div>
      <div className="mt-6 grid gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(260px,1fr)]">
        <Panel className="p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">近 {days} 日活跃趋势</h2>
            <select
              aria-label="趋势时间范围"
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="rounded-md border border-line bg-paper px-3 py-2 text-xs"
            >
              <option value={7}>最近7天</option>
              <option value={30}>最近30天</option>
            </select>
          </div>
          <p className="mt-2 text-xs text-muted">按当前浏览器记录的检索、问答次数统计</p>
          <div className="mt-5 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trend}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--color-line)" />
                <XAxis dataKey="day" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} width={28} />
                <Tooltip />
                <Area type="monotone" dataKey="检索" stroke="#246bfe" fill="#e8f0ff" />
                <Area type="monotone" dataKey="问答" stroke="#8b5cf6" fill="#f1ebff" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Panel>
        <Panel className="p-5">
          <h2 className="mb-4 text-sm font-semibold">快捷操作</h2>
          <div className="space-y-3">
            {actions
              .filter((a) => can(a.perm))
              .map(({ title, desc, to, icon: Icon }) => (
                <Link
                  key={to}
                  to={to}
                  className="flex items-center gap-3 rounded-lg border border-line bg-paper p-3 hover:border-teal"
                >
                  <span className="grid size-9 shrink-0 place-items-center rounded-full bg-blue-50 text-teal">
                    <Icon className="size-4" />
                  </span>
                  <span>
                    <span className="block text-sm font-medium">{title}</span>
                    <span className="mt-1 block text-xs text-muted">{desc}</span>
                  </span>
                </Link>
              ))}
          </div>
        </Panel>
      </div>
      <Panel className="mt-6 p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold">最近动态</h2>
          {can("系统日志") && (
            <Link to="/admin/logs" className="text-xs text-teal">
              查看全部
            </Link>
          )}
        </div>
        <ul className="mt-4 space-y-5">
          {logs.slice(0, 5).map((entry) => (
            <li key={entry.id} className="flex gap-3">
              <span className="grid size-8 shrink-0 place-items-center rounded-full bg-blue-50 text-teal">
                <Clock className="size-4" />
              </span>
              <div>
                <p className="text-sm font-medium">{entry.action}</p>
                <p className="mt-1 text-xs text-muted">
                  {entry.actor} · {entry.target} · {entry.result}
                </p>
                <p className="mt-1 text-xs text-muted">{formatTime(entry.createdAt)}</p>
              </div>
            </li>
          ))}
          {!logs.length && <li className="py-6 text-sm text-muted">暂无操作记录</li>}
        </ul>
      </Panel>
    </div>
  );
}
