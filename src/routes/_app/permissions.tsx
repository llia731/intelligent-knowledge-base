import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { PageTitle, Panel, NeedPerm } from "@/components/app-shell";
import { ACCESS_ROLES, type AccessRole } from "@/lib/kb/access";
import { useKb } from "@/lib/kb/store";
import { useCan } from "@/lib/kb/use-can";

export const Route = createFileRoute("/_app/permissions")({
  component: PermissionsPage,
});

function PermissionsPage() {
  const users = useKb((s) => s.users);
  const docs = useKb((s) => s.docs);
  const collections = useKb((s) => s.collections);
  const acl = useKb((s) => s.acl);
  const setAcl = useKb((s) => s.setAcl);
  const settings = useKb((s) => s.settings);
  const connections = useKb((s) => s.connections);
  const can = useCan();
  const [draft, setDraft] = useState<Record<string, AccessRole[]> | null>(null);
  const [saved, setSaved] = useState(false);
  const matrix = draft ?? acl;
  const names = [...new Set([...docs.map((doc) => doc.collection), ...collections])];
  const vector = connections.find((item) => item.kind === "向量数据库");
  if (!can("权限设置")) return <NeedPerm perm="权限设置">{null}</NeedPerm>;

  return (
    <div>
      <PageTitle kicker="安全" title="权限设置">
        <p className="max-w-md text-sm text-muted">基于角色的知识库访问控制与安全防护</p>
      </PageTitle>
      <Panel className="mb-5 p-5">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">角色管理</h2>
          {can("角色权限") && (
            <Link to="/admin/roles" className="text-sm text-teal">
              管理角色权限 →
            </Link>
          )}
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
          {ACCESS_ROLES.map((role) => (
            <div key={role} className="rounded-lg border border-line p-4">
              <p className="text-sm font-semibold">{role}</p>
              <p className="mt-2 text-xs text-muted">
                {users.filter((user) => user.roleLabel === role).length} 位用户
              </p>
            </div>
          ))}
        </div>
      </Panel>
      <div className="grid gap-5 xl:grid-cols-2">
        <Panel className="p-4">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold">用户 / 部门列表</h2>
            {can("用户管理") && (
              <Link to="/admin/users" className="text-sm text-teal">
                管理用户 →
              </Link>
            )}
          </div>
          <ul className="mt-3 divide-y divide-line text-sm">
            {users.map((user) => (
              <li key={user.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                <span>
                  <span className="font-medium">{user.name}</span>
                  <span className="mt-1 block text-xs text-muted">
                    {user.email} · {user.dept}
                  </span>
                </span>
                <span className={user.enabled ? "text-xs text-ok" : "text-xs text-copper"}>
                  {user.enabled ? "启用" : "已停用"} · {user.roleLabel}
                </span>
              </li>
            ))}
          </ul>
        </Panel>
        <Panel className="overflow-x-auto p-4">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold">知识库权限矩阵</h2>
            <button
              type="button"
              onClick={() => {
                Object.entries(matrix).forEach(([name, roles]) => setAcl(name, roles));
                setDraft(null);
                setSaved(true);
              }}
              className="min-h-10 rounded-md bg-teal px-3 text-sm text-white"
            >
              保存矩阵
            </button>
          </div>
          <p className="mt-2 text-xs leading-5 text-muted">
            勾选表示允许读取；整行不勾选时不额外限制。受限文档仍需受限知识权限。
          </p>
          {saved && (
            <p role="status" className="mt-2 text-sm text-ok">
              矩阵已保存
            </p>
          )}
          <table className="mt-3 w-full min-w-[640px] text-left text-sm">
            <thead className="text-xs text-muted">
              <tr>
                <th className="py-2 font-medium">知识库</th>
                {ACCESS_ROLES.map((role) => (
                  <th key={role} className="py-2 font-medium">
                    {role}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {names.map((name) => (
                <tr key={name} className="border-t border-line">
                  <td className="py-2 pr-2">{name}</td>
                  {ACCESS_ROLES.map((role) => {
                    const readers = matrix[name] ?? [];
                    const on = readers.includes(role);
                    return (
                      <td key={role} className="py-2">
                        <input
                          type="checkbox"
                          aria-label={`${name} ${role}`}
                          checked={on}
                          onChange={() => {
                            const next = on
                              ? readers.filter((item) => item !== role)
                              : [...readers, role];
                            setDraft({ ...matrix, [name]: next as AccessRole[] });
                            setSaved(false);
                          }}
                        />
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      </div>
      <Panel className="mt-5 p-5">
        <h2 className="font-semibold">权限动态回收</h2>
        <div className="mt-4 grid gap-3 md:grid-cols-3">
          {["离职自动回收", "调岗自动回收", "项目结项回收"].map((title) => (
            <div key={title} className="rounded-md bg-paper p-4">
              <h3 className="text-sm font-medium">{title}</h3>
              <p className="mt-2 text-xs text-muted">未接入组织与项目事件，当前不自动回收。</p>
            </div>
          ))}
        </div>
      </Panel>
      <h2 className="mb-3 mt-6 font-semibold">安全防护</h2>
      <div className="grid gap-3 sm:grid-cols-2">
        {[
          ["敏感词扫描", "上传时检测身份证号、银行卡、机密和薪资明细，命中后进入审核。"],
          [
            "严格拒识",
            settings.strict
              ? "问答已开启严格模式，资料以外的制度细节不会被补全。"
              : "严格模式已关闭，仍要求事实来自资料。",
          ],
          ["受限隔离", "没有「受限知识」权限的角色，检索和问答都拿不到受限文档。"],
          [
            "向量库隔离（未接入）",
            vector?.endpoint
              ? `已保存地址 ${vector.endpoint}，尚未接通。`
              : "未填写连接，检索使用本机关键词索引。",
          ],
          [
            "加密存储 / 多租户隔离（未接入）",
            "当前演示数据仅保存在本机浏览器，尚未连接 KMS 或租户级数据服务。",
          ],
          ["注入防御 / 输出合规审查（未接入）", "独立安全过滤与输出审查服务尚未接入。"],
        ].map(([title, body]) => (
          <Panel key={title} className="p-4">
            <h3 className="font-medium">{title}</h3>
            <p className="mt-2 text-sm leading-6 text-muted">{body}</p>
          </Panel>
        ))}
      </div>
    </div>
  );
}
