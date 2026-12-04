-- rag-core M2 追加迁移：文档版本血缘 + 解析作业（契约 v0.2 §五 审核状态映射）
-- 边界：仅新增表，不修改/清空既有 ikb_* 表（前期 v0 装载链保持幂等不变）。
-- 审核红线：采集≠审核通过。所有经采集入口入库的版本一律 pending_review；
-- 仅本产品审核流程产出 approved 的版本可进入 authorized_scope 可检索范围。
-- 服务器端应把该约束下推各检索后端（fail-closed：不允许静默降级为无过滤）。

CREATE TABLE IF NOT EXISTS ikb_document_version (
  version_id    TEXT PRIMARY KEY,
  doc_id        TEXT NOT NULL REFERENCES ikb_document(doc_id),
  ordinal       INTEGER NOT NULL,
  src_md5       TEXT NOT NULL DEFAULT '',
  mgmt_dataset_id TEXT,          -- 管理端叶子 dataset（空=非采集入口）
  mgmt_doc_id   TEXT,            -- 管理端文档记录 ID
  mgmt_url      TEXT,            -- 管理端 sourceFileUrl（原文件相对路径）
  audit_status  TEXT NOT NULL DEFAULT 'pending_review'
                CHECK (audit_status IN ('pending_review','approved','rejected','source_unavailable')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (doc_id, src_md5)
);
CREATE INDEX IF NOT EXISTS ikb_document_version_doc_idx ON ikb_document_version(doc_id);

-- 解析作业：MinerU（或其它解析器，均需带 parse_version，保证可重放/可重建索引）
-- MinerU 不可达 → status='parser_unavailable' 并如实标注，禁止用简易抽取伪造解析产物。
CREATE TABLE IF NOT EXISTS ikb_parse_job (
  job_id        TEXT PRIMARY KEY,
  version_id    TEXT NOT NULL REFERENCES ikb_document_version(version_id),
  parser        TEXT NOT NULL,
  parse_version TEXT,
  status        TEXT NOT NULL
                CHECK (status IN ('queued','running','done','failed','parser_unavailable')),
  error         TEXT,
  artifact_json_sha256 TEXT,
  started_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  finished_at   TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ikb_parse_job_version_idx ON ikb_parse_job(version_id);

-- 审核状态变更日志（撤权/改审留痕；供 M5 证据链引用）
CREATE TABLE IF NOT EXISTS ikb_audit_log (
  id            BIGSERIAL PRIMARY KEY,
  ts            TIMESTAMPTZ NOT NULL DEFAULT now(),
  actor         TEXT NOT NULL,
  action        TEXT NOT NULL,   -- e.g. version_collected / audit_status_changed / scope_revoked
  subject       TEXT NOT NULL,
  detail        JSONB NOT NULL DEFAULT '{}'::jsonb
);
