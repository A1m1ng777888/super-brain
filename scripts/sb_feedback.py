"""Explicit, project-local feedback. No write from a suggestion or a read.

Use a separate versioned log: an item-only preference must not leak into
unscoped memory search. A replacement closes its predecessor permanently.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
from collections import defaultdict
from pathlib import Path
import os
import re

import sb_core as core
import sb_policy as policy

Error = policy.MemoryPolicyError
_FORM = re.compile(
    r"(?P<scope>这次|仅本次|这篇|仅此稿|以后|今后|每次)?[，, ]*"
    r"(?:把|将)?[「“](?P<avoid>[^「」“”\r\n]+)[」”][，, ]*"
    r"(?:改成|改为|换成|替换为)[「“](?P<prefer>[^「」“”\r\n]+)[」”][。！!]?"
)
_PLAIN = re.compile(
    r"(?P<scope>这次|仅本次|这篇|仅此稿|以后|今后|每次)?[，, ]*"
    r"(?:不要|别再|别)(?P<avoid>[^，,。？！；;「」“”]+?)[，,] *"
    r"(?:改成|改为|换成)(?P<prefer>[^，,。？！；;「」“”]+)[。！!]?"
)
_LOCAL = ("这次","仅本次","这篇","仅此稿")
_REPEAT = ("以后","今后","每次")


def _text(value, limit=120):
    if (not isinstance(value, str) or not value.strip() or len(value)>limit
            or any(ord(c)<32 for c in value)):
        raise Error(f"Expected nonempty text up to {limit} characters")
    return value.strip()


def _key(value):
    return " ".join(value.casefold().split())


def _path(workspace):
    if workspace is None:
        workspace = core.resolve_workspace(initialize=False)
    name = _text(workspace)
    if not name.strip(" .") or name != workspace or any(c in name for c in "/\\:"):
        raise Error("Expected a project workspace name")
    path = Path(core.get_workspace_dir(name))
    base = path.resolve()
    if (base.parent != path.parent.resolve() or base.name != name
            or base == Path(core._resolve_persona_dir()).resolve() or name.casefold()=="persona"):
        raise Error("Feedback needs a project workspace, not a shared persona")
    file = base / "feedback.json"
    if file.is_symlink() or file.resolve().parent != base:
        raise Error("Unexpected feedback path")
    return file


def _day(value):
    return policy.today() if value is None else policy.check_date(value)


def _parse(quote, reusable):
    text = _text(quote, 1024)
    match = _FORM.fullmatch(text) or _PLAIN.fullmatch(text)
    if not match:
        raise Error("Use a single explicit correction such as 把「旧写法」改成「新写法」")
    if ((match["scope"] in _LOCAL and reusable) or
            (match["scope"] in _REPEAT and not reusable)):
        raise Error("Scope contradicts the quoted correction")
    avoid, prefer = (_text(match[k], 400) for k in ("avoid", "prefer"))
    if match.re is _PLAIN and re.search("也许|可能|如果|要不|或者|是否|试试|还是|[?!]", text):
        raise Error("Ambiguous correction, clarify the intended change first")
    if avoid == prefer:
        raise Error("The correction must change something")
    return avoid, prefer


def _rule(quote, scene, aspect, *, item, reuse, aliases, start, end, review, replaces):
    if type(reuse) is not bool or reuse == (item is not None):
        raise Error("Choose one item or explicit reuse")
    avoid, prefer = _parse(quote, reuse)
    scene, aspect = _text(scene), _text(aspect)
    if not isinstance(aliases, (list,tuple)) or len(aliases)>16:
        raise Error("Expected a list of at most 16 approved scene names")
    aliases = [_text(a) for a in aliases]
    if len({_key(a) for a in [scene]+aliases}) != len(aliases)+1:
        raise Error("Repeated scene name")
    start = _day(start)
    policy.check_window(start, end)
    if review is not None:
        policy.check_window(start, review)
        policy.check_window(review, end)
    return dict(action="record", quote=quote, avoid=avoid, prefer=prefer,
                scene=scene, aspect=aspect, aliases=aliases,
                item=None if reuse else _text(item), start=start, end=end, review=review,
                replaces=None if replaces is None else _text(replaces))


def _index(events):
    """Validate the whole log on both reads and writes, including lineage."""
    rules, closed, links, seen, ids = {}, {}, {}, set(), set()
    for e in events:
        uid = _text(e["id"])
        ref = _text(e["ref"], 240)
        if uid in ids or ref in seen or e["confirmed"] is not True:
            raise Error("Duplicate identity or invalid confirmation")
        ids.add(uid)
        seen.add(ref)
        body = {k:v for k,v in e.items() if k not in ("id","confirmed","ref")}
        if e["action"] == "record":
            expected = _rule(e["quote"], e["scene"], e["aspect"], item=e["item"],
                             reuse=e["item"] is None, aliases=e["aliases"], start=e["start"],
                             end=e["end"], review=e["review"], replaces=e["replaces"])
            target = e["replaces"]
        elif e["action"] == "link":
            uid_target = _text(e["target"])
            date = policy.check_date(e["start"])
            alias = _text(e["alias"])
            rule = rules.get(uid_target)
            if (not rule or rule["item"] is not None or date < rule["start"]
                    or (rule["end"] and date > rule["end"])
                    or (rule["review"] and date >= rule["review"])
                    or (uid_target in closed and date >= closed[uid_target])):
                raise Error("A link requires a reusable correction effective on that date")
            if (_key(alias) in {_key(a) for a in [rule["scene"]]+rule["aliases"]}
                    or any(x["target"]==uid_target and _key(x["alias"])==_key(alias)
                           and (k not in closed or date < closed[k]) for k,x in links.items())):
                raise Error("Scene already linked to this correction")
            expected = dict(action="link", target=uid_target, alias=alias, start=date)
            links[uid] = e
            target = None
        elif e["action"] == "withdraw":
            target = _text(e["target"])
            expected = dict(action="withdraw", target=target, start=policy.check_date(e["start"]))
        else:
            raise Error("Unrecognised feedback action")
        if expected != body:
            raise Error("Inconsistent feedback event")
        if target:
            old = rules.get(target) or (links.get(target) if e["action"]=="withdraw" else None)
            if not old or target in closed or e["start"] < old["start"]:
                raise Error("Expected an open predecessor and an ordered effective date")
            if e["action"]=="record" and any(e[k]!=old[k] for k in ("scene","aspect","item")):
                raise Error("A replacement cannot change the project scope, item, scene or aspect")
            closed[target] = e["start"]
        if e["action"] == "record":
            rules[uid] = e
    return rules, closed, links


def _load(path):
    data = core.read_json_strict(str(path), missing={"schema":1,"events":[]})
    try:
        if (not isinstance(data,dict) or set(data)!={"schema","events"}
                or data["schema"]!=1 or not isinstance(data["events"],list)):
            raise Error("Invalid feedback schema")
        _index(data["events"])
    except (KeyError, TypeError, ValueError) as exc:
        raise core.CorruptStoreError(str(path), str(exc)) from exc
    return data


def _commit(body, workspace, ref, confirmed):
    if type(confirmed) is not bool:
        raise Error("Expected a confirmation flag")
    if not confirmed:
        return dict(status="preview", saved=False, proposal=body)
    ref = _text(ref,240)
    path = _path(workspace)
    with core._dir_lock(str(path.parent)):
        data = _load(path)
        events = data["events"]
        for event in events:
            if event["ref"] == ref:
                if dict(body, id=event["id"], confirmed=True, ref=ref) != event:
                    raise Error("Evidence reference already identifies a different event")
                return dict(status="duplicate", saved=False, event=event)
        event = dict(body, id=core.generate_id("fb"), confirmed=True, ref=ref)
        events.append(event)
        _index(events)
        core.write_json(str(path), data)
        return dict(status="saved", saved=True, event=event)


def record(quote, *, scene, aspect, item=None, reuse=False, aliases=(), start=None,
           end=None, review=None, replaces=None, ref=None, confirmed=False, workspace=None):
    """Preview by default. A confirmed event requires a unique source reference."""
    body = _rule(quote,scene,aspect,item=item,reuse=reuse,aliases=aliases,
                 start=start,end=end,review=review,replaces=replaces)
    return _commit(body,workspace,ref,confirmed)


def withdraw(target, *, start=None, ref=None, confirmed=False, workspace=None):
    return _commit(dict(action="withdraw",target=_text(target),start=_day(start)),
                   workspace,ref,confirmed)


def link(target, alias, *, start=None, ref=None, confirmed=False, workspace=None):
    """Confirm one new task description, without extending any other correction."""
    return _commit(dict(action="link",target=_text(target),alias=_text(alias),start=_day(start)),
                   workspace,ref,confirmed)


def history(*, workspace=None):
    """Explicit audit view only. Never inject this unfiltered log into context."""
    path = _path(workspace)
    if not path.parent.exists():
        return []
    with core._dir_lock(str(path.parent)):
        return _load(path)["events"]


def _suggest(scene, pool):
    if not pool:
        return []
    from sb_hybrid import encoder
    base = os.environ.get("SUPERBRAIN_BGE_DIR")
    if not base:
        raise Error("Semantic suggestions require SUPERBRAIN_BGE_DIR")
    try:
        scores = encoder(base).scores(scene,[{"content":r["scene"]} for r in pool])
    except (OSError,ImportError,RuntimeError,ValueError) as exc:
        raise Error("Local model unavailable or invalid") from exc
    ranked = sorted(zip(scores,pool),key=lambda x:x[0],reverse=True)
    return [dict(id=r["id"],scene=r["scene"],aspect=r["aspect"],score=round(score,4))
            for score,r in ranked if score >= 0.60][:3]


def guidance(scene, *, item=None, aspect=None, as_of=None, workspace=None, semantic=False):
    """Only exact scenes or explicitly confirmed aliases can supply guidance."""
    scene = _text(scene)
    item = None if item is None else _text(item)
    aspect = None if aspect is None else _key(_text(aspect))
    on = _day(as_of)
    rules, closed, links = _index(history(workspace=workspace))
    approved = {e["target"]:e for uid,e in links.items()
                if _key(e["alias"])==_key(scene) and e["start"]<=on
                and (uid not in closed or on < closed[uid])}
    groups = defaultdict(list)
    near = []
    for uid,r in rules.items():
        if (on < r["start"] or (r["end"] and on > r["end"]) or
                (uid in closed and on >= closed[uid])):
            continue
        if r["item"] is not None and r["item"] != item:
            continue
        key = _key(r["aspect"])
        if aspect is not None and key!=aspect:
            continue
        if uid in approved or _key(scene) in {_key(a) for a in [r["scene"]]+r["aliases"]}:
            groups[key].append(r)
        elif semantic and r["item"] is None and (not r["review"] or on<r["review"]):
            near.append(r)
    decisions = []
    for key, active in sorted(groups.items()):
        # A specific exception controls this aspect of this item only.
        choices = [r for r in active if r["item"] is not None] or active
        values = {r["prefer"] for r in choices}
        if len(values)>1:
            status = "conflict"
        elif any(r["review"] and on>=r["review"] for r in choices):
            status = "review"
        else:
            status = "apply"
        decisions.append(dict(aspect=choices[0]["aspect"], status=status,
                              prefer=choices[0]["prefer"] if status=="apply" else None,
                              links=[approved[r["id"]] for r in choices if r["id"] in approved],
                              sources=[dict(id=r["id"],ref=r["ref"],quote=r["quote"],
                                            scene=r["scene"],item=r["item"]) for r in choices]))
    suggestions = _suggest(scene,[r for r in near if _key(r["aspect"]) not in groups]) if semantic else []
    return dict(scene=scene,item=item,as_of=on,decisions=decisions,suggestions=suggestions)
