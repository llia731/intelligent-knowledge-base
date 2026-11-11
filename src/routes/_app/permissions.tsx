import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import "./permissions-visual.css";
import { NeedPerm } from "@/components/app-shell";
import { ACCESS_ROLES, type AccessRole } from "@/lib/kb/access";
import { collectionNames } from "@/lib/kb/collections";
import { useKb } from "@/lib/kb/store";

export const Route = createFileRoute("/_app/permissions")({ component: Page });

const CARDS: { role: string; desc: string }[] = [
  { role: "管理员", desc: "全站配置、用户与角色管理、审计查看" },
  { role: "知识库 Owner", desc: "负责单一知识库权限分配与内容治理" },
  { role: "编辑者", desc: "上传、编辑、归档指定知识库内容" },
  { role: "读者", desc: "检索、查看、提问已授权知识库" },
  { role: "访客", desc: "受限查看公开知识片段，不可下载" },
];

function Page() {
  return (
    <NeedPerm perm="权限设置">
      <PermBody />
    </NeedPerm>
  );
}

function PermBody() {
  const users = useKb((s) => s.users);
  const docs = useKb((s) => s.docs);
  const collections = useKb((s) => s.collections);
  const acl = useKb((s) => s.acl);
  const setAcl = useKb((s) => s.setAcl);
  const names = collectionNames(docs, collections);
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  const [memberQuery, setMemberQuery] = useState("");
  const members = users.filter((u) =>
    `${u.name} ${u.email} ${u.dept} ${u.roleLabel}`
      .toLowerCase()
      .includes(memberQuery.trim().toLowerCase()),
  );
  const icon = (name: string) => (
    <span aria-hidden="true" className={`permissions-icon permissions-icon-${name}`} />
  );

  function toggle(collection: string, role: AccessRole) {
    const current = acl[collection] ?? [];
    const next = current.includes(role)
      ? current.filter((item) => item !== role)
      : [...current, role];
    setAcl(collection, next);
  }

  return (
    <div className="permissions-page">
      <div className="head-row">
        <div>
          <h1 className="page-h">权限设置</h1>
          <p className="page-sub">基于 RBAC 的知识库访问控制与安全防护</p>
        </div>
      </div>
      <section className="card permissions-roles">
        <div className="permissions-toolbar">
          <h2>{icon("roles")}角色管理</h2>
          <button type="button" className="btn" onClick={() => setOpen(true)}>
            ＋ 新增角色
          </button>
        </div>
        <div className="permissions-role-grid">
          {CARDS.map((card, i) => (
            <article key={card.role} className="permissions-role-card">
              <h3>
                {card.role}
                {icon(["shield", "crown", "pen", "book", "user"][i])}
              </h3>
              <p className="mt-2 text-xs leading-5 text-[var(--m-sub)]">{card.desc}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="card permissions-members">
        <div className="permissions-toolbar">
          <h2>{icon("members")}用户 / 部门列表</h2>
          <div className="permissions-member-actions">
            <input
              className="field"
              aria-label="搜索用户或部门"
              placeholder="搜索用户或部门..."
              value={memberQuery}
              onChange={(e) => setMemberQuery(e.target.value)}
            />
            <button
              type="button"
              className="btn"
              disabled
              title="成员授权需要正式角色与成员范围映射，尚未接入"
            >
              ＋ 添加用户
            </button>
          </div>
        </div>
        <div className="permissions-table-scroll">
          <table className="table">
            <thead>
              <tr>
                <th>用户名</th>
                <th>部门</th>
                <th>角色</th>
                <th>知识库范围</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {members.map((user) => (
                <tr key={user.id}>
                  <td>
                    {user.name}
                    <small>{user.email}</small>
                  </td>
                  <td>{user.dept}</td>
                  <td>{user.roleLabel}</td>
                  <td>
                    <span className="note">未建立成员级范围映射</span>
                  </td>
                  <td>
                    <button
                      type="button"
                      className="icon-btn"
                      disabled
                      aria-label={`编辑 ${user.name}`}
                      title="尚未接入成员授权服务"
                    >
                      {icon("edit")}
                    </button>
                    <button
                      type="button"
                      className="icon-btn"
                      disabled
                      aria-label={`删除 ${user.name}`}
                      title="尚未接入成员授权服务"
                    >
                      {icon("trash")}
                    </button>
                  </td>
                </tr>
              ))}
              {!members.length ? (
                <tr>
                  <td colSpan={5}>没有匹配的用户或部门</td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card permissions-matrix">
        <div className="permissions-toolbar">
          <h2>{icon("matrix")}知识库权限矩阵</h2>
          <span className="note">演示 ACL 即时保存</span>
        </div>
        <table className="table">
          <thead>
            <tr>
              <th>知识库</th>
              {ACCESS_ROLES.map((role) => (
                <th key={role}>{role}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {names.map((name) => (
              <tr key={name}>
                <td className="font-medium">{name}</td>
                {ACCESS_ROLES.map((role) => (
                  <td key={role}>
                    <input
                      type="checkbox"
                      aria-label={`${name} ${role}`}
                      checked={(acl[name] ?? []).includes(role)}
                      onChange={() => toggle(name, role)}
                    />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="card permissions-policies">
        <div className="permissions-toolbar">
          <h2>{icon("withdraw")}权限动态回收</h2>
          <span className="note">原型策略示意 · 未接入 HR / 项目服务</span>
        </div>
        <div className="permissions-policy-grid">
          {[
            ["离职自动回收", "HR 系统同步离职状态后，24 小时内回收全部知识库访问权限。"],
            ["调岗自动回收", "部门变更触发角色重算，旧知识库权限降级或移除。"],
            ["项目结项回收", "项目知识库归档后，相关成员自动转为只读或取消访问。"],
          ].map(([title, text], i) => (
            <article key={title}>
              {icon(`withdraw-${i}`)}
              <h3>{title}</h3>
              <p>{text}</p>
            </article>
          ))}
        </div>
      </section>
      <section className="card permissions-policies">
        <div className="permissions-toolbar">
          <h2>{icon("security")}安全防护</h2>
          <span className="note">设计说明，以下防护未接入服务，不代表已启用</span>
        </div>
        <h3 className="permissions-policy-sub">数据安全</h3>
        <div className="permissions-policy-grid permissions-data-policies">
          {[
            ["加密存储", "静态文件与向量数据均经 AES-256 加密，密钥托管于 KMS。"],
            ["敏感词扫描", "上传与检索结果均经敏感信息识别与脱敏处理。"],
            ["多租户隔离", "租户级数据沙箱，禁止跨租户检索与访问。"],
            ["向量库隔离", "按知识库与租户隔离向量索引，防止嵌入泄露。"],
          ].map(([title, text], i) => (
            <article key={title}>
              {icon(`security-${i}`)}
              <h3>{title}</h3>
              <p>{text}</p>
            </article>
          ))}
        </div>
        <h3 className="permissions-policy-sub">交互安全</h3>
        <div className="permissions-policy-grid">
          {[
            ["注入防御", "输入过滤、Prompt 边界与参数化调用，防御提示注入与越狱攻击。"],
            ["输出合规审查", "对模型输出进行合规扫描，拦截隐私、违规与偏见内容。"],
            ["严格拒识", "越权与不确定请求明确拒绝，不编造、不泄露未授权知识。"],
          ].map(([title, text], i) => (
            <article key={title}>
              {icon(`interaction-${i}`)}
              <h3>{title}</h3>
              <p>{text}</p>
            </article>
          ))}
        </div>
      </section>
      <p className="note permissions-boundary">
        角色卡为原型概念，不映射为新授权。下方矩阵沿用既有五种演示角色；空 ACL
        表示不额外限制。成员范围、动态角色与服务端鉴权未接入。
      </p>
      <Dialog.Root open={open} onOpenChange={setOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="permissions-backdrop" />
          <Dialog.Content
            className="permissions-dialog"
            onCloseAutoFocus={(e) => {
              e.preventDefault();
              document.querySelector<HTMLButtonElement>(".permissions-roles .btn")?.focus();
            }}
          >
            <Dialog.Title>新增角色</Dialog.Title>
            <Dialog.Description>
              当前权限模型固定为五种演示角色。自定义角色尚未接入，不会创建新权限或修改鉴权。
            </Dialog.Description>
            <Dialog.Close
              className="btn"
              onClick={() => setNote("未创建角色。请使用现有演示角色；正式角色映射待确认。")}
            >
              知道了
            </Dialog.Close>
            <Dialog.Close className="btn ghost">取消</Dialog.Close>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
      {note ? <p className="note mt-3">{note}</p> : null}
    </div>
  );
}
