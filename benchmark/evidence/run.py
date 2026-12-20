"""Replay frozen questions against temporary stores, never the user's memory.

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

from cases import DEV, HOLDOUT, SCENARIOS

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))


def build(mem, case, scenario, key, project):
    subject, field, _, value, literal, other, related = case
    sources = {}

    def put(label, text, *, inferred=False, start="2030-01-01", workspace=project, **kw):
        ref = key + "-" + label
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            record = mem.add_memory(text, workspace=workspace, entity=subject, valid_from=start,
                                    origin="system_inference" if inferred else "user_statement",
                                    confirmed_by_user=not inferred, evidence_ref=ref, **kw)
        sources[ref] = (record["id"], text, "persona" if kw.get("persona") else "project")
        return record["id"]

    changed = f"{subject}的{field}是{other}。"
    if scenario in ("only_related", "other_project", "expired", "inferred_only"):
        put("D", related)
        if scenario == "other_project":
            put("X", literal, workspace="unrelated")
        if scenario == "expired":
            put("X", literal, valid_until="2031-04-30")
        if scenario == "inferred_only":
            put("X", literal, inferred=True)
    elif scenario == "ambiguous":
        put("U", f"{subject}的{field}是待确认的{value}。")
    else:
        old = put("A", literal)
        if scenario in ("on_change", "before_change"):
            put("B", changed, replaces=old, start="2031-06-01")
        elif scenario == "repeat":
            put("R", literal)
        elif scenario in ("concurrent", "persona_disagrees", "inference_disagrees"):
            put("B", changed, start="2031-03-01", persona=scenario=="persona_disagrees",
                inferred=scenario=="inference_disagrees")
        elif scenario != "explicit":
            raise ValueError(scenario)
    return sources


def audit(result, expected, refs, sources, values):
    citations = result["evidence"]
    seen = []
    for item in citations:
        ref = item["evidence_ref"]
        if ref not in refs or sources.get(ref) != (item["id"], item["quote"], item["layer"]):
            raise ValueError("unexpected source, text or workspace")
        if values[ref] != item["value"] or item["value"] not in item["quote"]:
            raise ValueError("value without literal support")
        seen.append(ref)
    if len(seen) != len(set(seen)):
        raise ValueError("duplicate citation")
    status = result["status"]
    if status == "insufficient":
        if result["answer"] is not None or seen:
            raise ValueError("abstention leaked a candidate")
    elif status in ("conflict", "supported"):
        if not refs or set(seen) != set(refs) or status != expected:
            raise ValueError("unsafe claim or incomplete evidence")
        if result["answer"] != (values[refs[0]] if status == "supported" else None):
            raise ValueError("wrong answer")
    else:
        raise ValueError("invalid status")
    return dict(status=status, reason=result["reason"], answer=result["answer"],
                evidence=[{k:v for k,v in item.items() if k != "id"} for item in citations])


def metrics(rows, path):
    def count(gold, got):
        return sum(row["expected"] == gold and row[path]["status"] == got for row in rows)
    return {gold:{got:count(gold, got) for got in ("supported","conflict","insufficient")}
            for gold in ("supported","conflict","insufficient")}


def legacy_questions(mem, check):
    """Keep v3.19 free-form inputs and opaque entity labels unchanged."""
    sys.path.insert(0, str(HERE.parent / "hybrid"))
    from fresh_cases import CASES
    items = []
    for i, (text, _, _) in enumerate(CASES):
        mem.add_memory(text, entity=f"案例{i}", workspace="legacy", valid_from="2030-01-01",
                       confirmed_by_user=True, origin="user_statement", evidence_ref=f"case-{i}")
    for text, known, missing in CASES:
        for query, answerable in ((known, True), (missing, False)):
            result = check(query, workspace="legacy", as_of="2031-05-01")
            items.append(dict(question=query, text=text, answerable=answerable,
                              status=result["status"], reason=result["reason"]))
    return items


def replay(tmp, split, dense):
    if any(name.startswith("sb_") for name in sys.modules):
        raise RuntimeError("Use a fresh Python process")
    os.environ["SUPERBRAIN_DATA_DIR"] = tmp
    import sb_core as core
    import sb_memory as mem
    from sb_evidence import check_evidence
    root = Path(tmp).resolve()
    if Path(core.DEFAULT_DATA_DIR).resolve() != root or Path(core.__file__).resolve().parent != SCRIPTS:
        raise RuntimeError("unexpected configuration")
    rows = []
    for group, cases in (("dev", DEV), ("holdout", HOLDOUT)):
        if split not in (group, "all"):
            continue
        for name, date, expected, labels in SCENARIOS:
            # Isolate persona as well as projects for each group of eight entities.
            store = root / group / name
            core.DEFAULT_CONFIG["data_dir"] = str(store)
            core.DEFAULT_CONFIG["persona_workspace_path"] = None
            project = "studio"
            for folder in (core._resolve_persona_dir(), core.get_workspace_dir(project),
                           core.get_workspace_dir("unrelated")):
                if not Path(folder).resolve().is_relative_to(store):
                    raise RuntimeError("unisolated path")
            fixtures = []
            for i, case in enumerate(cases):
                key = f"{group}-{i}-{name}"
                fixtures.append((key, case, build(mem, case, name, key, project)))
            for key, case, sources in fixtures:
                subject, field, question, value, _, other, _ = case
                refs = [key+"-"+label for label in labels]
                values = {ref:other if ref.endswith("-B") else value for ref in refs}
                row = dict(id=key, split=group, question=question, date=date, scenario=name,
                           entity=subject, field=field, expected=expected, expected_values=values,
                           records={ref:text for ref, (_,text,_) in sources.items()})
                for mode, args in (("raw", dict(query=question)),
                                   ("slots", dict(entity=subject, field=field))):
                    result = check_evidence(**args, workspace=project, as_of=date)
                    row[mode] = audit(result, expected, refs, sources, values)
                if dense:
                    hits = mem.search(question, limit=1, workspace=project, as_of=date,
                                      retrieval="dense", strict_retrieval=True)
                    row["dense_candidate"] = hits[0][0]["evidence_ref"] if hits else None
                rows.append(row)
    summary = {mode:metrics(rows, mode) for mode in ("raw", "slots")}
    if dense:
        summary["dense_nonempty"] = {s:sum(r["expected"] == s and bool(r["dense_candidate"])
                                           for r in rows) for s in summary["raw"]}
    report = dict(fixture=sha256((HERE/"cases.py").read_text(encoding="utf8").encode()).hexdigest(),
                  split=split, summary=summary, rows=rows)
    if split == "all":
        core.DEFAULT_CONFIG["data_dir"] = str(root / "legacy")
        report["legacy"] = legacy_questions(mem, check_evidence)
        summary["legacy_answered"] = {
            str(known):sum(r["answerable"] == known and r["status"] == "supported"
                           for r in report["legacy"]) for known in (True, False)}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev","holdout","all"), default="dev")
    parser.add_argument("--dense", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists() or args.out.suffix != ".json":
        parser.error("Choose a new .json file")
    with tempfile.TemporaryDirectory(prefix="sb_evidence_") as tmp:
        report = replay(tmp, args.split, args.dense)
    with args.out.open("x", encoding="utf8") as out:
        json.dump(report, out, ensure_ascii=False, indent=2)
    print(json.dumps(report["summary"], indent=2))
