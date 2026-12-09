# -*- coding: utf-8 -*-
"""主库 .enl 与副本 sdb.eni 的差异比较与同步。"""

import hashlib
import os
import shutil

from . import config, db, groups, utils


def _open(path):
    con = db.connect(path)
    return con


def _group_map(con):
    out = {}
    for gid, spec, members in con.execute(
            "SELECT group_id, spec, members FROM groups ORDER BY group_id"):
        out[gid] = (groups.group_name(spec), bytes(members or b""))
    return out


def _file_rows(con):
    return set(con.execute(
        "SELECT refs_id, file_path FROM file_res").fetchall())


REF_COLUMNS = ("author", "year", "title", "secondary_title", "volume",
               "number", "pages", "keywords", "abstract", "url")


def _refs_hash(con):
    """id -> 关键字段摘要，用于发现"两侧记录内容不一致"。"""
    cols = ", ".join("COALESCE(%s,'')" % c for c in REF_COLUMNS)
    out = {}
    try:
        for row in con.execute("SELECT id, %s FROM refs" % cols):
            out[row[0]] = hashlib.sha1(repr(row[1:]).encode("utf-8")).hexdigest()
    except Exception:  # noqa: BLE001  老 schema 没有这些列时退化为只看 id
        out = {row[0]: "" for row in con.execute("SELECT id FROM refs")}
    return out


def compare(lib=None):
    """比较 .enl 与 sdb.eni，返回结构化差异。"""
    p = config.require_layout(lib)
    out = {"paths": p, "equal": True, "diffs": {}, "counts": {}, "mtime": {},
           "sdb_has_only": [], "enl_has_only": []}
    cons = {}
    for label, path in (("enl", p["enl"]), ("sdb", p["sdb"])):
        out["mtime"][label] = os.path.getmtime(path)
        con = _open(path)
        cons[label] = con
        out["counts"][label] = db.counts(con)
    try:
        refs = {k: _refs_hash(cons[k]) for k in cons}
        if refs["enl"] != refs["sdb"]:
            only_enl = sorted(set(refs["enl"]) - set(refs["sdb"]))
            only_sdb = sorted(set(refs["sdb"]) - set(refs["enl"]))
            changed = sorted(i for i in set(refs["enl"]) & set(refs["sdb"])
                             if refs["enl"][i] != refs["sdb"][i])
            out["equal"] = False
            out["diffs"]["refs"] = {"only_enl": only_enl[:20],
                                    "only_sdb": only_sdb[:20],
                                    "changed": changed[:20]}
        gm = {k: _group_map(cons[k]) for k in cons}
        if gm["enl"] != gm["sdb"]:
            only_enl = sorted(set(gm["enl"]) - set(gm["sdb"]))
            only_sdb = sorted(set(gm["sdb"]) - set(gm["enl"]))
            different = sorted(g for g in set(gm["enl"]) & set(gm["sdb"])
                               if gm["enl"][g] != gm["sdb"][g])
            # 只存在于 .enl 的在线检索组是 EndNote 的预期设计（不落 sdb 副本），
            # 不算不一致；只有用户分组(手动组)或内容不同才算漂移。
            expected_only_enl = [
                g for g in only_enl
                if gm["enl"][g][1] == groups.pack_members([])  # 成员为空
                and "TYPE;3" not in str(gm["enl"][g][0])]
            unexpected = {
                "only_enl": [g for g in only_enl if g not in expected_only_enl],
                "only_sdb": only_sdb,
                "different": different,
            }
            out["expected_only_enl_groups"] = expected_only_enl
            if any(unexpected.values()):
                out["equal"] = False
                out["diffs"]["groups"] = unexpected
        fr = {k: _file_rows(cons[k]) for k in cons}
        if fr["enl"] != fr["sdb"]:
            out["equal"] = False
            out["diffs"]["file_res"] = {
                "only_enl": sorted(fr["enl"] - fr["sdb"])[:20],
                "only_sdb": sorted(fr["sdb"] - fr["enl"])[:20]}
    finally:
        for con in cons.values():
            con.close()
    out["sdb_has_only"] = out["diffs"].get("groups", {}).get("only_sdb", [])
    out["enl_has_only"] = out["diffs"].get("groups", {}).get("only_enl", [])
    return out


def sync(lib=None, direction="enl2sdb", force=False, dry_run=True):
    """把一侧文件整体复制到另一侧（备份后）。direction: enl2sdb | sdb2enl。"""
    p = config.require_layout(lib)
    db.require_endnote_closed(force)
    src, dst = (p["enl"], p["sdb"]) if direction == "enl2sdb" else (p["sdb"], p["enl"])
    plan = {"direction": direction, "source": src, "target": dst,
            "backup": dst + ".bak.sync-" + utils.timestamp()}
    if dry_run:
        plan["dry_run"] = True
        return plan
    shutil.copy2(dst, plan["backup"])
    shutil.copy2(src, dst)
    con_src, con_dst = _open(src), _open(dst)
    try:
        plan["counts_source"] = db.counts(con_src)
        plan["counts_target"] = db.counts(con_dst)
        plan["equal"] = plan["counts_source"] == plan["counts_target"]
    finally:
        con_src.close()
        con_dst.close()
    return plan