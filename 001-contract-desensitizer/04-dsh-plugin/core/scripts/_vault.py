#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地保险库（插件版）：mapping / 审计日志的加密落盘。

🔴 为什么必须加密
----------------
这些文件里的 ``original`` / ``value`` 就是占位符↔原文的真值表（姓名、手机、
卡号、金额全在里面）。它们与脱敏稿同目录放在 workspaces，任何能跑本机命令的
AI 只要 ``cat *.mapping.json`` 就能拿到全部原文——脱敏等于没做。

本模块把「含原文的文件」内容整体加密：

* 文件名保持 ``*.mapping.json`` / ``*.style-map.json`` 不变 → 所有路径拼接、
  ``find_sibling_mapping``、meta 里存的路径都不用改；
* 磁盘上是密文（Fernet，带 ``DSV1\\x00`` 文件头），``cat`` 看到的是乱码；
* 密钥单独放在应用数据目录的 ``vault.key``（权限 600），不在 workspaces 里；
* 读时兼容历史明文文件（升级前生成的会话仍能还原），新写入一律密文。

边界（如实说明）：能读写本机文件系统、又知道 vault.key 位置的进程，仍然能
解密。这是「防止顺手 cat 就拿到明文」的门槛，不是面对本机 root 的密码学隔离。
要彻底隔离得把密钥放进系统钥匙串并要求用户口令解锁，与「纯本地无人值守
还原」的架构冲突，暂不做。
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

# 密文文件头：既能快速判断是否加密，也避免把二进制误当 UTF-8 文本读。
_MAGIC = b"DSV1\x00"

_key_cache: dict = {}


def key_path() -> Path:
    """密钥放在插件数据目录（与 workspaces 同级，不在会话目录内）。

    插件里没有 DS 的 `server.WORKSPACES`，所以由 runtime.py 在启动子进程前
    注入 `DOCUMENT_REDACTOR_DATA_ROOT`；环境变量缺失时才回退到平台数据目录，
    避免把密钥写进任意当前目录。
    """
    root = os.environ.get("DOCUMENT_REDACTOR_DATA_ROOT")
    if root:
        return Path(root).expanduser().resolve() / "vault.key"
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    else:
        base = Path.home() / "Library" / "Application Support"
    return base / "document-redactor" / "vault.key"


def _fernet():
    """取（必要时生成）Fernet 实例；同一路径进程内缓存，避免每次读写都读盘。"""
    from cryptography.fernet import Fernet  # 延迟导入：无 cryptography 时只在用到才报

    kp = key_path()
    cache_key = str(kp)
    if cache_key in _key_cache:
        return _key_cache[cache_key]
    kp.parent.mkdir(parents=True, exist_ok=True)
    if kp.exists():
        key = kp.read_bytes().strip()
    else:
        key = Fernet.generate_key()
        fd, stage = tempfile.mkstemp(prefix=".vault-", suffix=".tmp", dir=str(kp.parent))
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(key + b"\n")
                f.flush()
                os.fsync(f.fileno())
            try:
                os.chmod(stage, 0o600)      # 关键：除属主外谁都不能读密钥
            except OSError:
                pass
            os.replace(stage, kp)
        except Exception:
            if os.path.exists(stage):
                os.unlink(stage)
            raise
    f = Fernet(key)
    _key_cache[cache_key] = f
    return f


def available() -> bool:
    try:
        from cryptography.fernet import Fernet  # noqa: F401
        return True
    except Exception:
        return False


def is_encrypted(path) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(len(_MAGIC)) == _MAGIC
    except OSError:
        return False


def dump(obj: Any, path, indent: int = 2) -> str:
    """把对象以密文原子写入 path（原子写，避免并发读到半截文件）。返回 str(path)。"""
    raw = json.dumps(obj, ensure_ascii=False, indent=indent).encode("utf-8")
    cipher = _fernet().encrypt(raw)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, stage = tempfile.mkstemp(prefix=".vault-", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(_MAGIC + cipher)
            f.flush()
            os.fsync(f.fileno())
        os.replace(stage, p)
    except Exception:
        if os.path.exists(stage):
            os.unlink(stage)
        raise
    return str(p)


def load(path):
    """读文件并反序列化：新密文先解密，历史明文直接解析。"""
    data = Path(path).read_bytes()
    if data.startswith(_MAGIC):
        try:
            raw = _fernet().decrypt(data[len(_MAGIC):])
        except Exception as exc:
            raise RuntimeError(
                "mapping 解密失败：密钥丢失或文件损坏（%s）。"
                "若这个文件来自旧版本且未加密，请删除后重新脱敏。" % type(exc).__name__
            ) from exc
        return json.loads(raw.decode("utf-8"))
    # 兼容升级前遗留的明文文件
    return json.loads(data.decode("utf-8"))


def dump_text(text: str, path) -> str:
    """审计日志等非 JSON 文本的加密写。"""
    return dump({"text": text}, path, indent=0)


def load_text(path) -> str:
    """读加密的审计日志文本；历史明文原样返回。"""
    obj = load(path)
    if isinstance(obj, dict) and set(obj.keys()) == {"text"} and isinstance(obj["text"], str):
        return obj["text"]
    return obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
