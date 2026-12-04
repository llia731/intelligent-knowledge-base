"""诊断脚本：逐个 API 负例打印真实响应（结果写 JSON 文件，避开控制台编码）。"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ.setdefault("RAG_CORE_INTERNAL_TOKEN", "dev-caller-token")
os.environ.setdefault("RAG_CORE_HMAC_SECRET", "dev-hmac-secret")

from fastapi.testclient import TestClient  # noqa: E402

from ragcore.app.main import create_app  # noqa: E402
from ragcore.security.scope import sign_scope  # noqa: E402

TOKEN = "dev-caller-token"
SECRET = "dev-hmac-secret"

client = TestClient(create_app())


def scope(**o):
    base = {
        "kb_ids": ["kb_seed"],
        "max_sensitivity": "internal",
        "document_ids_excluded": [],
        "issued_by": "ikb-app",
        "issued_at": 1737800000,
        "expires_at": 9999999999,
    }
    base.update(o)
    return {**base, "signature": sign_scope(base, SECRET)}


out = {}
r = client.get("/v1/health", headers={"X-Internal-Auth": TOKEN})
out["health_no_token"] = {"status": client.get("/v1/health").status_code}
out["health"] = {"status": r.status_code, "body": r.json()}

r = client.post("/v1/retrieval/search", json={"query": "年假申请需要提前几天", "authorized_scope": scope()}, headers={"X-Internal-Auth": TOKEN})
out["search_bm25"] = {"status": r.status_code, "body": r.json()}

r = client.post("/v1/retrieval/search", json={"query": "知识分三级 密级", "authorized_scope": scope(max_sensitivity="internal"), "strategy": "bm25", "top_k": 20}, headers={"X-Internal-Auth": TOKEN})
out["search_restricted_filter"] = {"status": r.status_code, "body": r.json()}

req = {"query": "年假", "authorized_scope": scope(max_sensitivity="restricted")}
r = client.post("/v1/retrieval/search", json=req, headers={"X-Internal-Auth": TOKEN})
out["search_scope_restricted_ok"] = {"status": r.status_code, "body_first_hit": (r.json().get("hits") or [{}])[0].get("document_id")}

dest = Path(__file__).resolve().parents[1] / ".tmp-diag.json"
dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"written: {dest}")
