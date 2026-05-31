# -*- coding: utf-8 -*-
"""简单 token 鉴权 — 单用户模式"""

import hashlib
import os
import time

from logger import get_logger

log = get_logger()

DEFAULT_TOKEN_FILE = None  # 由调用方设置


def generate_token() -> str:
    """生成随机 token"""
    return hashlib.sha256(os.urandom(32)).hexdigest()[:32]


def create_auth_token(storage_dir) -> str:
    """创建并持久化 auth token"""
    import json
    token = generate_token()
    storage_dir.mkdir(parents=True, exist_ok=True)
    token_file = storage_dir / "auth.json"
    with open(token_file, "w", encoding="utf-8") as f:
        json.dump({"token": token, "created_at": time.time()}, f)
    return token


def load_auth_token(storage_dir) -> str:
    """加载已保存的 token，不存在或无效则创建"""
    import json
    token_file = storage_dir / "auth.json"
    if token_file.exists():
        try:
            with open(token_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            token = data.get("token", "")
            if token and len(token) >= 16:
                return token
            log.warning("已保存的 token 无效，重新生成")
        except Exception:
            log.exception("读取 auth token 失败，重新生成")
    return create_auth_token(storage_dir)


def verify_token(token: str, stored_token: str) -> bool:
    """常量时间比较，防时序攻击。拒绝空 token"""
    import hmac
    if not token or not stored_token:
        return False
    return hmac.compare_digest(token, stored_token)
