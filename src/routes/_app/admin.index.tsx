import { createFileRoute, Link } from "@tanstack/react-router";
import "./dashboard-visual.css";
import { NeedPerm } from "@/components/app-shell";
import { useKb } from "@/lib/kb/store";

export const Route = createFileRoute("/_app/admin/")({
  component: () => (
    <NeedPerm perm="总览仪表盘">
      <Dashboard />
    </NeedPerm>
  ),
});

const STATS = [
  { label: "注册用户", value: "2,458", delta: "+128 本周新增" },
  { label: "知识库文档", value: "12,846", delta: "+342 今日新增" },
  { label: "API 调用", value: "892,341", delta: "+15% 较昨日" },
  { label: "待审核内容", value: "18", delta: "需要尽快处理" },
];

const QUICK = [
  { to: "/admin/users", title: "新增用户", desc: "创建后台账号并分配角色" },
  { to: "/admin/config", title: "新增知识源", desc: "接入文档或网页来源" },
  { to: "/admin/review", title: "内容审核", desc: "处理待审内容与反馈" },
  { to: "/admin/keys", title: "创建 API 密钥", desc: "为第三方应用分配权限" },
] as const;

const FEED = [
  {
    title: "新用户注册",
    desc: "产品经理 张伟 已完成邮箱验证并加入「内容运营」角色",
    time: "5 分钟前",
  },
  {
    title: "知识库同步完成",
    desc: "产品帮助中心 来源同步成功，新增 24 篇文档，索引耗时 3 分 12 秒",
    time: "22 分钟前",
  },
  { title: "审核提醒", desc: "用户提交的问答被标记为「疑似侵权」，等待人工复核", time: "1 小时前" },
  { title: "安全告警", desc: "API 密钥 ak-7f3a… 在短时间内触发 403 异常 23 次", time: "2 小时前" },
];

function Dashboard() {
  const logs = useKb((s) => s.logs);
  const reviews = useKb((s) => s.reviews);
  const openReviews = reviews.filter((item) => item.status === "open").length;
  return (
    <div className="dashboard-page">
      <h1 className="page-h">总览仪表盘</h1>
      <p className="page-sub">实时掌握系统运行状态与用户活跃情况</p>
      <div className="dashboard-stats">
        {STATS.map((item, index) => (
          <article key={item.label} className="stat" title="原型示例指标">
            <div className="dashboard-stat-head">
              <p className="k">{item.label}</p>
              <span className={`dashboard-stat-bubble dashboard-stat-bubble-${index}`}>
                {" "}
                <i aria-hidden="true" className={`dashboard-icon dashboard-stat-${index}`} />{" "}
              </span>
            </div>
            <small className="dashboard-data-label">{index === 3 ? "本地" : "示例"}</small>
            <p className="v">{index === 3 ? String(openReviews) : item.value}</p>
            <p className="d">{index === 3 ? `本地待审 ${openReviews} 条` : item.delta}</p>
          </article>
        ))}
      </div>
      <div className="dashboard-middle">
        <section className="card dashboard-trend">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold">近 7 日活跃趋势</h2>
            <select className="select" aria-label="趋势时间范围" disabled value="最近7天">
              <option>最近7天</option>
            </select>
          </div>
          <div
            className="dashboard-empty-trend"
            role="img"
            aria-label="原型趋势空白区域，未接入统计服务"
          >
            <div>
              {["周一", "周二", "周三", "周四", "周五", "周六", "周日"].map((x) => (
                <span key={x}>{x}</span>
              ))}
            </div>
          </div>
          <p className="dashboard-trend-note">未接入统计服务；保持原型空图，不生成趋势数据。</p>
        </section>
        <section className="card dashboard-quick">
          <h2 className="text-sm font-semibold">快捷操作</h2>
          <div className="dashboard-quick-list">
            {QUICK.map((item, i) => (
              <Link
                key={item.to}
                to={item.to}
                className="flex gap-3 rounded-xl bg-[var(--m-paper)] px-3 py-3"
              >
                <span className="dashboard-quick-bubble">
                  <i aria-hidden="true" className={`dashboard-icon dashboard-quick-${i}`} />
                </span>
                <span>
                  <span className="block text-sm font-medium">{item.title}</span>
                  <span className="block text-xs text-[var(--m-sub)]">{item.desc}</span>
                </span>
              </Link>
            ))}
          </div>
        </section>
      </div>
      <section className="card dashboard-feed">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold">最近动态</h2>
          <Link to="/admin/logs" className="text-xs text-[var(--m-blue)]">
            查看全部
          </Link>
        </div>
        <ul className="dashboard-feed-list">
          {FEED.map((item, i) => (
            <li key={item.title}>
              <span className="dashboard-feed-bubble">
                <i aria-hidden="true" className={`dashboard-icon dashboard-feed-${i}`} />
              </span>
              <div>
                <p className="text-sm font-medium">
                  {item.title}
                  <small className="dashboard-feed-label">原型示例</small>
                </p>
                <p className="text-xs text-[var(--m-sub)]">{item.desc}</p>
                <p className="text-xs text-[var(--m-faint)]">{item.time}</p>
              </div>
            </li>
          ))}
        </ul>
      </section>
      <section className="card dashboard-local">
        <h2>实际本地记录（最近三条）</h2>
        <ul>
          {logs.slice(0, 3).map((item) => (
            <li key={item.id}>
              <p className="text-sm font-medium">{item.action}</p>
              <p className="text-xs text-[var(--m-sub)]">
                {item.actor} · {item.target} · {item.result}
              </p>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
