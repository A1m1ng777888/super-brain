"""Explicitly provision the two verified BGE assets. Retrieval never calls this.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from sb_hybrid import FILES

SOURCES = {
    "modelscope": "https://www.modelscope.cn/models/Xenova/bge-small-zh-v1.5/resolve/master/",
    "hf": "https://huggingface.co/Xenova/bge-small-zh-v1.5/resolve/main/",
}


def verify(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != FILES[path.name]:
        raise ValueError(f"SHA256 mismatch: {path.name}. Choose an empty directory or check upstream.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--source", choices=SOURCES, default="modelscope")
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name in FILES:
            target = args.directory / name
            if not target.exists():
                curl = shutil.which("curl")
                if not curl:
                    parser.error("curl is required for downloads")
                url = SOURCES[args.source] + ("onnx/" if name.endswith(".onnx") else "") + name
                staged = Path(tmp) / name
                subprocess.run([curl, "-q", "--proto", "=https", "--proto-redir", "=https",
                                "-fsSL", "--retry", "2", "--max-time", "180",
                                "-o", str(staged), url], check=True)
                verify(staged)
                with staged.open("rb") as source, target.open("xb") as output:
                    shutil.copyfileobj(source, output)
            verify(target)
            print("SHA256 OK", name)


if __name__ == "__main__":
    main()
