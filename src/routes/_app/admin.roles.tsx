import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";
import { NeedPerm } from "@/components/app-shell";
import { RealKbGrantsPanel } from "@/components/admin/real-rbac-panels";
import { type AccessRole, type Perm } from "@/lib/kb/access";
import { useKb } from "@/lib/kb/store";
import "./roles-visual.css";

export const Route = createFileRoute("/_app/admin/roles")({
  component: () => (
    <>
      <NeedPerm perm="角色权限">
        <RolesPage />
      </NeedPerm>
      {/* Real grant manager sits OUTSIDE the demo permission gate: the
          server-side verdict (ikb_role_kb / ikb_audit_log) — including its
          honest refusal for demo-role gaps — is authoritative and must be
          visible to every signed-in user. */}
      <RealKbGrantsPanel />
    </>
  ),
});

// Prototype display order only; the underlying permission enum and grant model stay unchanged.
const ROLE_DISPLAY_ORDER: AccessRole[] = [
  "系统管理员",
  "知识库管理员",
  "内容审核员",
  "开发者",
  "普通用户",
];

const MODULES: { label: string; perm: Perm }[] = [
  { label: "用户管理", perm: "用户管理" },
  { label: "角色权限", perm: "角色权限" },
  { label: "知识库配置", perm: "知识库配置" },
  { label: "内容审核", perm: "内容审核" },
  { label: "系统日志", perm: "系统日志" },
  { label: "API 密钥", perm: "API密钥" },
  { label: "受限知识", perm: "受限知识" },
];

const COUNTS: Record<string, string> = {
  系统管理员: "3 人",
  知识库管理员: "8 人",
  内容审核员: "5 人",
  开发者: "12 人",
  普通用户: "2,430 人",
};

function RolesPage() {
  const grants = useKb((s) => s.grants);
  const setGrants = useKb((s) => s.setGrants);
  const [role, setRole] = useState<AccessRole>("系统管理员");
  const [extra, setExtra] = useState<Record<string, boolean>>({});
  const [saved, setSaved] = useState("");

  function toggleView(perm: Perm) {
    const current = grants[role] ?? [];
    const next = current.includes(perm)
      ? current.filter((item) => item !== perm)
      : [...current, perm];
    setGrants(role, next);
    setSaved("");
  }

  return (
    <div className="roles-page">
      <h1 className="page-h">角色权限</h1>
      <p className="page-sub">配置角色组与细粒度功能权限矩阵</p>
      <div className="roles-layout">
        <section className="card roles-list">
          <div className="roles-toolbar">
            <h2 className="text-sm font-semibold">角色列表</h2>
            <span className="roles-sample-note">人数为示例</span>
            <button
              type="button"
              className="roles-add"
              disabled
              title="自定义角色未接入；当前仅有五种演示角色"
            >
              ＋ 新增
            </button>
          </div>
          <ul className="space-y-2">
            {ROLE_DISPLAY_ORDER.map((item) => (
              <li key={item}>
                <button
                  type="button"
                  className={`roles-item ${role === item ? "selected" : ""}`}
                  aria-pressed={role === item}
                  onClick={() => {
                    setRole(item);
                    setSaved("");
                  }}
                >
                  <span className="block text-sm font-semibold">
                    {item === "开发者" ? "API 开发者" : item}
                  </span>
                  <span className="roles-count">{COUNTS[item]}</span>
                  <span className="roles-desc">
                    {
                      {
                        系统管理员: "拥有后台全部权限",
                        知识库管理员: "管理知识源、索引与配置",
                        内容审核员: "审核、下架与反馈处理",
                        开发者: "可创建与查看 API 密钥",
                        普通用户: "仅可使用问答与检索",
                      }[item]
                    }
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
        <section className="card roles-matrix">
          <div className="roles-toolbar">
            <div>
              <h2 className="text-sm font-semibold">
                权限矩阵：{role === "开发者" ? "API 开发者" : role}
              </h2>
              <p className="text-xs text-[var(--m-sub)]">
                「查看」立即写入演示权限。新增 / 编辑 / 删除 / 导出只保存在本页，不代表服务端鉴权。
              </p>
            </div>
            <button
              type="button"
              className="btn"
              onClick={() => setSaved("查看列已即时生效。其余列只留在当前页面。")}
            >
              保存权限
            </button>
          </div>
          {saved ? (
            <p className="note roles-save-status" role="status">
              {saved}
            </p>
          ) : null}
          <div className="overflow-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>功能模块</th>
                  <th>查看</th>
                  <th>新增</th>
                  <th>编辑</th>
                  <th>删除</th>
                  <th>导出</th>
                </tr>
              </thead>
              <tbody>
                {MODULES.map((mod) => (
                  <tr key={mod.perm}>
                    <td>{mod.label}</td>
                    {["查看", "新增", "编辑", "删除", "导出"].map((col) => {
                      const key = `${role}:${mod.perm}:${col}`;
                      const checked =
                        col === "查看"
                          ? (grants[role] ?? []).includes(mod.perm)
                          : Boolean(extra[key]);
                      return (
                        <td key={col}>
                          <input
                            type="checkbox"
                            aria-label={`${role} ${mod.label} ${col}`}
                            checked={checked}
                            onChange={() => {
                              if (col === "查看") toggleView(mod.perm);
                              else {
                                setExtra((map) => ({ ...map, [key]: !map[key] }));
                                setSaved("");
                              }
                            }}
                          />
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
      <section className="card roles-scope">
        <h2 className="text-sm font-semibold">数据范围说明</h2>
        <div className="roles-scope-grid">
          {[
            ["全部数据", "系统管理员、安全审计员"],
            ["所在部门", "知识库管理员、内容审核员"],
            ["仅个人数据", "API 开发者、普通用户"],
            ["自定义范围", "可指定知识库集合"],
          ].map(([title, desc]) => (
            <article key={title} className="roles-scope-card">
              <p className="text-sm font-medium">{title}</p>
              <p className="text-xs text-[var(--m-sub)]">{desc}</p>
            </article>
          ))}
        </div>
      </section>
      <p className="note mt-2">
        数据范围说明来自原型，当前检索只执行知识库 ACL
        和「受限知识」权限；未接入部门、个人或租户服务端鉴权。新增/编辑/删除/导出勾选仅为本页草稿，不是可执行授权。
      </p>
    </div>
  );
}
