# -*- coding: utf-8 -*-
"""联网补全文献元数据（OpenAlex / Crossref）。

流程：读库 -> 按 DOI/标题查找 -> 只补空字段 -> 输出 CSV 报告 -> （可选）写库。
写库走 tx.apply：备份、DROP/重建触发器、FTS 重建、双库双写、失败回滚。
"""

import csv
import difflib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from . import config, db, tx

UA = {"User-Agent": "endnote-library-ops/2 (mailto:researcher@example.com)"}
FILL_FIELDS = [
    "year", "title", "secondary_title", "volume", "number", "pages",
    "abstract", "keywords", "url", "publisher", "author", "language",
]
REPORT_FIELDS = ["id", "title", "field", "old", "new", "source", "confidence"]


def http_json(url, timeout=12, retries=3):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code in (429, 500, 502, 503, 504) and i < retries - 1:
                time.sleep(2 ** i)
                continue
            raise
        except Exception as exc:  # noqa: BLE001
            last = exc
            if i < retries - 1:
                time.sleep(1)
                continue
            raise
    raise last


def norm_title(s):
    s = (s or "").lower()
    s = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _rebuild_abstract(inv):
    if not inv:
        return ""
    positions = {}
    for word, poss in inv.items():
        for pos in poss:
            positions[pos] = word
    return " ".join(positions[k] for k in sorted(positions))


def _authors_to_endnote(authorships):
    out = []
    for a in authorships or []:
        name = (a.get("author") or {}).get("display_name", "")
        if not name:
            continue
        parts = name.split()
        out.append("%s, %s" % (parts[-1], " ".join(parts[:-1]))
                   if len(parts) > 1 else name)
    return "\n".join(out)


def openalex_to_fields(d):
    loc = d.get("primary_location") or {}
    src = loc.get("source") or {}
    bib = d.get("biblio") or {}
    pages = ""
    if bib.get("first_page"):
        pages = str(bib["first_page"])
        if bib.get("last_page"):
            pages += "-" + str(bib["last_page"])
    doi = (d.get("doi") or "").replace("https://doi.org/", "")
    kws = [k.get("display_name", "") for k in (d.get("keywords") or [])
           if k.get("display_name")]
    if not kws:
        kws = [t.get("display_name", "") for t in (d.get("topics") or [])
               if t.get("display_name")]
    return {
        "title": d.get("display_name") or "",
        "author": _authors_to_endnote(d.get("authorships")),
        "year": str(d.get("publication_year") or ""),
        "secondary_title": src.get("display_name") or "",
        "volume": str(bib.get("volume") or ""),
        "number": str(bib.get("issue") or ""),
        "pages": pages,
        "abstract": _rebuild_abstract(d.get("abstract_inverted_index")),
        "keywords": "; ".join(kws),
        "url": loc.get("landing_page_url") or (
            ("https://doi.org/" + doi) if doi else ""),
        "publisher": d.get("publisher") or "",
        "_doi": doi,
    }


def crossref_to_fields(msg):
    authors = []
    for a in msg.get("author") or []:
        family, given = a.get("family", ""), a.get("given", "")
        authors.append("%s, %s" % (family, given) if family and given
                       else (family or given))
    return {
        "title": (msg.get("title") or [""])[0],
        "author": "\n".join(authors),
        "year": str(((msg.get("issued") or {}).get("date-parts")
                     or [[None]])[0][0] or ""),
        "secondary_title": (msg.get("container-title") or [""])[0],
        "volume": str(msg.get("volume") or ""),
        "number": str(msg.get("issue") or ""),
        "pages": str(msg.get("page") or ""),
        "abstract": re.sub(r"<[^>]+>", "", msg.get("abstract") or ""),
        "keywords": "; ".join(msg.get("keyword") or []),
        "url": msg.get("URL") or "",
        "publisher": msg.get("publisher") or "",
        "_doi": msg.get("DOI") or "",
    }


def lookup(doi, title, year, cache):
    """返回 (fields|None, source, confidence)。"""
    if doi:
        key = "doi:" + doi
        if key in cache:
            return cache[key]
        try:
            d = http_json("https://api.openalex.org/works/https://doi.org/"
                          + urllib.parse.quote(doi, safe=""))
            cache[key] = (openalex_to_fields(d), "OpenAlex/DOI", "high")
            return cache[key]
        except Exception:  # noqa: BLE001
            pass
        try:
            msg = http_json("https://api.crossref.org/works/"
                            + urllib.parse.quote(doi, safe=""))["message"]
            cache[key] = (crossref_to_fields(msg), "Crossref/DOI", "high")
            return cache[key]
        except Exception:  # noqa: BLE001
            cache[key] = (None, "DOI 未命中", 0)
            return cache[key]

    key = "title:" + norm_title(title)
    if key in cache:
        return cache[key]
    try:
        q = urllib.parse.urlencode({
            "search": title, "per-page": 5,
            "select": "id,doi,display_name,publication_year,authorships,"
                      "primary_location,biblio,abstract_inverted_index,keywords,topics"})
        data = http_json("https://api.openalex.org/works?" + q)
        target = norm_title(title)
        best, best_ratio = None, 0.0
        for d in data.get("results", []):
            ratio = difflib.SequenceMatcher(
                None, target, norm_title(d.get("display_name"))).ratio()
            try:
                dy = abs(int(d.get("publication_year") or 0) - int(year or 0)) if year else 99
            except (TypeError, ValueError):
                dy = 99
            if ratio > best_ratio and (dy <= 1 or ratio >= 0.97):
                best, best_ratio = d, ratio
        if best and best_ratio >= 0.92:
            conf = "high" if best_ratio >= 0.97 else "medium"
            cache[key] = (openalex_to_fields(best), "OpenAlex/标题", conf)
            return cache[key]
    except Exception as exc:  # noqa: BLE001
        print("  标题查询失败:", exc)
    cache[key] = (None, "标题未匹配", 0)
    return cache[key]


def collect(con, limit=0):
    rows = con.execute(
        "SELECT r.id,r.title,r.author,r.year,r.secondary_title,r.volume,"
        "r.number,r.pages,r.abstract,r.keywords,r.url,r.publisher,r.language,"
        "COALESCE(rw.clean_doi,'') "
        "FROM refs r LEFT JOIN ret_watch rw ON rw.refs_id=r.id ORDER BY r.id"
    ).fetchall()
    keys = ["id", "title", "author", "year", "secondary_title", "volume",
            "number", "pages", "abstract", "keywords", "url", "publisher",
            "language", "doi"]
    records = [dict(zip(keys, r)) for r in rows]
    return records[:limit] if limit else records


def build_changes(records, cache=None, sleep=0.2):
    cache = {} if cache is None else cache
    changes = []
    stats = {"high": 0, "medium": 0, "none": 0}
    for rec in records:
        fields, source, conf = lookup(
            (rec["doi"] or "").strip(), rec["title"], str(rec["year"] or ""), cache)
        if not fields:
            stats["none"] += 1
            changes.append({"id": rec["id"], "title": rec["title"], "field": "-",
                            "old": "", "new": "", "source": source,
                            "confidence": "-"})
            continue
        stats[conf] += 1
        for col in FILL_FIELDS:
            old = rec.get(col) or ""
            new = fields.get(col) or ""
            if not str(old).strip() and str(new).strip():
                changes.append({"id": rec["id"], "title": rec["title"], "field": col,
                                "old": old, "new": new, "source": source,
                                "confidence": conf})
        if not (rec["doi"] or "").strip() and fields.get("_doi"):
            changes.append({"id": rec["id"], "title": rec["title"],
                            "field": "clean_doi(ret_watch)", "old": "",
                            "new": fields["_doi"], "source": source,
                            "confidence": conf})
        if sleep:
            time.sleep(sleep)
    return changes, stats


def read_report(path):
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_report(path, changes):
    if not path:
        return None
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=REPORT_FIELDS)
        w.writeheader()
        for ch in changes:
            w.writerow({k: str(ch.get(k, ""))[:500] for k in REPORT_FIELDS})
    return path


def apply_changes(lib, changes, force=False, backup_suffix="enrich"):
    """把 changes 里 field != '-' 的条目写库。"""
    fills = [c for c in changes if c.get("field") and c["field"] != "-"]
    if not fills:
        return {"ok": True, "written": 0, "note": "无字段可写"}
    ref_updates, doi_updates = {}, {}
    for ch in fills:
        rid = int(ch["id"])
        if str(ch["field"]).startswith("clean_doi"):
            doi_updates[rid] = ch["new"]
        else:
            ref_updates.setdefault(rid, {})[ch["field"]] = ch["new"]

    def work(con):
        for rid, vals in ref_updates.items():
            sets = ",".join("%s=?" % k for k in vals)
            con.execute("UPDATE refs SET %s WHERE id=?" % sets,
                        list(vals.values()) + [rid])
        for rid, doi in doi_updates.items():
            con.execute("UPDATE ret_watch SET clean_doi=? WHERE refs_id=?",
                        (doi, rid))
        try:
            con.execute("INSERT INTO tag_members(tag_members) VALUES('rebuild')")
        except Exception:  # noqa: BLE001  FTS 表不存在时跳过
            pass

    res = tx.apply(lib, work, backup_suffix=backup_suffix, force=force)
    res.update({"written": len(fills), "records": len(ref_updates)})
    return res


def run(lib=None, apply=False, report="", from_report="", limit=0, force=False,
        network=True):
    p = config.require_layout(lib)
    if from_report and os.path.isfile(from_report):
        changes = read_report(from_report)
        stats = None
        records = None
    else:
        if not network:
            raise RuntimeError("没有 --from-report 时必须联网查询")
        con = db.connect(p["sdb"])
        try:
            records = collect(con, limit)
        finally:
            con.close()
        changes, stats = build_changes(records)
    fills = [c for c in changes if str(c.get("field")) != "-"]
    result = {
        "records": len(records) if records is not None else None,
        "stats": stats,
        "changes": len(changes),
        "fills": len(fills),
        "fill_records": len({str(c["id"]) for c in fills}),
        "fields": _field_histogram(fills),
        "report": write_report(report, changes) if report else None,
        "dry_run": not apply,
    }
    if apply:
        result["write"] = apply_changes(lib, changes, force=force)
    return result


def _field_histogram(fills):
    out = {}
    for ch in fills:
        out[ch["field"]] = out.get(ch["field"], 0) + 1
    return out