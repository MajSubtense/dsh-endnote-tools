# -*- coding: utf-8 -*-
"""文献记录读取、检索与 PDF 路径。"""

import os
import urllib.parse

SEARCH_FIELDS = {
    "title": ["title"],
    "author": ["author"],
    "year": ["year"],
    "keywords": ["keywords"],
    "abstract": ["abstract"],
}
SEARCH_FIELDS["all"] = ["title", "author", "year", "keywords", "abstract",
                        "secondary_title", "publisher", "url", "notes"]

BRIEF_FIELDS = ["id", "title", "author", "year", "secondary_title",
                "keywords", "url"]


def _clean(value):
    if isinstance(value, str):
        return value.replace("\r\n", "\n").replace("\r", "\n").strip()
    return value


def to_dict(row, fields=None):
    if fields is None:
        fields = list(row.keys())
    return {f: _clean(row[f]) for f in fields if f in row.keys()}


def total(con):
    return con.execute("SELECT COUNT(*) FROM refs").fetchone()[0]


def year_range(con):
    lo, hi = con.execute(
        "SELECT MIN(year), MAX(year) FROM refs WHERE year <> ''").fetchone()
    return [lo, hi]


def pdf_paths(con, lib_paths, ref_id):
    rows = con.execute(
        "SELECT file_path FROM file_res WHERE refs_id=? AND file_type=1 "
        "ORDER BY file_pos", (ref_id,)).fetchall()
    root = lib_paths["pdf"]
    return [os.path.join(root, r[0]).replace("\\", "/") for r in rows if r[0]]


def search(con, query, field="all", limit=20):
    fields = SEARCH_FIELDS[field]
    like = "%" + (query or "").lower() + "%"
    clauses = ["lower(coalesce(%s,'')) LIKE ?" % f for f in fields]
    sql = ("SELECT " + ",".join(BRIEF_FIELDS) + " FROM refs WHERE ("
           + " OR ".join(clauses) + ") ORDER BY year DESC, id DESC LIMIT ?")
    rows = con.execute(sql, [like] * len(fields) + [int(limit)]).fetchall()
    out = []
    for r in rows:
        d = to_dict(r, BRIEF_FIELDS)
        d["pdf_count"] = con.execute(
            "SELECT COUNT(*) FROM file_res WHERE refs_id=? AND file_type=1",
            (r["id"],)).fetchone()[0]
        out.append(d)
    return out


def detail(con, lib_paths, ref_id):
    row = con.execute("SELECT * FROM refs WHERE id=?", (ref_id,)).fetchone()
    if not row:
        raise LookupError("没有 id=%s 的文献" % ref_id)
    d = to_dict(row)
    d = {k: v for k, v in d.items() if v not in (None, "", 0)}
    d.setdefault("id", ref_id)
    d["pdf_paths"] = pdf_paths(con, lib_paths, ref_id)
    if d.get("url"):
        d["url_decoded"] = urllib.parse.unquote(d["url"])
    row_w = con.execute(
        "SELECT clean_doi, clean_pmid FROM ret_watch WHERE refs_id=?",
        (ref_id,)).fetchone()
    if row_w:
        d["doi"] = row_w[0] or None
        d["pmid"] = row_w[1] or None
    return d
