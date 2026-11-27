"""ES 词法检索后端（v1 索引，运行态 ES-ik 腿）——纯 HTTP（urllib transport 注入），无驱动依赖。

诚实边界：
- 索引装载/删除不在本适配器内（ES 索引由离线装载与 IndexRevision 管理），
  index_chunks/delete_document_version 如实抛 BackendUnsupported；
- ScopedFilters 沿用 M0 后置过滤语义（sensitivity_max post-filter + 取回余量）；
  tags 过滤与 inproc BM25 backend 同口径由上层语义约束；
- ES 不可达 / 响应 malformed → RuntimeError，上层（RRF 融合）走 fail-safe 降级、
  单腿调用侧映射 503；不伪造命中。
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any, Callable, Optional

from ragcore.adapters.search.base import BackendUnsupported
from ragcore.protocols.models import ScopedFilters, SENSITIVITY_ORDER

Transport = Callable[[str, str, dict[str, str], bytes, int], dict[str, Any]]


def _default_transport(method: str, url: str, headers: dict[str, str],
                       body: bytes, timeout: int) -> dict[str, Any]:
    req = urllib.request.Request(url, data=body if body else None,
                                 headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class ElasticLexBackend:
    """ikb_chunks_v1 形态索引（chunk_id/document_id/sensitivity/text keyword+text）。"""

    def __init__(self, es_url: str, index: str,
                 transport: Optional[Transport] = None,
                 timeout_s: int = 5, headroom: int = 16) -> None:
        self._es_url = es_url.rstrip("/")
        self._index = index
        self._transport = transport or _default_transport
        self._timeout = timeout_s
        self._headroom = max(0, headroom)

    def lexical_search(self, query: str, top_k: int, filters: ScopedFilters) -> list[tuple[str, float]]:
        body = {"size": top_k + self._headroom,
                "query": {"match": {"text": {"query": query}}}}
        data = self._transport("POST", f"{self._es_url}/{self._index}/_search",
                               {"Content-Type": "application/json"},
                               json.dumps(body).encode("utf-8"), self._timeout)
        try:
            hits = data["hits"]["hits"]
        except (KeyError, TypeError) as exc:
            raise RuntimeError(f"es search payload malformed: {exc}") from exc
        max_sens = filters.sensitivity_max
        out: list[tuple[str, float]] = []
        for h in hits:
            src = h.get("_source", {})
            cid = src.get("chunk_id")
            if not cid:
                cid = f"ck_{src.get('document_id')}:{src.get('ordinal', 0):03d}"
            if max_sens is not None and SENSITIVITY_ORDER.get(src.get("sensitivity", ""), 0) > \
                    SENSITIVITY_ORDER.get(max_sens, 0):
                continue
            out.append((cid, float(h.get("_score", 0.0))))
            if len(out) >= top_k:
                break
        return out

    def health(self) -> str:
        try:
            data = self._transport("GET", f"{self._es_url}/{self._index}/_count",
                                   {}, b"", self._timeout)
            return "up" if int(data.get("count", 0)) > 0 else "empty"
        except Exception:  # noqa: BLE001 — 健康检查失败即 down（如实）
            return "down"

    def describe(self) -> dict[str, object]:
        return {"type": "es-lexical", "url": self._es_url, "index": self._index}

    # --- 不支持的写路径（如实抛出） ---
    def index_chunks(self, chunks) -> int:  # noqa: ANN001
        raise BackendUnsupported("index_chunks")

    def delete_document_version(self, document_id: str, version_id: str) -> int:
        raise BackendUnsupported("delete_document_version")
