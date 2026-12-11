#!/usr/bin/env python3
"""
SuperBrain Memory Engine v3.0.0
Memory CRUD, confidence management, merging, time-decay retrieval.
v3.0.0: Auto-store, cross-session association, typo correction, expression learning.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""

import sys
import os
import re
import functools
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sb_core import (
    generate_id, get_timestamp, read_memories, write_memories,
    read_graph, write_graph, update_meta, print_json, print_table,
    ensure_workspace, load_config, read_json, write_json, get_workspace_dir,
    read_persona_memories, write_persona_memories, get_persona_workspace_dir,
    workspace_lock, persona_lock, bump_access_stats, CorruptStoreError
)
from sb_search import (
    simhash, search_memories, find_duplicates,
    ternary_hash, fuzzy_match, fuzzy_token_match, levenshtein_distance,
    tokenize
)
# v3.6.1: 接入 GWT 门控层（冷存储/活跃工作空间两层）。sb_gating 仅依赖 sb_core，无反向 import，单向安全。
from sb_gating import compute_salience, is_promoted, _audit_log, _cap_enforce, DEFAULT_CAP
# v1.0.0: 遗忘治理（实验 1 结论落地：软切降权，不降级检索算法）
from sb_forgetting import compute_project_stats, get_memory_weight


def _write_locked(func):
    """写事务装饰器：把整个 read→modify→write 序列包进跨进程锁。

    2026-08-30 并发安全修复：DSH / WorkBuddy / tdai-memory 三客户端并发写同一份库时，
    原子写只防文件损坏，防不了 lost update。锁必须覆盖完整事务（读→改→写），
    因此挂在事务函数层而非 write_json 层。锁进程内可重入（auto_store→add_memory
    嵌套安全）。要求 workspace 以 kwargs 传递（现有全部调用方均如此）。

    v3.16.1 (SB-02)：锁按**实际写入目标**选取，而不是按调用方传参。
    原版一律 workspace_lock(kwargs["workspace"])，而 persona=True 分支写的是
    get_persona_workspace_dir() 指向的另一个目录——CLI 传 persona=True、
    适配器传 workspace="persona"，两者写同一份文件却锁不同目录，并发写丢失。
    现在 persona 分支走 persona_lock()（锁 config.persona_workspace_path 真实目录）。
    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if kwargs.get("persona"):
            with persona_lock():
                return func(*args, **kwargs)
        ws = kwargs.get("workspace")
        with workspace_lock(ws):
            return func(*args, **kwargs)
    return wrapper


# Memory types
MEMORY_TYPES = ["fact", "preference", "event", "relationship", "task", "decision", "context", "reasoning_intermediate"]

# Default attributes for each type
TYPE_DEFAULTS = {
    "fact": {"scope": "global", "category": "knowledge"},
    "preference": {"scope": "global", "category": "personal"},
    "event": {"scope": "workspace", "category": "history"},
    "relationship": {"scope": "global", "category": "social"},
    "task": {"scope": "workspace", "category": "work", "task_status": "active"},
    "decision": {"scope": "workspace", "category": "work"},
    "context": {"scope": "session", "category": "background"},
    "reasoning_intermediate": {"scope": "session", "category": "reasoning"}
}

# v3.11.2: 幂等写入的相似度阈值（仅 add_memory(dedupe=True) 时生效）。
# 标定依据见 add_memory 的 docstring：真实重复对 sim=1.0000，
# 随机基线 max=0.719 → 0.95 有 0.23 安全余量。不要下调到 0.85。
DEDUPE_SIMHASH_THRESHOLD = 0.95

# v3.7: provenance labels — Karpathy "召唤的幽灵" 落地
# 在 get_context 输出中标注每条记忆的可信度来源
PROVENANCE_LABELS = {
    "verified": "✅已验证",
    "inferred": "🧠推断",
    "reasoning_step": "🔗推理步骤",
    "unknown": "❓未标注"
}

# v3.11.2 P0-E: persona（常驻身份层）相对 project 层的排序加成。
# 语义是「**相关**的身份记忆优先」，不是「身份记忆无条件优先」——
# 后者正是 P0-E 要修的缺陷（实测 persona 独占 60% 的 top-5 槽位）。
# 加成必须与 project 层共享同一归一化基准才成立，见 search() 内的合并检索。
PERSONA_BOOST = 1.1


# v3.16.1 (SB-05)：关键 token 签名——决定两条相似内容是否「等价」。
# SimHash 判重对单字数值改动不敏感（实测「30集→31集」sim=0.938），
# 一旦越过 0.95 就会把数值更正当重复吞掉。这里把数字/日期/版本/比例/
# 否定词单独抽出来比对：签名不同 = 内容不等价 = 不许当重复跳过。
_CRITICAL_PATTERNS = (
    re.compile(r"\d+(?:[.,]\d+)*\s*%"),          # 百分比 12.5%
    re.compile(r"\d{4}-\d{1,2}-\d{1,2}"),        # 日期 2026-12-11
    re.compile(r"\bv?\d+(?:\.\d+){1,}\b"),       # 版本号 v3.16.1 / 1.2.3
    re.compile(r"\d+\s*[:：/]\s*\d+"),           # 比例 9:16 / 16:9
    re.compile(r"\d+(?:\.\d+)?"),                # 裸数字 30 / 31 / 3.5
    re.compile(r"不|没|未|无|非|禁止|不得|无需|勿|别"),  # 否定词
)


def _critical_signature(text):
    """抽取关键 token 签名（保序去重的元组）。

    用于幂等去重的安全阀：签名一致才允许把两条高相似内容当作同一条。
    """
    if not text:
        return ()
    tokens = []
    for pat in _CRITICAL_PATTERNS:
        for m in pat.findall(text):
            tok = m if isinstance(m, str) else m[0]
            tok = re.sub(r"\s+", "", tok)
            if tok and tok not in tokens:
                tokens.append(tok)
    return tuple(tokens)


def _signature_diff(old_sig, new_sig):
    """把两个签名的差异压成一行可读文本（用于去重提示）。"""
    old_set, new_set = set(old_sig), set(new_sig)
    removed = sorted(old_set - new_set)
    added = sorted(new_set - old_set)
    parts = []
    if removed:
        parts.append("旧有 " + "/".join(removed[:4]))
    if added:
        parts.append("新有 " + "/".join(added[:4]))
    return "；".join(parts) if parts else "顺序不同"


def compute_provenance(mem):
    """
    v3.7: 根据 confidence + type 自动判定记忆的来源可信度等级。
    Karpathy LLM=召唤的幽灵 → 诚实标注而非伪装事实。

    返回 (provenance, provenance_source, confidence_adjustment)
    - provenance: verified / inferred / reasoning_step / unknown
    - provenance_source: user_statement / system_inference / reasoning_capture / auto_ingest
    - confidence_adjustment: multiplier for original confidence (仅在 downgrade 时有效)
    """
    mem_type = mem.get("type", "fact")

    # reasoning_intermediate 始终标为推理步骤——它可能是幽灵
    if mem_type == "reasoning_intermediate":
        return ("reasoning_step", "reasoning_capture", 1.0)

    conf = float(mem.get("confidence", 0.5))

    if conf >= 0.9:
        return ("verified", "user_statement", 1.0)       # 用户直述，不需要调整
    elif conf >= 0.7:
        return ("inferred", "system_inference", 1.0)      # 强推断，保持原置信度
    elif conf >= 0.5:
        return ("inferred", "auto_ingest", 1.0)           # 自动入库，保持
    else:
        return ("unknown", "system_inference", 1.0)       # 低置信度，不调整数字但标来源


@_write_locked
def add_memory(content, mem_type="fact", entity=None, confidence=0.8,
               source=None, attributes=None, tags=None, workspace=None,
               valid_from=None, valid_until=None, replaces=None,
               persona=False, dedupe=False):
    """
    Add a new memory to the store.

    v3.8.0: persona=True 时写入 persona workspace（常驻身份层）而非 project workspace。
    用于存储砚的身份记忆（偏好/决策/身份/跨项目事实），不随 cwd 切换。

    v3.11.2: dedupe=True 时开启**幂等写入**——若库中已存在高度相似
    （simhash 相似度 >= DEDUPE_SIMHASH_THRESHOLD）的 active 记忆，
    则**不新增**，直接返回那条已有记忆（并附 `_dedupe_hit` 标记）。
    默认 False，保持既有行为不变。

    为什么要做成可选而不是默认开启：
    下方已有的冲突检测是「只告警不阻断」（v3.8.7 注释：短字符串 SimHash
    偏高，误伤面大）。实测（2026-08-30）给了量化依据：随机 300 对记忆的
    simhash 相似度中位 0.516 / p90 0.594 / **max 0.719**，而真实重复对的
    sim = 1.0000。即阈值取 0.95 时，相对随机基线有 **0.23 的安全余量**；
    但取 0.85 时，在约 15 万对的全量空间里尾部可能触及。
    所以：0.95 足够安全，但仍属**行为变更**，默认关闭，由调用方显式开启。
    
    Temporal parameters (v2.1.0):
        valid_from: ISO date string (e.g. "2023-01-01") — when this fact became true
        valid_until: ISO date string (e.g. "2025-12-31") — when this fact ceased to be true
        replaces: Memory ID of an older memory this one supersedes
        
    When replaces is provided, the old memory is marked as 'superseded'
    and linked via replaced_by. Conflict detection warns on overlapping
    temporal ranges for the same entity+type.
    
    Returns the created memory dict.
    """
    if mem_type not in MEMORY_TYPES:
        raise ValueError(f"Invalid memory type: {mem_type}. Must be one of {MEMORY_TYPES}")

    # B3 修复 (2026-07-10): 校验空 content，避免创建空记忆污染数据
    if not content or not content.strip():
        raise ValueError("content cannot be empty or whitespace-only")

    # v3.8.0: persona 层走独立的读写路径
    # v3.16.1 (SB-03)：写事务一律 strict 读——文件损坏时抛 CorruptStoreError
    # 拒绝写入，绝不拿 [] 继续写把损坏文件覆盖成「只剩新记录」。
    if persona:
        memories = read_persona_memories(strict=True)
    else:
        memories = read_memories(workspace, strict=True)
    config = load_config()

    # v3.12.2（阶段2-B 时态启用）：valid_from 缺省锚定创建日期。
    # 动机：字段与冲突检测/过期降权（×0.85）机制 v2.1.0 就在，但生产库
    # 全量 valid_from=None——时态层整体休眠。默认锚定后：
    #   - 同 entity+type 的时间重叠检查（需要双方都有 valid_from）真正生效；
    #   - 每条记忆有「生效起点」，supersede 链（valid_until）有可对齐的锚。
    # 风险面：valid_from 单独存在不触发任何检索惩罚（惩罚只看 valid_until），
    # 零行为回归。存量记忆由 backfill_valid_from.py 一次性回填。
    if valid_from is None and config.get("temporal", {}).get("enabled", True):
        from datetime import datetime as _dt  # 本文件 datetime 均为函数内局部导入，此处保持同风格
        valid_from = _dt.now().strftime("%Y-%m-%d")

    # Merge default attributes with provided ones
    default_attrs = TYPE_DEFAULTS.get(mem_type, {}).copy()
    if attributes:
        default_attrs.update(attributes)
    if tags:
        default_attrs["tags"] = tags if isinstance(tags, list) else [tags]

    # R10 修复 (2026-07-10): 提前生成 new_id + SimHash，供 replaces 和冲突检测使用
    new_id = generate_id("mem")
    full_text = f"{entity or ''} {content}"
    sh = simhash(full_text, config.get("simhash_bits", 64))
    th = ternary_hash(full_text, config.get("simhash_bits", 64))

    # --- v3.11.2: 幂等写入（可选）---
    # 与下方「只告警不阻断」的冲突检测不同，这里会**真的不写入**。
    # 放在写入边界做防御，胜过事后靠审计清理（实测重复率 0.7%，
    # 但它是个会持续累积的问题）。
    #
    # v3.16.1 (SB-05) 两处修正：
    #   ① 显式 replaces 时**不做**幂等跳过——调用方已指明这是替代，
    #      原版在处理替代关系之前就提前 return，旧记忆永远不会被标 superseded。
    #   ② 关键 token（数字/日期/版本/比例/否定词）不同就不算重复。
    #      SimHash 对「30集→31集」这类单字差异不敏感（实测 sim=0.938），
    #      一旦越过阈值就会把数值更正当重复吞掉。相似度只用于**提示**差异，
    #      不作为「内容等价」的判据。
    if dedupe and not replaces:
        try:
            from sb_search import simhash_similarity as _sh_sim
            new_sig = _critical_signature(content)
            for _ex in memories:
                if _ex.get("status") != "active":
                    continue
                if (_ex.get("entity") or "general").lower() != (
                        entity or "general").lower():
                    continue
                if _ex.get("type") != mem_type:
                    continue
                if _sh_sim(sh, _ex.get("simhash") or 0) < DEDUPE_SIMHASH_THRESHOLD:
                    continue
                ex_sig = _critical_signature(_ex.get("content", ""))
                if ex_sig != new_sig:
                    print(f"  ⓘ 相似但关键信息不同（{_ex['id']}），不视为重复："
                          f"{_signature_diff(ex_sig, new_sig)}")
                    continue
                print(f"  ⓘ 幂等写入：已存在高度相似记忆 {_ex['id']}"
                      f"（simhash >= {DEDUPE_SIMHASH_THRESHOLD}），跳过新增。")
                # 不修改原对象：加下划线前缀的副本字段，避免污染落盘数据
                hit = dict(_ex)
                hit["_dedupe_hit"] = True
                return hit
        except (ImportError, TypeError, ValueError) as e:
            print(f"  ⚠ 幂等写入检查跳过：{e}")

    # --- Temporal: handle replaces (v2.1.0) ---
    if replaces:
        # Link to old memory — mark it superseded
        for old_mem in memories:
            if old_mem["id"] == replaces and old_mem.get("status") == "active":
                old_mem["status"] = "superseded"
                old_mem["replaced_by"] = new_id  # R10: 用真实 ID，不用 placeholder
                break

    # --- Temporal: conflict detection (v2.1.0) + R11 内容相似度 ---
    conflict = False
    conflict_target = None  # v3.8.7: 记录冲突目标，用于自动 replaces
    if config.get("temporal", {}).get("conflict_detection", True):
        entity_key = (entity or "general").lower()
        for existing in memories:
            if existing.get("entity", "").lower() != entity_key:
                continue
            if existing.get("type") != mem_type:
                continue
            if existing.get("status") not in ("active", "superseded"):
                continue
            # R11: 内容相似度检查（无论有无 valid_from，用 SimHash 防绕过）
            try:
                from sb_search import simhash_similarity
                sim = simhash_similarity(sh, existing.get("simhash") or 0)
                if sim >= 0.85:
                    if config.get("temporal", {}).get("conflict_overlap_warning", True):
                        print(f"  ⚠ Near-duplicate content with memory {existing['id']} (sim={sim:.3f})")
                    conflict = True
                    # v3.8.7: 记录 conflict score，auto-replace 仅对 ≥0.95 生效
                    conflict_score = sim
                    conflict_target = existing
                    if sim >= 0.95:
                        break  # 极高相似，立即截断（无需继续检查其他记忆）
            except (ImportError, TypeError, ValueError) as e:
                print(f"  ⚠ SimHash conflict check skipped: {e}")
            except Exception:
                pass
            # 时间重叠检查（需要双方都有 valid_from）
            ex_from = existing.get("valid_from")
            if not ex_from or not valid_from:
                continue
            ex_until = existing.get("valid_until") or "9999-12-31"
            new_until = valid_until or "9999-12-31"
            if valid_from <= ex_until and new_until >= ex_from:
                if config.get("temporal", {}).get("conflict_overlap_warning", True):
                    print(f"  ⚠ Temporal overlap detected with memory {existing['id']}")
                    print(f"    Existing: {existing.get('valid_from', '?')} → {existing.get('valid_until', 'ongoing')}")
                    print(f"    New:      {valid_from} → {valid_until or 'ongoing'}")
                    print(f"    Tip: use --replaces {existing['id']} if this supersedes the old fact.")
                conflict = True
                break

    # v3.8.7: conflict_score/conflict_target 已记录供诊断。
    # auto-replace 不在此层做——短字符串 SimHash 偏高，误伤面大。
    # R10: SimHash/ternary_hash/new_id 已在上方提前生成
    memory = {
        "id": new_id,
        "timestamp": get_timestamp(),
        "type": mem_type,
        "entity": entity or "general",
        "content": content,
        "attributes": default_attrs,
        "source_session": source or "unknown",
        "confidence": confidence,
        "last_accessed": get_timestamp(),
        "access_count": 0,
        "status": "active",
        "simhash": sh,
        "ternary_hash": th,  # v3.0.0
        "related_nodes": [],
        "valid_from": valid_from,
        "valid_until": valid_until,
        "replaces": replaces,
        "replaced_by": None,
        "salience": float(confidence),  # 占位，下方接入门控层后覆盖为真实显著度
        "chain_id": None,
        "reasoning_role": None,
        "workspace_promoted": False,  # 占位，下方接入门控层后覆盖为真实晋升标记
        "gating_override": None  # v3.6.1: 手动 promote/demote 标记（None/promote/demote）
    }

    # R10: replaced_by 已在上方 replaces 处理时一次性设置，无需二次更新

    # v3.6.1: 入库即晋升（接 GWT 门控层的选择性原则）
    # 单点接 add_memory 即覆盖 memory add / auto_store / longterm ingest 全部入口，
    # 让晋升在编码时发生，而非等查询时惰性重算。
    # v3.8.0: persona 层的门控计算用 "persona" 当 workspace 名
    effective_ws = "persona" if persona else workspace
    memory["salience"] = compute_salience(memory, effective_ws)
    memory["workspace_promoted"] = is_promoted(memory, effective_ws)

    # v3.7: provenance 自动标注 — 诚实区分验证过 vs 推断 vs 推理步骤
    provenance, provenance_source, _ = compute_provenance(memory)
    memory["provenance"] = provenance
    memory["provenance_source"] = provenance_source

    memories.append(memory)
    # v3.8.0: persona 层走独立写入路径
    if persona:
        write_persona_memories(memories)
    else:
        write_memories(memories, workspace)

    # v3.7: audit trail — 记录自动入库+自动晋升
    if memory.get("workspace_promoted"):
        _audit_log("auto_promote", new_id,
                   f"Auto-promoted via ingest (salience={memory.get('salience', '?')})",
                   {"workspace_promoted": False}, {"workspace_promoted": True},
                   reversible=True, workspace=effective_ws)
    else:
        _audit_log("auto_ingest", new_id,
                   f"Auto-ingested (salience={memory.get('salience', '?')} < threshold)",
                   {}, {"workspace_promoted": False},
                   reversible=False, workspace=effective_ws)

    # v3.11.2 (P0-H，编号顺延：P0-E persona / P0-F CJK 已占用): 写入路径事件驱动的容量执行。
    # 架构错位（2026-08-30 定位）：治理逻辑（_cap_enforce 降级）此前只挂在
    # 查询路径（get_active_workspace / chain_ignite），而 selfcheck 的
    # gating_flood_protection 直读存储里的 workspace_promoted 标志——只要
    # 不走查询路径，超容状态永不纠正，selfcheck 持续 CRITICAL（实测 137>50）。
    # add_memory 是全部入库入口（memory add / auto_store / longterm ingest
    # 的单点），在此直接执行容量约束，洪水保护不再依赖调用方自律。
    # 注意 _cap_enforce 只改内存不落盘，需在此重写。
    if memory.get("workspace_promoted"):
        active_after = [m for m in memories if m.get("status") == "active"]
        demoted = _cap_enforce(active_after, DEFAULT_CAP, effective_ws)
        if demoted:
            # 新记忆自身也可能被降级（salience 排不进 top-cap），落盘前同步标志
            if persona:
                write_persona_memories(memories)
            else:
                write_memories(memories, workspace)

    # v3.15.0 (2026-10-20)：守护停滞惰性提醒（零成本、只读一个文件）。
    # 背景：schtasks 调度在某些环境不可用（沙箱黑名单实测），守护可能静默停摆
    # 数月无人察觉。add_memory 是全部入库的单点入口，在此读 health_state.json
    # 的 timestamp，超 3 天未更新就往 stderr 打一行提醒（不打断流程、不改数据）。
    try:
        _hs_path = os.path.join(sb_core.DEFAULT_DATA_DIR, "health_state.json")
        if os.path.exists(_hs_path):
            with open(_hs_path, "r", encoding="utf-8") as _f:
                _hs = json.load(_f)
            _ts = (_hs or {}).get("timestamp")
            if _ts:
                from datetime import datetime, timezone
                _last = datetime.fromisoformat(str(_ts).replace("Z", "+00:00"))
                _days = (datetime.now(timezone.utc) - _last).days
                if _days >= 3:
                    print(f"⚠ 健康守护已 {_days} 天未运行（health_state.json 停于 "
                          f"{str(_ts)[:10]}）。跑一次 `SB healthlite` 可恢复体检。",
                          file=sys.stderr)
    except Exception:
        pass  # 提醒失败绝不拖垮入库主路径

    return memory


def get_memory(mem_id, workspace=None):
    """Get a single memory by ID."""
    memories = read_memories(workspace)
    for m in memories:
        if m["id"] == mem_id:
            return m
    return None


def list_memories(mem_type=None, entity=None, status="active", limit=50,
                  workspace=None, sort="time"):
    """
    List memories with optional filters.
    sort: 'time' (newest first), 'confidence' (highest first), 'access' (most accessed first)
    """
    memories = read_memories(workspace)
    filtered = memories

    if mem_type:
        filtered = [m for m in filtered if m.get("type") == mem_type]
    if entity:
        filtered = [m for m in filtered if m.get("entity", "").lower() == entity.lower()]
    if status:
        filtered = [m for m in filtered if m.get("status", "active") == status]

    # Sort
    if sort == "time":
        filtered.sort(key=lambda m: m.get("timestamp", ""), reverse=True)
    elif sort == "confidence":
        filtered.sort(key=lambda m: m.get("confidence", 0), reverse=True)
    elif sort == "access":
        filtered.sort(key=lambda m: m.get("access_count", 0), reverse=True)

    return filtered[:limit]


@_write_locked
def update_memory(mem_id, content=None, confidence=None, status=None,
                  attributes=None, workspace=None,
                  valid_from=None, valid_until=None):
    """
    Update an existing memory.
    v2.1.0: supports updating valid_from and valid_until temporal fields.
    Returns the updated memory or None.
    """
    memories = read_memories(workspace, strict=True)
    updated = None
    for m in memories:
        if m["id"] == mem_id:
            if content is not None:
                m["content"] = content
                # Recalculate both hashes (v3.8.7: 补 ternary_hash 更新 + simhash_bits 一致性)
                full_text = f"{m.get('entity', '')} {content}"
                bits = load_config().get("simhash_bits", 64)
                m["simhash"] = simhash(full_text, bits)
                m["ternary_hash"] = ternary_hash(full_text, bits)
            if confidence is not None:
                m["confidence"] = confidence
            if status is not None:
                m["status"] = status
            if attributes is not None:
                if "attributes" not in m:
                    m["attributes"] = {}
                m["attributes"].update(attributes)
            # v2.1.0: temporal field updates
            if valid_from is not None:
                m["valid_from"] = valid_from
            if valid_until is not None:
                m["valid_until"] = valid_until
            updated = m
            break

    if updated:
        write_memories(memories, workspace)
    return updated


@_write_locked
def delete_memory(mem_id, workspace=None):
    """Delete a memory by ID. Returns True if deleted."""
    memories = read_memories(workspace, strict=True)
    original_len = len(memories)
    memories = [m for m in memories if m["id"] != mem_id]
    if len(memories) < original_len:
        write_memories(memories, workspace)
        # Also clean up graph references
        graph = read_graph(workspace)
        changed = False
        for node_id, node in graph.get("nodes", {}).items():
            if mem_id in node.get("related_memories", []):
                node["related_memories"] = [x for x in node.get("related_memories", []) if x != mem_id]
                changed = True
        for edge_id, edge in graph.get("edges", {}).items():
            if edge.get("source_memory") == mem_id:
                edge["source_memory"] = None
                changed = True
        if changed:
            write_graph(graph, workspace)
        return True
    return False


@_write_locked
def merge_memories(id1, id2, workspace=None):
    """
    Merge two memories. The higher-confidence memory absorbs the lower one.
    Returns the merged memory or None if failed.
    """
    memories = read_memories(workspace, strict=True)  # v3.8.7: 直接持有全量引用，不走 update_memory 的重复读
    m1 = m2 = None
    for m in memories:
        if m["id"] == id1: m1 = m
        if m["id"] == id2: m2 = m
    if not m1 or not m2:
        print(f"  ⚠ merge_memories: one or both IDs not found (id1={id1}, id2={id2})")
        return None

    # Determine which absorbs which
    if m1["confidence"] >= m2["confidence"]:
        keeper, deprecated = m1, m2
    else:
        keeper, deprecated = m2, m1

    # Merge content (append if different)
    if deprecated["content"] not in keeper["content"]:
        keeper["content"] = keeper["content"] + " [merged: " + deprecated["content"] + "]"

    # Boost confidence slightly (corroboration)
    keeper["confidence"] = min(1.0, keeper["confidence"] + 0.05)

    # Merge attributes
    keeper_attrs = keeper.get("attributes", {})
    dep_attrs = deprecated.get("attributes", {})
    for k, v in dep_attrs.items():
        if k not in keeper_attrs:
            keeper_attrs[k] = v
        elif k == "tags" and isinstance(keeper_attrs[k], list):
            for tag in v if isinstance(v, list) else [v]:
                if tag not in keeper_attrs[k]:
                    keeper_attrs[k].append(tag)
    keeper["attributes"] = keeper_attrs

    # Merge related nodes
    keeper["related_nodes"] = list(set(
        keeper.get("related_nodes", []) + deprecated.get("related_nodes", [])
    ))

    # v3.8.7: 不走 update_memory（会从磁盘重读、丢失 related_nodes 合并结果）。
    # 直接在 memories 列表上操作后一次性写回——避免 3 次文件读取。
    keeper["attributes"] = keeper_attrs
    deprecated["status"] = "archived"
    deprecated["replaced_by"] = keeper["id"]
    write_memories(memories, workspace)
    _audit_log("merge", keeper["id"],
               f"Merged {deprecated['id']} into keeper (similarity-based)",
               {}, {"merged_from": deprecated["id"]},
               reversible=False, workspace=workspace)

    return keeper


def search(query, limit=10, workspace=None, update_access_stats=False,
           include_expired=False):
    """
    Search memories using hybrid retrieval.
    v2.1.0: time-aware filtering — expired memories get slight score penalty.
    R4 修复 (2026-07-10): update_access_stats 参数化写副作用，调用方可禁用。
    v3.9.5 P2-11: 默认关 access 回写（读路径不带写副作用），调用方显式 opt-in。
    R5 修复 (2026-07-10): 过期判断加日期格式校验，非 YYYY-MM-DD 不误判。

    v3.16.1 (SB-06)：默认在**排序前过滤**失效记录，而不是只降权。
      原版对过期记录 ×0.85、对未来记录（valid_from > 今天）完全不处理，
      实测 2020 年过期的结论仍能排第一、2099 年才生效的记录也排第一。
      现在默认排除「已过期」与「尚未生效」两条，include_expired=True 时
      保留历史模式（仍走 ×0.85 降权，用于查历史）。
    Returns list of results with scores.
    """
    from datetime import datetime, timezone as tz
    memories = read_memories(workspace)
    now = datetime.now().strftime("%Y-%m-%d")  # v3.8.7: 本地时间

    def _is_date(s):
        # R5: 格式校验——非 YYYY-MM-DD 不参与时效判断
        try:
            datetime.strptime(str(s)[:10], "%Y-%m-%d")
            return True
        except (ValueError, TypeError):
            return False

    def _in_window(m):
        if include_expired:
            return True
        valid_until = m.get("valid_until")
        if valid_until and _is_date(valid_until) and valid_until[:10] < now:
            return False  # 已过期
        valid_from = m.get("valid_from")
        if valid_from and _is_date(valid_from) and valid_from[:10] > now:
            return False  # 尚未生效
        return True

    # Only search active memories（v3.16.1：叠加时效窗口过滤）
    active = [m for m in memories
              if m.get("status") == "active" and _in_window(m)]
    config = load_config()
    threshold = config.get("similarity_threshold", 0.15) * 0.3  # Lower threshold for search

    # v3.11.2 P0-E: persona 层必须与 project 层在**同一量纲**下竞争。
    #
    # 旧写法对 persona 单独调一次 search_memories，而该函数每次调用都在自己
    # 内部归一化（top 恒为 1.0），于是 persona 的最佳匹配恒等于 1.0，再 ×1.1
    # 被 clamp 回 1.0 —— **无论多不相关都能压过 project 层全部结果**（project
    # 层分数还在上一步被过期惩罚与遗忘降权乘过，必然 < 1.0）。
    #
    # 实测（superbrain-bench/eval_real_queries.py，16 条真实中文问句）：
    #   persona 独占 60% 的 top-5 槽位，recall@5 从 0.938 掉到 0.625、mrr
    #   从 0.692 掉到 0.424。极端例子「上次说的那个茶是什么来着」5/5 全是
    #   身份记忆，答案（乌龙茶）被彻底埋掉。
    #
    # 与 P0-D 同属「量纲污染」：归一化发生在错误的边界上，破坏了跨集合可比性。
    #
    # 修法：两层合并成**一次**检索 → 单次归一化 → 共享同一个最高分。×1.1 的
    # 语义随之恢复为「相关的身份记忆优先」，而不再是「身份记忆无条件优先」。
    persona_memories = read_persona_memories() or []
    persona_active = [m for m in persona_memories
                      if m.get("status") == "active" and _in_window(m)]
    persona_ids = {m["id"] for m in persona_active}
    # workspace 本身可能就是 persona 层，去重后再合并，避免同一条被计两次
    pool = [m for m in active if m["id"] not in persona_ids] + persona_active

    results = search_memories(query, pool, limit=limit, similarity_threshold=threshold,
                              workspace=workspace)

    # v2.1.0: time-aware score penalty for expired facts
    # v3.16.1：默认已在上游过滤；include_expired=True 时仍走 ×0.85 降权（历史模式）
    scored_results = []
    for mem, score, match_type in results:
        valid_until = mem.get("valid_until")
        if valid_until and _is_date(valid_until) and valid_until[:10] < now:
            # Expired — slight penalty, don't completely hide
            score = score * 0.85
        scored_results.append((mem, score, match_type))
    scored_results.sort(key=lambda x: x[1], reverse=True)

    # v1.0.0: 遗忘感知降权（软切，软指标报告项）
    # 实验 1 结论：不降级检索算法（中文禁退回标签匹配），只对 dormant/warm 项目记忆
    # 的召回分数打折。dormant=0.5 / warm=0.8 / active=1.0；pinned/身份类永远 1.0。
    # 项目活跃度基于 active 记忆统计（read_memories 已过滤），与 gating 层同源。
    # 注：条件只判 scored_results 非空，不再要求 active 非空——
    # 否则 project 层为空时 persona 结果会漏掉标记与加成。
    if scored_results:
        try:
            fg_stats = compute_project_stats(active)

            # v3.11.2 P0-E: persona 层在此处套用自己的系数，与 project 层的遗忘
            # 降权**并列**而非叠加——两层已在同一次检索里共享同一最高分，这里
            # 只决定各自的附加系数。
            #  - project：遗忘档位降权（dormant 0.5 / warm 0.8 / active 1.0）
            #  - persona：×1.1 常驻身份层优先，clamp 在 1.0 以内（保持对外
            #    承诺的 0~1 量纲，get_context 的 min_score 过滤依赖它）
            def _layer_weight(mem, score, match_type):
                if mem["id"] in persona_ids:
                    return (mem, min(1.0, score * PERSONA_BOOST),
                            f"persona_{match_type}")
                return (mem, score * get_memory_weight(mem, fg_stats), match_type)

            scored_results = [_layer_weight(mem, score, match_type)
                              for mem, score, match_type in scored_results]
            scored_results.sort(key=lambda x: x[1], reverse=True)
        except Exception:
            pass  # 遗忘治理是软指标，任何异常不阻塞检索主流程

    # R4: 写副作用参数化——update_access_stats=False 时不更新 access_count
    # v3.16.1 (SB-01)：回写改为「持锁 → 重读最新数组 → 只按 ID 合并计数」。
    # 原版在检索开始时读到的旧数组上改计数、结束时整数组写回，检索期间其他
    # 进程新增的记忆会被这次写回抹掉（实测复现：seed 保留、并发新增丢失）。
    # 读路径仍不加排他锁——只把「回写」这一个小事务锁住，检索并发性不变。
    if update_access_stats and scored_results:
        result_ids = {r[0]["id"] for r in scored_results}
        try:
            bump_access_stats(result_ids, workspace)
        except CorruptStoreError as e:
            # 损坏时绝不静默回写（回写会覆盖损坏文件 = 清库）
            print(f"  ⚠ 访问统计回写已跳过：{e}", file=sys.stderr)

    # v3.11.2 P0-E: persona 层的合并已上移到检索前（合并成一次检索以共享量纲）
    # 与遗忘降权处（套用 PERSONA_BOOST 系数）。此处不再有独立的 persona 检索。

    return scored_results[:limit]


def get_context(query, limit=5, workspace=None, min_score=None, workspace_only=False):
    """
    Get relevant context for a query.
    v2.1.0: supports min_score for dynamic threshold override;
    includes valid_from/valid_until in output for temporal awareness.
    v3.6.0: workspace_only restricts results to memories currently promoted
    into the global workspace (GWT selective broadcast analog).
    Returns a compressed summary suitable for injection into conversation context.
    Uses Token optimization: structured format instead of full memory dumps.
    """
    results = search(query, limit=max(limit * 2, 20), workspace=workspace)  # Fetch more for filtering
    if not results:
        return {"memories": [], "summary": "No relevant memories found."}

    context_memories = []
    for mem, score, match_type in results:
        # v2.1.0: apply min_score filter if provided
        if min_score is not None and score < min_score:
            continue
        # v3.6.0: GWT gate — only surface memories broadcast into the workspace
        if workspace_only and not mem.get("workspace_promoted", False):
            continue
        entry = {
            "id": mem["id"],
            "type": mem["type"],
            "entity": mem["entity"],
            "content": mem["content"],
            "confidence": mem["confidence"],
            "score": round(score, 3),
            "match": match_type,
            "timestamp": mem["timestamp"][:10]  # Date only for brevity
        }
        # v2.1.0: include temporal validity if present
        if mem.get("valid_from"):
            entry["valid_from"] = mem["valid_from"]
        if mem.get("valid_until"):
            entry["valid_until"] = mem["valid_until"]
        if mem.get("replaces"):
            entry["replaces"] = mem["replaces"]
        # v3.6.0: surface workspace promotion so --workspace-only results
        # are transparent and verifiable by the caller
        entry["workspace_promoted"] = mem.get("workspace_promoted", False)
        # v3.7: provenance label — 诚实标注可信度来源（避免把幽灵当事实）
        provenance = mem.get("provenance", "unknown")
        entry["provenance"] = provenance
        entry["provenance_label"] = PROVENANCE_LABELS.get(provenance, "❓未标注")
        context_memories.append(entry)
        if len(context_memories) >= limit:
            break

    # Generate structured summary
    entities = list(set(m["entity"] for m in context_memories))
    types = list(set(m["type"] for m in context_memories))
    expired = [m for m in context_memories if m.get("valid_until") and m["valid_until"] < __import__("datetime").datetime.now().strftime("%Y-%m-%d")]

    summary_parts = [f"Found {len(context_memories)} relevant memories"]
    if expired:
        summary_parts.append(f"({len(expired)} may be expired)")
    summary_parts.append(f"(entities: {', '.join(entities[:5])}; types: {', '.join(types)})")

    return {
        "memories": context_memories,
        "summary": " ".join(summary_parts),
        "token_optimized": True,
        "temporal_aware": True
    }


def find_issues(workspace=None):
    """Find potential issues: duplicates and contradictions."""
    memories = read_memories(workspace)
    active = [m for m in memories if m.get("status") == "active"]

    dups = find_duplicates(active)
    # Contradictions are heuristic - just find high-similarity same-entity memories
    from sb_search import find_contradictions
    contradictions = []
    seen_pairs = set()
    for m in active:
        candidates = find_contradictions(m, active, threshold=0.6)
        for other_id, sim in candidates:
            pair = tuple(sorted([m["id"], other_id]))
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                contradictions.append({
                    "memory1": m["id"],
                    "memory2": other_id,
                    "similarity": round(sim, 3),
                    "entity": m["entity"],
                    "content1": m["content"][:80],
                    "content2": next((x["content"][:80] for x in active if x["id"] == other_id), "")
                })

    return {
        "duplicates": [{"id1": d[0], "id2": d[1], "similarity": round(d[2], 3)} for d in dups],
        "potential_contradictions": contradictions
    }


def get_stats(workspace=None):
    """Get memory statistics. v2.1.0: includes temporal stats."""
    from datetime import datetime, timezone as tz
    memories = read_memories(workspace)
    active = [m for m in memories if m.get("status") == "active"]
    archived = [m for m in memories if m.get("status") == "archived"]
    superseded = [m for m in memories if m.get("status") == "superseded"]

    # Type distribution
    type_dist = {}
    for m in active:
        t = m.get("type", "unknown")
        type_dist[t] = type_dist.get(t, 0) + 1

    # Entity distribution
    entity_dist = {}
    for m in active:
        e = m.get("entity", "general")
        entity_dist[e] = entity_dist.get(e, 0) + 1

    # Average confidence
    avg_conf = sum(m.get("confidence", 0) for m in active) / len(active) if active else 0

    # Most accessed
    by_access = sorted(active, key=lambda m: m.get("access_count", 0), reverse=True)[:5]

    # v2.1.0: temporal stats
    now = datetime.now().strftime("%Y-%m-%d")  # v3.8.7: 本地时间
    with_temporal = [m for m in active if m.get("valid_from")]
    expired_active = [m for m in active if m.get("valid_until") and m["valid_until"] < now]
    chain_linked = [m for m in active if m.get("replaces")]

    return {
        "total": len(memories),
        "active": len(active),
        "archived": len(archived),
        "superseded": len(superseded),
        "type_distribution": type_dist,
        "top_entities": dict(sorted(entity_dist.items(), key=lambda x: x[1], reverse=True)[:10]),
        "avg_confidence": round(avg_conf, 3),
        "most_accessed": [{"id": m["id"], "content": m["content"][:60], "accesses": m.get("access_count", 0)} for m in by_access],
        "temporal": {
            "with_temporal_info": len(with_temporal),
            "expired_but_active": len(expired_active),
            "chain_linked": len(chain_linked)
        },
        "v3": {
            "with_ternary_hash": sum(1 for m in active if m.get("ternary_hash") is not None),
            "auto_stored": sum(1 for m in active if m.get("attributes", {}).get("auto_ingested")),
            "with_category": sum(1 for m in active if m.get("attributes", {}).get("content_category"))
        }
    }


# ===================================================================
# v3.0.0: Auto-Store (自动存储重要信息)
# ===================================================================

def auto_store(text, source_session=None, workspace=None):
    """
    Automatically detect and store important information from text.
    
    This is the "对话即入库" entry point for the memory engine.
    It uses the perception module to decide what to store, and the
    pipeline module to classify it for differential retention.
    
    Returns: dict with stored memories and metadata
    """
    from sb_perception import should_learn_or_query
    from sb_pipeline import classify_content
    from sb_reasoning import extract_key_points
    
    # Perception: should we learn or query?
    perception = should_learn_or_query(text, workspace)
    
    if perception["decision"] == "skip":
        return {"action": "skipped", "reason": perception["reasoning"], "stored": []}
    
    if perception["decision"] == "query":
        results = search(text, limit=3, workspace=workspace)
        return {
            "action": "queried", 
            "reason": perception["reasoning"],
            "found": len(results),
            "results": [{"id": m["id"], "content": m["content"][:80]} for m, _, _ in results]
        }
    
    # Extract key points
    key_points = extract_key_points(text, max_points=3)
    classification = classify_content(text)
    
    stored = []
    points_to_store = key_points if key_points else [{"sentence": text[:300], "type": "contextual"}]
    
    for point in points_to_store:
        # v3.1.0: Anti-pollution check before storing
        inferred_type = _infer_type(point.get("type", "contextual"), classification["category"])
        stored_confidence = min(0.95, perception["value"] + 0.1)
        
        pollution = anti_pollution_check(
            content=point["sentence"],
            mem_type=inferred_type,
            confidence=stored_confidence,
            workspace=workspace
        )
        
        if pollution["action"] == "skip":
            continue  # Don't store pollution
        
        if pollution["action"] == "increment":
            increment_memory_counter(pollution["increment_target"], workspace)
            stored.append({
                "id": pollution["increment_target"],
                "content": point["sentence"][:80],
                "type": inferred_type,
                "category": classification["category"],
                "action": "incremented",
                "similarity": pollution.get("similarity", 0)
            })
            continue
        
        # Clean: store normally
        memory = add_memory(
            content=point["sentence"],
            mem_type=inferred_type,
            entity=_guess_entity(point["sentence"]),
            confidence=stored_confidence,
            source=source_session or "auto_store",
            attributes={
                "content_category": classification["category"],
                "perception_decision": perception["decision"],
                "auto_ingested": True,
                "point_type": point.get("type", "contextual")
            },
            workspace=workspace
        )
        stored.append({
            "id": memory["id"],
            "content": point["sentence"][:80],
            "type": memory["type"],
            "category": classification["category"],
            "action": "stored"
        })
    
    return {
        "action": "stored",
        "reason": perception["reasoning"],
        "stored": stored,
        "stored_count": len(stored),
        "classification": classification["category"]
    }


def _infer_type(point_type, category):
    """Infer memory type from point type and content category."""
    type_map = {
        "causal": "decision",
        "factual": "fact",
        "definitional": "fact",
        "contextual": "context"
    }
    return type_map.get(point_type, "context")


# ===================================================================
# v3.1.0: Anti-Pollution Rules (反污染规则)
# ===================================================================

# Patterns that indicate unresolved errors (should NOT be stored)
UNRESOLVED_ERROR_PATTERNS = [
    r'(?:报错|出错|失败|异常|错误|bug|error|fail|crash)',
    r'(?:不知道怎么|搞不定|没解决|未解决|不行|不行了)',
    r'(?:试了.*不行|试过.*没用|怎么都.*不了)',
    r'(?:还在找|还在查|还没|尚未|仍未)',
]

# Patterns that indicate a RESOLVED error (can be stored)
RESOLVED_ERROR_PATTERNS = [
    r'(?:解决了|已解决|解决完毕|修好了|已修复|修复完毕|搞定|弄好了|成功了|已处理|处理完毕)',
    r'(?:原来是|root cause|根本原因)',
    r'(?:解决方法|解决方案|fix|resolve|workaround)',
]

# Patterns that indicate dead-end exploration (transient, should skip)
DEAD_END_PATTERNS = [
    r'(?:试一下|试试看|先看看|看看能不能)',
    r'(?:或许可以|可能可以|大概可以|不确定)',
    r'(?:临时|暂定|先这样|凑合)',
]


def anti_pollution_check(content, mem_type=None, confidence=0.0, workspace=None):
    """
    v3.1.0: Check if a memory should be stored or is pollution.
    
    Rules:
    1. Decision-type + confidence < 0.7 → SKIP (likely dead-end exploration)
    2. Unresolved error → SKIP (only store resolved errors)
    3. Near-duplicate (SimHash distance < threshold) → INCREMENT counter
    4. Dead-end pattern → SKIP
    
    Returns:
        dict with:
        - action: "store" | "skip" | "increment"
        - reason: str
        - increment_target: memory id (if action == "increment")
    """
    # Rule 1: Low-confidence decisions
    if mem_type == "decision" and confidence < 0.7:
        return {
            "action": "skip",
            "reason": f"Low-confidence decision (confidence={confidence:.2f} < 0.7), likely dead-end exploration"
        }
    
    # Rule 2: Unresolved errors
    content_lower = content.lower()
    has_error = any(re.search(p, content_lower) for p in UNRESOLVED_ERROR_PATTERNS)
    has_resolution = any(re.search(p, content_lower) for p in RESOLVED_ERROR_PATTERNS)
    if has_error and not has_resolution:
        return {
            "action": "skip",
            "reason": "Unresolved error detected, only resolved errors should be stored"
        }
    
    # Rule 3: Dead-end exploration patterns
    has_dead_end = any(re.search(p, content_lower) for p in DEAD_END_PATTERNS)
    if has_dead_end and confidence < 0.75:
        return {
            "action": "skip",
            "reason": "Dead-end exploration pattern detected with low confidence"
        }
    
    # Rule 4: Near-duplicate detection (SimHash-based)
    try:
        content_sh = simhash(content)
        memories = read_memories(workspace)
        active = [m for m in memories if m.get("status") == "active"]
        best_match = None
        best_sim = 0.0
        for m in active:
            if m.get("simhash"):
                similarity = simhash_similarity(content_sh, m["simhash"])
                if similarity > best_sim:
                    best_sim = similarity
                    best_match = m
        
        # Very high similarity → increment counter instead of creating new
        if best_sim >= 0.92 and best_match:
            return {
                "action": "increment",
                "reason": f"Near-duplicate detected (SimHash similarity={best_sim:.3f}), incrementing counter",
                "increment_target": best_match["id"],
                "similarity": round(best_sim, 3)
            }
    except Exception as e:
        # R13 修复 (2026-07-10): 记录 warning，但仍存储（可用性优先于去重）
        print(f"  ⚠ [dedup] 去重检查失败，仍存储: {e}")

    return {"action": "store", "reason": "Passed all anti-pollution checks"}


def simhash_similarity(h1, h2):
    """Calculate SimHash similarity (0.0-1.0) via Hamming distance."""
    if h1 == 0 or h2 == 0:
        return 0.0
    xor = h1 ^ h2
    distance = bin(xor).count('1')
    return 1.0 - (distance / 64.0)


@_write_locked
def increment_memory_counter(mem_id, workspace=None):
    """
    Increment access/repetition counter on an existing memory.
    Instead of creating a duplicate, update the existing memory's
    access_count and last_accessed timestamp.
    """
    memories = read_memories(workspace, strict=True)
    for m in memories:
        if m["id"] == mem_id:
            m["access_count"] = m.get("access_count", 0) + 1
            m["last_accessed"] = get_timestamp()
            # v3.1.0: record observation sessions
            sessions = m.get("attributes", {}).get("sessions_observed", 1)
            if "attributes" not in m:
                m["attributes"] = {}
            m["attributes"]["sessions_observed"] = sessions + 1
            write_memories(memories, workspace)
            return {"incremented": True, "memory_id": mem_id, "new_count": m["access_count"]}
    return {"incremented": False, "reason": "Memory not found"}


def _guess_entity(text):
    """Guess the primary entity from text content."""
    # Chinese entity patterns
    cn_match = re.findall(r'[\u4e00-\u9fff]{2,}(?:项目|系统|模块|引擎|框架|平台|服务|技能|超脑)', text)
    if cn_match:
        return cn_match[0]
    
    # English entity patterns
    en_match = re.findall(r'[A-Z][a-z]+(?:[A-Z][a-z]+)+', text)
    if en_match:
        return en_match[0]
    
    # Technical terms
    tech_match = re.findall(r'\b(?:API|HTTP|JSON|React|Vue|Python|Node|Docker|SimHash|TF-IDF)\b', text)
    if tech_match:
        return tech_match[0]
    
    return "general"


# ===================================================================
# v3.0.0: Fuzzy Query Correction (错别字/用词纠偏)
# ===================================================================

def fuzzy_correct_query(query, workspace=None):
    """
    Correct typos and wording issues in a query.
    
    Uses Levenshtein distance to find the closest matching tokens
    from the memory store, correcting user input before search.
    
    Also uses the expression profile to recognize user-specific
    phrasings and map them to standard forms.
    
    Returns: dict with corrected query and correction details
    """
    if not query:
        return {"corrected": query, "corrections": [], "original": query}
    
    original_query = query  # v3.8.8: 保存原始输入（expression 循环会覆写 query）
    query_tokens = tokenize(query)
    if not query_tokens:
        return {"corrected": query, "corrections": [], "original": query}
    
    # Build vocabulary from memories
    memories = read_memories(workspace)
    active = [m for m in memories if m.get("status") == "active"]
    
    vocab = set()
    for m in active:
        vocab.update(tokenize(m.get("content", "") + " " + m.get("entity", "")))
    
    # Also check expression profile
    profile = get_expression_profile(workspace)
    for std, variants in profile.get("expression_map", {}).items():
        vocab.add(std)
        vocab.update(variants)
    
    if not vocab:
        return {"corrected": query, "corrections": [], "original": query}
    
    corrections = []
    corrected_tokens = list(query_tokens)
    
    for i, token in enumerate(query_tokens):
        if token in vocab:
            continue  # Token exists in vocabulary, no correction needed
        
        # Find closest match in vocabulary
        best_match = None
        best_sim = 0.0
        max_dist = max(1, len(token) // 3)
        
        for vocab_token in vocab:
            if abs(len(vocab_token) - len(token)) > max_dist + 1:
                continue
            
            is_match, sim = fuzzy_match(token, vocab_token, max_distance=max_dist)
            if is_match and sim > best_sim:
                best_sim = sim
                best_match = vocab_token
        
        if best_match and best_sim > 0.7:
            corrected_tokens[i] = best_match
            corrections.append({
                "original": token,
                "corrected": best_match,
                "similarity": round(best_sim, 3),
                "type": "token"  # v3.8.8: 补 type 键，避免 any(c["type"]...) KeyError
            })
    
    # Also check expression profile for phrase-level corrections
    # v3.8.8: 用 original_query 做全部匹配，循环内不覆写 query（P1-4 修复）。
    # 收集所有替换对，循环结束后统一应用。
    working_query = original_query
    for std_form, variants in profile.get("expression_map", {}).items():
        for variant in variants:
            if variant.lower() in working_query.lower():  # P2-6: variant 也做 lower
                corrected_query = re.sub(re.escape(variant), std_form, working_query, flags=re.IGNORECASE)
                if corrected_query != working_query:
                    corrections.append({
                        "original": variant,
                        "corrected": std_form,
                        "similarity": 1.0,
                        "type": "expression"
                    })
                    working_query = corrected_query
    query = working_query  # 仅在此处更新一次
    
    # Rebuild corrected query from tokens if token-level corrections were made
    if any(c.get("type") != "expression" for c in corrections):
        # v3.8.8: 用 corrected_tokens 拼接，替代 replace（P1-2 修复）
        corrected_query = " ".join(corrected_tokens) if corrected_tokens else query
    else:
        corrected_query = query
    
    return {
        "corrected": corrected_query,
        "corrections": corrections,
        "original": original_query,  # v3.8.8: P1-3 修复，返回原始输入而非被覆写值
        "correction_count": len(corrections)
    }


# ===================================================================
# v3.0.0: Expression Learning (学习用户表达习惯)
# ===================================================================

@_write_locked
def learn_expression(user_input, standard_form=None, workspace=None):
    """
    Learn a user's expression pattern.
    
    When a user consistently uses a specific phrase or wording,
    this function records the mapping so future queries using
    the same phrasing can be understood correctly.
    
    Args:
        user_input: The user's actual phrasing
        standard_form: The standard/canonical form (if known)
                       If None, the user_input itself becomes a known expression
        workspace: workspace name
    
    Returns: dict with learning result
    """
    ws_dir = ensure_workspace(workspace)
    profile_path = os.path.join(ws_dir, "expression_profile.json")
    profile = read_json(profile_path) or {
        "expression_map": {},      # standard_form -> [variants]
        "token_frequency": {},     # token -> count
        "phrase_patterns": {},     # pattern -> count
        "total_learned": 0,
        "last_updated": None
    }
    
    if standard_form:
        # Map user input to standard form
        if standard_form not in profile["expression_map"]:
            profile["expression_map"][standard_form] = []
        
        if user_input not in profile["expression_map"][standard_form]:
            profile["expression_map"][standard_form].append(user_input)
    else:
        # Just record the expression as known
        tokens = tokenize(user_input)
        for token in tokens:
            profile["token_frequency"][token] = profile["token_frequency"].get(token, 0) + 1
        
        # Detect phrase patterns (2-3 token sequences)
        for i in range(len(tokens) - 1):
            bigram = tokens[i] + " " + tokens[i + 1]
            profile["phrase_patterns"][bigram] = profile["phrase_patterns"].get(bigram, 0) + 1
    
    profile["total_learned"] += 1
    profile["last_updated"] = get_timestamp()
    
    write_json(profile_path, profile)
    
    return {
        "learned": True,
        "standard_form": standard_form,
        "user_input": user_input,
        "total_expressions": len(profile["expression_map"]),
        "total_tokens": len(profile["token_frequency"])
    }


def get_expression_profile(workspace=None):
    """
    Get the user's expression profile for a workspace.
    
    Returns: dict with expression_map, token_frequency, phrase_patterns
    """
    ws_dir = ensure_workspace(workspace)
    profile_path = os.path.join(ws_dir, "expression_profile.json")
    profile = read_json(profile_path)
    if not profile:
        return {
            "expression_map": {},
            "token_frequency": {},
            "phrase_patterns": {},
            "total_learned": 0,
            "last_updated": None
        }
    return profile


def search_with_correction(query, limit=10, workspace=None, update_access_stats=False,
                           include_expired=False):
    """
    Search with automatic typo/wording correction.
    
    This wraps the standard search function with fuzzy correction:
    1. Correct the query using expression profile + vocabulary
    2. Search with corrected query
    3. Also search with original query (fallback)
    4. Merge and deduplicate results
    
    Returns: list of (memory, score, match_type) tuples
    """
    # Correct the query
    correction_result = fuzzy_correct_query(query, workspace)
    corrected_query = correction_result["corrected"]
    
    # Search with corrected query
    results = search(corrected_query, limit=limit, workspace=workspace,
                     update_access_stats=update_access_stats,
                     include_expired=include_expired)
    
    # If corrections were made, also search with original query
    if correction_result["corrections"]:
        original_results = search(query, limit=limit, workspace=workspace,
                                  update_access_stats=update_access_stats,
                                  include_expired=include_expired)
        
        # Merge: add original results that aren't already in corrected results
        existing_ids = {r[0]["id"] for r in results}
        for mem, score, match_type in original_results:
            if mem["id"] not in existing_ids:
                results.append((mem, score * 0.8, "fuzzy_corrected"))  # Slight penalty
                existing_ids.add(mem["id"])
        
        results.sort(key=lambda x: x[1], reverse=True)
        results = results[:limit]
    
    return results
