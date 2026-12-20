"""Cross-process persistence and write safety on disposable workspaces.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import sb_core as core
import sb_gating
import sb_graph
import sb_longterm
import sb_memory
import sb_pipeline

HERE = Path(__file__).resolve().parent


class StoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.data = self.root / "data"
        self.ws = "交接测试"
        self.project = self.root / self.ws
        (self.project / ".workbuddy").mkdir(parents=True)
        self.cwd = self.project / "draft"
        self.cwd.mkdir()
        for change in (patch.object(core, "DEFAULT_DATA_DIR", str(self.data)),
                       patch.dict(core.DEFAULT_CONFIG, data_dir=str(self.data),
                                  persona_workspace_path=str(self.root / "identity"))):
            change.start()
            self.addCleanup(change.stop)
        self.store = self.data / "workspaces" / self.ws / "memories.json"
        self.store.parent.mkdir(parents=True)

    def cli(self, *args, expected=0):
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(HERE / "superbrain.py"), *args],
            cwd=self.cwd, env=dict(os.environ, SUPERBRAIN_DATA_DIR=str(self.data)),
            capture_output=True, encoding="utf-8", timeout=20)
        self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)
        return proc.stdout

    def test_cli_and_api_round_trip(self):
        # CLI resolves the parent marker. The second client supplies an explicit name.
        output = self.cli("memory", "add", "--content", "蓝鹭交稿采用纯文本")
        first = core.read_memories(self.ws, strict=True)[0]
        self.assertIn(first["id"], output)
        self.assertEqual(sb_memory.search("蓝鹭交稿", workspace=self.ws)[0][0]["id"], first["id"])
        second = sb_memory.add_memory("星河镜头采用竖屏", workspace=self.ws, dedupe=True)
        self.assertIn(second["id"], self.cli("memory", "search", "星河镜头"))
        self.cli("memory", "add", "--content", "雨景场次")
        for row in (first, second):
            saved = json.loads(self.cli("memory", "get", "--id", row["id"]))
            self.assertEqual(saved["content"], row["content"])
            self.assertEqual(saved["id"], row["id"])
        self.assertEqual(len(core.read_memories(self.ws, strict=True)), 3)

    def test_invalid_shape_or_encoding_never_becomes_empty_store(self):
        for bad in (b"null", b"{}", b"[null]", b"[{}]", b"\xff"):
            for persona in (False, True):
                with self.subTest(content=bad, persona=persona):
                    target = self.root / "identity/memories.json" if persona else self.store
                    target.parent.mkdir(exist_ok=True)
                    target.write_bytes(bad)
                    with self.assertRaises(core.CorruptStoreError):
                        sb_memory.add_memory("new", workspace=self.ws, persona=persona)
                    self.assertEqual(target.read_bytes(), bad)

    def test_maintenance_refuses_damaged_input(self):
        for operation in (sb_pipeline.cleanup_memories, sb_gating.chain_ignite,
                          sb_graph.build_from_memories, sb_longterm.build_index):
            with self.subTest(operation=operation.__name__):
                self.store.write_bytes(b"[")
                try:
                    with self.assertRaises(core.CorruptStoreError):
                        operation(workspace=self.ws)
                finally:
                    self.assertEqual(self.store.read_bytes(), b"[")

    def test_corrupt_cli_preserves_store_and_known_good_copy(self):
        original = sb_memory.add_memory("原始记录", workspace=self.ws)
        snapshot = self.store.read_bytes()
        self.store.write_bytes(b"null")
        self.cli("memory", "add", "--content", "不能覆盖", expected=2)
        self.assertEqual(self.store.read_bytes(), b"null")
        self.store.write_bytes(snapshot)
        restored = json.loads(self.cli("memory", "get", "--id", original["id"]))
        self.assertEqual(restored, json.loads(snapshot)[0])

    def test_damaged_graph_prevents_node_add_and_partial_memory_delete(self):
        original = sb_memory.add_memory("keep", workspace=self.ws)
        graph = self.store.with_name("graph.json")
        saved = self.store.read_bytes()
        for bad in (b"{", b'{"nodes": {}, "edges": []}'):
            graph.write_bytes(bad)
            with self.assertRaises(core.CorruptStoreError):
                sb_graph.add_node("new", workspace=self.ws)
            with self.assertRaises(core.CorruptStoreError):
                sb_memory.delete_memory(original["id"], workspace=self.ws)
            self.assertEqual(graph.read_bytes(), bad)
            self.assertEqual(self.store.read_bytes(), saved)

    def test_reentrant_only_in_owning_thread(self):
        started, entered = threading.Event(), threading.Event()

        def worker():
            started.set()
            with core.workspace_lock(self.ws):
                entered.set()

        with core.workspace_lock(self.ws):
            with core.workspace_lock(self.ws):
                thread = threading.Thread(target=worker, daemon=True)
                thread.start()
                self.assertTrue(started.wait(3))
                self.assertFalse(entered.wait(.2))
        thread.join(3)
        self.assertTrue(entered.is_set())

    def test_positional_workspace_locks_correct_directory(self):
        sb_memory.delete_memory("not-present", self.ws)
        self.assertTrue((self.store.parent / ".write.lock").exists())


if __name__ == "__main__":
    unittest.main()
