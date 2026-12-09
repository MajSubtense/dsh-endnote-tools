#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EndNote 库操作工具（兼容旧命令名与参数）。

命令：
  stats         查看主库与 sdb.eni 的计数
  groups        列出分组名与成员数
  missing       统计 DOI 与字段缺失情况
  sync-sdb      同步 .enl 与 sdb.eni（默认从 .enl 复制到 sdb，可 --direction 反向）
  enrich-dryrun 联网查找元数据，只输出报告不写库
  enrich-apply  联网查找元数据并写入库（双库双写，自动备份）

库位置可用位置参数 <enl> 或 --lib 显式传入，默认读 config.json / ENDNOTE_LIB。
加 --json 可输出机器可读结果（便于插件调用）。
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from endnote import config, db, enrich, groups, refs, sync, utils  # noqa: E402


def _dump(obj, as_json):
    if as_json:
        print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))
    return as_json


def cmd_stats(args):
    paths = config.require_layout(args.enl)
    from endnote import doctor
    out = {"enl": doctor._db_info(paths["enl"]),
           "sdb": doctor._db_info(paths["sdb"])}
    if _dump(out, args.json):
        return
    for label in ("enl", "sdb"):
        d = out[label]
        print("%s %s" % (label, d.get("path")))
        print("  counts:", d.get("counts"))
        print("  quick_check:", d.get("quick_check"), " triggers:", d.get("triggers"))


def cmd_groups(args):
    paths = config.require_layout(args.enl)
    con = db.connect(paths["sdb"])
    try:
        out = groups.list_groups(con, with_members=args.json)
    finally:
        con.close()
    if _dump(out, args.json):
        return
    for g in out:
        print("id=%-3s name=%-35s n=%s  %s" % (g["id"], g["name"], g["n"], g["rule"]))


def cmd_missing(args):
    paths = config.require_layout(args.enl)
    con = db.connect(paths["sdb"])
    try:
        total = refs.total(con)
        doi_n = con.execute(
            "SELECT COUNT(*) FROM ret_watch "
            "WHERE TRIM(COALESCE(clean_doi,''))<>''").fetchone()[0]
        missing_doi = [{"id": r[0], "title": r[1], "year": r[2]}
                       for r in con.execute(
                           "SELECT r.id, substr(r.title,1,70), r.year FROM refs r "
                           "LEFT JOIN ret_watch rw ON rw.refs_id=r.id "
                           "WHERE TRIM(COALESCE(rw.clean_doi,''))='' ORDER BY r.id")]
        fields = {}
        for col in enrich.FILL_FIELDS:
            fields[col] = con.execute(
                "SELECT COUNT(*) FROM refs WHERE %s IS NULL "
                "OR TRIM(CAST(%s AS TEXT))=''" % (col, col)).fetchone()[0]
    finally:
        con.close()
    out = {"total": total, "doi_present": doi_n,
           "missing_doi": missing_doi, "missing_fields": fields}
    if _dump(out, args.json):
        return
    print("DOI 非空: %d/%d" % (doi_n, total))
    print("缺 DOI 记录: %d 条" % len(missing_doi))
    for row in missing_doi[:20]:
        print("   ", row)
    print("字段缺失:", fields)


def cmd_sync(args):
    out = sync.sync(args.enl, direction=args.direction, force=args.force,
                    dry_run=args.dry_run)
    if _dump(out, args.json):
        return
    print("方向:", out["direction"], " 源:", out["source"], " -> 目标:", out["target"])
    if out.get("dry_run"):
        print("DRY-RUN：未复制")
        return
    print("备份:", out["backup"])
    print("enl:", out["counts_source"], " sdb:", out["counts_target"])
    print("一致:", out["equal"])


def cmd_enrich(args):
    out = enrich.run(args.enl, apply=args.cmd == "enrich-apply",
                     report=args.report, from_report=args.from_report,
                     limit=args.limit, force=args.force)
    if _dump(out, args.json):
        return
    if out["stats"]:
        s = out["stats"]
        print("记录 %s 条；匹配 high=%s medium=%s 未匹配=%s" % (
            out["records"], s["high"], s["medium"], s["none"]))
    print("待填字段 %d 个，涉及 %d 条记录" % (out["fills"], out["fill_records"]))
    print("字段分布:", out["fields"])
    if out.get("report"):
        print("报告:", out["report"])
    if out["dry_run"]:
        print("dry-run 完成，未写库")
    else:
        print("写入完成:", out.get("write", {}).get("written"))


def main():
    utils.ensure_utf8_stdout()
    p = argparse.ArgumentParser(description="EndNote 库操作工具")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("stats", cmd_stats), ("groups", cmd_groups),
                     ("missing", cmd_missing)):
        sp = sub.add_parser(name)
        sp.add_argument("enl", nargs="?", default=None,
                        help="主库 .enl，默认读 config.json")
        sp.add_argument("--lib", dest="lib", default=None,
                        help="主库 .enl（同位置参数，便于统一 CLI）")
        sp.add_argument("--json", action="store_true", help="输出 JSON")
        sp.set_defaults(func=fn)
    sp = sub.add_parser("sync-sdb")
    sp.add_argument("enl", nargs="?", default=None)
    sp.add_argument("--lib", dest="lib", default=None,
                    help="主库 .enl（同位置参数）")
    sp.add_argument("--direction", choices=("enl2sdb", "sdb2enl"),
                    default="enl2sdb", help="复制方向（默认 .enl -> sdb.eni）")
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--force", action="store_true", help="EndNote 运行中仍强制同步")
    sp.add_argument("--json", action="store_true", help="输出 JSON")
    sp.set_defaults(func=cmd_sync)
    for name in ("enrich-dryrun", "enrich-apply"):
        sp = sub.add_parser(name)
        sp.add_argument("enl", nargs="?", default=None)
        sp.add_argument("--lib", dest="lib", default=None, help="主库 .enl")
        sp.add_argument("--report", default="")
        sp.add_argument("--from-report", default="",
                        help="写入时复用预览报告，避免重复联网")
        sp.add_argument("--limit", type=int, default=0)
        sp.add_argument("--force", action="store_true")
        sp.add_argument("--json", action="store_true")
        sp.set_defaults(func=cmd_enrich)
    args = p.parse_args()
    if getattr(args, "lib", None):
        args.enl = args.lib
    if not getattr(args, "enl", None):
        args.enl = None  # 交给 config 解析
    args.func(args)


if __name__ == "__main__":
    main()