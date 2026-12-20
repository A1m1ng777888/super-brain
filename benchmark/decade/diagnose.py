"""Diagnostic on development prompts only. Widen the engine result limit, keep its thresholds.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
import json
import argparse
from pathlib import Path
import tempfile
import sys
import os
from unittest.mock import patch
import run as bench


def diagnose(baseline):
    bench.require(baseline["split"]=="dev" and baseline["variant"]=="default","expected dev baseline")
    with tempfile.TemporaryDirectory(prefix="sb_depth_") as tmp:
        os.environ["SUPERBRAIN_DATA_DIR"]=tmp
        sys.path.insert(0,str(bench.SCRIPTS))
        # Run a second query after the normal search, before the clock advances.
        original_evaluate = bench.evaluate
        extra = {}
        def inspect(probe, hits, evidence):
            import sb_memory as mem
            if probe["group"]=="main" and probe["expected"]:
                expected=probe["expected"]
                candidates=mem.search(probe["query"],workspace=probe["workspace"],limit=len(evidence))
                refs=[m.get("evidence_ref") for m,_,_ in candidates]
                ref="fixture-"+expected
                full=mem.read_memories(probe["workspace"])+mem.read_persona_memories()
                stored=any(m.get("evidence_ref")==ref and m["content"]==evidence[expected]["text"] for m in full)
                extra[probe["id"]]={"stored":stored,"wide_rank":refs.index(ref)+1 if ref in refs else None,
                                    "wide_count":len(refs)}
            return original_evaluate(probe,hits,evidence)
        with patch.object(bench,"evaluate",inspect):
            check=bench.run(tmp,"dev","default")

        bench.require(all(check[k]==baseline[k] for k in ("fixture","runner","engine","rows")),
                      "baseline differs from current run")
    return {r["id"]:extra[r["id"]] for r in check["rows"] if r["id"] in extra and not r["rank"]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("dev",type=Path)
    args=p.parse_args()
    findings=diagnose(json.loads(args.dev.read_text(encoding="utf8")))
    print(json.dumps(findings,ensure_ascii=False,indent=2))
