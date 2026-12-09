# -*- coding: utf-8 -*-
"""安全写入：备份 -> 双库同事务写 -> 重建触发器 -> 自检 -> 失败回滚。

为什么双写而不是"写 .enl 再复制给 sdb"？
用户日常在 EndNote 界面里的改动（建分组、拖成员）只落到 sdb.eni，
用文件复制同步会把界面改动静默抹掉。双写是对两个库执行同一组逻辑操作，
互不覆盖；写完后再比对两库计数，保证一致。

使用示例::

    from endnote import tx
    def work(con):
        con.execute("UPDATE ...")
    tx.apply(lib, work, backup_suffix="npr", verify=lambda p: ...)
"""

import os
import shutil

from . import config, db, groups, utils


class WriteError(RuntimeError):
    pass


def backup(path, suffix="edit"):
    bak = "%s.bak.%s-%s" % (path, suffix, utils.timestamp())
    n = 1
    while os.path.exists(bak):
        bak = "%s.bak.%s-%s-%d" % (path, suffix, utils.timestamp(), n)
        n += 1
    shutil.copy2(path, bak)
    return bak


def _cleanup_journal(path):
    for extra in ("-journal", "-wal", "-shm"):
        p = path + extra
        if os.path.exists(p):
            try:
                os.remove(p)
            except OSError:
                pass


def _run_one(path, work):
    """在单个库上执行 work(con)：事务内完成，触发器先删后重建。"""
    con = db.connect(path, readonly=False)
    con.isolation_level = None
    try:
        con.execute("BEGIN IMMEDIATE")
        triggers = db.trigger_list(con)
        for name, _ in triggers:
            con.execute('DROP TRIGGER IF EXISTS "%s"' % name)
        work(con)
        for _, sql in triggers:
            if sql:
                con.execute(sql)
        con.execute("COMMIT")
        return db.quick_check(con)
    except BaseException:
        try:
            con.execute("ROLLBACK")
        except Exception:  # noqa: BLE001
            pass
        raise
    finally:
        con.close()


def _counts(path):
    con = db.connect(path)
    try:
        return db.counts(con)
    finally:
        con.close()


def _group_specs(con):
    return {gid: (spec or b"", members or b"")
            for gid, spec, members in con.execute(
                "SELECT group_id, spec, members FROM groups")}


def _expected_group_delta(paths):
    """EndNote 的在线检索组只写在 .enl，sdb 副本天然缺这些组。

    只有"仅存在于 .enl、成员为空、且不是手动组(TYPE;3)"的分组才算预期差异。
    """
    con = db.connect(paths["enl"])
    try:
        enl = _group_specs(con)
    finally:
        con.close()
    con = db.connect(paths["sdb"])
    try:
        sdb = _group_specs(con)
    finally:
        con.close()
    only_enl = set(enl) - set(sdb)
    expected = set()
    for gid in only_enl:
        spec, members = enl[gid]
        if not groups.unpack_members(members) and "TYPE;3" not in spec.decode(
                "latin-1", "ignore"):
            expected.add(gid)
    return expected


def assert_consistent(paths):
    a, b = _counts(paths["enl"]), _counts(paths["sdb"])
    problems = {}
    for k in a:
        if a.get(k) == b.get(k):
            continue
        if k == "groups" and len(_expected_group_delta(paths)) == a["groups"] - b["groups"]:
            continue
        problems[k] = (a.get(k), b.get(k))
    if problems:
        raise WriteError("写入后两库计数不一致（enl, sdb）: %s" % problems)
    for key in ("enl", "sdb"):
        con = db.connect(paths[key])
        try:
            if len(db.trigger_list(con)) != 10:
                raise WriteError("%s 触发器数量异常: %d"
                                 % (key, len(db.trigger_list(con))))
            if db.quick_check(con) != "ok":
                raise WriteError("%s quick_check 未通过" % key)
        finally:
            con.close()
    return a


def apply(lib, work, backup_suffix="edit", force=False, verify=None):
    """对主库与 sdb 副本执行同一 work(con)，返回写入结果摘要。

    参数
    ----
    work : callable(con) -> None
        在已 DROP 触发器的事务内执行；函数内不要自己 commit。
    verify : callable(paths) -> None, 可选
        写后业务校验，抛异常即触发回滚（用备份还原）。
    """
    paths = config.require_layout(lib)
    pids = db.require_endnote_closed(force)
    backups = [backup(paths["enl"], backup_suffix), backup(paths["sdb"], backup_suffix)]
    result = {"backups": backups, "endnote_pids": pids}
    try:
        result["quick_check_enl"] = _run_one(paths["enl"], work)
        result["quick_check_sdb"] = _run_one(paths["sdb"], work)
        result["counts"] = assert_consistent(paths)
        if verify:
            verify(paths)
    except BaseException:
        for target, bak in zip((paths["enl"], paths["sdb"]), backups):
            shutil.copy2(bak, target)
            _cleanup_journal(target)
        raise
    result["ok"] = True
    return result


# ---- 常用 work 片段 -------------------------------------------------------

def set_group_members(con, group_id, add=(), remove=()):
    row = con.execute("SELECT members FROM groups WHERE group_id=?",
                      (int(group_id),)).fetchone()
    if not row:
        raise LookupError("没有 group_id=%s 的分组" % group_id)
    ids = groups.normalized(groups.unpack_members(row[0]), add=add, remove=remove)
    con.execute("UPDATE groups SET members=? WHERE group_id=?",
                (groups.pack_members(ids), int(group_id)))
    return ids