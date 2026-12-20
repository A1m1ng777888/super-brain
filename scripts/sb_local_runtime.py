"""Use the separate local model only when the caller requests vectors.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
import os
from pathlib import Path
import sys


def setup(args):
    if (not getattr(args, "semantic", False)
            and getattr(args, "retrieval", "bm25") == "bm25"):
        return
    if "LOCALAPPDATA" not in os.environ:
        return
    root = Path(os.environ["LOCALAPPDATA"]) / "SuperBrain" / "v322"
    model = root / "model"
    libs = root / "env" / "Lib" / "site-packages"
    if model.is_dir():
        os.environ.setdefault("SUPERBRAIN_BGE_DIR", str(model))
    if sys.version_info[:2] == (3, 12) and libs.is_dir() and str(libs) not in sys.path:
        sys.path.append(str(libs))
