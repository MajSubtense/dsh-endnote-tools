# -*- coding: utf-8 -*-
"""Word 文档里的纯文本引用 [n] / [1-3] / [1,5] 转 EndNote 临时引用。

改进点（相对旧版 docx_citations_to_endnote.py）：
- 只读库改成 sdb.eni 的 immutable 快照，EndNote 开着也能转；
- 可直接从 Markdown 文献表建映射（--md-refs），不必先手工做 refmap.json；
- 检测"引用被 Word 拆到多个 run"的情况，避免静默漏改；
- 只替换 REFERENCES 标题之前的正文；备份带时间戳；检测文件被 Word 占用。
"""

import json
import os
import re
import shutil
import zipfile

from . import config, db, utils


class ConvertError(RuntimeError):
    pass


def first_author_last(author):
    first = re.split(r"[\r\n]", author or "")[0].strip()
    return first.split(",")[0].strip()


def expand_numbers(s):
    nums = []
    for part in re.split(r"\s*,\s*", s.strip()):
        part = part.strip()
        m = re.match(r"^(\d+)\s*[-\u2013]\s*(\d+)$", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if b < a:
                raise ConvertError("引用区间倒置: %r" % part)
            nums.extend(range(a, b + 1))
        elif part.isdigit():
            nums.append(int(part))
        else:
            raise ConvertError("无法解析引用: %r" % part)
    return nums


CITE_PAT = re.compile(r"\[(\d+(?:\s*[-\u2013]\s*\d+)?(?:\s*,\s*\d+(?:\s*[-\u2013]\s*\d+)?)*)\]")
HEADING_PAT = re.compile(r"<w:t[^>]*>\s*(?:REFERENCES|References|参考文献)\s*</w:t>")
TAG_PAT = re.compile(r"<[^>]+>")


def load_map(path):
    with open(path, encoding="utf-8-sig") as f:
        raw = json.load(f)
    out = {}
    for num, info in raw.items():
        out[int(num)] = {"id": int(info["id"]),
                         "title": info.get("title", "")}
    return out


# ---- 从 Markdown 文献表自动建映射 ----------------------------------------

def parse_md_refs(md_path):
    """解析形如 "[1] Author A, Author B. Title. Journal, 2020." 的条目。"""
    with open(md_path, encoding="utf-8-sig") as f:
        text = f.read()
    out, current, buf = {}, None, []
    for line in text.splitlines():
        m = re.match(r"^\s*\[(\d+)\]\s*(.*)$", line)
        if m:
            if current is not None:
                out[current] = " ".join(buf).strip()
            current, buf = int(m.group(1)), [m.group(2)]
        elif current is not None and line.strip() and not line.startswith("#"):
            buf.append(line.strip())
    if current is not None:
        out[current] = " ".join(buf).strip()
    return out


def norm_text(s):
    s = TAG_PAT.sub(" ", s or "")  # 去掉 <sup>、<i> 等行内标记
    s = s.lower()
    s = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


DOI_PAT = re.compile(r"10\.\d{4,9}/[^\s,;]+")
YEAR_PAT = re.compile(r"\b(?:19|20)\d{2}\b")


def build_map_from_md(md_path, con):
    """从 Markdown 文献表建 [n] -> RecID 映射（DOI > 标题 > 年份/作者消歧）。"""
    refs = parse_md_refs(md_path)
    if not refs:
        raise ConvertError("没有从 %s 解析到 [n] 条目" % md_path)
    lib = []
    for rid, title, year, author, doi in con.execute(
            "SELECT id, title, year, author, electronic_resource_number FROM refs"):
        norm = norm_text(title)
        lib.append({"id": rid, "title": title or "", "norm": norm,
                    "year": str(year or ""),
                    "author": norm_text(first_author_last(author)),
                    "doi": (doi or "").strip().lower()})
    by_doi = {r["doi"]: r for r in lib if r["doi"]}
    mapping, unmatched = {}, []
    for num in sorted(refs):
        raw = refs[num]
        blob = norm_text(raw)
        hit, ids = None, []
        # 1) DOI 精确匹配（最可靠）
        for m in DOI_PAT.finditer(raw):
            cand = by_doi.get(m.group(0).rstrip(".").lower())
            if cand:
                hit = cand
                break
        if hit is None:
            # 2) 标题整串出现在 md 条目里（短标题只接受 >=8 字符，避免误配）
            hits = [r for r in lib if r["norm"] and len(r["norm"]) >= 8
                    and r["norm"] in blob]
            md_year = YEAR_PAT.search(raw)
            md_year = md_year.group(0) if md_year else ""
            if len(hits) > 1 and md_year:
                by_year = [r for r in hits if r["year"] == md_year]
                if by_year:
                    hits = by_year
            if len(hits) > 1:
                by_author = [r for r in hits if r["author"] and r["author"] in blob]
                if by_author:
                    hits = by_author
            if hits:
                hits.sort(key=lambda r: (-len(r["norm"]), r["id"]))
                top = [r for r in hits if len(r["norm"]) == len(hits[0]["norm"])]
                # 同一篇论文的重复记录：标题完全同串，任选一条并标注
                if len({r["norm"] for r in top}) == 1:
                    hit = top[0]
                    ids = [r["id"] for r in top]
                else:
                    top = top[:1]
        if hit is None:
            unmatched.append({"num": num, "reason": "标题未命中或命中不唯一",
                              "text": raw[:160]})
            continue
        item = {"id": hit["id"], "title": hit["title"]}
        if len(ids) > 1:
            item["duplicate_ids"] = ids
        mapping[num] = item
    return mapping, unmatched


# ---- docx 处理 -----------------------------------------------------------

def _read_docx(paper):
    with zipfile.ZipFile(paper) as z:
        names = z.namelist()
        datas = {n: z.read(n) for n in names}
    return names, datas


def visible_text(xml):
    return re.sub(r"&amp;", "&", TAG_PAT.sub("", xml))


def split_at_references(xml):
    m = HEADING_PAT.search(xml)
    if not m:
        raise ConvertError("文档里找不到 REFERENCES 标题（应在文末，EndNote 的书目会插在它下面）")
    return xml[:m.start()], xml[m.start():]


def _check_locked(paper):
    try:
        f = open(paper, "r+b")
        f.close()
    except PermissionError:
        raise ConvertError("文件被占用（多半是 Word 开着）: %s\n请先在 Word 里关闭该文档再转换" % paper)
    except OSError as exc:
        raise ConvertError("无法写入 %s: %s" % (paper, exc))


def convert(paper, mapping, lib=None, dry_run=False, ref_end="REFERENCES"):
    """把 paper 中 REFERENCES 标题之前的 [n] 换成 {Author, Year #RecID}。

    返回 dict：changes、cross_run_candidates、residual、written。
    """
    if not os.path.isfile(paper):
        raise ConvertError("论文不存在: %s" % paper)
    paths = config.paths(lib)
    con = db.connect(paths["sdb"])
    try:
        rows = {r[0]: r for r in con.execute(
            "SELECT id, author, year, title FROM refs")}
    finally:
        con.close()
    cite = {}
    missing = []
    for num, info in mapping.items():
        rid = int(info["id"])
        row = rows.get(rid)
        if not row:
            missing.append(rid)
            continue
        cite[int(num)] = {"au": first_author_last(row[1]),
                          "year": str(row[2] or ""), "id": rid}
    if missing:
        raise ConvertError("库中缺少记录: %s" % missing)

    names, datas = _read_docx(paper)
    xml = datas["word/document.xml"].decode("utf-8")
    head, tail = split_at_references(xml)
    text_before = visible_text(head)
    text_brackets = CITE_PAT.findall(text_before)

    changes = []

    def repl(m):
        nums = expand_numbers(m.group(1))
        parts = []
        for n in nums:
            if n not in cite:
                raise ConvertError("引用 [%s] 的编号 %d 不在映射表里" % (m.group(1), n))
            parts.append("%s, %s #%d" % (cite[n]["au"], cite[n]["year"], cite[n]["id"]))
        new = "{" + "; ".join(parts) + "}"
        changes.append({"raw": m.group(1), "new": new, "nums": nums})
        return new

    new_head, n = CITE_PAT.subn(repl, head)
    residual = CITE_PAT.findall(visible_text(new_head))
    result = {
        "paper": paper,
        "replaced": n,
        "changes": changes,
        "text_bracket_groups_before": len(text_brackets),
        "residual_brackets_after": len(residual),
        "cross_run": n < len(text_brackets),
        "dry_run": dry_run,
    }
    if dry_run:
        return result
    if not changes:
        result["note"] = "没有可转换的引用"
        return result
    _check_locked(paper)
    bak = "%s.bak.endnote-%s" % (paper, utils.timestamp())
    shutil.copy2(paper, bak)
    datas["word/document.xml"] = (new_head + tail).encode("utf-8")
    tmp = paper + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for name in names:
            z.writestr(name, datas[name])
    os.replace(tmp, paper)
    result["backup"] = bak
    result["written"] = True
    return result


def char_diff(before_path, after_path):
    """粗略字数差：替换处只增加 EndNote 临时引用文本。"""
    def length(path):
        with open(path, "rb") as f:
            return len(f.read())
    return {"before_bytes": length(before_path),
            "after_bytes": length(after_path)}