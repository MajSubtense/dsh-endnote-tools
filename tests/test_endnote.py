#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""endnote 包测试：只在临时目录的合成库上跑，不碰真实 EndNote 库、不联网。

运行：python -m unittest discover -s tests -v
"""

import hashlib
import json
import os
import shutil
import sqlite3
import struct
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
sys.path.insert(0, SKILL_ROOT)

from endnote import attach, citations, config, db, doctor, groups, importer, refs, sync, tx  # noqa: E402

TRIGGERS = [
    "AFTER INSERT ON refs BEGIN SELECT 1; END",
    "AFTER UPDATE ON refs BEGIN SELECT 1; END",
    "AFTER DELETE ON refs BEGIN SELECT 1; END",
    "AFTER INSERT ON refs_ord BEGIN SELECT 1; END",
    "AFTER UPDATE ON refs_ord BEGIN SELECT 1; END",
    "AFTER DELETE ON refs_ord BEGIN SELECT 1; END",
    "AFTER INSERT ON file_res BEGIN SELECT 1; END",
    "AFTER UPDATE ON file_res BEGIN SELECT 1; END",
    "AFTER DELETE ON file_res BEGIN SELECT 1; END",
    "AFTER INSERT ON tag_members BEGIN SELECT 1; END",
]

SCHEMA = """
CREATE TABLE refs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  reference_type INTEGER DEFAULT 0, author TEXT DEFAULT '', year TEXT DEFAULT '',
  title TEXT DEFAULT '', pages TEXT DEFAULT '', secondary_title TEXT DEFAULT '',
  volume TEXT DEFAULT '', number TEXT DEFAULT '', keywords TEXT DEFAULT '',
  abstract TEXT DEFAULT '', url TEXT DEFAULT '',
  electronic_resource_number TEXT DEFAULT '', language TEXT DEFAULT '',
  record_last_updated INTEGER DEFAULT 0);
CREATE TABLE refs_ord (ro_trash_state INTEGER DEFAULT 0, ro_key_3 TEXT,
  ro_key_2 TEXT, ro_id INTEGER PRIMARY KEY);
CREATE TABLE ref_props (refs_id INTEGER PRIMARY KEY, rec_stamp INTEGER);
CREATE TABLE ret_watch (refs_id INTEGER PRIMARY KEY, retwatch_status INTEGER,
  clean_doi TEXT, clean_pmid TEXT, clean_version INTEGER, retwatch_id INTEGER,
  retwatch_reason TEXT, retwatch_url TEXT);
CREATE TABLE groups (group_id INTEGER PRIMARY KEY, spec BLOB, members BLOB);
CREATE TABLE file_res (refs_id INTEGER, file_path TEXT, file_type INTEGER,
  file_pos INTEGER);
CREATE TABLE tag_members (rowid INTEGER PRIMARY KEY, tag_ids TEXT);
"""


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class EndnoteTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="endnote-test-")
        root = os.path.join(self.tmp, "Lib")
        self.enl = root + ".enl"
        data = root + ".Data"
        self.sdb = os.path.join(data, "sdb", "sdb.eni")
        self.pdf_root = os.path.join(data, "PDF")
        os.makedirs(os.path.dirname(self.sdb), exist_ok=True)
        os.makedirs(self.pdf_root, exist_ok=True)
        con = sqlite3.connect(self.enl)
        con.executescript(SCHEMA)
        for i, body in enumerate(TRIGGERS):
            con.execute('CREATE TRIGGER t%d %s' % (i, body))
        now = 1700000000
        for rid in (1, 2, 3):
            con.execute(
                "INSERT INTO refs (id, author, year, title) VALUES (?,?,?,?)",
                (rid, ["Ma, Jing", "Ren, Peng", "Li, Xiaohui"][rid - 1],
                 ["2020", "2022", "2024"][rid - 1],
                 ["Tibshirani regression shrinkage lasso",
                  "Deep learning for protein corona prediction",
                  "Ligand design with graph neural networks"][rid - 1]))
            con.execute("INSERT INTO refs_ord VALUES (0,?,?,?)", (str(1990 + rid), "KEY", rid))
            con.execute("INSERT INTO ref_props VALUES (?,?)", (rid, now + rid))
            con.execute("INSERT INTO ret_watch VALUES (?,4,'','',1,0,'','')", (rid,))
            con.execute("INSERT INTO tag_members (rowid, tag_ids) VALUES (?, '')", (rid,))
        spec = b"<groups><name>NPR</name><rule>TYPE;3</rule></groups>"
        con.execute("INSERT INTO groups VALUES (18,?,?)",
                    (spec, groups.pack_members([1, 2])))
        con.commit()
        con.close()
        shutil.copy2(self.enl, self.sdb)
        self._old_env = os.environ.get(config.ENV_VAR)
        os.environ[config.ENV_VAR] = self.enl

    def tearDown(self):
        if self._old_env is None:
            os.environ.pop(config.ENV_VAR, None)
        else:
            os.environ[config.ENV_VAR] = self._old_env
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestConfigAndDb(EndnoteTestBase):
    def test_paths_from_env(self):
        p = config.paths()
        self.assertEqual(os.path.normcase(p["enl"]), os.path.normcase(self.enl))
        self.assertTrue(os.path.isfile(p["sdb"]))

    def test_explicit_lib_wins(self):
        self.assertEqual(os.path.normcase(config.resolve_lib(self.enl)),
                         os.path.normcase(self.enl))

    def test_readonly_connect(self):
        con = db.connect(self.sdb)
        try:
            self.assertEqual(db.counts(con)["refs"], 3)
            self.assertEqual(db.quick_check(con), "ok")
            self.assertEqual(len(db.trigger_list(con)), 10)
        finally:
            con.close()

    def test_lock_probe_writable(self):
        probe = db.lock_probe(self.enl)
        self.assertTrue(probe["writable"], probe)


class TestGroups(EndnoteTestBase):
    def test_blob_roundtrip(self):
        blob = groups.pack_members([7, 9, 11])
        self.assertEqual(groups.unpack_members(blob), [7, 9, 11])
        self.assertEqual(blob[:4], struct.pack(">I", 2))
        self.assertEqual(groups.unpack_members(b""), [])
        self.assertEqual(groups.unpack_members(b"\x00\x00\x00\x02\x01\x00\x00\x00"), [])

    def test_name_and_normalize(self):
        spec = b"<x><name>NPR Papers</name><rule>TYPE;3</rule></x>"
        self.assertEqual(groups.group_name(spec), "NPR Papers")
        self.assertEqual(groups.group_rule(spec), "TYPE;3")
        self.assertEqual(groups.normalized([1, 2], add=[2, 3]), [1, 2, 3])
        self.assertEqual(groups.normalized([1, 2, 3], remove=[2]), [1, 3])

    def test_resolve_by_name(self):
        con = db.connect(self.sdb)
        try:
            gid, _, members = groups.resolve(con, group_name_="NPR")
            self.assertEqual(gid, 18)
            self.assertEqual(members, [1, 2])
        finally:
            con.close()


class TestImportAndAttach(EndnoteTestBase):
    def _papers(self, with_pdf=True):
        pdf = os.path.join(self.tmp, "newpaper.pdf")
        if with_pdf:
            with open(pdf, "wb") as f:
                f.write(b"%PDF-1.4 demo")
        return [{"authors": ["Lundberg, Scott"], "year": "2017",
                 "title": "A unified approach to interpreting model predictions",
                 "secondary_title": "NeurIPS", "doi": "10.1000/demo",
                 "pdf": pdf if with_pdf else ""}]

    def test_dry_run_plan(self):
        out = importer.run(None, self._papers(), dry_run=True)
        self.assertEqual([it["id"] for it in out["items"]], [4])
        self.assertTrue(out["dry_run"])

    def test_import_writes_both_dbs_and_group(self):
        papers = self._papers()
        out = importer.run(None, papers, group=18, dry_run=False)
        self.assertTrue(out["ok"])
        self.assertEqual(out["new_ids"], [4])
        # 两个库都应有 4 条
        for path in (self.enl, self.sdb):
            con = db.connect(path)
            try:
                self.assertEqual(db.counts(con)["refs"], 4)
                self.assertEqual(len(db.trigger_list(con)), 10)
                self.assertIn("unified approach",
                              con.execute("SELECT title FROM refs WHERE id=4").fetchone()[0])
            finally:
                con.close()
        con = db.connect(self.sdb)
        try:
            self.assertEqual(groups.resolve(con, 18)[2], [1, 2, 4])
            row = con.execute(
                "SELECT file_path FROM file_res WHERE refs_id=4").fetchone()
            self.assertTrue(row and row[0].endswith("newpaper.pdf"))
        finally:
            con.close()
        self.assertTrue(os.path.isfile(os.path.join(
            self.pdf_root, *(out["pdf_dir"], "newpaper.pdf"))))

    def test_import_skips_duplicate(self):
        im = importer.run(None, self._papers(with_pdf=False), dry_run=False)
        self.assertEqual(im["new_ids"], [4])
        again = importer.run(None, self._papers(with_pdf=False), dry_run=False)
        self.assertEqual(again["items"], [])
        self.assertEqual(len(again["duplicates"]), 1)

    def test_attach_appends_then_replace(self):
        importer.run(None, self._papers(), dry_run=False)
        pdf2 = os.path.join(self.tmp, "second.pdf")
        with open(pdf2, "wb") as f:
            f.write(b"%PDF-1.4 two")
        out = attach.run(None, 4, pdf2, dry_run=False)
        self.assertEqual(len(out["rows_after"]), 2)
        pdf3 = os.path.join(self.tmp, "third.pdf")
        with open(pdf3, "wb") as f:
            f.write(b"%PDF-1.4 three")
        out = attach.run(None, 4, pdf3, replace=True, dry_run=False)
        paths = [r["path"] for r in out["rows_after"]]
        self.assertEqual(len(paths), 2)
        self.assertTrue(paths[0].endswith("third.pdf"))

    def test_write_refused_when_endnote_running(self):
        orig = db.endnote_processes
        db.endnote_processes = lambda: [4242]
        try:
            with self.assertRaises(db.EndNoteRunningError):
                importer.run(None, self._papers(), dry_run=False)
        finally:
            db.endnote_processes = orig


class TestTxRollback(EndnoteTestBase):
    def test_rollback_restores_files(self):
        before = _sha(self.enl), _sha(self.sdb)

        def work(con):
            con.execute("UPDATE refs SET title='mutated' WHERE id=1")
            raise RuntimeError("boom")

        with self.assertRaises(RuntimeError):
            tx.apply(None, work)
        self.assertEqual((_sha(self.enl), _sha(self.sdb)), before)
        self.assertEqual(len(db.trigger_list(db.connect(self.enl))), 10)

    def test_work_verifies_counts(self):
        def work(con):
            tx.set_group_members(con, 18, add=[3])
        tx.apply(None, work)
        con = db.connect(self.sdb)
        try:
            self.assertEqual(groups.resolve(con, 18)[2], [1, 2, 3])
        finally:
            con.close()


class TestSyncAndDoctor(EndnoteTestBase):
    def test_compare_equal(self):
        info = sync.compare()
        self.assertTrue(info["equal"], info["diffs"])

    def test_compare_detects_divergence(self):
        con = sqlite3.connect(self.enl)
        con.execute("UPDATE refs SET title='changed' WHERE id=1")
        con.commit()
        con.close()
        info = sync.compare()
        self.assertFalse(info["equal"])

    def test_doctor_status(self):
        info = doctor.status(compare=True)
        self.assertEqual(info["databases"]["enl"]["counts"]["refs"], 3)
        self.assertEqual(info["databases"]["sdb"]["counts"]["refs"], 3)
        self.assertTrue(info["write_allowed_now"])
        text = doctor.report_text(info)
        self.assertIn("健康检查", text)

    def test_doctor_check_writable(self):
        out = doctor.check_writable()
        self.assertFalse(out["blocked"], out)


class TestCitations(EndnoteTestBase):
    def _docx(self, body):
        path = os.path.join(self.tmp, "paper.docx")
        xml = ('<?xml version="1.0" encoding="UTF-8"?>'
               '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
               '<w:body>' + body + '</w:body></w:document>')
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("word/document.xml", xml)
        return path

    def test_expand_numbers(self):
        self.assertEqual(citations.expand_numbers("1-3"), [1, 2, 3])
        self.assertEqual(citations.expand_numbers("1,5"), [1, 5])
        self.assertEqual(citations.expand_numbers("2"), [2])
        with self.assertRaises(citations.ConvertError):
            citations.expand_numbers("3-1")

    def test_convert_writes_temp_citations(self):
        paper = self._docx(
            "<w:p><w:r><w:t>Intro [1] and later [2-3].</w:t></w:r></w:p>"
            "<w:p><w:r><w:t>REFERENCES</w:t></w:r></w:p>")
        mapping = {1: {"id": 1}, 2: {"id": 2}, 3: {"id": 3}}
        dry = citations.convert(paper, mapping, dry_run=True)
        self.assertEqual(dry["replaced"], 2)
        self.assertEqual(dry["residual_brackets_after"], 0)
        out = citations.convert(paper, mapping, dry_run=False)
        self.assertTrue(out["written"])
        with zipfile.ZipFile(paper) as z:
            xml = z.read("word/document.xml").decode("utf-8")
        self.assertIn("{Ma, 2020 #1}", xml)
        self.assertIn("{Ren, 2022 #2; Li, 2024 #3}", xml)
        self.assertIn("REFERENCES", xml)

    def test_cross_run_detection(self):
        paper = self._docx(
            "<w:p><w:r><w:t>[1</w:t></w:r><w:r><w:t>-3]</w:t></w:r>"
            "<w:r><w:t> cite</w:t></w:r></w:p>"
            "<w:p><w:r><w:t>REFERENCES</w:t></w:r></w:p>")
        mapping = {1: {"id": 1}, 2: {"id": 2}, 3: {"id": 3}}
        out = citations.convert(paper, mapping, dry_run=True)
        self.assertTrue(out["cross_run"])

    def test_build_map_from_md(self):
        md = os.path.join(self.tmp, "refs.md")
        with open(md, "w", encoding="utf-8") as f:
            f.write("[1] Ma J. Tibshirani regression shrinkage lasso. JMLR, 2020.\n\n"
                    "[2] Ren P. Deep learning for protein corona prediction. ACS Nano, 2022.\n\n"
                    "[3] Li X. Ligand design with graph neural networks. JCIM, 2024.\n")
        con = db.connect(self.sdb)
        try:
            mapping, unmatched = citations.build_map_from_md(md, con)
        finally:
            con.close()
        self.assertEqual(unmatched, [])
        self.assertEqual({k: v["id"] for k, v in mapping.items()},
                         {1: 1, 2: 2, 3: 3})

    def test_map_file_roundtrip(self):
        path = os.path.join(self.tmp, "map.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"1": {"id": 1, "title": "x"}}, f)
        self.assertEqual(citations.load_map(path)[1]["id"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)