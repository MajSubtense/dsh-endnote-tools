# -*- coding: utf-8 -*-
"""SQLite 连接、自检与 EndNote 运行状态检测。"""

import os
import sqlite3
import subprocess
import urllib.parse

COLLATIONS = ["ENCI_Base", "ENCI_CaseSensitive", "ENCIN_zh_CN"]
ENDNOTE_EXE = "EndNote.exe"


class LibraryError(RuntimeError):
    pass


class EndNoteRunningError(LibraryError):
    """EndNote 正在运行，写库不安全。"""


def _collation(a, b):
    return (a > b) - (a < b)


def _register(con):
    for name in COLLATIONS:
        con.create_collation(name, _collation)


def connect(path, readonly=True, timeout=5.0):
    """打开库连接。

    readonly=True 时用 mode=ro&immutable=1：不建立文件锁、不触碰
    -wal/-journal，所以 EndNote 开着也能安全读取快照。
    """
    if not os.path.isfile(path):
        raise LibraryError("库文件不存在: %s" % path)
    if readonly:
        uri = ("file:" + urllib.parse.quote(os.path.abspath(path).replace("\\", "/"))
               + "?mode=ro&immutable=1")
        con = sqlite3.connect(uri, uri=True, timeout=timeout)
    else:
        con = sqlite3.connect(path, timeout=timeout)
    con.row_factory = sqlite3.Row
    _register(con)
    return con


def counts(con):
    out = {}
    for table in ("refs", "groups", "file_res", "ret_watch", "refs_ord"):
        try:
            out[table] = con.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]
        except sqlite3.Error:
            out[table] = None
    return out


def quick_check(con):
    row = con.execute("PRAGMA quick_check").fetchone()
    return row[0] if row else "?"


def journal_mode(con):
    try:
        return con.execute("PRAGMA journal_mode").fetchone()[0]
    except sqlite3.Error:
        return "?"


def trigger_list(con):
    return con.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='trigger' ORDER BY name"
    ).fetchall()


def endnote_processes():
    """返回正在运行的 EndNote 进程 pid 列表；无法检测时返回 []。"""
    if os.name != "nt":
        try:
            out = subprocess.run(["pgrep", "-f", "EndNote"], capture_output=True,
                                 text=True, timeout=5)
            return [int(x) for x in out.stdout.split() if x.isdigit()]
        except Exception:  # noqa: BLE001
            return []
    try:
        out = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH", "/FI", "IMAGENAME eq " + ENDNOTE_EXE],
            capture_output=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        # Windows 控制台输出是 OEM 代码页；只关心 ASCII 数字，宽松解码即可
        text_ = (out.stdout or b"").decode("utf-8", "replace")
        pids = []
        for line in text_.splitlines():
            if ENDNOTE_EXE.lower() in line.lower():
                parts = [p.strip('"') for p in line.split('","')]
                if len(parts) > 1 and parts[1].isdigit():
                    pids.append(int(parts[1]))
        return pids
    except Exception:  # noqa: BLE001
        return []


def require_endnote_closed(force=False):
    pids = endnote_processes()
    if pids and not force:
        raise EndNoteRunningError(
            "检测到 EndNote 正在运行（pid=%s）。写库前请先关闭 EndNote，"
            "否则可能被 EndNote 的缓存覆盖或造成库损坏；"
            "确认无风险时可加 --force（不推荐）" % ", ".join(map(str, pids)))
    return pids


def lock_probe(path, timeout=1.0):
    """尝试拿写锁再释放，判断库当前是否被别的进程锁住。"""
    info = {"path": path, "writable": False, "locked": False, "error": ""}
    if not os.path.isfile(path):
        info["error"] = "文件不存在"
        return info
    try:
        con = sqlite3.connect(path, timeout=timeout)
        _register(con)
        try:
            con.execute("BEGIN IMMEDIATE")
            con.execute("ROLLBACK")
            info["writable"] = True
        finally:
            con.close()
    except sqlite3.OperationalError as exc:
        info["locked"] = "locked" in str(exc).lower()
        info["error"] = str(exc)
    except Exception as exc:  # noqa: BLE001
        info["error"] = str(exc)
    return info
