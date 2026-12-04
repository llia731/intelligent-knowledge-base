"""服务身份与 authorized_scope 验签（fail-closed）。"""

from __future__ import annotations

import pytest

from ragcore.security.scope import (
    ScopeRejected,
    sign_scope,
    verify_scope,
    verify_token,
)


def _scope(**overrides):
    base = {
        "kb_ids": ["kb_seed"],
        "max_sensitivity": "internal",
        "document_ids_excluded": [],
        "issued_by": "ikb-app",
        "issued_at": 1737800000,
        "expires_at": 9999999999,
    }
    base.update(overrides)
    return base


def test_token_fail_closed() -> None:
    with pytest.raises(ScopeRejected):
        verify_token(None, None)
    with pytest.raises(ScopeRejected):
        verify_token("anything", None)  # 服务端未配置 → 一律拒绝
    with pytest.raises(ScopeRejected):
        verify_token("wrong", "right")


def test_scope_roundtrip() -> None:
    scope = _scope()
    signature = sign_scope(scope, "secret")
    verify_scope({**scope, "signature": signature}, "secret")


def test_tampered_scope_rejected() -> None:
    scope = _scope()
    signature = sign_scope(scope, "secret")
    tampered = {**scope, "signature": signature, "max_sensitivity": "restricted"}
    with pytest.raises(ScopeRejected):
        verify_scope(tampered, "secret")


def test_expired_scope_rejected() -> None:
    scope = _scope(expires_at=1)
    signature = sign_scope(scope, "secret")
    with pytest.raises(ScopeRejected) as exc:
        verify_scope({**scope, "signature": signature}, "secret", now_s=2)
    assert "已过期" in exc.value.message


def test_unconfigured_secret_rejects_everything() -> None:
    scope = _scope()
    signature = sign_scope(scope, "secret")
    with pytest.raises(ScopeRejected):
        verify_scope({**scope, "signature": signature}, None)


def test_unknown_sensitivity_rejected() -> None:
    scope = _scope(max_sensitivity="publicx")
    signature = sign_scope(scope, "secret")
    with pytest.raises(ScopeRejected):
        verify_scope({**scope, "signature": signature}, "secret")
