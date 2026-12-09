#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检索 EndNote 库（只读，读 sdb.eni 的 immutable 快照，EndNote 开着也能用）。

用法：
  python endnote_search.py list                       # 概览（总条数）
  python endnote_search.py search "graphene" --limit 10
  python endnote_search.py search "Lasso" --field title --json
  python endnote_search.py detail 331
  # 也支持纯选项写法（便于插件桥接）：
  python endnote_search.py --query "graphene" --limit 10 --json
  python endnote_search.py --detail 331 --json
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from endnote import config, db, refs, utils  # noqa: E402


def _normalize_argv(argv):
    """兼容 v1 子命令写法：list / search <q> / detail <id>。"""
    if not argv:
        return argv, None
    cmd = argv[0]
    if cmd == "list":
        return argv[1:], "list"
    if cmd == "detail":
        rest = argv[1:]
        if rest and not rest[0].startswith("-"):
            return ["--detail", rest[0]] + rest[1:], "detail"
        return rest, "detail"
    if cmd == "search":
        rest = argv[1:]
        if rest and not rest[0].startswith("-"):
            return ["--query", rest[0]] + rest[1:], "search"
        return rest, "search"
    return argv, None


def main():
    utils.ensure_utf8_stdout()
    argv, mode = _normalize_argv(sys.argv[1:])
    ap = argparse.ArgumentParser(description="检索 EndNote 库（只读）")
    ap.add_argument("--query", default=None, help="关键词")
    ap.add_argument("--field", default="all",
                    choices=sorted(refs.SEARCH_FIELDS), help="检索字段")
    ap.add_argument("--limit", type=int, default=20, help="最多返回条数")
    ap.add_argument("--detail", type=int, default=None, help="查看单条记录的完整字段")
    ap.add_argument("--lib", default=None, help="主库 .enl（默认读 config.json / 环境变量）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args(argv)

    paths = config.require_layout(args.lib) if args.detail else config.paths(args.lib)
    con = db.connect(paths["sdb"])
    try:
        if args.detail is not None:
            data = refs.detail(con, paths, args.detail)
            if args.json:
                print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
            else:
                for k, v in data.items():
                    print("%-28s %s" % (k, v))
            return
        if not args.query:
            if mode != "list":
                ap.error("需要 --query 或 --detail（或用子命令 list/search/detail）")
            payload = {"total_refs": refs.total(con)}
            if args.json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print("库内共 %d 条文献" % payload["total_refs"])
            return
        rows = refs.search(con, args.query, args.field, args.limit)
        total = refs.total(con)
        payload = {"query": args.query, "field": args.field,
                   "total_refs": total, "returned": len(rows), "results": rows}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
            return
        print("库内共 %d 条；命中 %d 条（字段=%s）" % (total, len(rows), args.field))
        for r in rows:
            print("  id=%-5s %-6s %-46s %s" % (
                r.get("id"), r.get("year") or "", (r.get("title") or "")[:46],
                (r.get("secondary_title") or "")[:24]))
    finally:
        con.close()


if __name__ == "__main__":
    main()