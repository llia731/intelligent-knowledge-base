"""进程内 BM25 后端（v1.0 §5 L0 基线）。

实现路线说明（2026-11-25 记录）：
- 计划的社区库 `bm25s` 因本机 shell 出网 TLS 被拦截（TCP 通、握手被重置）暂无法安装；
  M0 采用**仓内 Okapi BM25**（公式与变体在下方 docstring 写死，纯浮点确定运算），
  configuration_hash 里以 bm25_impl 显式登记。网络恢复后安装 bm25s 作为对照列，
  两实现排序一致才允许切换登记，否则视作"新变量新评测"。

打分公式（Okapi BM25，bm25s 变体）：
    idf(t)   = ln(1 + (N - df_t + 0.5) / (df_t + 0.5))
    score(Q,D) = Σ_t∈Q idf(t) · tf(t,D)·(k1+1) / (tf(t,D) + k1·(1 - b + b·|D|/avgdl))

- 分词：jieba（cut_for_search + 小写归一 + 停用词过滤 + 纯数字剔除），jieba 版本记入 config。
- 过滤语义：语料极小（演示限），检索取回全量后在适配器内过滤，
  客户端按 filter_pushdown="post_filter" 声明（不标称 native）。
- 索引更新：任何变更触发全量重建（演示语料规模下成本可忽略）。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import jieba

from ragcore.adapters.search.base import BackendUnsupported
from ragcore.protocols.models import ScopedFilters, SENSITIVITY_ORDER

# 从 chunk.ts 移植的最小中文停用词（记录在 config hash 中，增删属于变量切换）
STOPWORDS: frozenset[str] = frozenset(
    {"的", "了", "和", "是", "在", "有", "什么", "如何", "怎么", "可以", "我们", "这个", "是否", "一下", "请问"}
)

BM25_IMPL = "inproc-okapi-v1"


@dataclass(frozen=True)
class Bm25Config:
    k1: float = 1.5
    b: float = 0.75

    def describe(self) -> dict[str, object]:
        return {
            "bm25_impl": BM25_IMPL,
            "k1": self.k1,
            "b": self.b,
            "tokenizer": f"jieba+{jieba.__version__}",
            "stopwords": "chunk_ts_zh_v1",
        }


def tokenize(text: str) -> list[str]:
    """jieba 全模式 + 大小写归一 + 停用词过滤。返回全新列表，无共享状态。"""
    tokens: list[str] = []
    for raw in jieba.cut_for_search(text):
        token = raw.strip().lower()
        if not token or token in STOPWORDS:
            continue
        if token.isascii() and token.isdigit():
            continue  # 纯数字噪声 idf 过高，对中文制度语料弊大于利（记录为 M0 起参决策）
        tokens.append(token)
    return tokens


@dataclass
class _Entry:
    chunk_id: str
    document_id: str
    document_version_id: str
    kb_id: str
    sensitivity: str
    text: str
    tokens: list[str]


class _OkapiIndex:
    """确定性 BM25 倒排索引（词袋级，浮点仅依赖 finger order——按 chunk_id 字典序固定）。"""

    def __init__(self, entries: dict[str, _Entry], config: Bm25Config) -> None:
        self.order = sorted(entries)
        self.entries = entries
        self.k1 = config.k1
        self.b = config.b
        n_docs = len(self.order)
        df: dict[str, int] = {}
        doc_len: list[int] = []
        postings: dict[str, list[int]] = {}
        for idx, cid in enumerate(self.order):
            toks = entries[cid].tokens
            doc_len.append(len(toks))
            for tok in set(toks):
                df[tok] = df.get(tok, 0) + 1
                postings.setdefault(tok, []).append(idx)
        self.doc_len = doc_len
        self.avgdl = (sum(doc_len) / n_docs) if n_docs else 0.0
        self.idf = {
            tok: math.log(1.0 + (n_docs - cnt + 0.5) / (cnt + 0.5)) for tok, cnt in df.items()
        }
        self.postings = postings
        self.n_docs = n_docs

    def search(self, q_tokens: list[str], top_k: int) -> list[tuple[str, float]]:
        if not self.n_docs or not q_tokens:
            return []
        scores = [0.0] * self.n_docs
        for tok in q_tokens:
            docs = self.postings.get(tok)
            if not docs:
                continue
            idf = self.idf[tok]
            for idx in docs:
                tf = self.entries[self.order[idx]].tokens.count(tok)
                denom = tf + self.k1 * (1.0 - self.b + self.b * self.doc_len[idx] / max(self.avgdl, 1e-9))
                scores[idx] += idf * tf * (self.k1 + 1.0) / denom
        hits = [(cid, s) for cid, s in zip(self.order, scores) if s > 0.0]
        hits.sort(key=lambda t: (-t[1], t[0]))
        return hits[:top_k]


class InprocBM25Backend:
    def __init__(self, config: Bm25Config = Bm25Config()) -> None:
        self.config = config
        self._entries: dict[str, _Entry] = {}
        self._index: _OkapiIndex | None = None

    # --- SearchBackend ---
    def index_chunks(self, chunks) -> int:  # noqa: ANN001 — 见 base.SearchBackend
        changed = False
        for entry in chunks:
            old = self._entries.get(entry.chunk_id)
            if old is not None and old.text == entry.text:
                continue
            self._entries[entry.chunk_id] = _Entry(
                chunk_id=entry.chunk_id,
                document_id=entry.document_id,
                document_version_id=entry.document_version_id,
                kb_id=entry.kb_id,
                sensitivity=entry.sensitivity,
                text=entry.text,
                tokens=tokenize(entry.text),
            )
            changed = True
        if changed:
            self._rebuild()
        return len(self._entries)

    def delete_document_version(self, document_id: str, version_id: str) -> int:
        doomed = [
            cid
            for cid, e in self._entries.items()
            if e.document_id == document_id and e.document_version_id == version_id
        ]
        for cid in doomed:
            self._entries.pop(cid)
        if doomed:
            self._rebuild()
        return len(doomed)

    def lexical_search(self, query: str, top_k: int, filters: ScopedFilters) -> list[tuple[str, float]]:
        if self._index is None:
            return []
        q_tokens = tokenize(query)
        if not q_tokens:
            return []
        hits = self._index.search(q_tokens, self._index.n_docs)
        filtered: list[tuple[str, float]] = []
        for cid, score in hits:
            entry = self._entries[cid]
            max_sens = filters.sensitivity_max
            if max_sens and SENSITIVITY_ORDER.get(entry.sensitivity, 0) > SENSITIVITY_ORDER.get(max_sens, 0):
                continue
            filtered.append((cid, score))
        filtered.sort(key=lambda t: (-t[1], t[0]))
        return filtered[:top_k]

    def vector_search(self, query_vector, top_k):  # noqa: ANN001 — M0 不支持
        raise BackendUnsupported("vector_search")

    def health(self) -> str:
        return "up" if self._entries else "empty"

    # --- internals ---
    def _rebuild(self) -> None:
        self._index = _OkapiIndex(self._entries, self.config) if self._entries else None
