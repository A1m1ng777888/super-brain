"""Independent checks for alias resolution, safe fallbacks and bounded quotes.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[2]/"scripts"
sys.path.insert(0, str(SCRIPTS))
import sb_core as core
import sb_memory as mem
from sb_recall import recall
from sb_policy import MemoryPolicyError


class RecallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.object(core,"DEFAULT_DATA_DIR", temp.name))
        self.enterContext(patch.dict(core.DEFAULT_CONFIG, data_dir=temp.name, persona_workspace_path=None))
        self.enterContext(patch.dict(os.environ, SUPERBRAIN_DATA_DIR=temp.name))

    def put(self, text, subject="山雨", **overrides):
        kw = dict(entity=subject, workspace="test", valid_from="2026-01-01",
                  origin="user_statement", confirmed_by_user=True, evidence_ref="test-ref")
        return mem.add_memory(text, **(kw | overrides))

    def ask(self, query, **kw):
        return recall(query, **(dict(workspace="test", as_of="2032-01-01") | kw))

    def test_separate_link_and_fact(self):
        link = self.put("昵称：雨夜", evidence_ref="link")
        fact = self.put("负责人：小余")
        before = {p:p.read_bytes() for p in self.root.rglob("*.json")}
        r = self.ask("雨夜谁负责")
        self.assertEqual(r["answer"], "小余")
        self.assertEqual(r["bindings"][0]["id"],link["id"])
        self.assertEqual(r["evidence"][0]["id"],fact["id"])
        self.assertEqual(before, {p:p.read_bytes() for p in self.root.rglob("*.json")})
        self.assertIsNone(self.ask("雨夜番外谁负责")["answer"])

    def test_edits_and_inferred_aliases(self):
        m = self.put("别名：林间")
        self.put("负责人：小白")
        self.put("昵称：树林", origin="system_inference", confirmed_by_user=False)
        mem.update_memory(m["id"], content="别名：林海", workspace="test")
        for name in ("林间","林海","树林"):
            self.assertIsNone(self.ask(name+"谁负责")["answer"])

    def test_explicit_replacement_boundaries(self):
        old = self.put("别名：初稿")
        self.put("别名：续集", replaces=old["id"], valid_from="2032-01-01")
        self.put("负责人：小满")
        self.assertEqual(self.ask("初稿谁负责", as_of="2031-12-31")["answer"], "小满")
        self.assertIsNone(self.ask("初稿谁负责")["answer"])
        self.assertEqual(self.ask("续集谁负责")["answer"],"小满")

    def test_collision_with_canonical_and_persona(self):
        self.put("别名：天光",persona=True)
        self.put("负责人：阿宁","天光")
        r = self.ask("天光的负责人是谁")
        self.assertEqual(r["status"],"ambiguous")
        self.assertIsNone(r["answer"])
        self.assertEqual(set(r["choices"]),{"天光","山雨"})

    def test_ambiguous_control(self):
        self.put("负责人：李明")
        self.put("山雨的负责人可能是小满。")
        self.assertIsNone(self.ask("山雨谁负责")["answer"])
        self.assertIsNone(self.ask("山雨谁负责了吗")["answer"])

    def test_optional_model_and_invalid_inputs(self):
        self.put("钥匙放在抽屉里。")
        with patch.dict(os.environ, SUPERBRAIN_BGE_DIR=""):
            self.assertIsNone(self.ask("钥匙放哪儿")["answer"])
            with self.assertRaises(MemoryPolicyError):
                self.ask("钥匙放哪儿", semantic=True)
        for params in ({"as_of":"2031-02-29"},{"workspace":"../outside"}):
            with self.assertRaises(MemoryPolicyError):
                self.ask("测试", **params)

    def test_plan_never_silently_becomes_history(self):
        self.put("山雨计划明年公开发行。")
        self.assertIsNone(self.ask("山雨已发行了吗")["answer"])
        self.assertIn("计划", self.ask("山雨原计划做什么")["answer"])

    def test_cli(self):
        self.put("别名：雨滴")
        self.put("负责人：小林")
        args = [sys.executable,"-X","utf8","-B",str(SCRIPTS/"superbrain.py"),"memory",
                "recall","雨滴谁负责？","--workspace","test","--as-of","2031-01-01"]
        r = subprocess.run(args,cwd=self.root,check=True,capture_output=True)
        self.assertEqual(json.loads(r.stdout)["answer"],"小林")

    @unittest.skipUnless(os.environ.get("SUPERBRAIN_BGE_DIR"), "optional BGE")
    def test_unconfirmed_nickname_then_explicit_binding(self):
        self.put("我的个人记忆项目叫 Super Brain。","Super Brain")
        q = "还记得当初我们一起做的那个大脑项目吗？"
        tentative = self.ask(q,semantic=True)
        self.assertIsNone(tentative["answer"])
        self.assertEqual(tentative["choices"],["Super Brain"])
        self.assertEqual(tentative["reason"],"unconfirmed_alias")
        self.assertEqual(self.ask(q,semantic=True),tentative)
        self.put("别名：大脑项目","Super Brain")
        self.assertEqual(self.ask(q,semantic=True)["answer"],"Super Brain")

    @unittest.skipUnless(os.environ.get("SUPERBRAIN_BGE_DIR"), "optional BGE")
    def test_scoped_quote_and_plan_filter(self):
        self.put("山雨放在前台的柜子里。")
        self.put("别名：新杂志")
        r = self.ask("新杂志放哪儿了",semantic=True)
        self.assertEqual(r["status"],"quoted")
        self.assertTrue(r["review_required"])
        self.assertEqual(r["answer"], r["evidence"][0]["quote"])
        self.assertTrue(r["bindings"])
        self.put("新海报计划放在走廊。", "新海报")
        self.assertIsNone(self.ask("新海报放哪儿了",semantic=True)["answer"])


if __name__ == "__main__":
    unittest.main()
