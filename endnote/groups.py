# -*- coding: utf-8 -*-
"""EndNote 分组（groups 表）读写。

members 是二进制 BLOB：
    大端 uint32 版本(2) + 小端 uint32 数量 N + N 个小端 uint32 refs.id
spec 是 UTF-8 XML，<name>组名</name>、<rule>TYPE;3</rule>（3=手动组）。
"""

import re
import struct

_NAME_RE = re.compile(r"<name>(.*?)</name>", re.S)
_RULE_RE = re.compile(r"<rule>(.*?)</rule>", re.S)


def pack_members(ids):
    ids = [int(i) for i in ids]
    return struct.pack(">I", 2) + struct.pack("<I", len(ids)) + \
        b"".join(struct.pack("<I", i) for i in ids)


def unpack_members(blob):
    if not isinstance(blob, (bytes, bytearray)) or len(blob) < 8:
        return []
    n = struct.unpack("<I", blob[4:8])[0]
    if len(blob) < 8 + n * 4:
        return []
    return [struct.unpack("<I", blob[8 + i * 4:12 + i * 4])[0] for i in range(n)]


def spec_text(spec):
    if isinstance(spec, (bytes, bytearray)):
        return bytes(spec).decode("utf-8", "replace")
    return spec or ""


def group_name(spec):
    m = _NAME_RE.search(spec_text(spec))
    return m.group(1) if m else "?"


def group_rule(spec):
    m = _RULE_RE.search(spec_text(spec))
    return m.group(1) if m else ""


def list_groups(con, with_members=False):
    out = []
    for gid, spec, members in con.execute(
            "SELECT group_id, spec, members FROM groups ORDER BY group_id"):
        ids = unpack_members(members)
        item = {"id": gid, "name": group_name(spec),
                "rule": group_rule(spec), "n": len(ids)}
        if with_members:
            item["members"] = sorted(ids)
        out.append(item)
    return out


def resolve(con, group_id=None, group_name_=None):
    """按 id 或名字找分组，返回 (group_id, spec, members_list)。"""
    if group_id is None and not group_name_:
        return None
    if group_id is not None:
        row = con.execute(
            "SELECT group_id, spec, members FROM groups WHERE group_id=?",
            (int(group_id),)).fetchone()
        if not row:
            raise LookupError("没有 group_id=%s 的分组" % group_id)
        return row[0], row[1], unpack_members(row[2])
    for gid, spec, members in con.execute(
            "SELECT group_id, spec, members FROM groups"):
        if group_name(spec) == group_name_:
            return gid, spec, unpack_members(members)
    raise LookupError("没有名为 %r 的分组" % group_name_)


def normalized(ids, add=(), remove=()):
    """在既有顺序上追加/移除成员，保持顺序、去重。"""
    seen = set(int(i) for i in ids)
    out = [int(i) for i in ids]
    for i in add:
        i = int(i)
        if i not in seen:
            out.append(i)
            seen.add(i)
    if remove:
        drop = set(int(i) for i in remove)
        out = [i for i in out if i not in drop]
    return out
