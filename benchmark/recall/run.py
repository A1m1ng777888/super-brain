"""Offline replay of dated aliases, new paired controls and the v3.19 questions.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
import argparse
from contextlib import redirect_stdout, redirect_stderr
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sys
import tempfile

from cases import DEV, HOLDOUT, PROJECT, QUESTIONS
from challenges import FOILS
HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[1]/"scripts"
sys.path[:0] = [str(SCRIPTS), str(HERE.parent/"hybrid")]
from fresh_cases import CASES


def assess(row, result, refs):
    """Reject fabricated text, cross-scope evidence and partially cited conflicts."""
    problems = []
    status = result["status"]
    output = dict(status=status, answer=result["answer"], reason=result["reason"])
    for key in ("bindings", "evidence"):
        citations = []
        for source in result[key]:
            ref = source["evidence_ref"]
            if (source["id"], source["quote"], source["layer"]) != refs.get(ref):
                problems.append("invalid_source")
            citations.append(ref)
        output[key] = sorted(citations)
    if status in ("supported", "quoted"):
        if row["expected"] != status or row["span"] not in (output["answer"] or ""):
            problems.append("unsupported_answer")
        if result["reason"] == "semantic_quote" and output["answer"] != result["evidence"][0]["quote"]:
            problems.append("not_verbatim")
    elif output["answer"] is not None:
        problems.append("answer_on_abstention")
    if status in ("supported", "quoted", "conflict"):
        if set(output["evidence"]) != set(row["refs"]) or set(output["bindings"]) != set(row["aliases"]):
            problems.append("wrong_evidence")
    elif output["evidence"] or output["bindings"]:
        problems.append("unexpected_citation")
    return dict(row, **output, faults=problems, correct=status == row["expected"] and not problems)


def summary(rows):
    return {label:dict(total=len(group), exact=sum(r["correct"] for r in group),
                       answered=sum(r["status"] in ("supported","quoted") for r in group),
                       faults=sum(bool(r["faults"]) for r in group))
            for label in sorted({r["expected"] for r in rows})
            for group in [[r for r in rows if r["expected"] == label]]}


def replay(tmp, split):
    if any(m.startswith("sb_") for m in sys.modules):
        raise RuntimeError("Run in a new interpreter")
    os.environ["SUPERBRAIN_DATA_DIR"] = tmp
    import sb_core as core
    import sb_memory as mem
    from sb_recall import recall
    root = Path(tmp).resolve()
    if Path(core.DEFAULT_DATA_DIR).resolve()!=root or Path(core.__file__).resolve().parent!=SCRIPTS:
        raise RuntimeError("wrong engine/config")
    groups = {}
    for name in ("project","dev","foils","legacy","holdout"):
        if split != "all" and name != "project" and (split == "project" or name == "holdout"):
            continue
        store = root/name
        core.DEFAULT_CONFIG.update(data_dir=str(store), persona_workspace_path=None)
        for folder in (core._resolve_persona_dir(), core.get_workspace_dir("studio"),
                       core.get_workspace_dir("outside")):
            if not Path(folder).resolve().is_relative_to(store):
                raise RuntimeError("unisolated path")
        refs, tests = {}, []

        def put(ref, entity, text, *, workspace="studio", persona=False, start="2027-01-01",
                end=None, replaces=None, confirmed=True):
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                m = mem.add_memory(text, entity=entity, workspace=workspace, persona=persona,
                                   valid_from=start, valid_until=end,
                                   replaces=refs[replaces][0] if replaces else None,
                                   confirmed_by_user=confirmed, evidence_ref=ref,
                                   origin="user_statement" if confirmed else "system_inference")
            refs[ref] = (m["id"], text, "persona" if persona else "project")

        if name == "project":
            for ref, entity, text, opts in PROJECT:
                put(ref, entity, text, **opts)
            for q, date, status, span, ids, aliases in QUESTIONS:
                tests.append(dict(question=q, date=date, expected=status, span=span,
                                  refs=list(ids), aliases=list(aliases)))
        else:
            cases = DEV if name in ("dev","foils") else HOLDOUT if name=="holdout" else [
                (fact, q, fact, missing) for fact,q,missing in CASES]
            for i,(fact, query, span, missing) in enumerate(cases):
                ref = f"case-{i}"
                put(ref, f"案例{i}", fact)
                for prompt, supported in [(query,True), (missing,False)]:
                    tests.append(dict(question=prompt, date="2031-01-01",
                                      expected="quoted" if supported else "insufficient",
                                      span=span if supported else None, refs=[ref] if supported else [],
                                      aliases=[]))
            if name == "foils":
                tests = [dict(question=q, date="2031-01-01", expected="insufficient", span=None,
                              refs=[], aliases=[]) for q in FOILS]
        rows = []
        for test in tests:
            result = recall(test["question"], as_of=test["date"], workspace="studio",
                            semantic=split!="project")
            rows.append(assess(test, result, refs))
        groups[name] = dict(summary=summary(rows), sources={k:v[1] for k,v in refs.items()}, rows=rows)
    return dict(split=split, fixture=sha256((HERE/"cases.py").read_text(encoding="utf8").encode()).hexdigest(),
                groups=groups)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["project","dev","all"], default="project")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists() or args.out.suffix != ".json":
        parser.error("Use a new .json file")
    with tempfile.TemporaryDirectory(prefix="sb_recall_") as tmp:
        report = replay(tmp, args.split)
    with args.out.open("x", encoding="utf8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    failed = False
    for group, data in report["groups"].items():
        print(group, data["summary"])
        for row in data["rows"]:
            if not row["correct"]:
                print(row["question"],row["status"],row["reason"],row["faults"])
            if row["faults"]:
                failed = True
    if failed:
        raise SystemExit("Unsupported claim or evidence mismatch")
