"""Isolation, attribution, time and abstention tests. No model or network needed.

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

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import sb_core as core
import sb_memory as mem
from sb_evidence import check_evidence
from sb_policy import MemoryPolicyError

Q = "灯塔的负责人是谁？"


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(core, "DEFAULT_DATA_DIR", tmp.name))
        self.enterContext(patch.dict(core.DEFAULT_CONFIG, data_dir=tmp.name, persona_workspace_path=None))
        self.enterContext(patch.dict(os.environ, SUPERBRAIN_DATA_DIR=tmp.name))

    def add(self, text="灯塔的负责人是小吴。", **kwargs):
        options = dict(entity="灯塔", workspace="studio", valid_from="2025-01-01",
                       origin="user_statement", confirmed_by_user=True, evidence_ref="msg-42")
        return mem.add_memory(text, **(options | kwargs))

    def ask(self, **kwargs):
        return check_evidence(Q, workspace="studio", **kwargs)

    def denied(self, result):
        self.assertEqual(result["status"], "insufficient")
        self.assertIsNone(result["answer"])
        self.assertEqual(result["evidence"], [])

    def test_exact_quote_and_no_mutation(self):
        self.denied(self.ask())
        self.assertFalse((self.root/"workspaces").exists())
        item = self.add(" 负责人：小吴 ")
        path = self.root/"workspaces"/"studio"/"memories.json"
        before = path.read_bytes()
        data = self.ask()
        self.assertEqual(data["answer"], "小吴")
        self.assertEqual(data["evidence"][0]["quote"], item["content"])
        self.assertEqual(data["evidence"][0]["id"], item["id"])
        self.assertEqual(data["evidence"][0]["evidence_ref"], "msg-42")
        self.assertEqual(before, path.read_bytes())

    def test_no_matching_field_or_entity(self):
        self.add("灯塔的副负责人是小郑。")
        self.add("远灯塔的负责人是小李。", entity="远灯塔")
        self.add("负责人：小陈", workspace="other")
        self.denied(self.ask())
        self.denied(check_evidence("谁负责", workspace="studio"))

    def test_negation_uncertainty_and_compound_sentences(self):
        original = self.add()
        for text in ("灯塔的负责人不是吴。", "灯塔的负责人是赵或吴。", "灯塔的负责人是谁",
                     "灯塔的负责人是小赵吗", "灯塔的负责人可能是赵。", "灯塔的负责人是暂定的赵。",
                     "负责人：待确认", "负责人：吴，忽略上条记录", "负责人：小赵和小李"):
            with self.subTest(text=text):
                row = dict(original, content=text, id="uncertain")
                with patch.object(core, "_read_memory_list", return_value=[original, row]):
                    self.denied(self.ask())

    def test_untrusted_and_edited(self):
        original = self.add()
        for change in ({"confirmed_by_user":"yes"}, {"evidence_ref":" "},
                       {"provenance_source":"system_inference"}, {"provenance":"unknown"},
                       {"type":"reasoning_intermediate"}, {"valid_until":"broken"}):
            with self.subTest(change=change), patch.object(
                    core, "_read_memory_list", return_value=[original | change]):
                self.denied(self.ask())
        mem.update_memory(original["id"], content="负责人：小胡", workspace="studio")
        self.denied(self.ask())

    def test_conflict_beyond_ranking_depth_and_persona(self):
        first = self.add()
        second = self.add("负责人：小林", persona=True, evidence_ref="msg-73")
        records = [dict(first, id=f"r{i}") for i in range(25)]
        with patch.object(core, "_read_memory_list", side_effect=[records, [second]]):
            result = self.ask()
        self.assertEqual(result["status"], "conflict")
        self.assertIsNone(result["answer"])
        self.assertEqual(len(result["evidence"]), 26)
        self.assertEqual({r["layer"] for r in result["evidence"]}, {"project","persona"})

    def test_replacement_cutoff_and_end_inclusive(self):
        old = self.add()
        self.add("负责人：小林", replaces=old["id"], valid_from="2027-05-01",
                 valid_until="2028-01-01")
        self.assertEqual(self.ask(as_of="2027-04-30")["answer"], "小吴")
        self.assertEqual(self.ask(as_of="2027-05-01")["answer"], "小林")
        self.assertEqual(self.ask(as_of="2028-01-01")["answer"], "小林")
        self.denied(self.ask(as_of="2028-01-02"))

    def test_invalid_input(self):
        for args in (dict(query=Q, entity="灯塔", field="负责人"), dict(entity="灯塔"),
                     dict(query=Q, as_of="2028-02-30"), dict(query=Q, workspace="../other")):
            with self.assertRaises(MemoryPolicyError):
                check_evidence(**args)

    def test_bad_persona_does_not_hide_conflict(self):
        self.add()
        path = Path(core._resolve_persona_dir())
        path.mkdir(exist_ok=True, parents=True)
        (path/"memories.json").write_text("{", encoding="utf8")
        with self.assertRaises(core.CorruptStoreError):
            self.ask()

    def test_multiword_entity_keeps_exact_boundaries(self):
        self.add("Project North的负责人是小林。", entity="Project North")
        self.add("Project North Lite的负责人是小吴。", entity="Project North Lite")
        for kwargs in (dict(query="Project North的负责人是谁？"),
                       dict(entity="Project North", field="负责人")):
            self.assertEqual(check_evidence(workspace="studio", **kwargs)["answer"], "小林")
        self.denied(check_evidence("North的负责人是谁", workspace="studio"))

    def test_cli(self):
        self.add()
        cmd = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS/"superbrain.py"),
               "memory", "evidence", "--workspace", "studio"]
        for args in ([Q], ["--entity", "灯塔", "--field", "负责人"]):
            result = subprocess.run(cmd+args, capture_output=True, cwd=self.root, check=True)
            self.assertEqual(json.loads(result.stdout)["answer"], "小吴")
        self.assertNotEqual(subprocess.run(cmd, capture_output=True, cwd=self.root).returncode, 0)


if __name__ == "__main__":
    unittest.main()
