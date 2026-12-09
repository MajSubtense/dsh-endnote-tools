# -*- coding: utf-8 -*-
"""小工具：控制台编码、时间戳。"""

import sys
import time


def ensure_utf8_stdout():
    """Windows 控制台默认 GBK，打印中文会 UnicodeEncodeError。

    在所有 CLI 入口调用一次；失败时静默忽略。
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass


def timestamp():
    return time.strftime("%Y%m%d-%H%M%S")


def now_epoch():
    return int(time.time())
