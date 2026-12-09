# -*- coding: utf-8 -*-
"""给指定记录附加 PDF。

与旧版 enl_attach.py 的差异：
- 先复制 PDF、再提交数据库；数据库失败会清理已复制文件；
- 默认"追加附件"而不是覆盖已有附件（--replace 才对单附件条目做替换）；
- 写库走 tx.apply 双写，写前检测 EndNote 进程。
"""

import os
import shutil

from . import config, db, importer, tx


class AttachError(RuntimeError):
    pass


def plan(lib, ref_id, pdf):
    p = config.require_layout(lib)
    if not os.path.isfile(pdf):
        raise AttachError("PDF 不存在: %s" % pdf)
    con = db.connect(p["sdb"])
    try:
        row = con.execute("SELECT id, title FROM refs WHERE id=?", (ref_id,)).fetchone()
        if not row:
            raise AttachError("库中没有 id=%d 的记录" % ref_id)
        rows = con.execute(
            "SELECT file_path, file_pos FROM file_res WHERE refs_id=? "
            "AND file_type=1 ORDER BY file_pos", (ref_id,)).fetchall()
    finally:
        con.close()
    return {
        "ref_id": ref_id,
        "title": row[1],
        "pdf_dir": importer.new_pdf_dir(p["pdf"]),
        "rel_path": importer.new_pdf_dir(p["pdf"]) + "/" + os.path.basename(pdf),
        "existing": [{"path": r[0], "pos": r[1]} for r in rows],
    }


def run(lib, ref_id, pdf, dry_run=True, replace=False, force=False,
        backup_suffix=None):
    p = config.require_layout(lib)
    info = plan(lib, ref_id, pdf)
    info["dry_run"] = dry_run
    if dry_run:
        return info
    dst_dir = os.path.join(p["pdf"], info["pdf_dir"])
    target = os.path.join(dst_dir, os.path.basename(pdf))
    os.makedirs(dst_dir, exist_ok=True)
    shutil.copy2(pdf, target)
    rel = info["rel_path"]

    def work(con):
        rows = con.execute(
            "SELECT file_pos FROM file_res WHERE refs_id=? AND file_type=1 "
            "ORDER BY file_pos", (ref_id,)).fetchall()
        if replace and rows:
            con.execute(
                "UPDATE file_res SET file_path=? WHERE refs_id=? AND file_type=1 "
                "AND file_pos=(SELECT MIN(file_pos) FROM file_res "
                "WHERE refs_id=? AND file_type=1)", (rel, ref_id, ref_id))
        else:
            pos = (max(r[0] for r in rows) + 1) if rows else 0
            con.execute(
                "INSERT INTO file_res (refs_id, file_path, file_type, file_pos)"
                " VALUES (?,?,1,?)", (ref_id, rel, pos))

    try:
        res = tx.apply(lib, work, backup_suffix=backup_suffix or ("attach%d" % ref_id),
                       force=force)
    except BaseException:
        try:
            os.remove(target)
        except OSError:
            pass
        raise
    info.update({"ok": True, "written_path": target.replace("\\", "/"),
                 "rel_path": rel, "write": res})
    con = db.connect(p["sdb"])
    try:
        info["rows_after"] = [
            {"refs_id": r[0], "path": r[1], "pos": r[2]}
            for r in con.execute(
                "SELECT refs_id, file_path, file_pos FROM file_res "
                "WHERE refs_id=? AND file_type=1 ORDER BY file_pos", (ref_id,))]
    finally:
        con.close()
    return info