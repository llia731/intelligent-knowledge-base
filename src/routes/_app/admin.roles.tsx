import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";
import { ShieldCheck, Users } from "lucide-react";
import { PageTitle, Panel, NeedPerm } from "@/components/app-shell";
import { ACCESS_ROLES, ALL_PERMS, type AccessRole, type Perm } from "@/lib/kb/access";
import { useKb } from "@/lib/kb/store";
import { useCan } from "@/lib/kb/use-can";

export const Route = createFileRoute("/_app/admin/roles")({ component: RolesPage });
const ROLE_DESC: Record<AccessRole, string> = {
  普通用户: "使用已授权的检索、问答与知识上传",
  内容审核员: "复核敏感内容与用户反馈",
  知识库管理员: "管理知识库、索引配置与访问权限",
  开发者: "管理接入密钥，使用检索和问答",
  系统管理员: "管理全部后台功能",
};
function RolesPage() {
  const grants = useKb((s) => s.grants),
    setGrants = useKb((s) => s.setGrants),
    users = useKb((s) => s.users);
  const [selected, setSelected] = useState<AccessRole>("系统管理员");
  const [draft, setDraft] = useState<Perm[] | null>(null);
  const [notice, setNotice] = useState("");
  const can = useCan();
  if (!can("角色权限")) return <NeedPerm perm="角色权限">{null}</NeedPerm>;
  const current = draft ?? grants[selected] ?? [];
  return (
    <div>
      <PageTitle kicker="后台管理" title="角色权限">
        <p className="text-sm text-muted">配置角色组与功能访问权限</p>
      </PageTitle>
      <div className="grid items-start gap-5 lg:grid-cols-[280px_minmax(0,1fr)]">
        <Panel className="p-5">
          <h2 className="mb-4 flex items-center gap-2 font-semibold">
            <Users className="size-4" />
            角色列表
          </h2>
          <div className="space-y-3">
            {[...ACCESS_ROLES].reverse().map((role) => (
              <button
                key={role}
                type="button"
                onClick={() => {
                  setSelected(role);
                  setDraft(null);
                  setNotice("");
                }}
                className={`w-full rounded-lg border p-4 text-left ${selected === role ? "border-teal bg-teal/5" : "border-line hover:bg-paper"}`}
              >
                <span className="flex justify-between text-sm font-semibold">
                  {role}
                  <span className="text-xs font-normal text-muted">
                    {users.filter((u) => u.roleLabel === role).length} 人
                  </span>
                </span>
                <span className="mt-2 block text-xs leading-5 text-muted">{ROLE_DESC[role]}</span>
              </button>
            ))}
          </div>
          <p className="mt-4 text-xs leading-5 text-muted">
            当前支持 5 个预设角色。自定义角色尚未开放。
          </p>
        </Panel>
        <Panel className="overflow-hidden p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="font-semibold">权限矩阵：{selected}</h2>
              <p className="mt-1 text-xs text-muted">勾选模块访问权；保存后立即生效</p>
            </div>
            <button
              className="min-h-10 rounded-md bg-teal px-4 text-sm text-white"
              onClick={() => {
                setGrants(selected, current);
                setDraft(null);
                setNotice("权限已保存");
              }}
            >
              保存权限
            </button>
          </div>
          {notice && (
            <p role="status" className="mt-3 text-sm text-ok">
              {notice}
            </p>
          )}
          <table className="mt-5 w-full text-left text-sm">
            <thead className="text-xs text-muted">
              <tr>
                <th className="py-3 font-medium">功能模块</th>
                <th className="py-3 text-center font-medium">允许访问</th>
                <th className="hidden py-3 font-medium sm:table-cell">权限范围</th>
              </tr>
            </thead>
            <tbody>
              {ALL_PERMS.map((perm) => (
                <tr key={perm} className="border-t border-line">
                  <td className="py-3">{perm}</td>
                  <td className="text-center">
                    <input
                      type="checkbox"
                      className="size-4 accent-teal"
                      aria-label={`${selected} ${perm}`}
                      checked={current.includes(perm)}
                      onChange={() =>
                        setDraft(
                          current.includes(perm)
                            ? current.filter((p) => p !== perm)
                            : [...current, perm],
                        )
                      }
                    />
                  </td>
                  <td className="hidden text-xs text-muted sm:table-cell">
                    {perm === "受限知识" ? "检索与问答可召回受限文档" : "模块内现有功能"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      </div>
      <Panel className="mt-5 p-5">
        <h2 className="flex items-center gap-2 font-semibold">
          <ShieldCheck className="size-4" />
          数据范围说明
        </h2>
        <div className="mt-4 grid gap-3 md:grid-cols-3">
          {[
            ["模块权限", "控制页面访问和受限知识召回。"],
            ["知识库范围", "在权限设置中指定可读取该知识库的角色。"],
            [
              "待接入的权限能力",
              "按部门／个人划分数据，以及新增、编辑、删除、导出的独立授权尚未实现。",
            ],
          ].map(([title, body]) => (
            <div key={title} className="rounded-md bg-paper p-4">
              <h3 className="text-sm font-medium">{title}</h3>
              <p className="mt-2 text-xs leading-5 text-muted">{body}</p>
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
}
