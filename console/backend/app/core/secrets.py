"""敏感值（provider.apikey）对称加密工具。

使用 Fernet（基于 jwt_secret_key 派生）做 AES-128-CBC + HMAC-SHA256 对称加密。
加密后的值以 ``ENC$`` 开头；读回时无前缀视为明文（兼容历史数据）。
密钥派生：``jwt_secret_key`` → SHA-256 → base64url → Fernet key。
"""

from __future__ import annotations

import base64
import hashlib
import os
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import String
from sqlalchemy.types import TypeDecorator

ENC_PREFIX = "ENC$"


def _derive_key(secret: str) -> bytes:
    digest = hashlib.sha256(secret.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


@lru_cache(maxsize=1)
def _fernet() -> Fernet | None:
    try:
        from app.config import auth as auth_cfg
        secret = auth_cfg.jwt_secret_key
    except Exception:
        secret = ""
    if not secret:
        secret = os.environ.get("JWT_SECRET_KEY", "")
    if not secret:
        return None
    return Fernet(_derive_key(secret))


def encrypt_value(plaintext: str | None) -> str | None:
    if plaintext is None:
        return None
    if plaintext.startswith(ENC_PREFIX):
        return plaintext
    f = _fernet()
    if f is None:
        return plaintext
    token = f.encrypt(plaintext.encode("utf-8"))
    return ENC_PREFIX + token.decode("ascii")


def decrypt_value(ciphertext: str | None) -> str | None:
    if ciphertext is None:
        return None
    if not ciphertext.startswith(ENC_PREFIX):
        return ciphertext
    f = _fernet()
    if f is None:
        return ciphertext
    try:
        token = ciphertext[len(ENC_PREFIX):].encode("ascii")
        return f.decrypt(token).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError, ValueError):
        return ciphertext


class EncryptedString(TypeDecorator):
    """SQLAlchemy TypeDecorator：写入时自动加密，读取时自动解密。历史明文数据自动兼容。"""

    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return encrypt_value(value)

    def process_result_value(self, value, dialect):
        return decrypt_value(value)