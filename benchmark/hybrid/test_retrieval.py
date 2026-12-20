"""Dependency-free unit tests plus optional local model integration tests.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
import os
import sys
from pathlib import Path
from unittest.mock import patch
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import sb_core as core
import sb_memory as mem
import sb_hybrid as hybrid


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = temp.name
        for change in (patch.object(core,"DEFAULT_DATA_DIR",self.tmp),
                       patch.dict(core.DEFAULT_CONFIG, data_dir=self.tmp, persona_workspace_path=None)):
            change.start()
            self.addCleanup(change.stop)
        self.a = mem.add_memory("电影配乐使用钢琴", entity="音乐", workspace="a")
        self.b = mem.add_memory("天台花园每周浇水", entity="园艺", workspace="a")

    def test_bm25_and_missing_model(self):
        with patch.dict(os.environ, SUPERBRAIN_BGE_DIR=""), patch.object(hybrid,"encoder") as loader:
            expected = mem.search("天台花园", workspace="a")
            self.assertTrue(expected)
            with self.assertWarns(RuntimeWarning):
                self.assertEqual(expected, mem.search("天台花园",workspace="a",retrieval="hybrid"))
            with self.assertRaises(ValueError):
                mem.search("天台花园",workspace="a",retrieval="dense",strict_retrieval=True)
            loader.assert_not_called()

    def test_filter_before_encoding_and_no_leakage(self):
        mem.add_memory("应隐藏的过期记录",workspace="a",entity="过期",valid_until="2001-01-01")
        mem.add_memory("应隐藏的其他项目",workspace="b")
        mem.add_memory("应隐藏的未来计划",persona=True,valid_from="2099-01-01")
        with patch.dict(os.environ, SUPERBRAIN_BGE_DIR=self.tmp), patch.object(hybrid,"encoder") as loader:
            def scores(query, records):
                self.assertEqual({i["id"] for i in records}, {self.a["id"],self.b["id"]})
                return [0.2,0.8]
            loader.return_value.scores.side_effect = scores
            result = mem.search("怎么灌溉",workspace="a",retrieval="hybrid",strict_retrieval=True)
            self.assertEqual(result[0][0]["id"], self.b["id"])
            self.assertEqual(mem.search(" ",workspace="a",retrieval="dense"),[])
            self.assertEqual(mem.search("其他",workspace="empty",retrieval="dense"),[])

    def test_evidence_flags_are_not_confirmation(self):
        self.assertEqual(set(hybrid.evidence_flags("天气如何","气温低",0.2,False)),
                         {"weak_similarity","unconfirmed","no_phrase_overlap"})
        self.assertTrue(hybrid.lexical_support("版本 python", "Python 3"))
        self.assertFalse(hybrid.lexical_support("哪个人", "个子高的人"))

    @unittest.skipUnless(os.environ.get("SUPERBRAIN_BGE_DIR"), "optional BGE model")
    def test_real_model_and_edited_content(self):
        def lookup():
            return mem.search("给植物浇水",workspace="a",retrieval="hybrid",strict_retrieval=True)
        self.assertEqual(lookup()[0][0]["id"],self.b["id"])
        mem.update_memory(self.b["id"], content="演奏打击乐", workspace="a")
        self.assertNotIn("天台花园每周浇水", [m["content"] for m,_,_ in lookup()])
        mem.delete_memory(self.b["id"], workspace="a")
        self.assertEqual([m["id"] for m,_,_ in lookup()],[self.a["id"]])


if __name__=="__main__":
    unittest.main()
