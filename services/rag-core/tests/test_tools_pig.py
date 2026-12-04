# -*- coding: utf-8 -*-
"""pig_client 采集工具纯函数单测（无网络、无凭据依赖）。"""
from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

from pig_client import (  # noqa: E402
    PII_KEYS,
    _pt_json,
    enc_login_password,
    solve_gap_x,
    strip_pii,
)
from sync_public_standards import leaves_with_dataset, safe_name  # noqa: E402


def test_pct_json_matches_js_number_format():
    # 整数 x 不带小数点；非整数保留浮点形态；y 固定为 5
    assert _pt_json(192.0) == '{"x":192,"y":5}'
    assert _pt_json(192.374) == '{"x":192.374,"y":5}'
    assert '"y":5' in _pt_json(0.000001)


def test_enc_login_password_deterministic_and_b64():
    a = enc_login_password("Schd@bim@322prod")
    b = enc_login_password("Schd@bim@322prod")
    assert a == b
    # AES-CFB（NoPadding）输出长度 == 明文长度
    import base64 as _b64
    assert len(_b64.b64decode(a)) == len("Schd@bim@322prod")


def test_solve_gap_x_handles_real_png():
    import base64
    import io

    from PIL import Image

    # 构造 300x40 灰度图，在 x=200 处放一道竖直暗缝
    img = Image.new("L", (300, 40), 128)
    px = img.load()
    for x in (198, 199, 200):
        for y in range(40):
            px[x, y] = 0
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    gap = solve_gap_x(base64.b64encode(buf.getvalue()).decode())
    assert 198 <= gap <= 202


def test_strip_pii_masks_keys_and_phone_strings():
    rec = {
        "id": "123",
        "phone": "18080994813",
        "email": "a@b.c",
        "sysUsername": "张三",
        "nested": {"username": "admin", "name": "规范A.pdf"},
        "msgs": ["联系 13800138000 处理", "ok"],
    }
    out = strip_pii(rec)
    assert out["id"] == "123"
    assert out["phone"] == "***"
    assert out["email"] == "***"
    assert out["sysUsername"] == "***"
    assert out["nested"]["username"] == "***"
    assert out["nested"]["name"] == "规范A.pdf"
    assert out["msgs"][0] == "***"
    assert out["msgs"][1] == "ok"
    assert "username" in PII_KEYS


def test_leaves_only_collect_dataset_nodes():
    tree = [{
        "id": "r", "name": "专业技术规范", "nodes": [
            {"id": "c1", "name": "分类", "nodes": [
                {"id": "l1", "name": "库A", "datasetId": "ds-a"},
                {"id": "l2", "name": "库B", "datasetId": "ds-b"},
            ]},
        ],
    }]
    acc: list = []
    for n in tree:
        leaves_with_dataset(n, acc)
    assert [a["dataset_id"] for a in acc] == ["ds-a", "ds-b"]
    assert all("datasetId" not in a or a.get("dataset_id") for a in acc)


def test_safe_name_sanitizes_and_prefixes_dataset():
    name = safe_name("d71d1efa17ba11f1b929c36d029bcdc1", "GB 50156/加油站(试行) 规范:2.pdf")
    assert name.startswith("d71d1efa17ba__")
    assert all(ch not in name for ch in '\\/:*?"<>|')
    assert "/" not in name.split("__", 1)[1]
