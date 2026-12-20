"""Frozen fresh controls. Each missing-attribute query has a related, insufficient fact.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
from time import perf_counter

from fresh_cases import CASES

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scripts"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.out.exists() or args.out.suffix != ".json":
        parser.error("Use a fresh JSON path")
    with tempfile.TemporaryDirectory(prefix="sb_fresh_") as tmp:
        os.environ["SUPERBRAIN_DATA_DIR"] = tmp
        import sb_core
        import sb_memory
        from sb_hybrid import MODES
        root = Path(tmp).resolve()
        if not all(Path(p).resolve().is_relative_to(root) for p in (
                sb_core.get_workspace_dir("fresh"), sb_core._resolve_persona_dir())):
            raise RuntimeError("refusing an unisolated workspace")
        ids = {}
        for i, (fact, _, _) in enumerate(CASES):
            m = sb_memory.add_memory(fact, entity=f"案例{i}", workspace="fresh",
                                     confirmed_by_user=True, origin="user_statement",
                                     evidence_ref=f"case-{i}")
            ids[m["id"]] = i
        results = {}
        for mode in MODES:
            rows = []
            start = perf_counter()
            for i, (fact, known, missing) in enumerate(CASES):
                for query, supported in ((known, True), (missing, False)):
                    hits = sb_memory.get_context(query, workspace="fresh", limit=5,
                                                 retrieval=mode, strict_retrieval=True)["memories"]
                    indices = [ids[m["id"]] for m in hits]
                    top = hits[0] if hits else {}
                    rows.append(dict(query=query, supported=supported, fact=fact,
                                     rank=indices.index(i)+1 if supported and i in indices else None,
                                     best=top.get("content"), score=top.get("score"),
                                     review=top.get("review_flags", [])))
            known = [r for r in rows if r["supported"]]
            absent = [r for r in rows if not r["supported"]]
            stats = dict(hit1=sum(r["rank"]==1 for r in known),
                         hit5=sum(bool(r["rank"]) for r in known),
                         no_answer_nonempty=sum(bool(r["best"]) for r in absent),
                         unflagged_missing=sum(bool(r["best"]) and not r["review"] for r in absent)
                         if mode!="bm25" else None,
                         flagged_correct=sum(bool(r["review"]) and r["rank"]==1 for r in known)
                         if mode!="bm25" else None)
            results[mode] = dict(stats=stats, rows=rows)
            print(mode, stats, round(perf_counter()-start, 2))
        with args.out.open("x", encoding="utf8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
