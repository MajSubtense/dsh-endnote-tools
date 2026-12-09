#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给 EndNote 库中指定 refs.id 附加 PDF。

用法：
  python enl_attach.py --id 295 --pdf "D:\\papers\\x.pdf"
  python enl_attach.py --id 295 --pdf "...pdf" --replace   # 替换该条已有附件
  python enl_attach.py --id 295 --pdf "...pdf" --dry-run

PDF 复制到 <主名>.Data/PDF/<YYYYMMDDnn>/<文件名>（目录自动避让），
写库前检测 EndNote 进程；数据库写失败会清理已复制的 PDF。
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from endnote import attach, utils  # noqa: E402


def main():
    utils.ensure_utf8_stdout()
    ap = argparse.ArgumentParser(description="EndNote 条目附加 PDF")
    ap.add_argument("--id", type=int, required=True, help="目标 refs.id")
    ap.add_argument("--pdf", required=True, help="本地 PDF 文件路径")
    ap.add_argument("--lib", default=None, help="主库 .enl（默认读 config.json）")
    ap.add_argument("--dry-run", action="store_true", help="只打印计划，不写库不复制")
    ap.add_argument("--replace", action="store_true",
                    help="替换该条已有附件（默认追加为额外附件）")
    ap.add_argument("--force", action="store_true", help="EndNote 运行中仍强制写库（不推荐）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    out = attach.run(args.lib, args.id, args.pdf, dry_run=args.dry_run,
                     replace=args.replace, force=args.force)
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
        return
    print("目标条目:", (out.get("title") or "")[:70])
    print("附件路径:", out.get("rel_path"))
    if out.get("existing"):
        print("已有附件:", out["existing"])
    if out["dry_run"]:
        print("DRY-RUN：未写库、未复制 PDF")
        return
    print("备份:", out["write"]["backups"])
    print("写后附件:", out.get("rows_after"))
    print("ATTACH DONE")


if __name__ == "__main__":
    main()