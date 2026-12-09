#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EndNote 库健康检查（只读）。

用法：
  python endnote_doctor.py                 # 人类可读报告
  python endnote_doctor.py --json          # 机器可读（插件用）
  python endnote_doctor.py --probe         # 额外做一次写锁探测（不写入）

检查项：配置来源、.enl / sdb.eni 计数与完整性、触发器数量、双库一致性、
EndNote 进程、PDF 附件与缺失文件、当前是否可写。
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from endnote import doctor, utils  # noqa: E402


def main():
    utils.ensure_utf8_stdout()
    ap = argparse.ArgumentParser(description="EndNote 库健康检查（只读）")
    ap.add_argument("--lib", default=None, help="主库 .enl（默认读 config.json）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--no-compare", action="store_true", help="跳过双库逐项比较")
    ap.add_argument("--probe", action="store_true", help="做一次写锁探测")
    args = ap.parse_args()
    info = doctor.status(args.lib, probe=args.probe, compare=not args.no_compare)
    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2, default=str))
    else:
        print(doctor.report_text(info))
    if info.get("fatal"):
        sys.exit(2)


if __name__ == "__main__":
    main()