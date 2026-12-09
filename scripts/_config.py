#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""兼容层：旧脚本 import _config 时仍可用。

新代码请直接 `from endnote import config, db, groups, ...`。
本文件只是把旧 API 转接到端到端包（endnote/）上的薄壳，方便已有脚本平滑迁移。
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
if SKILL_ROOT not in sys.path:
    sys.path.insert(0, SKILL_ROOT)

from endnote import config as _config  # noqa: E402
from endnote import db as _db  # noqa: E402
from endnote import groups as _groups  # noqa: E402

COLLATIONS = _db.COLLATIONS
CONFIG_PATH = str(_config.DEFAULT_CONFIG)


def load_lib():
    """读 config.json / ENDNOTE_LIB，返回主库 .enl 路径。"""
    return _config.resolve_lib()


def sdb_path(enl):
    return _config.paths(enl)["sdb"]


def pdf_root(enl):
    return _config.paths(enl)["pdf"]


def connect(path, readonly=True):
    return _db.connect(path, readonly=readonly)


def pack_members(ids):
    return _groups.pack_members(ids)


def unpack_members(blob):
    return _groups.unpack_members(blob)


def new_pdf_dir(root):
    from endnote import importer
    return importer.new_pdf_dir(root)