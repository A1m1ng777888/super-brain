"""Feedback contracts and cross-process CLI checks using throwaway workspaces.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[2]/"scripts"
sys.path.insert(0,str(SCRIPTS))
import sb_core as core
import sb_feedback as fb
import sb_memory as mem
from sb_policy import MemoryPolicyError

QUOTE = "以后把「流水账」改成「先说风险」。"


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(core,"DEFAULT_DATA_DIR",tmp.name))
        self.enterContext(patch.dict(core.DEFAULT_CONFIG,data_dir=tmp.name,persona_workspace_path=None))
        self.enterContext(patch.dict(os.environ,SUPERBRAIN_DATA_DIR=tmp.name))
        self.path = self.root/"workspaces"/"稿件"/"feedback.json"

    def record(self, **kw):
        base = dict(quote=QUOTE, scene="周报", aspect="开场", ref="m1",
                    reuse=True, confirmed=True, workspace="稿件", start="2030-01-01")
        return fb.record(**(base|kw))

    def view(self, scene="周报", **kw):
        return fb.guidance(scene,**(dict(workspace="稿件",as_of="2031-01-01")|kw))

    def test_preview_and_scope(self):
        self.assertFalse(self.record(confirmed=False,ref=None)["saved"])
        for kw in [dict(quote="可能可以试试"),dict(ref=None),dict(confirmed="true"),
                   dict(quote="这次把「空话」改成「例子」"),dict(item="a"),
                   dict(reuse=False),dict(workspace="../other"),dict(workspace="persona"),
                   dict(start="2031-02-29"),dict(end="2029-05-01"),dict(aliases=["周报"])]:
            with self.subTest(kw=kw), self.assertRaises(MemoryPolicyError):
                self.record(**kw)
        self.assertFalse(self.path.exists())

    def test_plain_chinese_requires_clear_intent(self):
        preview=self.record(quote="以后不要先写过程，改为先说结论。",confirmed=False)
        self.assertEqual(preview["proposal"]["prefer"],"先说结论")
        self.assertEqual(preview["proposal"]["avoid"],"先写过程")
        self.assertFalse(self.path.exists())
        for quote in ("这次别列背景，改为先讲变化", "不要写太长，改成短一点试试",
                      "不要先写过程，改为先说结论，再举例", "不要写过程，改成结论？"):
            with self.assertRaises(MemoryPolicyError):
                self.record(quote=quote)

    def test_idempotent_ref(self):
        self.record()
        before = self.path.read_bytes()
        self.assertEqual(self.record()["status"],"duplicate")
        with self.assertRaises(MemoryPolicyError):
            self.record(scene="月报")
        self.assertEqual(self.path.read_bytes(),before)

    def test_no_unscoped_leak(self):
        self.record()
        self.assertNotIn("feedback",mem.get_context("流水账",workspace="稿件"))
        self.assertEqual(mem.search("先说风险",workspace="稿件"),[])
        self.assertEqual(mem.get_context("周报",scene="周报",workspace="另稿")["feedback"],[])
        with self.assertRaises(MemoryPolicyError):
            mem.get_context("周报",item="x",workspace="稿件")

    def test_context_when_regular_memory_exists(self):
        self.record()
        mem.add_memory("周报记录时间",workspace="稿件",valid_from="2030-01-01")
        result=mem.get_context("周报",scene="周报",workspace="稿件",as_of="2030-01-01")
        self.assertTrue(result["memories"])
        self.assertEqual(result["feedback"][0]["prefer"],"先说风险")
        self.assertNotIn("流水账",str(result))

    def test_single_item_does_not_escape_by_link_or_replacement(self):
        uid=self.record(reuse=False,item="A",quote="这次把「旧」改为「新」")["event"]["id"]
        with self.assertRaises(MemoryPolicyError):
            fb.link(uid,"月报",workspace="稿件",start="2031-01-01",confirmed=True,ref="m2")
        with self.assertRaises(MemoryPolicyError):
            self.record(replaces=uid,ref="m3")
        self.assertEqual(self.view(item="B")["decisions"],[])

    def test_confirmed_link_then_withdraw(self):
        uid=self.record()["event"]["id"]
        self.assertFalse(fb.link(uid,"本周总结",workspace="稿件")["saved"])
        self.assertFalse(self.view("本周总结")["decisions"])
        event=fb.link(uid,"本周总结",workspace="稿件",start="2030-06-01",
                      confirmed=True,ref="m2")["event"]
        fb.withdraw(event["id"],workspace="稿件",start="2031-01-01",confirmed=True,ref="m3")
        self.assertFalse(self.view("本周总结",as_of="2030-05-31")["decisions"])
        ctx=mem.get_context("新稿",scene="本周总结",workspace="稿件",as_of="2030-06-01")
        self.assertEqual(ctx["feedback"][0]["refs"],["m1","m2"])
        self.assertFalse(self.view("本周总结")["decisions"])
        self.assertEqual(self.view()["decisions"][0]["prefer"],"先说风险")

    def test_replacement_requires_new_link(self):
        uid=self.record()["event"]["id"]
        fb.link(uid,"别称",start="2030-01-01",workspace="稿件",confirmed=True,ref="m2")
        self.record(replaces=uid,ref="m3",start="2031-01-01",quote="把「先说风险」改成「先说结论」")
        self.assertFalse(self.view("别称")["decisions"])
        self.assertEqual(self.view()["decisions"][0]["prefer"],"先说结论")

    def test_review_keeps_other_aspects(self):
        self.record(review="2031-01-01")
        self.record(aspect="长度",ref="m2",quote="把「一页」改为「半页」")
        d={r["aspect"]:r["prefer"] for r in self.view()["decisions"]}
        self.assertEqual(d,{"开场":None,"长度":"半页"})

    def test_corrupt_file_preserved(self):
        self.record()
        data=json.loads(self.path.read_text(encoding="utf8"))
        data["events"][0]["prefer"]="tampered"
        for broken in ("{","null",json.dumps(data),'{"schema":1,"events":[{}]}'):
            self.path.write_text(broken,encoding="utf8")
            with self.assertRaises(core.CorruptStoreError):
                self.record(ref="m2")
            self.assertEqual(self.path.read_text(encoding="utf8"),broken)

    def test_semantic_suggestion_is_read_only(self):
        self.record()
        before=self.path.read_bytes()
        with patch.dict(os.environ,SUPERBRAIN_BGE_DIR="fake"),patch("sb_hybrid.encoder") as enc:
            enc.return_value.scores.return_value=[0.99]
            view=self.view("团队周报",semantic=True)
        self.assertFalse(view["decisions"])
        self.assertTrue(view["suggestions"])
        self.assertNotIn("先说风险",str(view))
        self.assertEqual(before,self.path.read_bytes())

    def cli(self,*args):
        r=subprocess.run([sys.executable,"-B","-X","utf8",str(SCRIPTS/"superbrain.py"),
                          "memory",*args,"--workspace","稿件"],cwd=self.root,
                         capture_output=True,timeout=30)
        self.assertEqual(r.returncode,0,r.stderr.decode("utf8"))
        return json.loads(r.stdout)

    def test_concurrent_cli(self):
        def post(i):
            return self.cli("feedback","record",QUOTE,"--scene","周报","--aspect",str(i),
                            "--reuse","--ref",f"m{i}","--confirm")
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertTrue(all(r["saved"] for r in pool.map(post,range(8))))
        self.assertEqual(len(self.cli("feedback","history")),8)
        self.assertEqual(len(self.cli("context","续稿","--scene","周报")["feedback"]),8)

    def test_cli_link(self):
        uid=self.record()["event"]["id"]
        link=self.cli("feedback","link",uid,"--alias","新名","--start","2030-03-01",
                      "--ref","m2","--confirm")["event"]
        args=("feedback","guidance","--scene","新名","--as-of","2031-01-01")
        self.assertTrue(self.cli(*args)["decisions"])
        self.cli("feedback","withdraw",link["id"],"--start","2030-04-01","--ref","m3","--confirm")
        self.assertFalse(self.cli(*args)["decisions"])


if __name__=="__main__":
    unittest.main()
