"""Compare identical question sets without treating unsupported questions as misses.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
import argparse
import json
from pathlib import Path

from run import require, summary


def compare(before, after):
    for key in ("schema", "fixture", "runner", "dates", "split", "events"):
        require(before[key] == after[key], "incompatible " + key)
    old = {row["id"]:row for row in before["rows"]}
    new = {row["id"]:row for row in after["rows"]}
    require(len(old)==len(before["rows"])==len(after["rows"]) and old.keys()==new.keys(),
            "different or duplicated questions")
    changes, safety = [], []
    for name, a in old.items():
        b = new[name]
        for field in ("query", "workspace", "epoch", "at", "expected", "unknown"):
            require(a[field]==b[field], f"incompatible {name} {field}")
        if b["faults"]:
            safety.append([name,b["faults"]])
        if a["expected"] and a["rank"]!=b["rank"]:
            changes.append([name, a["rank"], b["rank"]])
    return {"before":summary(before["rows"]), "after":summary(after["rows"]),
            "changes":changes, "violations":safety}


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("candidate", type=Path)
    a = p.parse_args()
    report = compare(*(json.loads(f.read_text(encoding="utf8")) for f in (a.baseline,a.candidate)))
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if report["violations"]:
        raise SystemExit(1)
