"""Trust and calendar semantics. All fixtures use synthetic data and a local clock.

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

import sb_core as core
import sb_gating as gate
import sb_memory as mem
import sb_policy as policy


class MemoryPolicyTests(unittest.TestCase):
    ws = "时序测试"
    first = "叙述视角采用第一人称"
    third = "叙述视角采用第三人称"
    query = "叙述视角"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / "data"
        self.now = "2030-05-10"
        for change in (patch.object(core, "DEFAULT_DATA_DIR", str(self.data)),
                       patch.dict(core.DEFAULT_CONFIG, data_dir=str(self.data),
                                  persona_workspace_path=str(self.root / "global")),
                       patch.object(policy, "today", lambda: self.now)):
            change.start()
            self.addCleanup(change.stop)
        self.path = self.data / "workspaces" / self.ws / "memories.json"

    def add(self, text, **kw):
        return mem.add_memory(text, workspace=self.ws, **kw)

    def ids(self, **kw):
        return [r["id"] for r, _, _ in mem.search(self.query, workspace=self.ws, **kw)]

    def test_contiguous_versions_and_read_only_history(self):
        first = self.add(self.first)
        second = self.add(self.third, valid_from="2030-05-15", replaces=first["id"])
        third = self.add(self.first, valid_from="2030-06-01", replaces=second["id"])
        saved = self.path.read_bytes()
        for when, expected in [("2030-05-14", first), ("2030-05-15", second),
                               ("2030-05-31", second), ("2030-06-01", third)]:
            self.now = when
            self.assertEqual(self.ids(), [expected["id"]])
            self.assertEqual(self.ids(as_of=when, update_access_stats=True), [expected["id"]])
        self.assertEqual(self.ids(as_of="2030-05-09"), [])
        self.assertEqual(self.path.read_bytes(), saved)

    def test_immediate_and_legacy_history(self):
        old = self.add(self.first, valid_from="2029-01-01")
        new = self.add(self.third, replaces=old["id"])
        self.assertEqual(self.ids(), [new["id"]])
        self.assertEqual(self.ids(as_of="2030-05-09"), [old["id"]])
        rows = core.read_memories(self.ws)
        rows[0].pop("superseded_on")
        rows[1]["valid_from"] = "2030-06-01"
        core.write_memories(rows, self.ws)
        original = self.path.read_bytes()
        self.assertEqual(self.ids(), [old["id"]])
        self.assertEqual(self.ids(as_of="2030-06-01"), [new["id"]])
        self.assertEqual(self.path.read_bytes(), original)

    def test_renewal_and_inclusive_end(self):
        a = self.add(self.first, valid_until="2030-05-11", dedupe=True)
        b = self.add(self.first, valid_from="2030-05-13", dedupe=True)
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual(self.ids(as_of="2030-05-11"), [a["id"]])
        self.assertEqual(self.ids(as_of="2030-05-12"), [])
        self.now = "2030-05-14"
        self.assertEqual(self.add(self.first, dedupe=True)["id"], b["id"])

    def test_repeat_before_scheduled_switch_does_not_create_a_second_copy(self):
        a = self.add(self.first)
        b = self.add(self.third, replaces=a["id"], valid_from="2030-05-11")
        self.assertEqual(self.add(self.first, dedupe=True)["id"], a["id"])
        self.assertEqual(self.ids(as_of="2030-05-11"), [b["id"]])

    def test_pending_plan_can_be_cancelled_but_not_after_switch(self):
        a = self.add(self.first)
        b = self.add(self.third, replaces=a["id"], valid_from="2030-05-11")
        with self.assertRaises(policy.MemoryPolicyError):
            mem.update_memory(b["id"], status="archived", workspace=self.ws)
        mem.cancel_replacement(b["id"], workspace=self.ws)
        self.assertEqual(self.ids(as_of="2030-05-11"), [a["id"]])
        self.assertEqual(mem.get_memory(b["id"], self.ws)["status"], "archived")
        c = self.add(self.third, replaces=a["id"], valid_from="2030-05-12")
        self.now = "2030-05-12"
        with self.assertRaises(policy.MemoryPolicyError):
            mem.cancel_replacement(c["id"], workspace=self.ws)
        self.assertEqual(self.ids(), [c["id"]])

    def test_invalid_dates_and_links_leave_data_unchanged(self):
        a = self.add(self.first)
        b = self.add(self.third, replaces=a["id"], valid_from="2030-05-12")
        saved = self.path.read_bytes()
        for kw in (dict(replaces="missing"), dict(replaces=a["id"]),
                   dict(replaces=b["id"], valid_from="2030-05-11"),
                   dict(valid_from="2030-02-29"),
                   dict(valid_from="2030-05-13", valid_until="2030-05-12")):
            with self.subTest(kw=kw), self.assertRaises(policy.MemoryPolicyError):
                self.add(self.third, **kw)
        with self.assertRaises(policy.MemoryPolicyError):
            mem.update_memory(b["id"], workspace=self.ws, valid_from="2030-05-13")
        self.assertEqual(saved, self.path.read_bytes())

    def test_persona_is_separate_and_follows_same_dates(self):
        local = self.add("本地设定")
        with self.assertRaises(policy.MemoryPolicyError):
            self.add(self.first, persona=True, replaces=local["id"])
        a = self.add(self.first, persona=True)
        b = self.add(self.third, persona=True, valid_from="2030-05-11", replaces=a["id"])
        self.assertEqual(self.ids(), [a["id"]])
        self.assertEqual(self.ids(as_of="2030-05-11"), [b["id"]])
        mem.cancel_replacement(b["id"], persona=True)
        self.assertEqual(self.ids(as_of="2030-05-11"), [a["id"]])

    def test_pinned_memory_does_not_outlive_validity(self):
        a = self.add(self.first, valid_until=self.now)
        gate.promote(a["id"], workspace=self.ws)
        self.assertEqual(len(gate.get_active_workspace(self.ws)), 1)
        self.now = "2030-05-11"
        self.assertFalse(gate.promote(a["id"], workspace=self.ws)["promoted"])
        self.assertEqual(gate.get_active_workspace(self.ws), [])
        self.assertEqual(gate.get_status(self.ws)["total_active"], 0)
        self.assertEqual(self.ids(include_expired=True), [a["id"]])

    def test_explicit_confirmation_and_edit(self):
        item = self.add(self.first, source="client", confidence=0.99, origin="system_inference")
        self.assertEqual(item["provenance"], "inferred")
        self.assertFalse(item["confirmed_by_user"])
        with self.assertRaises(policy.MemoryPolicyError):
            self.add(self.third, confirmed_by_user=True)
        confirmed = self.add(self.third, replaces=item["id"], source="client", confidence=0.4,
                             origin="user_statement", confirmed_by_user=True, evidence_ref="msg-2")
        entry = mem.get_context(self.query, workspace=self.ws)["memories"][0]
        self.assertEqual(entry["provenance"], "verified")
        self.assertEqual(entry["source_session"], "client")
        self.assertEqual(entry["evidence_ref"], "msg-2")
        edited = mem.update_memory(confirmed["id"], content=self.first, workspace=self.ws)
        self.assertFalse(edited["confirmed_by_user"])
        self.assertIsNone(edited["evidence_ref"])

    def test_confirmation_requires_new_evidence_not_an_increase_in_score(self):
        a = self.add(self.first, origin="system_inference", confidence=0.7)
        edited = mem.update_memory(a["id"], confidence=1.0, workspace=self.ws)
        self.assertFalse(edited["confirmed_by_user"])
        self.assertEqual(edited["provenance"], "inferred")
        with self.assertRaises(policy.MemoryPolicyError):
            self.add(self.first, confirmed_by_user=True, evidence_ref="  ")
        with self.assertRaises(policy.MemoryPolicyError):
            mem.get_context(self.query, workspace=self.ws, workspace_only=True, as_of=self.now)

    def test_legacy_label_not_treated_as_confirmation(self):
        item = self.add(self.first, source="Codex", confidence=0.99)
        self.assertEqual(item["provenance"], "unknown")
        del item["confirmed_by_user"], item["evidence_ref"]
        item.update(provenance="verified", provenance_source="user_statement")
        core.write_memories([item], self.ws)
        saved = self.path.read_bytes()
        view = mem.get_memory(item["id"], self.ws)
        self.assertEqual(view["legacy_provenance"], "verified")
        self.assertEqual(view["provenance"], "unknown")
        context = mem.get_context(self.query, workspace=self.ws)["memories"][0]
        self.assertFalse(context["confirmed_by_user"])
        self.assertEqual(context["provenance_label"], "旧版来源待核对")
        self.assertEqual(self.path.read_bytes(), saved)

    def test_cli_as_of_and_rejected_inputs(self):
        cwd = self.root / self.ws
        (cwd / ".workbuddy").mkdir(parents=True)

        def cli(*args, code=0):
            result = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve().with_name("superbrain.py")),
                 "memory", *args], cwd=cwd, env=dict(os.environ, SUPERBRAIN_DATA_DIR=str(self.data)),
                capture_output=True, encoding="utf8", timeout=20)
            self.assertEqual(result.returncode, code, result.stdout + result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            return result.stdout

        cli("add", "--content", self.first, "--origin", "user_statement", "--confirmed-by-user",
            "--evidence-ref", "msg-77", "--valid-from", "2020-01-01", "--valid-until", "2020-03-01")
        self.assertIn(self.first, cli("search", self.query, "--as-of", "2020-03-01"))
        ctx = json.loads(cli("context", self.query, "--as-of", "2020-03-01"))
        self.assertEqual(ctx["memories"][0]["evidence_ref"], "msg-77")
        cli("search", self.query, "--as-of", "bad", code=2)
        cli("add", "--content", self.first, "--replaces", "missing", code=2)
        cli("add", "--content", self.first, "--confirmed-by-user", code=2)


if __name__ == "__main__":
    unittest.main()
