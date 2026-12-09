#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Word 纯文本引用 [n] 转 EndNote 临时引用 {作者, 年份 #记录号}。

用法：
  # 直接给映射文件
  python docx_citations_to_endnote.py --paper 论文.docx --map refmap.json --dry-run
  python docx_citations_to_endnote.py --paper 论文.docx --map refmap.json --lib <库.enl>
  # 或直接从 Markdown 文献表自动建映射（按标题精确匹配）
  python docx_citations_to_endnote.py --paper 论文.docx --md-refs md/12_References.md --dry-run

只替换 REFERENCES 标题之前的正文；写前自动备份（.bak.endnote-时间戳）；
兼容旧用法：设置 DRYRUN=1 等价于 --dry-run。
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from endnote import citations, config, db, utils  # noqa: E402


def main():
    utils.ensure_utf8_stdout()
    ap = argparse.ArgumentParser(description="Word 纯文本引用转 EndNote 临时引用")
    ap.add_argument("--paper", required=True, help="论文 .docx 路径")
    ap.add_argument("--map", dest="map_json", default=None,
                    help="编号到 RecID 的映射 JSON（{\"1\": {\"id\": 343, ...}}）")
    ap.add_argument("--md-refs", default=None,
                    help="Markdown 文献表路径（自动按标题匹配建映射，与 --map 二选一）")
    ap.add_argument("--lib", default=None, help="主库 .enl（默认读 config.json）")
    ap.add_argument("--dry-run", action="store_true", help="只报告，不写入")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    dry_run = args.dry_run or os.environ.get("DRYRUN") == "1"
    if not args.map_json and not args.md_refs:
        ap.error("需要 --map 或 --md-refs")

    paths = config.paths(args.lib)
    if args.md_refs:
        con = db.connect(paths["sdb"])
        try:
            mapping, unmatched = citations.build_map_from_md(args.md_refs, con)
        finally:
            con.close()
        if unmatched:
            print("警告：%d 条 Markdown 文献没能唯一匹配，以下引用会被跳过：" % len(unmatched))
            for u in unmatched:
                print("  [%s] %s" % (u["num"], u["reason"]))
    else:
        mapping = citations.load_map(args.map_json)
        unmatched = []

    out = citations.convert(args.paper, mapping, lib=args.lib, dry_run=dry_run)
    out["unmatched_md_refs"] = unmatched
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
    else:
        print("替换处数:", out["replaced"])
        for ch in out["changes"]:
            print("  [%s] -> %s" % (ch["raw"], ch["new"]))
        if out["cross_run"]:
            print("警告：文本层有 %d 组方括号，但只替换了 %d 处——"
                  "%d 组引用可能被 Word 拆到了多个 run，需要人工检查。"
                  % (out["text_bracket_groups_before"], out["replaced"],
                     out["text_bracket_groups_before"] - out["replaced"]))
        if out["residual_brackets_after"]:
            print("警告：REFERENCES 之前仍残留 %d 组方括号" % out["residual_brackets_after"])
        if dry_run:
            print("DRY-RUN：未写入")
        else:
            print("已写入，备份:", out.get("backup"))
    if out.get("residual_brackets_after") and not dry_run:
        sys.exit(2)


if __name__ == "__main__":
    main()