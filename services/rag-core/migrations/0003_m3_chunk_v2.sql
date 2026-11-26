-- rag-core M3 追加迁移：v2 结构感知分块的存储层（只新增，不动 v0/0002 既有对象）
-- chunk_version=para-280-40-v2-struct：标题路径注入 chunk 文本 + heading_path 血统列。
CREATE TABLE IF NOT EXISTS ikb_chunk_v2 (
  chunk_id      TEXT PRIMARY KEY,
  document_id   TEXT NOT NULL REFERENCES ikb_document(doc_id),
  document_version_id TEXT NOT NULL,
  kb_id         TEXT NOT NULL,
  sensitivity   TEXT NOT NULL,
  heading_path  TEXT NOT NULL DEFAULT '',
  ordinal       INTEGER NOT NULL,
  text          TEXT NOT NULL,
  text_sha256   TEXT NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ikb_chunk_v2_doc_idx ON ikb_chunk_v2(document_id);

-- 说明：pg_jieba 扩展在 152/ikb-pg 容器未安装（pg_extension 仅 plpgsql/vector），
-- 此前"PG 全文对照腿"从未建成（非静默失败——ikb_chunk 仅有 pkey/doc btree 索引）。
-- 诚实边界：词法对照腿 = 本地 inproc BM25（jieba）+ ES-IK；待 pg_jieba 可用后另行迁移补建。

-- IndexRevision（M4 融合检索开通前置：契约 v0.2 §3）
CREATE TABLE IF NOT EXISTS ikb_index_revision (
  revision_id   TEXT PRIMARY KEY,
  chunk_version TEXT NOT NULL,
  search_backend TEXT NOT NULL,          -- 如 es-ik-v2 / inproc-bm25 / rrf:inproc+es-ik-v2
  embedding_model TEXT NOT NULL DEFAULT 'none-lexical-only',  -- dense 未开通时如实标注
  embedding_dim  INTEGER,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  config_hash   TEXT NOT NULL,
  chunk_count   INTEGER NOT NULL
);
