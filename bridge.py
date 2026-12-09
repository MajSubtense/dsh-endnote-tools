#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""JSON bridge between the DSH EndNote tools plugin and the `endnote` package.

Protocol (one call per process):
  stdin : {"command": "<name>", "args": {...}}
  stdout: {"ok": true, "data": ...} | {"ok": false, "error": "...", "type": "..."}

The bridge is the only Node <-> Python seam: it keeps the plugin dependency-free
and lets the Python package stay importable on its own (CLI / tests / scripts).

Environment:
  ENDNOTE_HOME        directory containing the `endnote` package
                      (optional; searched in this order: ENDNOTE_HOME,
                      this plugin directory, its parent)
                      ENDNOTE_SKILL_DIR is still accepted as a legacy alias.
  ENDNOTE_DEBUG=1     include a traceback in error envelopes
"""

import json
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))


def _package_root():
    """First candidate directory that actually contains an `endnote` package."""
    candidates = []
    env = os.environ.get("ENDNOTE_HOME") or os.environ.get("ENDNOTE_SKILL_DIR")
    if env:
        candidates.append(env)
    candidates.extend([HERE, os.path.dirname(HERE)])
    for candidate in candidates:
        if os.path.isdir(os.path.join(candidate, "endnote")):
            return candidate
    return os.path.dirname(HERE)


PACKAGE_ROOT = _package_root()
if PACKAGE_ROOT not in sys.path:
    sys.path.insert(0, PACKAGE_ROOT)

from endnote import attach, citations, config, db, doctor, groups, importer, refs, sync, utils  # noqa: E402


def _open_sdb(lib):
    paths = config.paths(lib)
    return paths, db.connect(paths["sdb"])


def _titles(con, ids):
    ids = list(ids)
    if not ids:
        return {}
    placeholders = ",".join("?" * len(ids))
    return {row[0]: row[1] for row in con.execute(
        "SELECT id, title FROM refs WHERE id IN (%s)" % placeholders, ids)}


def cmd_status(a):
    return doctor.status(a.get("lib"), probe=True, compare=True)


def cmd_search(a):
    _, con = _open_sdb(a.get("lib"))
    try:
        field = a.get("field") or "all"
        limit = int(a.get("limit") or 10)
        rows = refs.search(con, a["query"], field, limit)
        return {"query": a["query"], "field": field, "total_refs": refs.total(con),
                "returned": len(rows), "results": rows}
    finally:
        con.close()


def cmd_detail(a):
    paths = config.require_layout(a.get("lib"))
    con = db.connect(paths["sdb"])
    try:
        return refs.detail(con, paths, int(a["id"]))
    finally:
        con.close()


def cmd_groups(a):
    paths, con = _open_sdb(a.get("lib"))
    try:
        if a.get("group_id") is not None or a.get("group_name"):
            gid, spec, members = groups.resolve(
                con, group_id=a.get("group_id"), group_name_=a.get("group_name"))
            members = sorted(members)
            titles = _titles(con, members)
            return {"group_id": gid, "name": groups.group_name(spec) if spec else None,
                    "rule": groups.group_rule(spec) if spec else "",
                    "count": len(members),
                    "members": [{"id": mid, "title": titles.get(mid)} for mid in members]}
        listing = groups.list_groups(con, with_members=bool(a.get("with_members")))
        return {"total_groups": len(listing), "groups": listing}
    finally:
        con.close()


def _normalize_papers(papers, pdf_dir):
    out = []
    for i, p in enumerate(papers):
        if not isinstance(p, dict):
            raise ValueError("papers[%d] 不是对象" % i)
        item = dict(p)
        if not item.get("authors") and item.get("author"):
            item["authors"] = [x.strip() for x in str(item["author"]).split(";") if x.strip()]
        if item.get("pdf") and pdf_dir and not os.path.isabs(item["pdf"]):
            item["pdf"] = os.path.join(pdf_dir, item["pdf"])
        for key in importer.REQUIRED:
            if not item.get(key):
                raise ValueError("papers[%d] 缺必填字段 %s" % (i, key))
        out.append(item)
    return out


def cmd_import(a):
    papers = _normalize_papers(a.get("papers") or [], a.get("pdf_dir"))
    return importer.run(
        a.get("lib"), papers,
        group=a.get("group_id"), group_name=a.get("group_name"),
        dry_run=bool(a.get("dry_run", True)), force=bool(a.get("force", False)))


def cmd_attach(a):
    return attach.run(
        a.get("lib"), int(a["id"]), a["pdf"],
        dry_run=bool(a.get("dry_run", True)),
        replace=bool(a.get("replace", False)),
        force=bool(a.get("force", False)))


def cmd_cite(a):
    paths, con = _open_sdb(a.get("lib"))
    try:
        if a.get("refs_md"):
            mapping, unmatched_md = citations.build_map_from_md(a["refs_md"], con)
        elif a.get("map_json"):
            mapping, unmatched_md = citations.load_map(a["map_json"]), []
        else:
            raise ValueError("需要 refs_md 或 map_json 之一")
        unmatched = sorted(int(n) for n, info in mapping.items() if not info.get("id"))
        duplicate = {str(n): info["duplicate_ids"] for n, info in mapping.items()
                     if info.get("duplicate_ids")}
        result = citations.convert(
            a["docx"], mapping, a.get("lib"),
            dry_run=bool(a.get("dry_run", True)))
        result["mapping_size"] = len(mapping)
        result["unmatched_numbers"] = unmatched
        result["unmatched_md_entries"] = unmatched_md[:20]
        result["ambiguous_numbers"] = duplicate
        return result
    finally:
        con.close()


def cmd_sync(a):
    direction = (a.get("direction") or "check").lower()
    if direction in ("", "check", "diff", "compare"):
        return sync.compare(a.get("lib"))
    return sync.sync(a.get("lib"), direction,
                     force=bool(a.get("force", False)),
                     dry_run=bool(a.get("dry_run", True)))


COMMANDS = {
    "status": cmd_status,
    "search": cmd_search,
    "detail": cmd_detail,
    "groups": cmd_groups,
    "import": cmd_import,
    "attach": cmd_attach,
    "cite": cmd_cite,
    "sync": cmd_sync,
}


def main():
    utils.ensure_utf8_stdout()
    try:
        raw = sys.stdin.buffer.read().decode("utf-8-sig")
        request = json.loads(raw or "{}")
    except ValueError as exc:
        print(json.dumps({"ok": False, "error": "invalid request JSON: %s" % exc,
                          "type": "BridgeError"}, ensure_ascii=False))
        return 0
    command = request.get("command")
    args = request.get("args") or {}
    handler = COMMANDS.get(command)
    if handler is None:
        print(json.dumps({"ok": False, "error": "unknown command: %r" % command,
                          "type": "BridgeError"}, ensure_ascii=False))
        return 0
    try:
        data = handler(args)
        print(json.dumps({"ok": True, "data": data}, ensure_ascii=False, default=str))
        return 0
    except Exception as exc:  # noqa: BLE001 - the envelope carries the failure
        envelope = {"ok": False, "error": str(exc), "type": exc.__class__.__name__}
        if os.environ.get("ENDNOTE_DEBUG"):
            envelope["trace"] = traceback.format_exc()
        print(json.dumps(envelope, ensure_ascii=False))
        return 0


if __name__ == "__main__":
    sys.exit(main())
