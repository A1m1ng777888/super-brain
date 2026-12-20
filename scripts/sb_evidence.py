"""Opt-in, extractive checks for one explicitly named single-valued field.

No score threshold or top-k filter: every visible record for the entity matters.
This narrow grammar does not attempt general question answering or NLI.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
from pathlib import Path
import re

import sb_core as core
import sb_policy as policy


_NAME = r"[\w·-]{1,48}"
# Keep a single literal space between words of a project name.
_ENTITY = r"[\w·-]+(?: [\w·-]+)*"
_QUESTION = re.compile(
    rf"(?P<entity>{_ENTITY})的(?P<field>{_NAME})"
    r"(?:是(?:什么|谁|多少|几点|多久|哪天|哪个)|在哪里)[？?]?"
)
# Values are contiguous substrings of the original statement, including dates/times.
_VALUE = r"[\w·-]+(?:[.:][0-9]+)*"
_UNCERTAIN = re.compile(
    r"不|没|未|并非|尚|待定|可能|暂|大概|估计|也许|似乎|听说|"
    r"计划|预计|疑似|应该|据说|或|还是|改为|改成|取消|作废|有误|错误|"
    r"候选|备选|忘了|记错|待确认|待核实|待查|^无$|^[非约否]|"
    r"什么|谁|哪|多少|几点|多久|是否|[吗呢吧呀么]$|[和及与].+|"
    r"^[-_]+$|大约|似是|好像|拟定|猜测|待议|待补|曾经|以前|原来|改到|"
    r"(?i:^(?:unknown|null|none|tbd|maybe|not)$)"
)


def _target(query, entity, field):
    if query is not None:
        if entity is not None or field is not None:
            raise policy.MemoryPolicyError("Use a question OR --entity and --field")
        match = _QUESTION.fullmatch(query.strip())
        if not match or query.count("的") != 1 or len(match.group("entity")) > 48:
            return None, None
        return match.group("entity"), match.group("field")
    if not (isinstance(entity, str) and len(entity) <= 48 and re.fullmatch(_ENTITY, entity)
            and isinstance(field, str) and re.fullmatch(_NAME, field)):
        raise policy.MemoryPolicyError("Supply a question or a single entity and field")
    return entity, field


def _confirmed(m):
    ref = m.get("evidence_ref")
    return (m.get("type") in ("fact", "decision", "preference")
            and m.get("confirmed_by_user") is True and m.get("provenance") == "verified"
            and m.get("provenance_source") == "user_statement"
            and isinstance(ref, str) and bool(ref.strip()))


def _sources(workspace):
    if workspace is None:
        workspace = core.resolve_workspace(initialize=False)
    if not isinstance(workspace, str) or not workspace.strip(" .") or any(
            c in workspace for c in "/\\:\0"):
        raise policy.MemoryPolicyError("Expected a workspace name")
    path = Path(core.get_workspace_dir(workspace))
    project = path.resolve()
    if project.parent != path.parent.resolve() or project.name != path.name:
        raise policy.MemoryPolicyError("Unexpected workspace path")
    yield "project", core._read_memory_list(str(project / "memories.json"))
    if project != Path(core._resolve_persona_dir()).resolve():
        yield "persona", core.read_persona_memories(strict=True)


def check_evidence(query=None, *, entity=None, field=None, workspace=None, as_of=None):
    """Return a cited literal value only when eligible observations agree."""
    entity, field = _target(query, entity, field)
    on = policy.today() if as_of is None else policy.check_date(as_of)
    result = dict(entity=entity, field=field, as_of=on, status="insufficient",
                  answer=None, evidence=[], reason="no_confirmed_value",
                  message="现有记录不足以确认这个属性，我不知道。")
    if entity is None:
        result.update(reason="unparsed_question", message="无法确定问题所指的对象和属性，请明确这两项。")
        return result

    # Require both exact metadata and a complete declarative sentence. Only
    # explicit field labels can stand alone without a subject in the text.
    prefix = re.escape(entity) + "的" + re.escape(field)
    direct = re.compile(rf"(?:{prefix}(?:是|为|在|[：:])|{re.escape(field)}[：:])"
                        rf" *(?P<value>{_VALUE})[。]?")
    findings = []
    incomplete = False
    for layer, records in _sources(workspace):
        for m in policy.visible(records, on):
            if m.get("entity") != entity or not _confirmed(m):
                continue
            text = m.get("content")
            if not isinstance(text, str) or any(
                    m.get(key) is not None and not policy.day(m[key])
                    for key in ("valid_from", "valid_until", "superseded_on")):
                incomplete = True
                continue
            match = direct.fullmatch(text.strip())
            if not match:
                # Do not mistake a non-parsed correction for corroboration.
                if field in text or not re.fullmatch(
                        rf"(?:{re.escape(entity)}的{_NAME}(?:是|为|在)|{_NAME}[：:]){_VALUE}。?",
                        text.strip()):
                    incomplete = True
                continue
            value = match.group("value")
            if len(value) > 48 or _UNCERTAIN.search(value):
                incomplete = True
                continue
            findings.append(dict(id=m["id"], layer=layer, value=value, quote=text,
                                 evidence_ref=m["evidence_ref"], valid_from=m.get("valid_from"),
                                 valid_until=m.get("valid_until")))
    values = {item["value"] for item in findings}
    if len(values) > 1:
        result.update(status="conflict", evidence=findings, reason="multiple_values",
                      message="有效记录中的取值不一致，请确认以哪一条为准。")
    elif incomplete:
        result.update(reason="ambiguous_statement", message="有记录无法可靠解读，需要核对原文。")
    elif findings:
        result.update(status="supported", evidence=findings, answer=findings[0]["value"],
                      reason="confirmed_literal", message="有已确认的原文支持。")
    return result
