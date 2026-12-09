# -*- coding: utf-8 -*-
"""库路径解析。

优先级（从高到低）：
1. 显式传入的 lib（CLI --lib / 函数参数）
2. 环境变量 ENDNOTE_LIB
3. 仓库根目录的 config.json（开发用，已被 .gitignore 排除）
4. 用户级 ~/.dsh-endnote.json（安装后插件用这个；仓库不含路径）
5. 当前工作目录的 config.json

这样 skill 可以整体搬到别的机器，只改 config.json 或设环境变量；
插件化之后 Host 侧也可以用 --lib 或环境变量注入。
"""

import json
import os
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = SKILL_ROOT / "config.json"
USER_CONFIG = Path.home() / ".dsh-endnote.json"
ENV_VAR = "ENDNOTE_LIB"


class ConfigError(RuntimeError):
    pass


def _read_config(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except Exception as exc:  # noqa: BLE001
        raise ConfigError("config.json 解析失败: %s (%s)" % (path, exc))
    lib = (data or {}).get("lib", "")
    if not lib:
        raise ConfigError("config.json 缺少 lib 字段: %s" % path)
    return lib


def resolve_lib(explicit=None):
    """返回主库 .enl 的绝对路径。"""
    if explicit:
        lib = explicit
    elif os.environ.get(ENV_VAR):
        lib = os.environ[ENV_VAR]
    else:
        candidates = [DEFAULT_CONFIG, USER_CONFIG]
        cwd_cfg = Path.cwd() / "config.json"
        if cwd_cfg != DEFAULT_CONFIG:
            candidates.append(cwd_cfg)
        lib = None
        for cfg in candidates:
            if cfg.is_file():
                lib = _read_config(cfg)
                break
        if lib is None:
            raise ConfigError(
                "找不到 EndNote 库路径。请任选其一：\n"
                "  - 在 %s 写入 {\"lib\": \"<X.enl 绝对路径>\"}\n"
                "  - 在 %s 写入同样内容（安装版插件用这个）\n"
                "  - 设置环境变量 %s\n"
                "  - 命令行传 --lib" % (DEFAULT_CONFIG, USER_CONFIG, ENV_VAR))
    lib = str(Path(os.path.expanduser(lib)).resolve())
    if not os.path.isfile(lib):
        raise ConfigError("主库文件不存在: %s" % lib)
    return lib


def paths(lib=None):
    """返回库相关路径字典（绝对路径）。"""
    enl = resolve_lib(lib) if not _looks_resolved(lib) else lib
    root, _ = os.path.splitext(enl)
    return {
        "enl": enl,
        "root": root,
        "data": root + ".Data",
        "sdb": os.path.join(root + ".Data", "sdb", "sdb.eni"),
        "pdf": os.path.join(root + ".Data", "PDF"),
    }


def _looks_resolved(lib):
    return isinstance(lib, str) and os.path.isabs(lib) and os.path.isfile(lib)


def require_layout(lib=None):
    p = paths(lib)
    if not os.path.isfile(p["sdb"]):
        raise ConfigError(
            "找不到 EndNote 数据副本: %s\n"
            "请确认 .Data 目录与 .enl 同名且完整（可在 EndNote 中重新打开库，"
            "或运行 doctor 检查）" % p["sdb"])
    return p
