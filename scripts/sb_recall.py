"""Opt-in Chinese recall. Resolve explicit names before attempting semantic quotes.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
from collections import defaultdict
import os
import re

from sb_evidence import _sources, _confirmed, _UNCERTAIN, _VALUE
import sb_policy as policy

_NAME = r"[\w·-]+(?: +[\w·-]+)*"
_ALIAS = re.compile(rf"(?:别名|又名|昵称|简称)[:：] *({_NAME})[。]?")
_NAMING = re.compile(rf"(.+?)(?:叫做|名叫|叫|取名为|命名为) *({_NAME})[。]?")
_PLAN = re.compile(r"计划|打算|准备|希望|拟于|预计|考虑|设想|将要|提议|预定")
_OWNER = re.compile(r"(?:现在|目前|如今)?(?:由|是)?谁(?:来|在)?(?:负责|牵头|管理|接手)")
_FIELD = re.compile(r"的?([\w·-]{1,48}?)(?:是什么|是谁|为谁|是多少|是几点|是多久|是哪天|在哪里|在哪儿|叫什么)")
_REFERENCE = re.compile(r"(?:你)?(?:还)?记得(?:当初|当时|以前|之前)?(?:我们|咱们)?(?:一起)?(?:做的|开发的|写的|聊过的)?(?:那个|这个)?")
_END = re.compile(r"[？?！!。呢吗呀啊吧啦 ]+$")


def _key(s):
    return " ".join(s.casefold().split())


def _alias(m):
    text = m["content"].strip()
    match = _ALIAS.fullmatch(text)
    if match:
        return match[1]
    match = _NAMING.fullmatch(text)
    if (match and _key(match[2]) == _key(m["entity"]) and not _PLAN.search(match[1])
            and not _UNCERTAIN.search(match[1]) and re.fullmatch(_NAME, match[1])):
        return match[1]


def _source(layer, m):
    return dict(id=m["id"], layer=layer, entity=m["entity"], quote=m["content"],
                evidence_ref=m["evidence_ref"], valid_from=m.get("valid_from"),
                valid_until=m.get("valid_until"), superseded_on=m.get("superseded_on"))


def _eligible(workspace, on):
    for layer, records in _sources(workspace):
        for m in policy.visible(records, on):
            if (not _confirmed(m) or not isinstance(m.get("content"), str)
                    or not isinstance(m.get("entity"), str) or not m["entity"].strip()):
                continue
            if any(m.get(k) is not None and not policy.day(m[k])
                   for k in ("valid_from", "valid_until", "superseded_on")):
                raise policy.MemoryPolicyError("Invalid date in confirmed memory")
            yield _source(layer, m), _alias(m)


def _resolve(question, rows):
    """Return all owners of the longest matching name, plus its unconsumed suffix."""
    names = defaultdict(lambda: defaultdict(list))
    for rec, alias in rows:
        owner = rec["entity"]
        names[_key(owner)][owner]
        if alias and _key(alias) != _key(owner):
            names[_key(alias)][owner].append(rec)
    q = _key(_END.sub("", question))
    q = _REFERENCE.sub("", q, count=1).strip()
    matches = [n for n in names if q.startswith(n)]
    if not matches:
        return {}, q
    name = max(matches, key=len)
    tail = q[len(name):].strip()
    if re.match(r"^(和|与|、|还有)", tail):
        return None, tail
    return names[name], tail


def _field(tail):
    if tail in ("", "叫啥", "叫什么", "叫什么名字", "的名字是什么", "的名称是什么"):
        return "name"
    if _OWNER.fullmatch(tail):
        return "负责人"
    if re.fullmatch(r"(?:的)?(?:原|当初|之前|当时)?(?:计划|打算|设想)(?:是)?(?:做)?什么", tail):
        return "plan"
    match = _FIELD.fullmatch(tail)
    if match:
        return match[1]


def _extract(entity, field, records):
    """Collect all contemporaneous assertions. Never elect a winner by recency."""
    subject = re.escape(entity)
    attr = re.escape(field)
    pattern = re.compile(rf"(?:{subject}的{attr}(?:是|为|在|[：:])|{attr}[：:]) *({_VALUE})。?")
    plan = re.compile(rf"{subject}(?:的)?(?:计划|打算|设想)(?:是|为|[：:])?(.+?)。?")
    found, unclear = [], False
    for rec in records:
        text = rec["quote"].strip()
        if field == "plan":
            match = plan.fullmatch(text)
            if match and not re.search("取消|放弃|作废|撤回|不再|未定", text):
                found.append(dict(rec, value=text))
            elif _PLAN.search(text):
                unclear = True
            continue
        match = pattern.fullmatch(text)
        if (match and len(match[1]) <= 48 and not _UNCERTAIN.search(match[1])
                and not _PLAN.search(match[1])):
            found.append(dict(rec, value=match[1]))
        elif field in text or (field == "负责人" and re.search("负责|接手|牵头", text)):
            unclear = True
    return found, unclear


def recall(query, *, workspace=None, as_of=None, semantic=False):
    """Return evidence, alias links and an explicit decision. Does not write memory."""
    if not isinstance(query, str) or not query.strip() or len(query) > 512:
        raise policy.MemoryPolicyError("Supply one question of 1 to 512 characters")
    on = policy.today() if as_of is None else policy.check_date(as_of)
    rows = list(_eligible(workspace, on))
    result = dict(as_of=on, entity=None, field=None, answer=None, status="insufficient",
                  evidence=[], bindings=[], reason="no_matching_evidence")
    owners, tail = _resolve(query.strip(), rows)
    if owners is None or len(owners) > 1:
        return dict(result, status="ambiguous", reason="multiple_entities",
                    choices=sorted(owners or []))
    if not owners:
        if not semantic:
            return result
        from sb_quote import find_quote, suggest_names
        if _REFERENCE.match(query.strip()) and re.fullmatch(_NAME, tail):
            return suggest_names(tail, rows, result, os.environ.get("SUPERBRAIN_BGE_DIR"))
        return find_quote(query, rows, result, os.environ.get("SUPERBRAIN_BGE_DIR"))
    entity, bindings = next(iter(owners.items()))
    field = _field(tail)
    result.update(entity=entity, field=field)
    records = [r for r, alias in rows if r["entity"] == entity and not alias]
    if not field:
        if semantic and re.match(r"^(?:在|放|要|能|用|是|什么|周几|星期几|多少|多久|哪|每|多长时间)", tail):
            from sb_quote import find_quote
            quoted = find_quote(entity + tail, [(r, None) for r in records], result,
                                os.environ.get("SUPERBRAIN_BGE_DIR"))
            if quoted["status"] == "quoted":
                quoted["bindings"] = bindings
            return quoted
        return dict(result, reason="unresolved_attribute")
    if field == "name":
        if not bindings:
            return dict(result, reason="no_explicit_name_link")
        return dict(result, status="supported", answer=entity, reason="confirmed_alias",
                    evidence=bindings, bindings=bindings)
    found, unclear = _extract(entity, field, records)
    if len({r["value"] for r in found}) > 1:
        return dict(result, status="conflict", reason="multiple_values",
                    evidence=found, bindings=bindings)
    if not found or unclear:
        return dict(result, reason="unclear_statement" if unclear else "no_confirmed_value")
    return dict(result, status="supported", answer=found[0]["value"], evidence=found,
                bindings=bindings, reason="plan_only" if field == "plan" else "confirmed_literal")
