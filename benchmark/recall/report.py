"""Generate the offline inspector from two replays.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
from pathlib import Path
import json
import sys

root = Path(sys.argv[1])
groups = json.loads((root/"recall.json").read_text(encoding="utf8"))["groups"]
groups["prior"] = json.loads((root/"prior.json").read_text(encoding="utf8"))
if not {"project","legacy","dev","holdout","foils"} <= groups.keys():
    raise SystemExit("Use the full --split all report")
here = Path(__file__).resolve().parent
template = (here/"report.html").read_text(encoding="utf8")
payload = json.dumps(groups, ensure_ascii=False, separators=(",",":")).replace("<", r"\u003c")
with (root/"recall.html").open("x", encoding="utf8") as out:
    out.write(template.replace("__DATA__", payload))
