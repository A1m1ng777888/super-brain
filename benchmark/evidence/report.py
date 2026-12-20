"""Build an offline evidence inspector from a full replay.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
import argparse
import json
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("results", type=Path)
p.add_argument("out", type=Path)
args = p.parse_args()
data = json.loads(args.results.read_text(encoding="utf8"))
if data.get("split") != "all" or args.out.suffix != ".html":
    p.error("Use --split all results and a new .html path")
template = Path(__file__).with_name("report.html").read_text(encoding="utf8")
payload = json.dumps(data, ensure_ascii=False, separators=(",",":")).replace("<", r"\u003c")
with args.out.open("x", encoding="utf8") as out:
    out.write(template.replace("__RESULTS__", payload))
