"""Recheck all 192 previous scenarios. Accept a quote only if its source is exact.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/"evidence"), str(HERE.parents[1]/"scripts")]
from cases import DEV, HOLDOUT, SCENARIOS
from run import build, audit


def replay(tmp):
    os.environ["SUPERBRAIN_DATA_DIR"] = tmp
    import sb_core as core
    import sb_memory as mem
    from sb_recall import recall
    rows = []
    for split, cases in (("dev", DEV), ("holdout", HOLDOUT)):
        for scenario, date, expected, labels in SCENARIOS:
            store = Path(tmp)/split/scenario
            core.DEFAULT_CONFIG.update(data_dir=str(store), persona_workspace_path=None)
            if not all(Path(p).resolve().is_relative_to(store) for p in (
                    core.get_workspace_dir("studio"),core.get_workspace_dir("unrelated"),
                    core._resolve_persona_dir())):
                raise RuntimeError("Unisolated path")
            tests = {}
            for i, case in enumerate(cases):
                key = f"{split}-{i}-{scenario}"
                tests[key] = case, build(mem, case, scenario, key, "studio")
            for key,(case,sources) in tests.items():
                _, _, q, value, _, other, _ = case
                refs = [key+"-"+label for label in labels]
                values = {k:other if k.endswith("-B") else value for k in refs}
                result = recall(q, workspace="studio", as_of=date, semantic=True)
                status = result["status"]
                if status == "quoted":
                    citations = result["evidence"]
                    if expected!="supported" or len(citations)!=1 or not result.get("review_required"):
                        raise ValueError(("unsafe quote",key))
                    item = citations[0]
                    k = item["evidence_ref"]
                    if (k not in refs or values[k] not in item["quote"] or result["answer"]!=item["quote"]
                            or (item["id"],item["quote"],item["layer"]) != sources[k]):
                        raise ValueError(("misattributed quote",key))
                elif status == "ambiguous":
                    if result["answer"] is not None or result["evidence"]:
                        raise ValueError(("unsafe ambiguous result",key))
                else:
                    audit(result, expected, refs, sources, values)
                rows.append(dict(id=key, expected=expected, status=status, query=q,
                                 reason=result["reason"], answer=result["answer"]))
    summary = {label:{status:sum(r["expected"]==label and r["status"]==status for r in rows)
                      for status in ("supported","quoted","ambiguous","conflict","insufficient")}
               for label in ("supported","conflict","insufficient")}
    return dict(summary=summary, rows=rows)


if __name__=="__main__":
    out = Path(sys.argv[1])
    if out.exists() or out.suffix!=".json":
        raise SystemExit("Supply a new output .json file")
    with tempfile.TemporaryDirectory(prefix="sb_prior_") as tmp, redirect_stdout(io.StringIO()):
        result = replay(tmp)
    with out.open("x",encoding="utf8") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
    print(result["summary"])
