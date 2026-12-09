# -*- coding: utf-8 -*-
"""批量导入文献（含 PDF 与分组）。

与旧版 enl_import.py 的差异：
- 写库走 tx.apply：.enl 与 sdb.eni 双写同一逻辑操作，不再用文件复制同步；
- 写前检测 EndNote 进程，默认拒绝；
- PDF 先复制、再提交数据库，提交失败会清理已复制文件，不留悬空引用；
- 支持 DOI / 标题查重，默认跳过重复条目；
- 支持 --json 输出，便于插件调用。
"""

import json
import os
import re
import shutil
import time

from . import config, db, groups, tx

REQUIRED = ("authors", "year", "title")


class ImportError_(RuntimeError):
    pass


def load_papers(path, pdf_dir=None):
    with open(path, encoding="utf-8-sig") as f:
        papers = json.load(f)
    if not isinstance(papers, list) or not papers:
        raise ImportError_("papers.json 必须是非空数组")
    for i, p in enumerate(papers):
        # 兼容两种作者写法：authors 数组 / author 分号字符串
        if not p.get("authors") and p.get("author"):
            p["authors"] = [a.strip() for a in str(p["author"]).split(";") if a.strip()]
        if p.get("pdf") and pdf_dir and not os.path.isabs(p["pdf"]):
            p["pdf"] = os.path.join(pdf_dir, p["pdf"])
        for k in REQUIRED:
            if not p.get(k):
                raise ImportError_("第 %d 条缺必填字段 %s" % (i + 1, k))
        if p.get("pdf") and not os.path.isfile(p["pdf"]):
            raise ImportError_("第 %d 条 PDF 不存在: %s" % (i + 1, p["pdf"]))
    return papers


def author_key(authors):
    """refs_ord 排序键：姓大写 + 名首字母，三个空格连接。无逗号时按单词猜。"""
    parts = []
    for a in authors:
        a = (a or "").strip()
        if not a:
            continue
        if "," in a:
            last, first = a.split(",", 1)
        else:
            words = a.split()
            last, first = (words[-1], " ".join(words[:-1])) if len(words) > 1 else (a, "")
        inits = "".join(w[0].upper() for w in first.split() if w)
        parts.append((last.strip().upper() + " " + inits).strip())
    return "   ".join(parts) + "   "


def new_pdf_dir(root):
    """当日不重复的 PDF 子目录名 YYYYMMDDnn。"""
    day = time.strftime("%Y%m%d")
    n = 1
    while os.path.exists(os.path.join(root, day + "%02d" % n)):
        n += 1
    return day + "%02d" % n


def _norm_title(s):
    s = (s or "").lower()
    s = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _existing_index(con):
    """返回 (doi->id, normalized_title->id) 用于查重。"""
    doi_map, title_map = {}, {}
    for rid, title in con.execute("SELECT id, title FROM refs"):
        if title:
            title_map.setdefault(_norm_title(title), rid)
    try:
        for rid, doi in con.execute(
                "SELECT refs_id, clean_doi FROM ret_watch "
                "WHERE TRIM(COALESCE(clean_doi,'')) <> ''"):
            if doi:
                doi_map.setdefault(doi.strip().lower(), rid)
    except Exception:  # noqa: BLE001
        pass
    return doi_map, title_map


def build_plan(lib, papers, group=None, group_name=None, skip_duplicates=True):
    p = config.require_layout(lib)
    con = db.connect(p["sdb"])
    try:
        base_id = con.execute("SELECT COALESCE(MAX(id),0) FROM refs").fetchone()[0]
        base_stamp = con.execute(
            "SELECT COALESCE(MAX(rec_stamp),0) FROM ref_props").fetchone()[0]
        gid, gspec, gmembers = (None, None, [])
        if group is not None or group_name:
            gid, gspec, gmembers = groups.resolve(con, group_id=group,
                                                 group_name_=group_name)
        doi_map, title_map = _existing_index(con)
        items, duplicates = [], []
        next_id = base_id + 1
        for i, ppr in enumerate(papers):
            doi = (ppr.get("doi") or "").strip().lower()
            hit = doi_map.get(doi) if doi else None
            if hit is None:
                hit = title_map.get(_norm_title(ppr["title"]))
            item = {"index": i, "title": ppr["title"],
                    "pdf": os.path.basename(ppr["pdf"]) if ppr.get("pdf") else "-",
                    "duplicate_of": hit}
            if hit is not None:
                duplicates.append(item)
                if skip_duplicates:
                    continue
            item["id"] = next_id
            next_id += 1
            items.append(item)
        return {
            "pdf_dir": new_pdf_dir(p["pdf"]),
            "group_id": gid,
            "group_name": groups.group_name(gspec) if gspec else None,
            "group_members": len(gmembers),
            "base_id": base_id,
            "base_stamp": base_stamp,
            "items": items,
            "duplicates": duplicates,
            "counts": db.counts(con),
        }
    finally:
        con.close()


def _insert_all(con, plan, papers):
    by_index = {it["index"]: it for it in plan["items"]}
    now = int(time.time())
    for i, ppr in enumerate(papers):
        it = by_index.get(i)
        if it is None:
            continue
        rid = it["id"]
        doi = (ppr.get("doi") or "").strip()
        url = ppr.get("url") or ("https://doi.org/" + doi if doi else "")
        con.execute(
            "INSERT INTO refs (id, reference_type, author, year, title, pages,"
            " secondary_title, volume, number, keywords, abstract, url,"
            " electronic_resource_number, language, record_last_updated)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (rid, ppr.get("rtype", 0), "\r".join(ppr["authors"]), ppr["year"],
             ppr["title"], ppr.get("pages", ""), ppr.get("secondary_title", ""),
             ppr.get("volume", ""), ppr.get("number", ""), ppr.get("keywords", ""),
             ppr.get("abstract", ""), url, doi, ppr.get("language", "en"), now))
        con.execute("INSERT INTO refs_ord (ro_trash_state, ro_key_3, ro_key_2, ro_id)"
                    " VALUES (0,?,?,?)",
                    (str(ppr["year"]), author_key(ppr["authors"]), rid))
        con.execute("INSERT INTO ref_props (refs_id, rec_stamp) VALUES (?,?)",
                    (rid, plan["base_stamp"] + 1 + i))
        con.execute(
            "INSERT INTO ret_watch (refs_id, retwatch_status, clean_doi, clean_pmid,"
            " clean_version, retwatch_id, retwatch_reason, retwatch_url)"
            " VALUES (?,?,?,'',1,0,'','')", (rid, 4, doi))
        if ppr.get("pdf"):
            con.execute("INSERT INTO file_res (refs_id, file_path, file_type, file_pos)"
                        " VALUES (?,?,1,0)",
                        (rid, plan["pdf_dir"] + "/" + os.path.basename(ppr["pdf"])))
        try:
            con.execute("INSERT INTO tag_members (rowid, tag_ids) VALUES (?, '')", (rid,))
        except Exception:  # noqa: BLE001  FTS 表缺失时跳过
            pass
    if plan["items"]:
        new_ids = [it["id"] for it in plan["items"]]
        con.execute("UPDATE sqlite_sequence SET seq=? WHERE name='refs'",
                    (max(new_ids),))
        if plan["group_id"] is not None:
            tx.set_group_members(con, plan["group_id"], add=new_ids)


def run(lib, papers, group=None, group_name=None, dry_run=True, force=False,
        skip_duplicates=True, backup_suffix="import"):
    p = config.require_layout(lib)
    plan = build_plan(lib, papers, group, group_name, skip_duplicates)
    plan["counts"] = plan.get("counts") or {}
    result = {"plan": {k: v for k, v in plan.items() if k != "items"},
              "items": plan["items"], "duplicates": plan["duplicates"],
              "dry_run": dry_run}
    if dry_run:
        return result
    if not plan["items"]:
        result["ok"] = True
        result["note"] = "没有需要导入的条目（全部重复或被跳过）"
        return result

    dst_dir = os.path.join(p["pdf"], plan["pdf_dir"])
    copied = []
    try:
        if any(ppr.get("pdf") for ppr in papers):
            os.makedirs(dst_dir, exist_ok=True)
            for it in plan["items"]:
                ppr = papers[it["index"]]
                if ppr.get("pdf"):
                    target = os.path.join(dst_dir, os.path.basename(ppr["pdf"]))
                    shutil.copy2(ppr["pdf"], target)
                    copied.append(target)
        before = {k: v for k, v in plan["counts"].items() if v is not None}

        def work(con):
            _insert_all(con, plan, papers)
            after = db.counts(con)
            for table in ("refs", "file_res"):
                if table in before and before[table] is not None:
                    delta = after[table] - before[table]
                    expect = len(plan["items"]) if table == "refs" else len(copied)
                    if delta != expect:
                        raise tx.WriteError(
                            "%s 计数增量 %d != 预期 %d" % (table, delta, expect))

        res = tx.apply(lib, work, backup_suffix=backup_suffix, force=force)
        result.update({"ok": True, "new_ids": [it["id"] for it in plan["items"]],
                       "pdf_dir": dst_dir if copied else None,
                       "write": res})
        con = db.connect(p["sdb"])
        try:
            ids = [it["id"] for it in plan["items"]]
            result["post_counts"] = db.counts(con)
            result["group_members_after"] = (
                len(groups.resolve(con, plan["group_id"])[2])
                if plan["group_id"] is not None else None)
            result["imported_in_db"] = len(
                [r for r in con.execute(
                    "SELECT id FROM refs WHERE id IN (%s)" % ",".join(map(str, ids)))])
        finally:
            con.close()
        return result
    except BaseException:
        for path in copied:
            try:
                os.remove(path)
            except OSError:
                pass
        raise