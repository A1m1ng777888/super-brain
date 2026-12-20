"""Conservative question/statement compatibility for optional local semantic recall.

Return a short verbatim statement, never a generated value. These are language
heuristics, not a proof of entailment. Unrecognised intents abstain.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
import re

from sb_hybrid import encoder
from sb_policy import MemoryPolicyError

_NUMBER = r"[零一二两三四五六七八九十百千万半\d]+"
_INTERVAL = _NUMBER + r"(?:个)?(?:秒钟?|分钟|小时|天|周|星期|月|季度|年)"
_DURATION = r"持续|期限|保留|时长|有效期|可用|保存|长达|耗时|需时"
_REPEAT = r"每(?:隔)?|定期|一次|一回"
# A question must request a relation the actual text expresses. Keep specific
# intents before broader ones. Do not infer an actor from a mere mention.
_RULES = [
    ("weekday", r"周几|星期几|礼拜几", r"(?:周|星期|礼拜)[一二三四五六日天]"),
    ("clock", r"几点|什么时刻", r"\d{1,2}[:：]\d\d|[零一二两三四五六七八九十\d]+点"),
    ("frequency", r"(?:多久|多长时间|几天).*(?:一[次遍回]|一次|一趟)|多频繁|频率",
     rf"每(?:隔)?(?:{_INTERVAL}|天|周|月|年)|{_INTERVAL}一次"),
    ("duration", r"多久|多长时间|几小时|几分钟|多少天",
     rf"(?:{_DURATION}).{{0,6}}{_INTERVAL}"),
    ("price", r"多少钱|价格|费用|花费|收费", _NUMBER+r"(?:元|块钱)"),
    ("perspective", r"第几人称|什么人称|哪种人称", r"第[一二三123]人称"),
    ("people", r"(?:几个?人|多少人)(?!称)|多少位", _NUMBER+r"(?:个?人(?!称)|位)|座位.{0,6}"+_NUMBER),
    ("color", r"什么颜色|哪种颜色|什么色|主色|配色", r"色.{0,5}[红橙黄绿青蓝紫黑白棕粉灰金银褐]|[红橙黄绿青蓝紫黑白棕粉灰金银褐]色"),
    ("location", r"哪儿|哪里|哪个地方|什么地方|何处|什么位置",
     r"(?:存|放|收|约|藏|停|摆|设|留|位|挂|寄|放置|地点|位置)在|(?:地点|位置|地址)[是为：]|由.{2,12}(?:代管|保管)"),
    ("recipient", r"(?:送|交|寄|转交|发)给(?:谁|哪个部门|哪位|什么人)", r"交给|寄到|寄给|发给|送给|转交"),
    ("custodian", r"找谁(?:拿|取|借)|谁(?:保管|代管|手上|那里|那儿)|哪位保管", r"保管|代管|交给|托付|保留副本"),
    ("grouping", r"按什么|用什么(?:来)?(?:分组|分类|归类)|怎么分类", r"按|依据|根据"),
    ("storage", r"(?:怎么|如何|怎样|什么方式)(?:存放|保存|保管|储存)", r"密封|避光|冷藏|冷冻|干燥|保存在|放入"),
    ("removal", r"(?:去掉|删掉|去除|删除|剪掉|移除)什", r"删去|删除|去掉|去除|剪掉|移除"),
    ("switch_off", r"(?:关闭|关掉|关上)(?:什么|哪)", r"关掉|关上|关闭"),
    ("cleaning", r"(?:清理|清洁|擦拭|清洗)(?:哪|什么)", r"清洗|清洁|擦拭|清理"),
    ("permission", r"(?:允许|许可|可以).*(?:做什么|什么用途|怎么用)", r"允许|可用作|可以|用于|仅限"),
    ("requirement", r"(?:出示|携带|要带|带上|准备)(?:什么|哪)", r"要带|出示|携带|凭借|需带|带上"),
    ("contents", r"包括哪些|包含什么|写哪些|写什么", r"包括|包含|只写|内容[是为]|写入"),
]
_UNSAFE = re.compile(r"计划|拟定|建议|听说|将要|希望|预计|打算|不|没有|并非|未|"
                     r"可能|也许|暂|大概|取消|作废|撤回|待定|待确认|待核实|待查|"
                     r"推测|推断|假设|考虑|据说|候选|估计|疑似|[？?！!；;\n]|禁止")
_BLOCKED = re.compile(r"是否|了吗|对吗|还是|哪个项目|哪家公司|假如|如果|不是|不再|为什么|以前|去年|明年|曾经|原来|上次|上回|下次|过去|上周|昨天|明天|将来|打算|计划")


def _intent(question):
    if _BLOCKED.search(question):
        return None
    for intent, question_pattern, statement in _RULES:
        if re.search(question_pattern, question):
            return intent, statement
    return None


def _compatible(query, text, field, directory):
    # Protect modifiers on both sides of 的. Dense similarity can remain high
    # when a language, owner or subcomponent has changed.
    if query.count("的") > 1:
        return False
    if "的" in query:
        left, right = query.split("的")
        def support(part):
            return _scores(directory, part, [{"quote":text}])[0]
        if len(left) >= 2 and left not in text and support(left) < 0.48:
            return False
        if (len(right) >= 2 and not re.match("什么|哪|怎么|如何|多少|啥|几|谁|是|在|要|用|能", right)
                and right[:2] not in text):
            # A repeated topic with a new sub-object is particularly risky.
            shared = any(left[i:i+2] in text for i in range(len(left)-1))
            if (shared and support(right[:2]) < 0.45) or support(right) < 0.44:
                return False
    if field == "weekday":
        action = re.split("星期几|礼拜几|周几", query)[-1].strip("呀了呢啊？?")
        if len(action) >= 3 and not any(action[i:i+2] in text for i in range(len(action)-1)):
            return False
    return True


def _scores(directory, query, records):
    if not directory:
        raise MemoryPolicyError("Semantic recall needs SUPERBRAIN_BGE_DIR")
    try:
        return encoder(directory).scores(query, [{"content":r["quote"]} for r in records])
    except (OSError, ImportError, ValueError, RuntimeError) as exc:
        raise MemoryPolicyError("Local model unavailable or invalid") from exc


def suggest_names(subject, rows, result, directory):
    """A similarity may prompt a clarification, never establish an alias."""
    links = [(r, alias) for r, alias in rows if alias]
    if not links or len(subject) < 2:
        return result
    scores = _scores(directory, subject, [{"quote":alias} for _,alias in links])
    proposals = {}
    for (r, _), score in sorted(zip(links, scores), key=lambda p:p[1], reverse=True):
        if score >= 0.60 and len(proposals) < 3:
            proposals.setdefault(r["entity"], r)
    if not proposals:
        return result
    return dict(result, status="ambiguous", reason="unconfirmed_alias",
                choices=list(proposals), suggestions=list(proposals.values()))


def find_quote(query, rows, result, directory):
    intent = _intent(query)
    if not intent:
        return dict(result, reason="unsupported_question")
    field, statement = intent
    result = dict(result, field=field)
    records = [rec for rec, alias in rows if not alias]
    if not records:
        return result
    scores = _scores(directory, query, records)
    ranked = sorted(zip(scores, records), key=lambda pair:pair[0], reverse=True)
    score, best = ranked[0]
    quote = best["quote"].strip()
    if score < 0.48 or len(quote) > 100 or "。" in quote.rstrip("。") or _UNSAFE.search(quote):
        return dict(result, reason="weak_or_uncertain")
    if not re.search(statement, quote):
        return dict(result, reason="attribute_not_supported")
    if not _compatible(query, quote, field, directory):
        return dict(result, reason="unmatched_qualifier")
    if field == "duration" and re.search(_REPEAT, quote):
        return dict(result, reason="frequency_not_duration")
    for other_score, other in ranked[1:]:
        if other["quote"].strip() == quote and best["entity"] == other["entity"]:
            continue
        if re.search(statement, other["quote"]) and (
                best["entity"] == other["entity"] or score - other_score < 0.06):
            return dict(result, status="ambiguous", reason="competing_evidence")
    return dict(result, entity=best["entity"], status="quoted", answer=best["quote"],
                reason="semantic_quote", evidence=[best], similarity=round(score, 4),
                review_required=True)
