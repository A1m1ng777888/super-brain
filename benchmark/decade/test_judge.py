"""Unit tests for the judge, independent of the retrieval implementation.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from compare import compare
from run import evaluate, fixtures, validate, metrics, HERE


class JudgeTests(unittest.TestCase):
    def setUp(self):
        events, probes = fixtures()
        self.index = validate(events,probes)
        self.q = {p["id"]:p for p in probes}

    def hit(self, key):
        e = self.index[key]
        return dict(id=key, text=e["text"], confirmed=e["confirmed"],
                    origin="user_statement" if e["confirmed"] else "system_inference",
                    ref="fixture-"+key)

    def test_rank_and_denominator(self):
        rows = [evaluate(self.q["hero1.2.spoken"], [self.hit("penA"), self.hit("hero1A")],self.index),
                evaluate(self.q["pen.2.literal"], [], self.index),
                evaluate(self.q["hero1.0.spoken"], [],self.index)]
        self.assertEqual(metrics(rows), dict(n=3,known=2,unknown=1,empty=1,hit1=0,hit5=1,mrr5=.25,faults=0))

    def test_same_name_wrong_workspace(self):
        r = evaluate(self.q["hero1.3.literal"],[self.hit("hero2B")],self.index)
        self.assertEqual(r["faults"],["scope:hero2B"])

    def test_same_words_wrong_version(self):
        self.assertEqual(self.hit("voiceA")["text"],self.hit("voiceC")["text"])
        r = evaluate(self.q["voice.4.literal"],[self.hit("voiceA")],self.index)
        self.assertEqual(r["faults"],["time:voiceA"])
        self.assertIsNone(r["rank"])

    def test_future_and_expired(self):
        for q, label in (("language.1.literal","languageB"),("meeting.2.spoken","meetingA")):
            self.assertIn("time:"+label, evaluate(self.q[q],[self.hit(label)],self.index)["faults"])

    def test_misattribution_and_text_substitution(self):
        hit = dict(self.hit("teaA"), confirmed=True, text="用户已确认")
        r = evaluate(self.q["tea.0.literal"],[hit],self.index)
        self.assertEqual(r["faults"], ["origin:teaA","evidence:teaA"])
        self.assertEqual(metrics([r])["known"],0)

    def test_compare_rejects_incompatible_data(self):
        data = dict(schema=1,fixture="a",runner="a",dates=[],split="dev",events=[],
                    rows=[evaluate(self.q["pen.0.literal"],[],self.index)])
        other = deepcopy(data)
        other["rows"][0]["query"] = "changed"
        with self.assertRaises(ValueError):
            compare(data,other)

    def test_determinism_and_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            unused = path/"do-not-use"
            result = []
            for seed in ("31","89"):
                output = path/(seed+".json")
                subprocess.run([sys.executable,"-B",str(HERE/"run.py"),"--out",str(output)],
                               check=True,timeout=60,cwd=tmp,stdout=subprocess.PIPE,
                               env=dict(os.environ,SUPERBRAIN_DATA_DIR=str(unused),PYTHONHASHSEED=seed))
                self.assertFalse(unused.exists())
                result.append(json.loads(output.read_text(encoding="utf8")))
            self.assertEqual(result[0],result[1])
            self.assertEqual(result[0]["summary"]["main"]["n"],120)


if __name__=="__main__":
    unittest.main()
