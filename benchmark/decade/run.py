"""Offline Super Brain decade replay. Run as a fresh Python process.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
import argparse
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from datetime import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

from cases import DATES, PROJECTS, EVENTS, GOLD, STORIES, TRANSFER

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[1] / "scripts"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(files):
    h = hashlib.sha256()
    for f in sorted(files):
        h.update(f.name.encode() + b"\0" + f.read_text(encoding="utf-8-sig").encode())
    return h.hexdigest()


def fixtures():
    """Map human-written labels to stable IDs, independent of engine-generated UUIDs."""
    events, probes = [], []
    for index, (split, key, scope, kind, entity, literal, spoken, *claims) in enumerate(STORIES):
        require(len(claims) == len(EVENTS[kind]), key)
        labels = GOLD[kind]
        for i, (written, start, end, prior) in enumerate(EVENTS[kind]):
            letter = "ABC"[i]
            events.append(dict(id=key+letter, scope=scope, entity=entity, text=claims[i],
                               recorded=written, start=start, end=end,
                               replaces=key+prior if prior else None,
                               confirmed=not (kind == "correction" and i == 0),
                               eligible=[j for j, label in enumerate(labels)
                                         if label == letter or (label == "?" and i == 0)]))
        for when in range(6):
            epoch = min(when, 4)
            at = 1 if when == 5 else epoch
            group = "history" if when == 5 else "main"
            target = labels[at]
            workspace = PROJECTS[(index + epoch) % len(PROJECTS)] if scope == "*" else scope
            queries = [("literal", literal), ("spoken", spoken)] if when < 5 else [("as_of", literal)]
            for mode, query in queries:
                probes.append(dict(id=f"{key}.{when}.{mode}", split=split, group=group,
                                   story=key, kind=kind, epoch=epoch, at=at,
                                   mode=mode, workspace=workspace, query=query,
                                   expected=None if target in "?-" else key+target,
                                   unknown={"?":"inference_only", "-":"absent"}.get(target)))
    for key, project, other, feedback, brief, opposite in TRANSFER:
        for side, ws, text in (("X", project, feedback), ("Y", other, opposite)):
            events.append(dict(id=key+side, scope=ws, entity="交付反馈", text=text, recorded=1,
                               start=1, end=None, replaces=None, confirmed=True, eligible=[1,2,3,4]))
        for mode, ws, label, query in (("original",project,"X",feedback),
                                        ("new",project,"X",brief), ("contrast",other,"Y",brief)):
            probes.append(dict(id=f"{key}.{mode}", split="extra", group="transfer", story=key,
                               kind="transfer", epoch=4, at=4, mode=mode, workspace=ws,
                               query=query, expected=key+label, unknown=None))
    return events, probes


def validate(events, probes):
    evidence = {e["id"]: e for e in events}
    require(len(evidence)==len(events), "duplicate evidence ID")
    require(len({p["id"] for p in probes})==len(probes)==300, "invalid probe IDs/count")
    for split in ("dev", "holdout"):
        part = [p for p in probes if p["group"]=="main" and p["split"]==split]
        require(len(part)==120 and len({p["story"] for p in part})==12, "bad split")
    for e in events:
        require(e["recorded"] <= e["start"] < 5, e["id"])
        if e["replaces"]:
            old = evidence[e["replaces"]]
            require(old["scope"] == e["scope"] and old["recorded"] <= e["recorded"], e["id"])
    for p in probes:
        if p["expected"]:
            e = evidence[p["expected"]]
            require(e["confirmed"] and e["scope"] in (p["workspace"], "*")
                    and e["recorded"] <= p["epoch"] and p["at"] in e["eligible"], p["id"])
        else:
            require(p["unknown"] in ("inference_only", "absent"), p["id"])
    return evidence


def evaluate(probe, hits, evidence):
    """Hit metrics only for answerable probes. Audit each returned record independently."""
    faults = []
    for hit in hits:
        key = hit["id"]
        e = evidence[key]
        if e["scope"] not in ("*", probe["workspace"]):
            faults.append("scope:" + key)
        if e["recorded"] > probe["epoch"] or probe["at"] not in e["eligible"]:
            faults.append("time:" + key)
        if hit["confirmed"] != e["confirmed"] or hit["origin"] != (
                "user_statement" if e["confirmed"] else "system_inference"):
            faults.append("origin:" + key)
        if hit["text"] != e["text"] or hit["ref"] != "fixture-" + key:
            faults.append("evidence:" + key)
    ids = [h["id"] for h in hits]
    gold = probe["expected"]
    rank = ids.index(gold)+1 if gold in ids else None
    return dict(probe, rank=rank, hits=hits, faults=faults)


def metrics(rows):
    known = [r for r in rows if r["expected"]]
    unknown = [r for r in rows if not r["expected"]]
    return dict(n=len(rows), known=len(known), hit1=sum(r["rank"]==1 for r in known),
                hit5=sum(bool(r["rank"]) for r in known),
                mrr5=round(sum(1/r["rank"] for r in known if r["rank"])/len(known), 5) if known else None,
                unknown=len(unknown), empty=sum(not r["hits"] for r in unknown),
                faults=sum(len(r["faults"]) for r in rows))


def summary(rows):
    main = [r for r in rows if r["group"]=="main"]
    out = {group:metrics([r for r in rows if r["group"]==group])
           for group in ("main", "history", "transfer")}
    for field in ("split","kind","epoch","mode"):
        out[field] = {str(v):metrics([r for r in main if r[field]==v])
                      for v in sorted({r[field] for r in main})}
    out["transfer_mode"] = {mode:metrics([r for r in rows if r["mode"]==mode])
                            for mode in ("original","new","contrast")}
    return out


class Clock(datetime):
    current = DATES[0]

    @classmethod
    def now(cls, tz=None):
        return cls.fromisoformat(cls.current + "T12:00:00").replace(tzinfo=tz)


def run(temp, split, variant, retrieval="bm25"):
    # Refuse an already-loaded engine. Never redirect an active user session.
    require(not any(name.startswith("sb_") for name in sys.modules), "Use a fresh process")
    os.environ["SUPERBRAIN_DATA_DIR"] = temp
    sys.path.insert(0, str(SCRIPTS))
    import sb_core as core
    import sb_policy as policy
    import sb_memory as mem
    import sb_gating as gate
    import sb_forgetting as forget

    root = Path(temp).resolve()
    require(Path(core.__file__).resolve().parent == SCRIPTS and
            Path(core.DEFAULT_DATA_DIR).resolve()==root, "unisolated engine")
    for p in [core._resolve_persona_dir()] + [core.get_workspace_dir(ws) for ws in PROJECTS]:
        require(Path(p).resolve().is_relative_to(root), "unisolated store")
    events, probes = fixtures()
    evidence = validate(events, probes)
    keys, reverse, rows = {}, {}, []
    with ExitStack() as stack:
        for module in (core, forget, gate):
            stack.enter_context(patch.object(module, "datetime", Clock))
        stack.enter_context(patch.object(policy, "today", lambda: Clock.current))
        if variant=="no_decay":
            stack.enter_context(patch.object(mem, "get_memory_weight", lambda *args: 1.0))
        if variant=="no_persona_boost":
            stack.enter_context(patch.object(mem, "PERSONA_BOOST", 1.0))
        for epoch, date in enumerate(DATES):
            Clock.current = date
            for e in events:
                if e["recorded"]!=epoch:
                    continue
                shared = e["scope"]=="*"
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    item = mem.add_memory(
                        e["text"], workspace="persona" if shared else e["scope"], persona=shared,
                        entity=e["entity"], valid_from=DATES[e["start"]],
                        valid_until=DATES[e["end"]] if e["end"] is not None else None,
                        replaces=keys[e["replaces"]] if e["replaces"] else None,
                        source="fixture", confidence=0.95, dedupe=True,
                        origin="user_statement" if e["confirmed"] else "system_inference",
                        confirmed_by_user=e["confirmed"], evidence_ref="fixture-"+e["id"])
                require(item["id"] not in reverse, "unexpected dedupe: "+e["id"])
                keys[e["id"]] = item["id"]
                reverse[item["id"]] = e["id"]
            for p in probes:
                if p["epoch"]!=epoch or split not in ("all", p["split"]):
                    continue
                result = mem.search(p["query"], workspace=p["workspace"], limit=5,
                                    retrieval=retrieval, strict_retrieval=True,
                                    as_of=DATES[p["at"]] if p["group"]=="history" else None)
                hits = [dict(id=reverse[m["id"]], text=m["content"], score=round(s,6),
                             origin=m.get("provenance_source"), confirmed=m.get("confirmed_by_user"),
                             ref=m.get("evidence_ref")) for m,s,_ in result]
                rows.append(evaluate(p, hits, evidence))
    return dict(schema=1, retrieval=retrieval, fixture=digest([HERE/"cases.py"]), runner=digest([Path(__file__)]),
                engine=digest(SCRIPTS.glob("sb_*.py")), split=split, variant=variant, dates=DATES,
                summary=summary(rows), events=events, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev","holdout","all"), default="dev")
    parser.add_argument("--variant", choices=("default","no_decay","no_persona_boost"), default="default")
    parser.add_argument("--retrieval", choices=("bm25","dense","rerank","hybrid"), default="bm25")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.retrieval!="bm25" and args.variant!="default":
        parser.error("Do not combine BM25 ablations with vector modes")
    if args.variant!="default" and args.split!="dev":
        parser.error("Ablations use development questions only")
    if args.out.suffix!=".json" or args.out.exists():
        parser.error("Provide a new .json path. Existing reports are never overwritten.")
    with tempfile.TemporaryDirectory(prefix="sb_decade_") as tmp:
        report = run(tmp, args.split, args.variant, args.retrieval)
    with args.out.open("x", encoding="utf8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    for group in ("main","history","transfer"):
        print(group, report["summary"][group])
    if any(row["faults"] for row in report["rows"]):
        raise SystemExit("Scope, time or attribution violations. See report.")


if __name__ == "__main__":
    main()
