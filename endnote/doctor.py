# -*- coding: utf-8 -*-
"""健康检查：库结构、双库一致性、EndNote 运行状态、PDF 附件、配置来源。

回答"EndNote 打开时这些脚本能不能跑"的关键证据也在这里：
- 只读检索：走 sdb.eni 的 immutable 快照，不建锁，EndNote 开着也能读；
- 写库：先看进程，再看锁探测，再备份、双写、自检。
"""

import os
import platform
import sqlite3

from . import __version__, config, db, sync

EXPECTED_TRIGGERS = 10


def _db_info(path):
    info = {"path": path, "exists": os.path.isfile(path)}
    if not info["exists"]:
        return info
    info["size"] = os.path.getsize(path)
    try:
        con = db.connect(path)
    except Exception as exc:  # noqa: BLE001
        info["error"] = str(exc)
        return info
    try:
        info.update({
            "counts": db.counts(con),
            "quick_check": db.quick_check(con),
            "journal_mode": db.journal_mode(con),
            "triggers": len(db.trigger_list(con)),
        })
    finally:
        con.close()
    return info


def _pdf_stats(paths):
    con = db.connect(paths["sdb"])
    try:
        total = con.execute("SELECT COUNT(*) FROM refs").fetchone()[0]
        with_pdf = con.execute(
            "SELECT COUNT(DISTINCT refs_id) FROM file_res WHERE file_type=1"
        ).fetchone()[0]
        rows = con.execute(
            "SELECT refs_id, file_path FROM file_res WHERE file_type=1").fetchall()
    finally:
        con.close()
    missing_files = [{"refs_id": r, "file_path": p}
                     for r, p in rows
                     if p and not os.path.isfile(os.path.join(paths["pdf"], p))]
    return {"total": total, "with_pdf": with_pdf,
            "without_pdf": total - with_pdf,
            "rows_missing_file": missing_files[:20],
            "rows_missing_file_count": len(missing_files)}


def status(lib=None, probe=False, compare=True):
    info = {
        "python": platform.python_version(),
        "package_version": __version__,
        "platform": platform.platform(),
        "config_source": describe_config_source(lib),
    }
    try:
        paths = config.paths(lib)
    except config.ConfigError as exc:
        info["fatal"] = str(exc)
        return info
    info["paths"] = paths
    info["endnote_running_pids"] = db.endnote_processes()
    info["databases"] = {k: _db_info(paths[k]) for k in ("enl", "sdb")}
    for k, d in info["databases"].items():
        d["path"] = paths[k]
    if info["databases"]["sdb"].get("exists"):
        info["pdf"] = _pdf_stats(paths)
    if compare:
        try:
            info["sync"] = sync.compare(None if lib is None else lib)
        except Exception as exc:  # noqa: BLE001
            info["sync"] = {"error": str(exc)}
    if probe:
        info["probe"] = {
            "enl": db.lock_probe(paths["enl"]),
            "sdb": db.lock_probe(paths["sdb"]),
        }
    info["warnings"] = _warnings(info)
    info["write_allowed_now"] = not info["endnote_running_pids"]
    return info


def _warnings(info):
    out = []
    if info.get("endnote_running_pids"):
        out.append("EndNote 正在运行：只读检索可用；写库默认会被拒绝（可 --force 强写，不推荐）")
    dbs = info.get("databases", {})
    enl, sdb = dbs.get("enl", {}), dbs.get("sdb", {})
    if not enl.get("exists"):
        out.append("主库 .enl 不存在")
    if not sdb.get("exists"):
        out.append("找不到 sdb.eni（.Data/sdb 目录可能损坏，需在 EndNote 中重新打开库）")
    if enl.get("quick_check") not in (None, "ok"):
        out.append("主库 quick_check 异常: %s" % enl.get("quick_check"))
    if sdb.get("quick_check") not in (None, "ok"):
        out.append("sdb 副本 quick_check 异常: %s" % sdb.get("quick_check"))
    for label, want in (("enl", EXPECTED_TRIGGERS), ("sdb", EXPECTED_TRIGGERS)):
        got = dbs.get(label, {}).get("triggers")
        if got is not None and got != want:
            out.append("%s 触发器数量 %d（正常应为 %d）" % (label, got, want))
    sync_info = info.get("sync") or {}
    if sync_info.get("error"):
        out.append("双库比较失败: %s" % sync_info["error"])
    elif sync_info and not sync_info.get("equal", True):
        out.append("主库与 sdb 副本存在差异：%s" % sorted(sync_info.get("diffs", {})))
    pdf = info.get("pdf") or {}
    if pdf.get("without_pdf"):
        out.append("有 %d 条文献没有 PDF 附件" % pdf["without_pdf"])
    if pdf.get("rows_missing_file_count"):
        out.append("有 %d 条附件记录指向的文件不存在" % pdf["rows_missing_file_count"])
    return out


def describe_config_source(lib=None):
    """说明 lib 是从哪里解析出来的，便于排障。"""
    if lib:
        return {"source": "工具参数 lib", "value": lib}
    env = os.environ.get(config.ENV_VAR)
    if env:
        return {"source": "环境变量 %s" % config.ENV_VAR, "value": env}
    for label, path in (("仓库 config.json", config.DEFAULT_CONFIG),
                        ("用户级 ~/.dsh-endnote.json", config.USER_CONFIG),
                        ("cwd config.json", os.path.join("config.json"))):
        if os.path.isfile(path):
            return {"source": label, "path": str(path)}
    return {"source": "未配置"}


def check_writable(lib=None, force=False):
    """写库前的快速检查，返回结构化结论（不真正写入）。"""
    paths = config.require_layout(lib)
    pids = db.endnote_processes()
    out = {"endnote_pids": pids, "blocked": False, "reasons": []}
    if pids and not force:
        out["blocked"] = True
        out["reasons"].append("EndNote 正在运行（pid=%s）" % pids)
    probe = db.lock_probe(paths["enl"], timeout=1.0)
    out["probe_enl"] = probe
    if not probe["writable"] and not probe["locked"] and probe["error"]:
        out["reasons"].append("主库不可写: %s" % probe["error"])
    if probe["locked"]:
        out["blocked"] = True
        out["reasons"].append("主库被其他进程锁定")
    return out


def report_text(info):
    lines = []
    lines.append("EndNote 库健康检查  (package %s, Python %s)" % (
        info.get("package_version"), info.get("python")))
    cfg = info.get("config_source") or {}
    lines.append("库配置: %s %s" % (cfg.get("source"), cfg.get("value") or cfg.get("path") or ""))
    if info.get("fatal"):
        lines.append("致命错误: %s" % info["fatal"])
        return "\n".join(lines)
    paths = info.get("paths") or {}
    lines.append("主库: %s" % paths.get("enl"))
    lines.append("副本: %s" % paths.get("sdb"))
    pids = info.get("endnote_running_pids") or []
    lines.append("EndNote 进程: %s" % ("运行中 pid=%s" % pids if pids else "未运行"))
    for label in ("enl", "sdb"):
        d = (info.get("databases") or {}).get(label) or {}
        if not d.get("exists"):
            lines.append("[%s] 不存在" % label)
            continue
        lines.append("[%s] refs=%s groups=%s file_res=%s triggers=%s journal=%s quick_check=%s" % (
            label, (d.get("counts") or {}).get("refs"), (d.get("counts") or {}).get("groups"),
            (d.get("counts") or {}).get("file_res"), d.get("triggers"),
            d.get("journal_mode"), d.get("quick_check")))
    sync_info = info.get("sync") or {}
    if sync_info and not sync_info.get("error"):
        lines.append("双库一致: %s" % ("是" if sync_info.get("equal") else "否"))
        if not sync_info.get("equal"):
            for key, val in (sync_info.get("diffs") or {}).items():
                lines.append("  差异 %s: %s" % (key, val))
    pdf = info.get("pdf") or {}
    if pdf:
        lines.append("PDF: %d/%d 条有附件，%d 条无附件" % (
            pdf.get("with_pdf", 0), pdf.get("total", 0), pdf.get("without_pdf", 0)))
    for w in info.get("warnings") or []:
        lines.append("警告: " + w)
    lines.append("当前可写: %s" % ("是" if info.get("write_allowed_now") else "否"))
    return "\n".join(lines)
