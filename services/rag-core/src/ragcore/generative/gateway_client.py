"""内网模型网关客户端（M5 单遍 QA 生成腿，ADR-0002）。

规则（docs/architecture/internal-chat-model-catalog.md）：
- 模型可用 = 服务端允许列表（env IKB_CHAT_MODELS）∩ 网关 GET /models 声明存在；
- rag-core 在发起生成前对 model_id 复验（不信任请求方声明）；
- 网关失败或交集为空 → GENERATOR_UNAVAILABLE（fail-closed，不伪造）；
- API Key 只经服务端环境注入（INTERNAL_LLM_API_KEY，无 VITE_ 前缀、不入 Git/日志）。

transport 注入：默认 urllib 实现；测试注入 fake transport 覆盖正/负例，不触网。

EmbeddingClient（dense 腿用）：同 ADR-0002 语义，独立允许列表 env IKB_EMBED_MODELS，
端点 POST {base}/embeddings（OpenAI 兼容）；向量仅作检索输入，语义增益以评测口径说话。

RerankClient（QA 证据重排腿，§14.2 红蓝方案 env opt-in）：独立允许列表 env
IKB_RERANK_MODELS，端点 POST {base}/rerank（jina 风格 results[index,score]）；
重排只调整"已召进候选池"证据的顺序，不扩大受权范围（受权过滤先于重排）。
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Callable, Optional

BASE_URL_ENV = "IKB_MODEL_BASE_URL"
API_KEY_ENV = "INTERNAL_LLM_API_KEY"
ALLOWLIST_ENV = "IKB_CHAT_MODELS"
EMBED_ALLOWLIST_ENV = "IKB_EMBED_MODELS"
RERANK_ALLOWLIST_ENV = "IKB_RERANK_MODELS"
CHAT_EXTRA_ENV = "IKB_CHAT_EXTRA_PARAMS"
DEFAULT_TIMEOUT_S = 60

Transport = Callable[[str, str, dict[str, str], bytes, int], dict[str, Any]]


class GatewayUnavailable(Exception):
    """网关不可达 / 4xx5xx / 配置缺失——统一按 fail-closed 处理。"""


def _default_transport(method: str, url: str, headers: dict[str, str],
                       body: bytes, timeout: int) -> dict[str, Any]:
    req = urllib.request.Request(url, data=body if body else None,
                                 headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # 网关有应答但拒绝（如 401=缺/错密钥）：与"网络不可达"区分，如实带状态码
        raise GatewayUnavailable(f"gateway HTTP {exc.code} ({exc.reason})") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise GatewayUnavailable(f"gateway transport failed: {type(exc).__name__}") from exc


class GatewayClient:
    """OpenAI 兼容 chat/completions 客户端（内网网关）。"""

    def __init__(self, transport: Optional[Transport] = None,
                 timeout_s: int = DEFAULT_TIMEOUT_S) -> None:
        self._transport = transport or _default_transport
        self._timeout = timeout_s

    # ---- 配置解析（fail-closed：缺任一项即不可用） ------------------------
    def config(self) -> dict[str, str]:
        base = os.environ.get(BASE_URL_ENV, "").rstrip("/")
        key = os.environ.get(API_KEY_ENV, "")
        allow = [m.strip() for m in os.environ.get(ALLOWLIST_ENV, "").split(",") if m.strip()]
        return {"base_url": base, "api_key": key, "allowlist": "|".join(allow)}

    def resolve_model(self, requested: Optional[str], transport: Optional[Transport] = None) -> str:
        """requested 必须落在 允许列表 ∩ 网关在线列表 内；缺省时**按 IKB_CHAT_MODELS 配置顺序**
        取首个在线模型（显式配置语义，2026-11-27 用户决断②：弃用字典序隐式默认）。
        失败/空交集如实不可用。"""
        cfg = self.config()
        if not cfg["base_url"] or not cfg["api_key"] or not cfg["allowlist"]:
            raise GatewayUnavailable("generator config missing (base_url/api_key/allowlist)")
        allow = set(cfg["allowlist"].split("|"))
        if requested and requested not in allow:
            raise GatewayUnavailable("requested model not in server allowlist")
        online = self._list_models()
        if requested and requested not in online:
            raise GatewayUnavailable("requested model not currently online at gateway")
        if requested:
            return requested
        for m in cfg["allowlist"].split("|"):
            if m in online:
                return m
        raise GatewayUnavailable("allowlist ∩ gateway models is empty")

    def _list_models(self) -> set[str]:
        cfg = self.config()
        data = self._fetch(f"{cfg['base_url']}/models", cfg["api_key"], None)
        try:
            return {m["id"] for m in data["data"]}
        except (KeyError, TypeError) as exc:
            raise GatewayUnavailable("gateway /models payload malformed") from exc

    def _fetch(self, url: str, api_key: str, body: Optional[dict]) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {api_key}"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        try:
            return self._transport("GET" if body is None else "POST", url, headers,
                                   json.dumps(body).encode("utf-8") if body else b"",
                                   self._timeout)
        except GatewayUnavailable:
            raise
        except Exception as exc:  # noqa: BLE001 — 注入/默认 transport 的任意异常统一 fail-closed
            raise GatewayUnavailable(f"gateway transport failed: {type(exc).__name__}") from exc

    # ---- 生成 -------------------------------------------------------------
    def chat(self, model_id: str, system_prompt: str, user_prompt: str,
             max_tokens: int = 1024, temperature: float = 0.2) -> str:
        """单遍生成；传输/协议失败一律 GatewayUnavailable（app 层映射 503）。

        生成超参可由服务端 env 注入（IKB_CHAT_EXTRA_PARAMS，JSON 对象，逐键合并进
        请求体顶层，如关闭思考或调整 max_tokens）；解析/类型非法时如实拒绝注入
        （fail-closed），继续用默认参数可见值不入 Git。
        """
        cfg = self.config()
        if not cfg["base_url"] or not cfg["api_key"]:
            raise GatewayUnavailable("generator config missing")
        body = {
            "model": model_id,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        raw_extra = os.environ.get(CHAT_EXTRA_ENV, "").strip()
        if raw_extra:
            try:
                extra = json.loads(raw_extra)
                if not isinstance(extra, dict) or not all(isinstance(k, str) for k in extra):
                    raise ValueError("must be a JSON object with string keys")
            except ValueError as exc:
                raise GatewayUnavailable(
                    f"{CHAT_EXTRA_ENV} 非法（{exc}）；fail-closed 拒绝注入") from exc
            body.update(extra)
        data = self._fetch(f"{cfg['base_url']}/chat/completions", cfg["api_key"], body)
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise GatewayUnavailable("gateway chat payload malformed") from exc


class EmbeddingClient:
    """OpenAI 兼容 /embeddings 客户端（内网网关，dense 腿用）。

    语义与 ADR-0002 生成腿一致：**独立允许列表**（env IKB_EMBED_MODELS）∩ 网关在线列表、
    发起前服务端复验 model_id、传输/协议失败统一 fail-closed、密钥只经 env。
    """

    def __init__(self, transport: Optional[Transport] = None,
                 timeout_s: int = DEFAULT_TIMEOUT_S) -> None:
        self._gw = GatewayClient(transport=transport, timeout_s=timeout_s)

    def config(self) -> dict[str, str]:
        cfg = self._gw.config()
        cfg["allowlist"] = "|".join(
            m.strip() for m in os.environ.get(EMBED_ALLOWLIST_ENV, "").split(",") if m.strip())
        return cfg

    def resolve_model(self, requested: Optional[str] = None) -> str:
        """requested 必须落在 允许列表（IKB_EMBED_MODELS 配置顺序）∩ 网关在线列表 内；
        缺省时按配置顺序取首个在线模型（与 chat 侧同语义）。失败/空交集如实不可用。"""
        cfg = self.config()
        if not cfg["base_url"] or not cfg["api_key"] or not cfg["allowlist"]:
            raise GatewayUnavailable("embedding config missing (base_url/api_key/embed-allowlist)")
        allow = set(cfg["allowlist"].split("|"))
        if requested and requested not in allow:
            raise GatewayUnavailable("requested embed model not in server allowlist")
        online = self._gw._list_models()
        if requested and requested not in online:
            raise GatewayUnavailable("requested embed model not currently online at gateway")
        if requested:
            return requested
        for m in cfg["allowlist"].split("|"):
            if m in online:
                return m
        raise GatewayUnavailable("embed allowlist ∩ gateway models is empty")

    def embed(self, texts: list[str], model_id: str,
              batch_size: int = 64) -> list[list[float]]:
        """批量向量化。要求：返回按 index 有序、数量与请求一致、全批维度一致；否则 fail-closed。

        model_id 必须先经 resolve_model（复验允许列表归属，不信任调用方）。
        """
        cfg = self.config()
        if not cfg["base_url"] or not cfg["api_key"]:
            raise GatewayUnavailable("embedding config missing")
        if not cfg["allowlist"] or model_id not in set(cfg["allowlist"].split("|")):
            raise GatewayUnavailable("embed model not in server allowlist")
        if not texts:
            raise GatewayUnavailable("embed: empty input")
        vectors: list[list[float]] = []
        step = max(1, batch_size)
        for start in range(0, len(texts), step):
            batch = texts[start:start + step]
            data = self._gw._fetch(f"{cfg['base_url']}/embeddings", cfg["api_key"],
                                   {"model": model_id, "input": batch})
            try:
                items = data["data"]
                if not isinstance(items, list) or len(items) != len(batch):
                    raise ValueError("embedding count mismatch")
                ordered = sorted(items, key=lambda d: int(d["index"]))
                if [int(d["index"]) for d in ordered] != list(range(len(batch))):
                    raise ValueError("embedding index mismatch")
                vecs = [[float(x) for x in it["embedding"]] for it in ordered]
            except (KeyError, ValueError, TypeError) as exc:
                raise GatewayUnavailable("gateway embeddings payload malformed") from exc
            dim = len(vecs[0])
            if dim == 0 or any(len(v) != dim for v in vecs[1:]):
                raise GatewayUnavailable("embedding dim inconsistent/zero")
            vectors.extend(vecs)
        return vectors


class RerankClient:
    """网关 /rerank 客户端（QA 证据重排腿，jina 风格 results[index,score]）。

    语义与 EmbeddingClient 一致：独立允许列表（env IKB_RERANK_MODELS 配置序）∩ 网关在线
    列表、发起前服务端复验 model_id、传输/协议失败统一 fail-closed、密钥只经 env。

    请求契约 = POST {base}/rerank，body {"model", "query", "documents": [text...],
    "top_n": len(documents)}；响应 {"results": [{"index": 池内下标, "relevance_score": 分数}]}。
    docs 顺序协议（M6d 评测同版）：本端按请求顺序分批，响应 index 合并回批次前缀定位原文位置，
    结果数量/序一致性校验 fail-closed。
    """

    def __init__(self, transport: Optional[Transport] = None,
                 timeout_s: int = DEFAULT_TIMEOUT_S, batch_size: int = 64) -> None:
        self._gw = GatewayClient(transport=transport, timeout_s=timeout_s)
        self._batch = max(1, batch_size)

    def config(self) -> dict[str, str]:
        cfg = self._gw.config()
        cfg["allowlist"] = "|".join(
            m.strip() for m in os.environ.get(RERANK_ALLOWLIST_ENV, "").split(",") if m.strip())
        return cfg

    def resolve_model(self, requested: Optional[str] = None) -> str:
        """requested 必须落在 允许列表（IKB_RERANK_MODELS 配置顺序）∩ 网关在线列表 内；
        缺省时按配置顺序取首个在线模型（与 chat/embed 侧同语义）。失败/空交集如实不可用。"""
        cfg = self.config()
        if not cfg["base_url"] or not cfg["api_key"] or not cfg["allowlist"]:
            raise GatewayUnavailable("rerank config missing (base_url/api_key/rerank-allowlist)")
        allow = set(cfg["allowlist"].split("|"))
        if requested and requested not in allow:
            raise GatewayUnavailable("requested rerank model not in server allowlist")
        online = self._gw._list_models()
        if requested and requested not in online:
            raise GatewayUnavailable("requested rerank model not currently online at gateway")
        if requested:
            return requested
        for m in cfg["allowlist"].split("|"):
            if m in online:
                return m
        raise GatewayUnavailable("rerank allowlist ∩ gateway models is empty")

    def rerank(self, query: str, documents: list[str], model_id: str) -> list[tuple[int, float]]:
        """重排候选文本，返回 [(池内下标, relevance_score)] 按 score 降序。

        model_id 必须先经 resolve_model（复验允许列表归属，不信任调用方）；
        数量不齐 / index 越界 / score 非有限浮点 → GatewayUnavailable（fail-closed）。
        """
        cfg = self.config()
        if not cfg["base_url"] or not cfg["api_key"]:
            raise GatewayUnavailable("rerank config missing")
        if not cfg["allowlist"] or model_id not in set(cfg["allowlist"].split("|")):
            raise GatewayUnavailable("rerank model not in server allowlist")
        if not query or not documents:
            raise GatewayUnavailable("rerank: empty query or candidates")
        scored: list[tuple[int, float]] = []
        for start in range(0, len(documents), self._batch):
            batch = documents[start:start + self._batch]
            data = self._gw._fetch(f"{cfg['base_url']}/rerank", cfg["api_key"],
                                   {"model": model_id, "query": query, "documents": batch,
                                    "top_n": len(batch)})
            try:
                results = data["results"]
                if not isinstance(results, list) or len(results) != len(batch):
                    raise ValueError("rerank result count mismatch")
                for r in results:
                    idx = int(r["index"]) + start
                    if not (0 <= idx < len(documents)):
                        raise ValueError("rerank index out of range")
                    val = float(r["relevance_score"])
                    if val != val or val in (float("inf"), float("-inf")):
                        raise ValueError("rerank score not finite")
                    scored.append((idx, val))
            except (KeyError, ValueError, TypeError) as exc:
                raise GatewayUnavailable(f"gateway rerank payload malformed: {exc}") from exc
        if len(scored) != len(documents):
            raise GatewayUnavailable("gateway rerank result count mismatch")
        scored.sort(key=lambda t: -t[1])
        return scored


# ---- 提示词模板（生成侧红线：只依据检索证据作答，无证据即拒答） -----------
QA_SYSTEM_PROMPT = (
    "你是企业知识库问答助手。只依据用户提供的【检索证据】回答问题；"
    "证据不足或彼此矛盾时明确说明无法确认，不得使用证据之外的知识编造。"
    "回答使用简体中文，正文中以【eN】标注所引用证据的编号。"
    "直接输出最终答案正文：不要输出思考过程、草稿、英文推理或对证据清单的复述，"
    "正文中不得出现 doc/chunk 等内部标识符；回答的第一个字就是答案内容本身。"
)


def build_evidence_prompt(query: str, evidence: list[dict[str, Any]]) -> str:
    """evidence: [{evidence_no, chunk_id, document_id, heading_path, text}]（text 截断 800 字）。"""
    lines = [f"【检索证据】共 {len(evidence)} 条："]
    for e in evidence:
        head = e.get("heading_path") or ""
        lines.append(
            f"[{e['evidence_no']}] (doc={e['document_id']}, chunk={e['chunk_id']}"
            + (f", section={head}" if head else "") + ")\n"
            + str(e["text"])[:800]
        )
    lines.append(f"【问题】{query}")
    return "\n\n".join(lines)
