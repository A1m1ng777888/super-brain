"""Produce the standalone, read-only feedback replay.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
import argparse
import json
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("input",type=Path)
p.add_argument("output",type=Path)
args=p.parse_args()
if args.output.suffix!=".html":
    p.error("Use a new .html path")
data=json.loads(args.input.read_text(encoding="utf8"))
payload=json.dumps(data,ensure_ascii=False,separators=(",",":")).replace("<",r"\u003c")
template=Path(__file__).with_name("report.html").read_text(encoding="utf8")
with args.output.open("x",encoding="utf8") as f:
    f.write(template.replace("__REPLAY__",payload))
