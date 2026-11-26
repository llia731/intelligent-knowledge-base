# -*- coding: utf-8 -*-
"""文档源管理端采集客户端（rag-core M1 语料采集专用）。

只读能力：登录（blockPuzzle 滑块自动验证）、公共知识库树、文档分页/统计、原文件下载。
**不提供** upload / parse / enabled / delete 等写操作。

凭据从环境变量读取（不进 Git、不进日志）：
    PIG_BASE_URL    管理端地址
    PIG_USERNAME    用户名（默认 admin）
    PIG_PASSWORD    登录密码

隐私边界（采集器调用方须遵守）：records 里的 phone/email/姓名/username 等字段
出现在本模块所有对外输出（meta/日志）之前都会被 scrub_pii 掩码。
"""
from __future__ import annotations

import base64
import io
import os
import urllib.parse
import uuid

import numpy as np
import requests
from Crypto.Cipher import AES
from PIL import Image

DEFAULT_BASE = "http://bimgis-traffic-code-ui.traffic-code-prod.192.168.240.55.sslip.io"
PW_AES_KEY = b"pigxpigxpigxpigx"            # 前端登录加密 key（公开契约，见管理端 JS）
CAPTCHA_FALLBACK_KEY = b"XwKsGlMcdPMEhR1B"  # aj-captcha 默认 key（secretKey 为空时使用）
OAUTH_CLIENT = "Basic " + base64.b64encode(b"pig:Schd@pig@666").decode()
_LOGIN_TOKEN_OK_CODES = (0, "0")
_PII_PHONE = __import__("re").compile(r"1[3-9]\d{9}")

PII_KEYS = frozenset({"phone", "email", "sysUsername", "username", "nickName", "realName", "userId", "ragFlowUserId"})


def strip_pii(obj):
    """递归掩码 PII 字段与 11 位手机号形态的字符串，供采集产物/日志使用。"""
    if isinstance(obj, dict):
        return {k: ("***" if k in PII_KEYS else strip_pii(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [strip_pii(x) for x in obj]
    if isinstance(obj, str) and _PII_PHONE.search(obj):
        return "***"
    return obj


def _aes_ecb_pkcs7_b64(data: bytes, key: bytes) -> str:
    n = 16 - len(data) % 16
    cipher = AES.new(key, AES.MODE_ECB)
    return base64.b64encode(cipher.encrypt(data + bytes([n]) * n)).decode()


def enc_login_password(plaintext: str) -> str:
    """密码 AES-128-CFB（key=iv=PW_AES_KEY），与前端一致；CryptoJS CFB-128 + NoPadding 等价。"""
    cipher = AES.new(PW_AES_KEY, AES.MODE_CFB, iv=PW_AES_KEY, segment_size=128)
    return base64.b64encode(cipher.encrypt(plaintext.encode("utf-8"))).decode()


def _pt_json(x: float) -> str:
    v = round(x, 6)
    sv = str(int(v)) if float(v).is_integer() else repr(v)
    return '{"x":%s,"y":5}' % sv


def solve_gap_x(png_b64: str) -> float:
    """在底图灰度上以列间梯度峰值定位拼图缺口左缘（块从 x=0 平移到位）。"""
    from PIL import Image
    img = Image.open(io.BytesIO(base64.b64decode(png_b64))).convert("L")
    a = np.asarray(img, dtype=np.float32)
    grads = [(float(np.abs(a[:, x] - a[:, x - 1]).mean()), x) for x in range(52, a.shape[1] - 5)]
    grads.sort(reverse=True)
    return float(max(grads[0][1], 52))


class PigAuthError(RuntimeError):
    pass


class PigClient:
    """单会话客户端；所有请求带 Bearer（登录前不带）。"""

    def __init__(self, base_url: str = "", timeout: int = 30):
        self.base = (base_url or os.environ.get("PIG_BASE_URL", DEFAULT_BASE)).rstrip("/")
        self.timeout = timeout
        self.username = os.environ.get("PIG_USERNAME", "admin")
        self.password = os.environ.get("PIG_PASSWORD", "")
        self.token: str | None = None
        self.s = requests.Session()
        self.s.headers["Enc-Flag"] = "false"

    # ---------- 认证 ----------
    def _captcha_verification(self) -> str:
        rep = self._request("GET", "/admin/code/create", params={"captchaType": "blockPuzzle"})
        data = rep.get("data") or {}
        vo = data.get("repData") or {}
        if data.get("repCode") != "0000" or not vo.get("token"):
            raise PigAuthError(f"captcha create 失败: {data.get('repMsg')}")
        secret = vo.get("secretKey")
        key = secret.encode("utf-8") if secret else CAPTCHA_FALLBACK_KEY
        token = vo["token"]
        gap_x = solve_gap_x(vo["originalImageBase64"])
        pt = _pt_json(gap_x)
        check = self._request("POST", "/admin/code/check", params={
            "captchaType": "blockPuzzle",
            "pointJson": _aes_ecb_pkcs7_b64(pt.encode("utf-8"), key),
            "token": token,
        })
        if (check.get("data") or {}).get("repCode") != "0000":
            raise PigAuthError(f"captcha check 失败 x={gap_x} resp={check.get('data')}")
        return _aes_ecb_pkcs7_b64(f"{token}---{pt}".encode("utf-8"), key)

    def login(self) -> "PigClient":
        """登录：验证码自动求解失败时重新生成并重试（最多 6 次）。"""
        if not self.password:
            raise PigAuthError("缺少环境变量 PIG_PASSWORD")
        last = None
        for attempt in range(6):
            try:
                r = self.s.post(
                    urllib.parse.urljoin(self.base, "/api/admin/oauth2/token"),
                    params={"username": self.username, "randomStr": "blockPuzzle",
                            "code": self._captcha_verification(),
                            "grant_type": "password", "scope": "server"},
                    data={"password": enc_login_password(self.password)},
                    headers={"Authorization": OAUTH_CLIENT,
                             "Content-Type": "application/x-www-form-urlencoded"},
                    timeout=self.timeout)
                j = r.json()
            except PigAuthError as e:
                last = str(e)
                continue
            if j.get("access_token"):
                self.token = j["access_token"]
                return self
            last = j
        raise PigAuthError(f"登录失败（6 次尝试）: {last}")

    # ---------- 只读业务接口 ----------
    def public_tree(self) -> list:
        """公共知识库树：节点含 datasetId（叶子）/ parentId / name / nodes。"""
        return self._get("/admin/knowledgeBase/public/getKnowledgeBaseTree").get("data") or []

    def document_paged(self, dataset_id: str, current: int = 1, size: int = 20,
                       state: str = "DONE") -> list:
        """文档分页（只读）。state 非 None 时过滤该解析状态（默认 DONE）。"""
        j = self._get("/admin/local/document/page",
                      params={"current": current, "size": size, "datasetId": dataset_id})
        data = j.get("data") or {}
        out = []
        for r in data.get("records") or []:
            rec = {
                "id": r.get("id"),
                "name": r.get("name"),
                "size": r.get("size"),
                "md5": r.get("sourceFileMd5"),
                "chunk_num": r.get("chunkNum"),
                "state": r.get("state"),
                "update_time": r.get("updateTime"),
                "dataset_id": r.get("datasetId"),
            }
            if state and rec["state"] != state:
                continue
            out.append(rec)
        return out

    def document_total(self, dataset_id: str) -> int:
        j = self._get("/admin/local/document/page",
                      params={"current": 1, "size": 1, "datasetId": dataset_id})
        return int((j.get("data") or {}).get("total") or 0)

    def document_detail(self, doc_id: str) -> dict:
        """仅返回采集相关字段（剔除 PII 解析日志等大/敏感字段）。"""
        j = self._get("/admin/local/document/queryOne", params={"id": doc_id})
        d = j.get("data") or {}
        info = d.get("ragFlowDocumentInfo") or {}
        return {
            "id": d.get("id"), "dataset_id": d.get("datasetId"),
            "name": d.get("name"), "size": d.get("size"),
            "document_id": d.get("documentId"), "chunk_num": d.get("chunkNum"),
            "state": d.get("state"), "run": info.get("run"),
            "token_count": info.get("tokenCount"),
            "chunk_method": info.get("chunkMethod"),
        }

    def download_document(self, dataset_id: str, doc_id: str) -> bytes:
        for attempt in (1, 2):  # 过期时自动续登重试一次
            r = self.s.get(
                urllib.parse.urljoin(self.base, "/api/admin/local/document/download"),
                # current/size 为该端点要求的分页参数
                params={"datasetId": dataset_id, "id": doc_id, "current": 1, "size": 20},
                headers={"Authorization": "Bearer " + (self.token or "")},
                timeout=self.timeout * 4,
            )
            if attempt == 1 and (self._miss_auth(r.content)):
                self.login()
                continue
            break
        r.raise_for_status()
        if not r.content[:8].startswith((b"%PDF", b"PK\x03\x04", b"\xd0\xcf\x11\xe0", b"{\\rtf")):
            raise PigAuthError(f"非预期文件头: {r.content[:8]!r}")
        return r.content

    @staticmethod
    def _miss_auth(body: bytes) -> bool:
        """响应体为 PIG 过期/未认证 JSON（而非文件字节）说明需续登。"""
        return body.startswith(b"{") and (b"\xe8\xbf\x87\xe6\x9c\x9f" in body[:300]  # 过期
                                          or b"authentication is required" in body[:300])

    # ---------- 基础方法 ----------
    def _get(self, path: str, params: dict | None = None) -> dict:
        j = self._request("GET", path, params=params)
        if self._is_expired(j):
            # token 过期：重登一次并重试（客户端无写操作，重试安全）
            self.login()
            j = self._request("GET", path, params=params)
        return j

    @staticmethod
    def _is_expired(j: dict) -> bool:
        """PIG 对过期凭证返回 HTTP 424 / code=1 "用户凭证已过期"。"""
        return j.get("code") == 1 and "过期" in str(j.get("msg") or "")

    def _request(self, method: str, path: str, params=None) -> dict:
        headers = {"Authorization": "Bearer " + self.token} if self.token else {}
        url = urllib.parse.urljoin(self.base, "/api" + path)
        r = self.s.request(method, url, params=params, headers=headers, timeout=self.timeout)
        try:
            return r.json()
        except ValueError:
            raise PigAuthError(f"非 JSON 响应[{r.status_code}] {r.text[:200]!r}")
