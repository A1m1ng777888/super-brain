"""Regression tests for gating reads that persist promotion state.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import sb_core
import sb_gating
import sb_memory


class GatingStoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for target in (sb_core, sb_gating):
            redirect = patch.object(target, "DEFAULT_DATA_DIR", temp.name)
            redirect.start()
            self.addCleanup(redirect.stop)
        config = patch.dict(sb_core.DEFAULT_CONFIG, data_dir=temp.name)
        config.start()
        self.addCleanup(config.stop)
        self.ws = "gating_store_test"
        directory = Path(sb_core.get_workspace_dir(self.ws)).resolve()
        self.assertIn(Path(temp.name).resolve(), directory.parents)
        directory.mkdir(parents=True, exist_ok=True)
        self.store = directory / "memories.json"

    def test_corrupt_store_is_never_replaced(self):
        for read in (sb_gating.get_active_workspace, sb_gating.get_status):
            with self.subTest(entry=read.__name__):
                damaged = b'[{"id":"incomplete"'
                self.store.write_bytes(damaged)
                with self.assertRaises(sb_core.CorruptStoreError):
                    read(workspace=self.ws)
                self.assertEqual(self.store.read_bytes(), damaged)

    def test_empty_store_is_valid(self):
        self.store.write_bytes(b"[]")
        self.assertEqual(sb_gating.get_status(workspace=self.ws)["total_active"], 0)

    def test_manual_promotion_survives_refresh(self):
        item = sb_memory.add_memory("Test fixture", workspace=self.ws)
        sb_gating.promote(item["id"], workspace=self.ws)
        self.assertEqual(sb_gating.get_status(workspace=self.ws)["promoted"], 1)
        saved = sb_core.read_memories(self.ws, strict=True)
        self.assertEqual([row["id"] for row in saved], [item["id"]])
        self.assertTrue(saved[0]["workspace_promoted"])


if __name__ == "__main__":
    unittest.main()
