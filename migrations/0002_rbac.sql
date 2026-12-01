-- 0002_rbac.sql — real role-based access control (owner-approved 2026-12-01:
-- first admin is anchored to the owner's own email; authorization granularity
-- is role -> knowledge base, decided at the same review).
--
-- Structure + role catalog only. The user anchor, kb registry rows and the
-- role grants are deployment-specific CONTROLLED initialization (driven by the
-- serving env's IKB_RAG_SCOPE_KB_IDS) — never invented inside this file.

create table if not exists ikb_role (
  "code" text primary key,
  "label" text not null
);

create table if not exists ikb_user_role (
  "userId" text not null references "user" ("id") on delete cascade,
  "roleCode" text not null references ikb_role ("code") on delete cascade,
  "grantedBy" text,
  "grantedAt" timestamptz not null default now(),
  primary key ("userId", "roleCode")
);

create table if not exists ikb_kb_registry (
  "kbId" text primary key,
  "title" text not null,
  "enabled" boolean not null default true,
  "registeredAt" timestamptz not null default now()
);

create table if not exists ikb_role_kb (
  "roleCode" text not null references ikb_role ("code") on delete cascade,
  "kbId" text not null references ikb_kb_registry ("kbId") on delete cascade,
  "grantedAt" timestamptz not null default now(),
  primary key ("roleCode", "kbId")
);

insert into ikb_role ("code", "label") values
  ('system_admin', '系统管理员'),
  ('content_reviewer', '内容审核员'),
  ('civilian_user', '普通用户')
on conflict ("code") do nothing;
