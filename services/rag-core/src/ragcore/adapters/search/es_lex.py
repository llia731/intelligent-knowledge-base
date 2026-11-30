"""ES 词法检索后端（v1 索引，运行态 ES-ik 腿）——纯 HTTP（urllib transport 注入），无驱动依赖。

诚实边界：
- M10 起 index_chunks/delete_document_version 为**真实实现**（bulk 写入 / delete_by_query）；
  写入文档形态与离线装载的 ikb_chunks_v1 一致（chunk_id/document_id/document_version_id/
  kb_id/sensitivity/ordinal/heading_path/text），_id=chunk_id 覆盖式写入 → 同文重commit幂等；
- bulk 带 refresh=wait_for：写入返回后检索立即可见（不依赖 ES 默认 1s 刷新周期，
  供端到端验收确定性）；delete 路径的可见性同理跟随 refresh 参数（本适配器不传）；
- ScopedFilters 沿用 M0 后置过滤语义（sensitivity_max post-filter + 取回余量）；
  tags 过滤与 inproc BM25 backend 同口径由上层语义约束；
- ES 不可达 / 响应 malformed / bulk 任一 item 失败 → RuntimeError，上层
  （RRF 融合）走 fail-safe 降级、写路径侧映射 503 事务性失败；不伪造命中。
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any, Callable, Optional

from ragcore.pipeline.chunker import CHUNK_VERSION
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

    # --- 写路径（M10 检索可见闭环）：bulk 写入 / 按文档版本删除（fail-closed） ---
    def index_chunks(self, chunks) -> int:  # noqa: ANN001 — 见 base.SearchBackend
        """Bulk 写入（_id=chunk_id 覆盖式 → 同文重复 commit 幂等替换）。

        任一 item 失败 / 响应 malformed / ES 不可达 → RuntimeError（上层事务性
        503 INGEST_INDEX_WRITE_FAILED：内存侧不登记、IndexRevision 不推进）。
        返回成功写入条数。
        """
        lines: list[str] = []
        for c in chunks:
            action = {"index": {"_id": c.chunk_id}}
            doc = {
                "chunk_id": c.chunk_id,
                "document_id": c.document_id,
                "document_version_id": c.document_version_id,
                "kb_id": c.kb_id,
                "sensitivity": c.sensitivity,
                "ordinal": c.ordinal,
                "heading_path": getattr(c, "heading_path", "") or "",
                "chunk_version": CHUNK_VERSION,  # 分块契约版本入索引（防漂移红线）
                "text": c.text,
            }
            lines.append(json.dumps(action, ensure_ascii=False))
            lines.append(json.dumps(doc, ensure_ascii=False))
        if not lines:
            return 0
        body = ("\n".join(lines) + "\n").encode("utf-8")
        data = self._transport(
            "POST", f"{self._es_url}/{self._index}/_bulk?refresh=wait_for",
            {"Content-Type": "application/x-ndjson"}, body, self._timeout)
        try:
            if bool(data.get("errors")):
                # 带上首个 item error（如 strict_dynamic_mapping_exception）便于 503 detail 直接定位：
                first = (data.get("items") or [{}])[0]
                raise RuntimeError(f"es bulk reported item errors: {first}")
            items = data.get("items") or []
            if len(items) != len(chunks):
                raise RuntimeError(f"es bulk items mismatch: {len(items)} != {len(chunks)}")
            bad = [
                it for it in items
                if not (isinstance(it, dict)
                        and isinstance((r := next(iter(it.values()), None)), dict)
                        and int(r.get("status", 0)) in (200, 201))
            ]
            if bad:
                raise RuntimeError(f"es bulk item failure: {bad[0]}")
        except (AttributeError, TypeError, ValueError) as exc:
            raise RuntimeError(f"es bulk payload malformed: {exc}") from exc
        return len(items)

    def delete_document_version(self, document_id: str, version_id: str) -> int:
        """delete_by_query（term 过滤，keyword/standard-analyzed 两类映射均命中）；返回删除数。"""
        body = {"query": {"bool": {"filter": [
            {"term": {"document_id": document_id}},
            {"term": {"document_version_id": version_id}},
        ]}}}
        data = self._transport(
            "POST", f"{self._es_url}/{self._index}/_delete_by_query",
            {"Content-Type": "application/json"},
            json.dumps(body, ensure_ascii=False).encode("utf-8"), self._timeout)
        try:
            return int(data["deleted"])
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError(f"es delete_by_query payload malformed: {exc}") from exc
