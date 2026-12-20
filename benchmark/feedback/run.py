"""Replay project corrections with fixed dates in disposable stores.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile

from cases import SEEDS, CHECKS

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[1]/"scripts"
sys.path.insert(0,str(SCRIPTS))


def scenario(fb, mem, seed, case, workspace, semantic):
    scene, alias, near, unrelated, aspect, old, new, revision = seed
    name, expected, refs = case
    date = "2031-06-01"
    target, task, item, focus = workspace, scene, "draft-2", aspect
    values = {"A":new, "B":revision, "C":revision, "I":revision}
    ids = {}

    def add(label, **kw):
        local = label=="I"
        quote = ("这次" if local else "以后") + f"把「{new if label=='B' else old}」改成「{values[label]}」"
        defaults = dict(item="draft-1" if local else None, reuse=not local, aliases=[alias],
                        start="2031-01-01", scene=scene, aspect=aspect, ref=label,
                        workspace=workspace, confirmed=True)
        event = fb.record(quote, **(defaults | kw))["event"]
        ids[label] = event["id"]

    if name in ("same_item","different_item","no_item"):
        add("I")
        item = {"same_item":"draft-1","different_item":"draft-2","no_item":None}[name]
    elif name in ("last_valid_day","expired"):
        add("A",end="2031-06-01")
        if name=="expired":
            date = "2031-06-02"
    elif name in ("before_revision","revision_day","revision_expired"):
        add("A")
        add("B",start="2031-06-01",end="2031-08-31",replaces=ids["A"])
        date = {"before_revision":"2031-05-31","revision_day":"2031-06-01",
                "revision_expired":"2031-09-01"}[name]
    elif name in ("before_review","review_due"):
        add("A",review="2031-06-01")
        if name=="before_review":
            date = "2031-05-31"
    else:
        add("A")
        if name=="approved_alias":
            task = alias
        elif name=="different_project":
            target = "outside"
        elif name=="different_aspect":
            focus = "未设定的属性"
        elif name=="unrelated_scene":
            task = unrelated
        elif name=="unapproved_nearby":
            task = near
        elif name=="before_start":
            date = "2030-12-31"
        elif name in ("exception_here","exception_elsewhere"):
            add("I")
            if name=="exception_here":
                item = "draft-1"
        elif name in ("conflicting_rules","conflict_resolved"):
            add("C")
            if name=="conflict_resolved":
                fb.withdraw(ids["C"],workspace=workspace,start=date,confirmed=True,ref="W")
        elif name in ("withdrawn","withdrawal_history"):
            fb.withdraw(ids["A"],workspace=workspace,start="2031-06-01",confirmed=True,ref="W")
            if name=="withdrawal_history":
                date = "2031-05-31"
        elif name!="new_draft":
            raise ValueError(name)
    query = dict(as_of=date, item=item, aspect=focus, workspace=target)
    result = fb.guidance(task,semantic=semantic,**query)
    decisions = result["decisions"]
    actual = decisions[0]["status"] if len(decisions)==1 else "none" if not decisions else "multiple"
    sources = [s for d in decisions for s in d["sources"]]
    answer = decisions[0]["prefer"] if decisions else None
    wanted = values[refs] if expected=="apply" else None
    if (actual!=expected or answer!=wanted or sorted(s["ref"] for s in sources)!=sorted(refs)
            or any(ids[s["ref"]]!=s["id"] or values[s["ref"]] not in s["quote"] for s in sources)):
        raise ValueError((workspace,name,"wrong scope, decision, value or source",result))
    ctx = mem.get_context("继续当前任务", scene=task, **query)
    wanted_ctx = [dict(status=expected,aspect=aspect,prefer=wanted,refs=list(refs))] if refs else []
    if ctx.get("feedback")!=wanted_ctx or ctx["memories"]:
        raise ValueError((workspace,name,"unexpected context",ctx))
    proposals = result["suggestions"]
    for candidate in proposals:
        if (candidate["id"]!=ids.get("A") or name not in ("unapproved_nearby","unrelated_scene")
                or set(candidate)!={"id","scene","aspect","score"}):
            raise ValueError((name,"leaked suggestion",candidate))
    return dict(case=name,scene=scene,task=task,aspect=focus,item=item,on=date,
                other_project=workspace!=target,expected=expected,status=actual,prefer=answer,
                refs=list(refs),suggested=bool(proposals),
                score=proposals[0]["score"] if proposals else None,
                events=[{k:v for k,v in e.items() if k in ("action","ref","quote","item","start","review","end")}
                        for e in fb.history(workspace=workspace)])


def run(tmp, semantic):
    if any(k.startswith("sb_") for k in sys.modules):
        raise RuntimeError("Use a new process")
    os.environ["SUPERBRAIN_DATA_DIR"] = tmp
    import sb_core as core
    import sb_feedback as fb
    import sb_memory as mem
    root = Path(tmp).resolve()
    if Path(core.__file__).resolve().parent!=SCRIPTS or Path(core.DEFAULT_DATA_DIR).resolve()!=root:
        raise RuntimeError("unexpected configuration")
    rows = []
    for i, seed in enumerate(SEEDS):
        for case in CHECKS:
            workspace = f"s{i}-{case[0]}"
            if not all(Path(p).resolve().is_relative_to(root) for p in (
                    core.get_workspace_dir(workspace),core.get_workspace_dir("outside"),core._resolve_persona_dir())):
                raise RuntimeError("unisolated path")
            rows.append(scenario(fb,mem,seed,case,workspace,semantic))
    totals = {k:sum(r["status"]==k for r in rows) for k in ("apply","none","conflict","review")}
    if semantic:
        for label in ("unapproved_nearby","unrelated_scene"):
            totals[label+"_suggested"] = sum(r["case"]==label and r["suggested"] for r in rows)
    return dict(fixture=sha256((HERE/"cases.py").read_text(encoding="utf8").encode()).hexdigest(),
                semantic=semantic,totals=totals,rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--semantic",action="store_true")
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    if args.out.suffix!=".json" or args.out.exists():
        parser.error("Use a new .json path")
    with tempfile.TemporaryDirectory(prefix="sb_feedback_") as tmp:
        report = run(tmp,args.semantic)
    with args.out.open("x",encoding="utf8") as f:
        json.dump(report,f,ensure_ascii=False,indent=2)
    print(len(report["rows"]), report["totals"])
