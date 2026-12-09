#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EndNote .enl 库结构诊断（只读）。

库位置默认从 skill 根目录 config.json 读取，--lib 可覆盖。

用法：
  python enl_inspect.py                          # 全库概览
  python enl_inspect.py --ref-id 300            # 加看单条的全部字段与关联表行
  python enl_inspect.py --group-id 9            # 加解包指定分组的成员 id

输出：reference_type 分布、refs 计数、NOT-NULL 无默认列、各关联表 schema、
refs CREATE 语句、分组清单、sqlite_sequence、触发器名、rec_stamp 极值、csort 概况。
"""

import argparse
import re
import sqlite3

import _config


def show(cur, q, label):
    print("==", label)
    try:
        rows = list(cur.execute(q))
        for r in rows:
            print("  ", r)
        if not rows:
            print("   (empty)")
    except Exception as e:
        print("   ERR:", e)


def main():
    ap = argparse.ArgumentParser(description="EndNote 库结构诊断")
    ap.add_argument("--lib", default=None, help="主库 .enl 路径（默认读 config.json）")
    ap.add_argument("--ref-id", type=int, default=None, help="查看单条 refs 的全部字段")
    ap.add_argument("--group-id", type=int, default=None, help="解包指定分组成员")
    args = ap.parse_args()

    lib = args.lib or _config.load_lib()
    con = _config.connect(lib)
    cur = con.cursor()

    show(cur, "SELECT reference_type, COUNT(*) FROM refs GROUP BY reference_type",
         "reference_type counts")
    show(cur, "SELECT MAX(id), COUNT(*) FROM refs", "refs max id / count")

    if args.ref_id is not None:
        cur.execute("SELECT * FROM refs WHERE id=?", (args.ref_id,))
        cols = [d[0] for d in cur.description]
        row = cur.fetchone()
        print("== refs id=%d populated fields:" % args.ref_id)
        if row:
            for c, v in zip(cols, row):
                if v not in (None, "", 0):
                    print("   %s = %r" % (c, str(v)[:90]))
        else:
            print("   (不存在)")
        show(cur, "SELECT * FROM refs_ord WHERE ro_id=%d" % args.ref_id,
             "refs_ord row")
        show(cur, "SELECT * FROM ref_props WHERE refs_id=%d" % args.ref_id,
             "ref_props row")
        show(cur, "SELECT * FROM ret_watch WHERE refs_id=%d" % args.ref_id,
             "ret_watch row")
        show(cur, "SELECT * FROM file_res WHERE refs_id=%d" % args.ref_id,
             "file_res rows")
        show(cur, "SELECT * FROM tag_members WHERE rowid=%d" % args.ref_id,
             "tag_members row")

    show(cur, "SELECT name, type, dflt_value FROM pragma_table_info('refs') "
              "WHERE \"notnull\"=1 AND dflt_value IS NULL",
         "refs NOT-NULL-no-default cols")

    for t in ["refs_ord", "ref_props", "ret_watch", "file_res", "tag_members", "groups"]:
        show(cur, "SELECT sql FROM sqlite_master WHERE name='%s'" % t, "schema " + t)

    print("== refs CREATE statement (前 800 字符)")
    print(cur.execute("SELECT sql FROM sqlite_master WHERE name='refs'").fetchone()[0][:800])

    print("== groups list")
    for gid, spec, mem in cur.execute(
            "SELECT group_id, spec, members FROM groups ORDER BY group_id"):
        s = spec.decode("utf-8", "replace") if isinstance(spec, bytes) else str(spec)
        m = re.search(r"<name>(.*?)</name>", s)
        name = m.group(1) if m else "?"
        print("   id=%-3d %-35s n=%d" % (gid, name, len(_config.unpack_members(mem))))

    if args.group_id is not None:
        row = cur.execute("SELECT members FROM groups WHERE group_id=?",
                          (args.group_id,)).fetchone()
        if row:
            print("== group %d member ids:" % args.group_id, _config.unpack_members(row[0]))
        else:
            print("== group %d 不存在" % args.group_id)

    show(cur, "SELECT * FROM sqlite_sequence", "sqlite_sequence")
    show(cur, "SELECT name FROM sqlite_master WHERE type='trigger'", "trigger names")
    show(cur, "SELECT sql FROM sqlite_master WHERE name LIKE '%csort%'", "csort schema")
    print("== max rec_stamp:", cur.execute(
        "SELECT MAX(rec_stamp) FROM ref_props").fetchone()[0])
    print("== type-3 样例:")
    for r in cur.execute("SELECT id, title, secondary_title, year FROM refs "
                        "WHERE reference_type=3 LIMIT 3"):
        print("  ", r)

    con.close()
    print("DONE")


if __name__ == "__main__":
    main()
