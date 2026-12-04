"""authorized_scope 验签与服务身份校验（v0.2 §2）。

fail-closed:
- RAG_CORE_INTERNAL_TOKEN 未配置 → 所有请求 401（无身份信任）。
- RAG_CORE_HMAC_SECRET 未配置 → 所有 scope 验签 401。
签名覆盖 scope 序列化（不含 signature 字段，键排序、紧凑分隔符、UTF-8）。
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Any, Mapping, Optional

from ragcore.protocols.models import SENSITIVITY_ORDER

INTERNAL_TOKEN_ENV = "RAG_CORE_INTERNAL_TOKEN"
HMAC_SECRET_ENV = "RAG_CORE_HMAC_SECRET"


class ScopeRejected(Exception):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


def _canonical_scope_bytes(scope: Mapping[str, Any]) -> bytes:
    body = {k: v for k, v in scope.items() if k != "signature"}
    return json.dumps(
        body, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")


def sign_scope(scope: Mapping[str, Any], secret: str) -> str:
    return hmac.new(
        secret.encode("utf-8"), _canonical_scope_bytes(scope), hashlib.sha256
    ).hexdigest()


def verify_token(header_value: Optional[str], expected_token: Optional[str]) -> None:
    """expected 为 None（未配置）时一律拒绝。"""
    if not expected_token or not header_value or not hmac.compare_digest(
        header_value, expected_token
    ):
        raise ScopeRejected("UNAUTHORIZED_SCOPE", "服务身份令牌缺失或不匹配")


def verify_scope(
    scope: Optional[Mapping[str, Any]],
    secret: Optional[str],
    now_s: Optional[int] = None,
) -> None:
    now = int(time.time() if now_s is None else now_s)
    if not secret:
        raise ScopeRejected("UNAUTHORIZED_SCOPE", "服务端未配置验签密钥，拒绝信任任何 scope")
    if not isinstance(scope, Mapping):
        raise ScopeRejected("UNAUTHORIZED_SCOPE", "authorized_scope 缺失")
    expected = scope.get("signature")
    if not isinstance(expected, str) or not expected:
        raise ScopeRejected("UNAUTHORIZED_SCOPE", "scope 缺少 signature")
    actual = sign_scope(scope, secret)
    if not hmac.compare_digest(actual, expected):
        raise ScopeRejected("UNAUTHORIZED_SCOPE", "scope 验签失败")
    expires_at = scope.get("expires_at")
    if not isinstance(expires_at, int):
        raise ScopeRejected("UNAUTHORIZED_SCOPE", "scope 缺少 expires_at")
    if now >= expires_at:
        raise ScopeRejected("UNAUTHORIZED_SCOPE", "scope 已过期")
    max_sens = scope.get("max_sensitivity")
    if max_sens is not None and max_sens not in SENSITIVITY_ORDER:
        raise ScopeRejected("UNAUTHORIZED_SCOPE", f"未知敏感级 {max_sens!r}")
