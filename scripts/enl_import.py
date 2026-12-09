#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把新文献批量导入 EndNote 库（含 PDF 附件与分组）。

用法：
  python enl_import.py --papers papers.json --group 9
  python enl_import.py --papers papers.json --group-name "Machine Learning" --dry-run
  python enl_import.py --papers papers.json --json

papers.json 是数组，authors / year / title 必填：
  {"authors": ["Branco, Paula", "Torgo, Luis"], "year": "2019",
   "title": "...", "secondary_title": "Neurocomputing", "volume": "343",
   "pages": "76-99", "doi": "10.1016/...", "pdf": "<PDF 路径>"}

写库前会检测 EndNote 进程（运行中默认拒绝，--force 可强写），
默认按 DOI/标题跳过重复条目（--no-skip-duplicates 可关闭）。
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from endnote import importer, utils  # noqa: E402


def main():
    utils.ensure_utf8_stdout()
    ap = argparse.ArgumentParser(description="EndNote 批量导入文献（含 PDF 与分组）")
    ap.add_argument("--papers", required=True, help="papers.json 路径")
    ap.add_argument("--pdf-dir", default=None,
                    help="papers.json 里 pdf 为相对路径时的基准目录")
    ap.add_argument("--lib", default=None, help="主库 .enl（默认读 config.json）")
    ap.add_argument("--group", type=int, default=None, help="目标分组 group_id")
    ap.add_argument("--group-name", default=None, help="目标分组名（与 --group 二选一）")
    ap.add_argument("--dry-run", action="store_true", help="只打印计划，不写库不复制")
    ap.add_argument("--no-skip-duplicates", action="store_true",
                    help="不跳过库中已存在的 DOI/同标题条目")
    ap.add_argument("--force", action="store_true", help="EndNote 运行中仍强制写库（不推荐）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    papers = importer.load_papers(args.papers, pdf_dir=args.pdf_dir)
    out = importer.run(args.lib, papers, group=args.group,
                       group_name=args.group_name, dry_run=args.dry_run,
                       force=args.force,
                       skip_duplicates=not args.no_skip_duplicates)
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
        return
    plan = out["plan"]
    print("计划导入 %d 条（分组: %s, PDF 子目录: %s）" % (
        len(out["items"]), plan.get("group_name") or "不进分组", plan.get("pdf_dir")))
    for it in out["items"]:
        print("  id=%d  %s  pdf=%s" % (it["id"], it["title"][:60], it["pdf"]))
    for dup in out["duplicates"]:
        print("  跳过重复: %s (库中 id=%s)" % (dup["title"][:60], dup["duplicate_of"]))
    if out["dry_run"]:
        print("DRY-RUN：未写库、未复制 PDF")
        return
    print("新 id:", out["new_ids"])
    print("写后计数:", out["post_counts"])
    if out.get("group_members_after") is not None:
        print("分组成员数:", out["group_members_after"])
    print("备份:", out["write"]["backups"])
    print("IMPORT DONE")


if __name__ == "__main__":
    main()