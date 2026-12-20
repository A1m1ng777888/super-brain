#!/usr/bin/env python3
"""
SuperBrain CLI v3.6.0 — Unified entry point for the Super Brain skill.
Provides subcommands for memory, graph, search, selfcheck, workspace, stats,
skillopt (self-evolution), trace, orchestration, Obsidian sync, and the
Global Workspace gating layer (v3.6.0) management.

Usage:
    # Core commands
    python superbrain.py init
    python superbrain.py version
    python superbrain.py stats

    # Memory engine
    python superbrain.py memory add --type fact --content "..." --entity "..."
    python superbrain.py memory list [--type TYPE] [--entity ENTITY] [--limit N]
    python superbrain.py memory search QUERY [--limit N]
    python superbrain.py memory update --id ID [--content TEXT] [--confidence FLOAT]
    python superbrain.py memory delete --id ID
    python superbrain.py memory merge --id1 ID --id2 ID
    python superbrain.py memory context QUERY [--limit N]
    python superbrain.py memory stats

    # Knowledge graph
    python superbrain.py graph add-node --name NAME --type TYPE [--aliases ...]
    python superbrain.py graph add-edge --source NAME --target NAME --type TYPE
    python superbrain.py graph query NAME [--depth N]
    python superbrain.py graph list [--type TYPE]
    python superbrain.py graph stats
    python superbrain.py graph delete --name NAME

    # Self-check and health
    python superbrain.py selfcheck [--fix]
    python superbrain.py health

    # Workspace management
    python superbrain.py workspace list
    python superbrain.py workspace create --name NAME
    python superbrain.py workspace switch --name NAME

    # SkillOpt self-evolution & trace recording (v2.0.0+)
    python superbrain.py skillopt status
    python superbrain.py skillopt self-evolve --epochs 3
    python superbrain.py skillopt optimize --skill-path PATH --epochs 3
    python superbrain.py skillopt history
    python superbrain.py skillopt rejected

    # Temporal memory (v2.1.0)
    python superbrain.py memory add --type fact --content "..." --valid-from 2023-01-01 --valid-until 2025-12-31
    python superbrain.py memory add --type fact --content "new fact" --replaces mem_xxx
    python superbrain.py memory search "query" --min-score 0.3
    python superbrain.py trace record --command "memory add" --input '{"content": "..."}'
    python superbrain.py trace feedback --trace-id ID --rating satisfied
    python superbrain.py trace list [--limit N]
    python superbrain.py trace stats
    python superbrain.py trace export [--output PATH]

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""

import sys
import os
import json
import argparse
import time

# Add scripts directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# v3.9.8 修复：cmd_version/cmd_init/cmd_health 三处引用 sb_core.VERSION
# 但此前只 `from sb_core import ...` 未 `import sb_core` 模块名 → NameError
import sb_core

from sb_policy import MemoryPolicyError, ORIGINS
from sb_core import (
    load_config, save_config, ensure_workspace, list_workspaces,
    switch_workspace, print_json, print_table, get_timestamp,
    DEFAULT_DATA_DIR, get_persona_workspace_dir,
    read_persona_memories, write_persona_memories,
    CorruptStoreError
)
from sb_memory import (
    add_memory, get_memory, list_memories, update_memory, delete_memory, cancel_replacement,
    merge_memories, search, get_context, get_stats as get_mem_stats,
    MEMORY_TYPES, auto_store, fuzzy_correct_query, learn_expression,
    get_expression_profile, search_with_correction
)
from sb_graph import (
    add_node, add_edge, find_node, list_nodes, list_edges, query_graph,
    delete_node, get_stats as get_graph_stats, NODE_TYPES, EDGE_TYPES
)
from sb_selfcheck import (
    run_full_check, get_health_report, get_health_score
)
from sb_trace import (
    record_trace, add_explicit_feedback, get_traces, get_trace_stats,
    export_traces_for_skillopt
)
from sb_skillopt import (
    optimize_external_skill, self_evolve, get_optimization_history,
    get_rejected_buffer, rollback_skillopt, skillopt_status,
    get_default_validation_tasks
)
# v3.0.0 imports
from sb_perception import (
    should_learn_or_query, information_value_assessment, get_perception_stats,
    batch_perceive
)
from sb_pipeline import (
    classify_content, compute_decay_factor, should_archive, get_pipeline_stats,
    cleanup_memories
)
from sb_reasoning import (
    extract_key_points, analyze_logic, derive_conclusion, assist_decision,
    get_reasoning_stats, capture_reasoning_chain
)
# v3.6.0 imports — Global Workspace gating layer
from sb_gating import (
    get_threshold, set_threshold, compute_salience, is_promoted,
    chain_ignite, get_active_workspace, promote, demote,
    calibrate, get_status, DEFAULT_THRESHOLD, DEFAULT_CAP
)
from sb_entanglement import (
    mine_entanglement, reinforce_links, build_entanglement_field,
    query_entanglement, get_entanglement_stats
)
from sb_context import (
    topic_cluster, trace_thread, cross_session_recall, get_topic_context,
    get_context_stats
)
from sb_longterm import (
    auto_ingest, cross_session_associate, zero_cost_retrieve, build_index,
    get_longterm_stats
)

# v3.2.0 imports
from sb_orchestrator import (
    should_orchestrate, decompose_task, generate_sub_agent_specs,
    get_orchestration_stats, reset_circuit_breaker, orchestrate,
    select_minimal_tools, TOOL_PROFILES, record_spawn, record_complete,
    record_failure, run_tests as run_orch_tests,
    # v3.3.0
    evaluate_goal_completion, should_continue_goal, record_continuation,
    reset_continuation_state, get_goal_status, orchestrate_continue,
    _hash_results, MAX_CONTINUATIONS
)


# v1.0.0: 遗忘治理 CLI（实验 1 结论落地：软切降权 + dormant demote）
from sb_forgetting import (
    scan_forgetting, apply_forgetting, status_forgetting
)




# ===== v3.13.2: category 拆键共存（2026-09-14 审计修复）=====
# 背景：attributes.category 原被两类写入混用——机器类型分类（受控枚举）与
#       用户自由主题标注（如「前端技术模式」「协作方法论」）。
# 修复：机器语义留在 category（受控），用户自由文本改投 topic（开放）。
# 兼容：--category 参数名不变；越界值自动转 topic，不报错、不丢失输入。
#
# 来源说明：下列 7 个值 = sb_memory.TYPE_DEFAULTS 各 type 的 category 值域
#   （注意不是 TYPE_DEFAULTS 的「键」——键是记忆 type: fact/preference/...）。
#   当前 TYPE_DEFAULTS 全库仅 1 处消费（sb_memory.py:178），无漂移风险，
#   故此处保持字面量以便阅读；若未来新增 type 或改 category 值域，
#   需同步本集合（grep 关键字：VALID_CATEGORIES）。
VALID_CATEGORIES = {
    "background",
    "history",
    "knowledge",
    "personal",
    "reasoning",
    "social",
    "work",
}


def _split_category(value):
    """把 --category 的值分流到受控 category 或开放 topic。

    返回 (attrs_fragment, notice)：
      - 值在 VALID_CATEGORIES 内 -> {"category": value}, None
      - 值越界                  -> {"topic": value}, 提示串（供 CLI 打印）

    设计依据（2026-09-14 全量审计 P1-1）：用户决策走「拆键共存」——
    既不限制自由主题标注，又让机器分类语义恢复受控。
    """
    v = (value or "").strip()
    if not v:
        return {}, None
    if v in VALID_CATEGORIES:
        return {"category": v}, None
    notice = (
        f'[note] category "{v}" 不在受控枚举内，已写入 topic（自由主题标注）。\n'
        f"       受控枚举: {chr(44).join(sorted(VALID_CATEGORIES))}"
    )
    return {"topic": v}, notice

def cmd_init(args):
    """Initialize SuperBrain data directory and default workspace."""
    ensure_workspace("default")
    config = load_config()
    print("SuperBrain initialized successfully.")
    print(f"  Data directory: {config.get('data_dir', DEFAULT_DATA_DIR)}")
    print(f"  Current workspace: {config.get('current_workspace', 'default')}")
    print(f"  Version: {sb_core.VERSION}")
    print("\nWorkspace 'default' is ready. Use 'workspace create' to add more.")


def cmd_memory_add(args):
    """Add a new memory. v2.1.0: supports --valid-from/--valid-until/--replaces.
    v3.8.0: supports --persona flag to write to persona workspace."""
    attrs = {}
    if args.category:
        _frag, _notice = _split_category(args.category)
        attrs.update(_frag)
        if _notice:
            print(_notice)
    if args.scope:
        attrs["scope"] = args.scope
    if args.tags:
        attrs["tags"] = args.tags.split(",") if isinstance(args.tags, str) else args.tags

    memory = add_memory(
        content=args.content,
        mem_type=args.type,
        entity=args.entity,
        confidence=args.confidence,
        source=args.source,
        origin=args.origin,
        confirmed_by_user=args.confirmed_by_user,
        evidence_ref=args.evidence_ref,
        attributes=attrs if attrs else None,
        tags=args.tags.split(",") if args.tags else None,
        valid_from=args.valid_from,      # v2.1.0
        valid_until=args.valid_until,    # v2.1.0
        replaces=args.replaces,          # v2.1.0
        persona=getattr(args, 'persona', False),   # v3.8.0
        dedupe=getattr(args, 'dedupe', False)      # v3.11.2
    )
    layer = "persona" if getattr(args, 'persona', False) else "project"
    # v3.11.2: 幂等写入命中时说清楚是复用，别让调用方误以为是新增
    if memory.get("_dedupe_hit"):
        print(f"Memory NOT added [{layer}] — 复用已有记忆: {memory['id']}")
    else:
        print(f"Memory added [{layer}]: {memory['id']}")
    print_json(memory)


def cmd_memory_list(args):
    """List memories with filters."""
    memories = list_memories(
        mem_type=args.type,
        entity=args.entity,
        status=args.status,
        limit=args.limit,
        sort=args.sort
    )
    if args.json:
        print_json(memories)
    else:
        print(f"Found {len(memories)} memories:")
        print_table(memories, ["id", "type", "entity", "content", "confidence", "timestamp"])


def cmd_memory_get(args):
    """Get a single memory by ID."""
    memory = get_memory(args.id)
    if memory:
        print_json(memory)
    else:
        print(f"Memory not found: {args.id}")
        sys.exit(1)


def cmd_memory_search(args):
    """Search memories."""
    # v3.12.2 (access 统计恢复)：用户主动检索路径显式开启访问计数——
    # v3.9.5 起 update_access_stats 默认关闭且无调用方传 True，导致
    # 2026-08 后创建的记忆 access_count 恒为 0（v3.11.2 仅做了断裂
    # 时点止损）。此处恢复 CLI+MCP 两条用户路径的计数；评测器走进程内
    # sb_memory.search() 默认 False，统计不被污染。
    results = search(args.query, limit=args.limit, update_access_stats=True,
                     include_expired=args.include_expired, as_of=args.as_of,
                     retrieval=args.retrieval)
    if not results:
        print("No matching memories found.")
        return

    print(f"Found {len(results)} matching memories:")
    # 2026-11-28 量纲声明：sb_search.search_memories 返回的 score 是「本次检索内的
    # 相对分」——归一化方式为 r / 本次最高分（sb_search.py:843），因此最高者恒为 1.0，
    # 与查询质量无关。不加这行时调用方（含模型）会把 1.000 误读为绝对完美匹配。
    print("  (Score 仅用于本次候选排序，不能作为事实置信度)")
    for mem, score, match_type in results:
        print(f"\n  [{match_type}] Score: {score:.3f} | ID: {mem['id']}")
        print(f"  Type: {mem['type']} | Entity: {mem['entity']} | Confidence: {mem['confidence']}")
        print(f"  Content: {mem['content']}")
        print(f"  Origin: {mem.get('provenance_source', 'unknown')} | "
              f"User confirmed: {mem.get('confirmed_by_user', False)}")
        print(f"  Source: {mem.get('source_session', 'unknown')} | Timestamp: {mem.get('timestamp', 'N/A')}")


def cmd_cancel_replacement(args):
    print_json(cancel_replacement(args.id, persona=args.persona))


def cmd_memory_update(args):
    """Update a memory."""
    attrs = None
    if args.category:
        _frag, _notice = _split_category(args.category)
        attrs = dict(_frag)
        if _notice:
            print(_notice)

    updated = update_memory(
        args.id,
        content=args.content,
        confidence=args.confidence,
        status=args.status,
        attributes=attrs,
        valid_from=args.valid_from,      # v2.1.0
        valid_until=args.valid_until     # v2.1.0
    )
    if updated:
        print(f"Memory updated: {updated['id']}")
        print_json(updated)
    else:
        print(f"Memory not found: {args.id}")
        sys.exit(1)


def cmd_memory_delete(args):
    """Delete a memory."""
    if delete_memory(args.id):
        print(f"Memory deleted: {args.id}")
    else:
        print(f"Memory not found: {args.id}")
        sys.exit(1)


def cmd_memory_merge(args):
    """Merge two memories."""
    result = merge_memories(args.id1, args.id2)
    if result:
        print(f"Memories merged. Keeper: {result['id']}")
        print_json(result)
    else:
        print("Failed to merge memories. Check that both IDs exist.")
        sys.exit(1)


def cmd_memory_feedback(args):
    import sb_feedback
    params = vars(args).copy()
    method = params.pop("feedback_action")
    from inspect import signature
    handler = getattr(sb_feedback, method)
    print_json(handler(**{key:params[key] for key in signature(handler).parameters}))


def cmd_memory_recall(args):
    """Look up one confirmed entity or return a bounded quote."""
    from sb_recall import recall
    print_json(recall(args.query, workspace=args.workspace, as_of=args.as_of,
                      semantic=args.semantic))


def cmd_memory_evidence(args):
    """Check one field without injecting loosely related memories."""
    from sb_evidence import check_evidence
    print_json(check_evidence(args.query, entity=args.entity, field=args.field,
                              workspace=args.workspace, as_of=args.as_of))


def cmd_memory_context(args):
    """Get context for injection. v2.1.0: supports --min-score.
    v3.6.0: --workspace-only restricts to the global workspace (promoted
    memories only), mirroring GWT's selective broadcast into the workspace."""
    ctx = get_context(
        args.query, limit=args.limit, min_score=args.min_score,
        workspace=args.workspace,
        workspace_only=getattr(args, "workspace_only", False), as_of=args.as_of,
        retrieval=args.retrieval, scene=args.scene, item=args.item, aspect=args.aspect
    )
    print_json(ctx)


# === Global Workspace Gating Layer (v3.6.0) ===

def cmd_gating_status(args):
    """Show workspace gating status: threshold, cap, promotion ratio."""
    print_json(get_status(workspace=args.workspace))


def cmd_gating_active(args):
    """List memories currently promoted into the global workspace."""
    active = get_active_workspace(workspace=args.workspace, cap=args.limit)
    print_json(active)


def cmd_gating_promote(args):
    """Force-promote a memory into the global workspace (override salience)."""
    ok = promote(args.id, workspace=args.workspace)
    if ok:
        print(f"Promoted {args.id} into the global workspace.")
    else:
        print(f"Memory {args.id} not found.")
        sys.exit(1)


def cmd_gating_demote(args):
    """Force-demote a memory out of the global workspace."""
    ok = demote(args.id, workspace=args.workspace)
    if ok:
        print(f"Demoted {args.id} out of the global workspace.")
    else:
        print(f"Memory {args.id} not found.")
        sys.exit(1)


def cmd_gating_threshold(args):
    """Get or set the promotion salience threshold (0-1).
    v3.11.2 (P0-L): --auto 清除手动值回到相对门控自动模式。"""
    if getattr(args, "auto", False):
        set_threshold(None, workspace=args.workspace)
        print(f"Threshold cleared for workspace '{args.workspace or 'default'}' — relative gating (auto mode).")
    elif args.value is not None:
        set_threshold(args.value, workspace=args.workspace)
        print(f"Threshold set to {args.value} for workspace '{args.workspace or 'default'}' (manual mode).")
    else:
        t = get_threshold(workspace=args.workspace)
        print(f"Current threshold: {t}")


def cmd_gating_calibrate(args):
    """Report promotion ratio across thresholds to tune selectivity."""
    print_json(calibrate(workspace=args.workspace, threshold=args.threshold))


def cmd_gating_audit(args):
    """v3.7: View recent gating audit trail entries."""
    from sb_gating import get_audit_log
    limit = int(getattr(args, 'limit', 20))
    result = get_audit_log(limit=limit, workspace=args.workspace)
    print_json(result)


def cmd_gating_rollback(args):
    """v3.7: Rollback the last N reversible auto-actions."""
    from sb_gating import rollback
    n = int(getattr(args, 'n', 1))
    result = rollback(n=n, workspace=args.workspace)
    print(f"Rolled back {result['rolled_back']} action(s).")
    if result['ids']:
        print("IDs:", ", ".join(result['ids']))


def cmd_gating_explain(args):
    """v3.7: Explain why a memory is in its current gating state."""
    from sb_gating import explain
    result = explain(args.mem_id, workspace=args.workspace)
    print_json(result)


def cmd_forgetting_status(args):
    """v1.0.0: 遗忘治理状态总览（项目档位 + 豁免/候选统计）。"""
    from sb_core import read_memories
    memories = read_memories(args.workspace)
    if not memories:
        print_json({"total": 0, "exempt": 0, "tier_counts": {}, "projects": {}})
        return
    result = status_forgetting(memories)
    # 精简输出：只列每个档位 + 项目明细表
    print_json({
        "total": result["total"],
        "active": result["active"],
        "exempt": result["exempt"],
        "tier_counts": result["tier_counts"],
        "projects": {
            k: {"count": v["count"], "activity": v["activity"], "tier": v["tier"], "weight": v["weight"]}
            for k, v in sorted(result["projects"].items(), key=lambda x: -x[1]["count"])
        },
    })


def cmd_forgetting_scan(args):
    """v1.0.0: dry-run 扫描——预览将降权/归档的记忆（不写库）。"""
    from sb_core import read_memories
    memories = read_memories(args.workspace)
    if not memories:
        print_json({"stats": {}, "dormant_candidates": [], "warm_high_risk": []})
        return
    result = scan_forgetting(memories)
    print_json({
        "dormant_projects": {
            k: {"count": v["count"], "activity": v["activity"]}
            for k, v in result["stats"].items() if v["tier"] == "dormant"
        },
        "dormant_candidate_count": len(result["dormant_candidates"]),
        "dormant_candidates": result["dormant_candidates"][: args.limit],
        "warm_high_risk_count": len(result["warm_high_risk"]),
        "warm_high_risk": result["warm_high_risk"][: args.limit],
    })


def cmd_forgetting_apply(args):
    """v1.0.0: 执行遗忘治理——dormant 项目记忆批量 demote（幂等，软切）。"""
    from sb_core import read_memories, resolve_workspace, workspace_lock, write_memories
    workspace = args.workspace or resolve_workspace()
    with workspace_lock(workspace):
        memories = read_memories(workspace, strict=True)
        if not memories:
            print_json({"changed": 0, "stats": {}, "message": "no memories"})
            return
        result = apply_forgetting(memories)
        changed = result["changed"]
        if changed > 0:
            write_memories(result["memories"], workspace)
    print_json({
        "changed": changed,
        "dormant_projects": {
            k: {"count": v["count"], "activity": v["activity"]}
            for k, v in result["stats"].items() if v["tier"] == "dormant"
        },
        "note": "软切：demote 降权但保留在检索中，可随时 gating promote 恢复",
    })


def cmd_capability_list(args):
    """v3.7: List all capability profiles."""
    from sb_capability import list_capabilities
    print_json(list_capabilities(workspace=args.workspace))


def cmd_capability_check(args):
    """v3.7: Check a single capability."""
    from sb_capability import check_capability
    score, strategy, ask = check_capability(args.cap_id, workspace=args.workspace)
    print_json({
        "cap_id": args.cap_id,
        "score": score,
        "degradation_strategy": strategy,
        "should_ask_user": ask
    })


def cmd_capability_update(args):
    """v3.7: Update a capability profile."""
    from sb_capability import update_capability
    ask_user = None
    if args.ask_user is not None:
        ask_user = args.ask_user.lower() == "true"
    result = update_capability(
        args.cap_id, score=args.score, evidence=args.evidence,
        strategy=args.strategy, ask_user=ask_user, workspace=args.workspace
    )
    print_json(result)


def cmd_reason_capture(args):
    """Capture a text's reasoning chain as reasoning_intermediate memories (v3.6.0)."""
    result = capture_reasoning_chain(
        args.text, source_id=args.source_id, workspace=args.workspace
    )
    print_json(result)


def cmd_memory_stats(args):
    """Show memory statistics."""
    stats = get_mem_stats()
    print_json(stats)


def cmd_graph_add_node(args):
    """Add a graph node."""
    aliases = args.aliases.split(",") if args.aliases else None
    node = add_node(
        name=args.name,
        node_type=args.type,
        aliases=aliases,
        attributes={"description": args.description} if args.description else None
    )
    print(f"Node added: {node['id']}")
    print_json(node)


def cmd_graph_add_edge(args):
    """Add a graph edge."""
    edge = add_edge(
        source_name_or_id=args.source,
        target_name_or_id=args.target,
        edge_type=args.type,
        weight=args.weight
    )
    print(f"Edge added: {edge['id']}")
    print_json(edge)


def cmd_graph_query(args):
    """Query the graph."""
    result = query_graph(args.name, depth=args.depth)
    print_json(result)


def cmd_graph_list(args):
    """List graph nodes or edges."""
    if args.edges:
        edges = list_edges(edge_type=args.type, limit=args.limit)
        print(f"Found {len(edges)} edges:")
        print_table(edges, ["id", "source", "target", "type", "weight"])
    else:
        nodes = list_nodes(node_type=args.type, limit=args.limit)
        print(f"Found {len(nodes)} nodes:")
        print_table(nodes, ["id", "name", "type", "updated_at"])


def cmd_graph_delete(args):
    """Delete a graph node."""
    if delete_node(args.name):
        print(f"Node deleted: {args.name}")
    else:
        print(f"Node not found: {args.name}")
        sys.exit(1)


def cmd_graph_build(args):
    """v3.11.2 (P0-I): 从 active 记忆自动构建图谱并回填 related_nodes。"""
    import sb_graph
    kwargs = {}
    if args.floor is not None:
        kwargs["floor"] = args.floor
    if args.top is not None:
        kwargs["top_k"] = args.top
    result = sb_graph.build_from_memories(workspace=getattr(args, "workspace", None),
                                          dry_run=args.dry_run, **kwargs)
    print_json(result)


def cmd_graph_stats(args):
    """Show graph statistics."""
    stats = get_graph_stats()
    print_json(stats)


def cmd_graph_mermaid(args):
    """Export the knowledge graph as a Mermaid diagram (v3.8.x)."""
    from sb_mermaid import graph_to_mermaid
    print(graph_to_mermaid(workspace=args.workspace, direction=args.direction))


def cmd_drift(args):
    """记忆漂移四态体检（v3.15，只读，2026-10-20 借鉴 AOCI）。

    刻意不在本函数内做任何写盘动作：sb_drift 全程只读，报告落盘只走 --out。
    「程序只报事实，语义裁决权归人」——这是 AOCI 治理分工在超脑侧的落地。
    """
    import sb_drift  # 延迟导入：drift 不是高频路径，避免拖慢 CLI 启动

    state = sb_drift.detect(
        workspace=args.workspace,
        repo_root=args.repo_root,
        limit=args.limit,
    )
    if args.json:
        print_json(state)
    else:
        md = sb_drift.render_markdown(state)
        print(md)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(md if not args.json else json.dumps(state, ensure_ascii=False, indent=2))
        print(f"\n[sb_drift] 报告已写入 {args.out}", file=sys.stderr)

    if args.no_fail:
        return 0
    return 1 if state.get("has_drift") else 0


def cmd_selfcheck(args):
    """Run self-check."""
    result = run_full_check(auto_fix=args.fix)
    print(f"\n=== SuperBrain Health Check ===")
    print(f"Overall Status: {result['overall_status'].upper()}")
    print(f"Score Status: {result.get('score_status', 'valid').upper()}")  # v3.10.0
    if result.get("invalid_reason"):
        print(f"Invalid Reason: {result['invalid_reason']}")  # v3.10.0
    print(f"Total Issues: {result['total_issues']}")
    if args.fix:
        print(f"Auto-Fixed: {result['auto_fixed']}")
        fv = result.get("fix_validation")
        if isinstance(fv, dict) and "pre_score" in fv:
            mark = "接受" if fv.get("accepted") else "未提升（建议回滚）"
            print(f"Fix Validation: {fv['pre_score']} -> {fv['post_score']} ({mark})")
    print(f"Timestamp: {result['timestamp']}")
    print()
    for check_name, check in result["checks"].items():
        status_icon = "[OK]" if check["status"] == "healthy" else "[!]"
        print(f"  {status_icon} {check_name}: {check['issues_found']} issues")
        if check["status"] != "healthy" and check.get("details"):
            details = check["details"]
            if isinstance(details, list):
                for detail in details[:3]:
                    print(f"      - {json.dumps(detail, ensure_ascii=False)[:120]}")
                if len(details) > 3:
                    print(f"      ... and {len(details) - 3} more")
            elif isinstance(details, dict):
                for k, v in details.items():
                    print(f"      - {k}: {v}")
    print(f"\n  Recommendation: {result['checks'].get('duplicates', {}).get('recommendation', '')}")


def cmd_health(args):
    """Show health score and latest report."""
    score = get_health_score()
    report = get_health_report()
    print(f"Health Score: {score}/100")
    if report.get("score_status") == "invalid":
        print(f"Score Status: INVALID ({report.get('invalid_reason', 'unknown')})  # v3.10.0")
    else:
        print(f"Score Status: {report.get('score_status', 'valid').upper()}")  # v3.10.0
    print(f"Last Check: {report.get('timestamp', 'N/A')}")
    print(f"Status: {report.get('overall_status', 'unknown')}")
    print(f"Total Issues: {report.get('total_issues', 0)}")
    print()
    for check_name, check in report.get("checks", {}).items():
        status_icon = "[OK]" if check["status"] == "healthy" else "[!]"
        print(f"  {status_icon} {check_name}: {check['issues_found']} issues")


def cmd_workspace_list(args):
    """List workspaces."""
    config = load_config()
    current = config.get("current_workspace", "default")
    workspaces = list_workspaces()
    if not workspaces:
        print("No workspaces found. Run 'init' to create the default workspace.")
        return
    print(f"Current workspace: {current}")
    print(f"\nAll workspaces ({len(workspaces)}):")
    for ws in workspaces:
        marker = " *" if ws == current else ""
        print(f"  - {ws}{marker}")


def cmd_workspace_create(args):
    """Create a new workspace."""
    ensure_workspace(args.name)
    print(f"Workspace created: {args.name}")
    print(f"Switch to it with: workspace switch --name {args.name}")


def cmd_workspace_switch(args):
    """Switch workspace."""
    switch_workspace(args.name)
    print(f"Switched to workspace: {args.name}")


def cmd_workspace_persona(args):
    """v3.8.0: Configure or show persona workspace path.
    v3.8.1: 首次使用检测——路径未配 + persona 为空时打印 onboarding 提示。"""
    from sb_core import get_persona_workspace_dir, read_persona_memories
    config = load_config()

    if args.path:
        # 设置 persona workspace 路径
        import os
        path = os.path.abspath(args.path)
        config["persona_workspace_path"] = path
        save_config(config)
        # 确保目录和数据文件存在
        from sb_core import ensure_dir, write_json
        ensure_dir(path)
        mem_path = os.path.join(path, "memories.json")
        graph_path = os.path.join(path, "graph.json")
        meta_path = os.path.join(path, "meta.json")
        if not os.path.exists(mem_path):
            write_json(mem_path, [])
        if not os.path.exists(graph_path):
            write_json(graph_path, {"nodes": {}, "edges": {}})
        if not os.path.exists(meta_path):
            write_json(meta_path, {
                "name": "persona",
                "created_at": get_timestamp(),
                "memory_count": 0,
                "node_count": 0,
                "edge_count": 0,
                "last_self_check": None
            })
        print(f"Persona workspace path set to: {path}")
        # 统计已有记忆数
        mems = read_persona_memories()
        print(f"  Memories: {len(mems)}")
    elif args.show:
        # 显示当前配置
        persona_path = config.get("persona_workspace_path")
        if persona_path:
            print(f"Persona workspace path: {persona_path}")
        else:
            print(f"Persona workspace path: (not set, using default: {get_persona_workspace_dir()})")
        mems = read_persona_memories()
        print(f"  Memories: {len(mems)}")
        active = [m for m in mems if m.get("status") == "active"]
        print(f"  Active: {len(active)}")
        # v3.8.1: 首次使用检测
        _persona_onboarding_hint(config, mems)
    else:
        # 默认显示
        persona_path = config.get("persona_workspace_path")
        if persona_path:
            print(f"Persona workspace path: {persona_path}")
        else:
            print(f"Persona workspace path: (not set, using default)")
        mems = read_persona_memories()
        print(f"  Memories: {len(mems)}")
        # v3.8.1: 首次使用检测
        _persona_onboarding_hint(config, mems)


def _persona_onboarding_hint(config, persona_mems):
    """v3.8.1: 首次使用检测——路径未配 + persona 为空时打印 onboarding 提示。

    触发条件：persona_workspace_path is None AND persona memories 为空。
    这意味着用户从未配置过 persona workspace，也没有写入过 persona 记忆。
    打印一段简短提示，引导用户（或 AI）参考 SKILL.md 的 onboarding 向导。
    """
    persona_path = config.get("persona_workspace_path")
    if persona_path is None and len(persona_mems) == 0:
        print()
        print("  ℹ️  Persona workspace not configured yet.")
        print("      This is where AI assistant's identity memories live (preferences, decisions, etc.)")
        print("      Options:")
        print("        1. Your local knowledge base:  SB workspace persona --path \"<your-vault>/super-brain-persona\"")
        print("        2. Default location (no action needed): ~/.workbuddy/super-brain/workspaces/persona/")
        print("        3. Custom path:  SB workspace persona --path \"<your-path>\"")
        print("      See SKILL.md > 'Persona Workspace 首次配置向导' for details.")


def cmd_stats(args):
    """Show overall statistics."""
    mem_stats = get_mem_stats()
    graph_stats = get_graph_stats()
    config = load_config()

    print("=== SuperBrain Statistics ===")
    print(f"Workspace: {config.get('current_workspace', 'default')}")
    print(f"Version: {sb_core.VERSION}")
    print()
    print(f"Memory:")
    print(f"  Total: {mem_stats['total']} | Active: {mem_stats['active']} | Archived: {mem_stats['archived']}")
    print(f"  Average Confidence: {mem_stats['avg_confidence']}")
    print(f"  Type Distribution: {json.dumps(mem_stats['type_distribution'], ensure_ascii=False)}")
    print(f"  Top Entities: {json.dumps(mem_stats.get('top_entities', {}), ensure_ascii=False)}")
    print()
    print(f"Knowledge Graph:")
    print(f"  Nodes: {graph_stats['total_nodes']} | Edges: {graph_stats['total_edges']}")
    print(f"  Orphan Nodes: {graph_stats['orphan_nodes']}")
    print(f"  Node Types: {json.dumps(graph_stats['node_types'], ensure_ascii=False)}")


def cmd_token_roi(args):
    """v3.4.0: Show Token ROI quantification."""
    from sb_token_roi import get_token_roi_summary, calc_token_roi, get_roi_quickline, generate_dashboard_html
    if args.dashboard:
        output = generate_dashboard_html(recent_days=args.days, output_path=args.dashboard, trend_days=args.trend_days)
        if output:
            print(f"[SB] Dashboard generated: {output}")
        else:
            print("[SB] Dashboard generation failed (no data?).", file=sys.stderr)
    elif args.quickline:
        print(get_roi_quickline(recent_days=args.days))
    elif args.json:
        data = calc_token_roi(recent_days=args.days)
        print_json(data)
    else:
        print(get_token_roi_summary(recent_days=args.days))


def cmd_version(args):
    """Show version information."""
    config = load_config()
    print(f"SuperBrain version {sb_core.VERSION}")
    print(f"Release date: {sb_core.RELEASE_DATE}")
    print(f"Features: memory (v3.1 anti-pollution), search (BM25 + optional local BGE, "
          f"CJK bigram+trigram), graph (v3.12 auto-build), gating (v3.12 scale-free "
          f"relative threshold), forgetting (v3.11 governance engine), "
          f"consolidation (v3.12 zero-LLM background), workbench (v3.12 local UI), "
          f"perception (v3.0), pipeline (v3.1 cleanup), reasoning (v3.1 warmup), "
          f"entanglement (v3.1 warmup), context (v3.0), longterm (v3.0), "
          f"obsidian (v3.7.2 export+sync+canvas), session (v3.1 T1+T2+T3), "
          f"orchestrator (v3.2 sub-agent decomposition, "
          f"v3.2.1 implicit scope detection, v3.2.2 ambient via SOUL.md), "
          f"self-check (v2.1 temporal), SkillOpt, traces, workspace isolation")
    print(f"Data directory: {config.get('data_dir', DEFAULT_DATA_DIR)}")
    print(f"Current workspace: {config.get('current_workspace', 'default')}")


# === SkillOpt Commands ===

def cmd_skillopt_optimize(args):
    """Optimize an external skill using SkillOpt."""
    import json as json_mod
    
    # Load validation tasks
    validation_tasks = None
    if args.validation_tasks:
        with open(args.validation_tasks, "r", encoding="utf-8") as f:
            validation_tasks = json_mod.load(f)
    
    result = optimize_external_skill(
        skill_path=args.skill_path,
        traces=[],  # TODO: load traces from file if provided
        validation_tasks=validation_tasks,
        epochs=args.epochs,
        workspace=args.workspace
    )
    
    print(f"\n=== SkillOpt Optimization ===")
    print(f"Skill: {args.skill_path}")
    print(f"Epochs completed: {result['epochs_completed']}")
    print(f"Final status: {result['final_status']}")
    print()
    for r in result["results"]:
        status_icon = "[OK]" if r["accepted"] else "[X]"
        print(f"  Epoch {r['epoch']}: {status_icon} {r['message']}")


def cmd_skillopt_self_evolve(args):
    """Run self-evolution on super-brain's own SKILL.md."""
    import json as json_mod
    
    # Load validation tasks if provided
    validation_tasks = None
    if args.validation_tasks:
        with open(args.validation_tasks, "r", encoding="utf-8") as f:
            validation_tasks = json_mod.load(f)
    
    result = self_evolve(
        epochs=args.epochs,
        validation_tasks=validation_tasks,
        workspace=args.workspace
    )
    
    if result["status"] == "error":
        print(f"Error: {result['message']}")
        sys.exit(1)
    
    print(f"\n=== SuperBrain Self-Evolution ===")
    print(f"Epochs completed: {result['epochs_completed']}")
    print(f"Final status: {result['final_status']}")
    print()
    for r in result["results"]:
        status_icon = "[OK]" if r.get("accepted") else "[X]"
        print(f"  Epoch {r['epoch']}: {status_icon} {r['message']}")


def cmd_skillopt_history(args):
    """Show optimization history."""
    history = get_optimization_history(args.workspace, limit=args.limit)
    
    if not history:
        print("No optimization history found.")
        return
    
    print(f"Optimization History ({len(history)} epochs):")
    for h in history:
        status_icon = "[OK]" if h["accepted"] else "[X]"
        print(f"  {status_icon} Epoch {h['epoch']}: {h['status']}")
        print(f"      Score: {h['current_score']:.3f} -> {h['candidate_score']:.3f}")
        print(f"      Edits: {len(h['applied_edits'])} applied")
        print(f"      Time: {h['timestamp']}")


def cmd_skillopt_rejected(args):
    """Show rejected edit buffer."""
    buffer = get_rejected_buffer(args.workspace)
    
    if not buffer:
        print("Rejected edit buffer is empty.")
        return
    
    print(f"Rejected Edit Buffer ({len(buffer)} entries):")
    for entry in buffer[-args.limit:]:
        print(f"  Epoch {entry['epoch']}: {entry['message']}")
        print(f"    Proposed edits: {len(entry['proposed_edits'])}")


def cmd_skillopt_status(args):
    """Show SkillOpt status."""
    status = skillopt_status(args.workspace)
    
    print("=== SkillOpt Status ===")
    print(f"Optimization epochs: {status['optimization_epochs']}")
    if status['last_epoch']:
        print(f"Last epoch: {status['last_epoch']} ({status['last_epoch_status']})")
    print(f"Rejected edits in buffer: {status['rejected_edits']}")
    print()
    
    trace_stats = status['trace_stats']
    if trace_stats['total'] > 0:
        print(f"Traces: {trace_stats['total']} total")
        print(f"  Avg score: {trace_stats.get('avg_score', 'N/A')}")
        print(f"  Explicit feedback: {trace_stats.get('satisfied_count', 0)} satisfied / {trace_stats.get('dissatisfied_count', 0)} dissatisfied")
    else:
        print("Traces: No execution traces recorded yet.")
    print()
    print(f"Default validation tasks: {status['default_validation_tasks']}")


def cmd_skillopt_rollback(args):
    """Rollback to a previous epoch."""
    # Find skill path
    skill_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    skill_path = os.path.join(skill_dir, "SKILL.md")
    
    result = rollback_skillopt(args.epoch, skill_path, args.workspace)
    print(f"Rollback result: {result['status']}")
    print(f"  {result['message']}")


# === Trace Commands ===

def cmd_trace_record(args):
    """Record an execution trace (usually called programmatically)."""
    import json as json_mod
    
    try:
        input_data = json_mod.loads(args.input) if args.input else {}
    except json_mod.JSONDecodeError as e:
        print(f"Error: invalid JSON in --input: {e}")
        return
    try:
        output_data = json_mod.loads(args.output) if args.output else {}
    except json_mod.JSONDecodeError as e:
        print(f"Error: invalid JSON in --output: {e}")
        return
    
    trace = record_trace(
        command=args.command,
        input_data=input_data,
        output_data=output_data,
        workspace=args.workspace,
        explicit_rating=args.rating,
        implicit_signals={"completed": True, "error": False, "timeout": False} if not args.error else {"completed": False, "error": True, "timeout": False},
        validation_score=args.validation_score
    )
    
    print(f"Trace recorded: {trace['trace_id']}")
    print(f"  Weighted score: {trace['weighted_score']}")


def cmd_trace_feedback(args):
    """Add explicit feedback to a trace."""
    trace = add_explicit_feedback(args.trace_id, args.rating, args.workspace)
    if trace:
        print(f"Feedback added to trace {args.trace_id}")
        print(f"  New weighted score: {trace['weighted_score']}")
    else:
        print(f"Trace not found: {args.trace_id}")
        sys.exit(1)


def cmd_trace_list(args):
    """List execution traces."""
    traces = get_traces(args.workspace, limit=args.limit)
    
    if not traces:
        print("No traces found.")
        return
    
    print(f"Execution Traces ({len(traces)} shown):")
    for t in traces:
        rating = t["signals"]["explicit"]["rating"] if t["signals"]["explicit"] else "none"
        print(f"  {t['trace_id']} | {t['command']} | score: {t['weighted_score']:.2f} | rating: {rating}")
        print(f"    Time: {t['timestamp']}")


def cmd_trace_stats(args):
    """Show trace statistics."""
    stats = get_trace_stats(args.workspace)
    import json as json_mod
    print_json(stats)


def cmd_trace_export(args):
    """Export traces for SkillOpt."""
    output_path = export_traces_for_skillopt(args.workspace, args.output)
    print(f"Traces exported to: {output_path}")


# === v3.0.0 Commands ===

def cmd_memory_auto_store(args):
    """Auto-store important information from text."""
    result = auto_store(args.text, source_session=args.source, workspace=args.workspace)
    print_json(result)


def cmd_memory_correct(args):
    """Fuzzy-correct a query for typos and wording."""
    result = fuzzy_correct_query(args.query, workspace=args.workspace)
    print_json(result)


def cmd_memory_learn_expr(args):
    """Learn a user expression pattern."""
    result = learn_expression(args.input, args.standard, workspace=args.workspace)
    print_json(result)


def cmd_memory_search_corrected(args):
    """Search with automatic typo correction."""
    # v3.12.2 (access 统计恢复)：与 cmd_memory_search 同口径，用户主动检索计数
    results = search_with_correction(args.query, limit=args.limit,
                                     workspace=args.workspace,
                                     update_access_stats=True)
    if not results:
        print("No matching memories found.")
        return
    print(f"Found {len(results)} matching memories:")
    # 2026-11-28 量纲声明：sb_search.search_memories 返回的 score 是「本次检索内的
    # 相对分」——归一化方式为 r / 本次最高分（sb_search.py:843），因此最高者恒为 1.0，
    # 与查询质量无关。不加这行时调用方（含模型）会把 1.000 误读为绝对完美匹配。
    print("  (Score 为本次检索内的相对分，最高者恒为 1.0，不可跨查询比较)")
    for mem, score, match_type in results:
        print(f"\n  [{match_type}] Score: {score:.3f} | ID: {mem['id']}")
        print(f"  Type: {mem['type']} | Entity: {mem['entity']}")
        print(f"  Content: {mem['content']}")


def cmd_perceive(args):
    """Perception: determine learn vs query."""
    result = should_learn_or_query(args.text, workspace=args.workspace)
    print_json(result)


def cmd_perceive_batch(args):
    """Batch perception analysis."""
    import json as json_mod
    messages = json_mod.loads(args.messages) if args.messages else []
    result = batch_perceive(messages, workspace=args.workspace)
    print_json(result)


def cmd_perceive_stats(args):
    """Perception statistics."""
    print_json(get_perception_stats(args.workspace))


def cmd_pipeline_classify(args):
    """Classify content as definition/chitchat."""
    result = classify_content(args.text)
    print_json(result)


def cmd_pipeline_stats(args):
    """Pipeline statistics."""
    print_json(get_pipeline_stats(args.workspace))


def cmd_pipeline_cleanup(args):
    """Clean up decayed memories."""
    result = cleanup_memories(args.workspace, dry_run=args.dry_run, force=args.force)
    print_json(result)


def cmd_reason_extract(args):
    """Extract key points from text."""
    result = extract_key_points(args.text, max_points=args.max_points)
    print_json(result)


def cmd_reason_analyze(args):
    """Analyze logical structure of text."""
    result = analyze_logic(args.text)
    print_json(result)


def cmd_reason_conclude(args):
    """Derive conclusion from memories."""
    result = derive_conclusion(args.query, workspace=args.workspace, max_premises=args.max_premises)
    print_json(result)


def cmd_reason_decide(args):
    """Assist decision-making."""
    import json as json_mod
    options = json_mod.loads(args.options) if args.options else []
    result = assist_decision(options, workspace=args.workspace)
    print_json(result)


def cmd_entangle_mine(args):
    """Mine entanglement for a concept."""
    result = mine_entanglement(args.concept, workspace=args.workspace, min_strength=args.min_strength)
    print_json(result)


def cmd_entangle_build(args):
    """Build the entanglement field."""
    result = build_entanglement_field(workspace=args.workspace, min_strength=args.min_strength)
    print_json(result)


def cmd_entangle_query(args):
    """Query entanglement for a search query."""
    result = query_entanglement(args.query, workspace=args.workspace, max_results=args.max_results)
    print_json(result)


def cmd_entangle_reinforce(args):
    """Reinforce a link between two tokens."""
    result = reinforce_links(args.token1, args.token2, strength=args.strength, workspace=args.workspace)
    print_json(result)


def cmd_entangle_stats(args):
    """Entanglement field statistics."""
    print_json(get_entanglement_stats(args.workspace))


def cmd_context_cluster(args):
    """Cluster memories by topic."""
    result = topic_cluster(workspace=args.workspace, min_similarity=args.min_similarity)
    print_json(result)


def cmd_context_trace(args):
    """Trace a conversation thread."""
    result = trace_thread(args.topic, workspace=args.workspace)
    print_json(result)


def cmd_context_recall(args):
    """Cross-session recall."""
    result = cross_session_recall(args.query, workspace=args.workspace, days_back=args.days_back)
    print_json(result)


def cmd_context_topic(args):
    """Get topic context."""
    result = get_topic_context(args.topic, workspace=args.workspace, limit=args.limit)
    print_json(result)


def cmd_context_stats(args):
    """Context memory statistics."""
    print_json(get_context_stats(args.workspace))


def cmd_longterm_ingest(args):
    """Auto-ingest: dialogue as storage."""
    result = auto_ingest(args.text, source_session=args.source, workspace=args.workspace)
    print_json(result)


def cmd_longterm_index(args):
    """Build retrieval index."""
    result = build_index(workspace=args.workspace)
    print_json(result)


def cmd_longterm_retrieve(args):
    """Zero-cost retrieval."""
    result = zero_cost_retrieve(args.query, workspace=args.workspace, limit=args.limit)
    print_json(result)


def cmd_longterm_associate(args):
    """Cross-session association."""
    result = cross_session_associate(args.memory_id, workspace=args.workspace)
    print_json(result)


def cmd_longterm_stats(args):
    """Long-term memory statistics."""
    print_json(get_longterm_stats(args.workspace))


# v3.1.0: Session lifecycle handlers
def cmd_session_start(args):
    """T1: Session start briefing."""
    from sb_core import session_start
    print_json(session_start(args.workspace))


def cmd_session_end(args):
    """T2: Session end wrap-up."""
    from sb_core import session_end
    print_json(session_end(args.workspace))


def cmd_session_health(args):
    """T3: Periodic 7-dimension health scan."""
    from sb_core import periodic_health_check
    print_json(periodic_health_check(args.workspace))


# v3.1.0: Obsidian sync handlers
def cmd_obsidian_export(args):
    """Export memories to Obsidian .md + [[wikilinks]]."""
    from sb_obsidian import export_to_obsidian
    result = export_to_obsidian(
        workspace=args.workspace,
        vault_path=getattr(args, 'vault_path', None),
        include_graph=not getattr(args, 'no_graph', False)
    )
    print_json(result)


def cmd_obsidian_sync(args):
    """Reverse sync .md changes back to JSON."""
    from sb_obsidian import reverse_sync_from_obsidian
    result = reverse_sync_from_obsidian(
        workspace=args.workspace,
        vault_path=getattr(args, 'vault_path', None),
        dry_run=not getattr(args, 'apply', False)
    )
    print_json(result)


def cmd_obsidian_stats(args):
    """Obsidian sync statistics."""
    from sb_obsidian import get_obsidian_stats
    print_json(get_obsidian_stats(args.workspace, getattr(args, 'vault_path', None)))


def cmd_obsidian_canvas(args):
    """Export knowledge graph as Obsidian .canvas (json-canvas)."""
    from sb_obsidian import export_graph_as_canvas
    result = export_graph_as_canvas(args.workspace, getattr(args, 'vault_path', None))
    print_json(result)


# v3.2.0: Orchestrator handlers
def cmd_orch_assess(args):
    """Assess task complexity and need for orchestration."""
    result = should_orchestrate(
        args.task,
        current_context_size=getattr(args, 'context_size', 0) or 0,
        workspace=args.workspace
    )
    print_json(result)


# v3.9.8: Domain glossary handler
def cmd_domain(args):
    """Project domain glossary (术语表/共享语言)."""
    from sb_domain import cmd_domain as run_domain
    run_domain(args)


def cmd_orch_decompose(args):
    """Decompose a task into independent sub-tasks."""
    result = decompose_task(args.task, workspace=args.workspace)
    print_json(result)


def cmd_orch_spec(args):
    """Generate complete sub-agent specs for a task."""
    result = generate_sub_agent_specs(
        args.task,
        current_context_size=getattr(args, 'context_size', 0) or 0,
        workspace=args.workspace
    )
    print_json(result)


def cmd_orch_spawn(args):
    """Record spawn of a sub-agent."""
    result = record_spawn(
        args.orchestration_id or generate_id("orch"),
        args.sub_count,
        args.profiles.split(",") if getattr(args, 'profiles', None) else [],
        args.task,
        workspace=args.workspace
    )
    print_json(result)


def cmd_orch_complete(args):
    """Record completion of an orchestration."""
    import json as json_mod
    results = json_mod.loads(args.results) if args.results else []
    result = record_complete(args.orchestration_id, results, workspace=args.workspace)
    print_json({"status": "recorded", "orchestration_id": args.orchestration_id})


def cmd_orch_stats(args):
    """Orchestrator statistics."""
    print_json(get_orchestration_stats(args.workspace))


def cmd_orch_reset(args):
    """Reset the circuit breaker."""
    print_json(reset_circuit_breaker(args.workspace))


def cmd_orch_profiles(args):
    """List available tool profiles."""
    profiles = {
        name: {
            "description": p["description"],
            "subagent_type": p["subagent_type"],
            "tools": p["tools"],
            "skills": p.get("skills", [])
        }
        for name, p in TOOL_PROFILES.items()
    }
    print_json(profiles)


# ─── v3.3.0: Goal Continuation CLI handlers ──────────────────────────────

def cmd_orch_evaluate(args):
    """Evaluate goal completion from sub-results."""
    import json
    try:
        results = json.loads(args.results)
    except json.JSONDecodeError:
        print_json({"error": "Invalid JSON for --results"})
        sys.exit(1)
    result = evaluate_goal_completion(results, args.workspace)
    print_json(result)


def cmd_orch_continue(args):
    """Attempt continuation for an incomplete orchestration."""
    import json
    try:
        results = json.loads(args.results)
    except json.JSONDecodeError:
        print_json({"error": "Invalid JSON for --results"})
        sys.exit(1)

    result = orchestrate_continue(
        args.orchestration_id,
        args.task,
        results,
        current_context_size=args.context_size,
        workspace=args.workspace
    )
    print_json(result)


def cmd_orch_goal_status(args):
    """Get goal continuation status for an orchestration."""
    result = get_goal_status(args.orchestration_id, args.workspace)
    print_json(result)


def cmd_orch_continuation_reset(args):
    """Reset continuation state."""
    print_json(reset_continuation_state(args.workspace))


def build_parser():
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        description="SuperBrain - Cognitive enhancement system for AI agents",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # init
    sp = subparsers.add_parser("init", help="Initialize SuperBrain")
    sp.set_defaults(func=cmd_init)

    # memory
    sp_mem = subparsers.add_parser("memory", help="Memory engine operations")
    mem_sub = sp_mem.add_subparsers(dest="memory_command")

    # memory add
    sp = mem_sub.add_parser("add", help="Add a memory")
    sp.add_argument("--type", default="fact", choices=MEMORY_TYPES, help="Memory type")
    sp.add_argument("--content", required=True, help="Memory content")
    sp.add_argument("--entity", help="Primary entity name")
    sp.add_argument("--confidence", type=float, default=0.8, help="Confidence score (0-1)")
    sp.add_argument("--source", help="Source session identifier")
    sp.add_argument("--origin", choices=ORIGINS, default="unknown",
                    help="Origin of the claim, independent of the writing client")
    sp.add_argument("--confirmed-by-user", action="store_true",
                    help="Record explicit confirmation, requires --evidence-ref")
    sp.add_argument("--evidence-ref", help="Reference to evidence, e.g. a message ID")
    sp.add_argument("--category", help="Category attribute")
    sp.add_argument("--scope", help="Scope attribute (global/project/workspace)")
    sp.add_argument("--tags", help="Comma-separated tags")
    sp.add_argument("--valid-from", help="Temporal: when this fact became true (ISO date, e.g. 2023-01-01) (v2.1.0)")
    sp.add_argument("--valid-until", help="Temporal: when this fact ceased to be true (ISO date) (v2.1.0)")
    sp.add_argument("--replaces", help="Memory ID this one supersedes (v2.1.0)")
    sp.add_argument("--persona", action="store_true",
                    help="v3.8.0: 写入 persona workspace（常驻身份层）而非 project workspace")
    sp.add_argument("--dedupe", action="store_true",
                    help="v3.11.2: 幂等写入——已存在高度相似记忆(simhash>=0.95)"
                         "时跳过新增，直接返回那条。默认关闭以保持既有行为")
    sp.add_argument("--force", action="store_true",
                    help="[已废弃 v3.13.0] 保留仅为向后兼容，现为无操作；硬步骤门控已移除")
    sp.set_defaults(func=cmd_memory_add)

    sp = mem_sub.add_parser("cancel-replacement", help="Withdraw a future replacement")
    sp.add_argument("--id", required=True, help="ID of the pending new version")
    sp.add_argument("--persona", action="store_true", help="Use the shared persona store")
    sp.set_defaults(func=cmd_cancel_replacement)

    # memory list
    sp = mem_sub.add_parser("list", help="List memories")
    sp.add_argument("--type", choices=MEMORY_TYPES, help="Filter by type")
    sp.add_argument("--entity", help="Filter by entity")
    sp.add_argument("--status", default="active", help="Filter by status")
    sp.add_argument("--limit", type=int, default=20, help="Max results")
    sp.add_argument("--sort", default="time", choices=["time", "confidence", "access"])
    sp.add_argument("--json", action="store_true", help="Output as JSON")
    sp.set_defaults(func=cmd_memory_list)

    # memory get
    sp = mem_sub.add_parser("get", help="Get a memory by ID")
    sp.add_argument("--id", required=True, help="Memory ID")
    sp.set_defaults(func=cmd_memory_get)

    # memory search
    sp = mem_sub.add_parser("search", help="Search memories")
    sp.add_argument("query", help="Search query")
    sp.add_argument("--limit", type=int, default=10, help="Max results")
    sp.add_argument("--min-score", type=float, help="Minimum score filter (v2.1.0)")
    dates = sp.add_mutually_exclusive_group()
    dates.add_argument("--as-of", help="Only facts effective on YYYY-MM-DD")
    dates.add_argument("--include-expired", action="store_true",
                    help="v3.16.1: 历史模式——不过滤已过期/尚未生效的记录（默认排除）")
    sp.add_argument("--retrieval", choices=("bm25", "dense", "hybrid", "rerank"), default="bm25")
    sp.set_defaults(func=cmd_memory_search)

    # memory update
    sp = mem_sub.add_parser("update", help="Update a memory")
    sp.add_argument("--id", required=True, help="Memory ID")
    sp.add_argument("--content", help="New content")
    sp.add_argument("--confidence", type=float, help="New confidence score")
    sp.add_argument("--status", choices=["active", "archived", "deprecated", "superseded"], help="New status")
    sp.add_argument("--category", help="New category")
    sp.add_argument("--valid-from", help="Update temporal valid_from (v2.1.0)")
    sp.add_argument("--valid-until", help="Update temporal valid_until (v2.1.0)")
    sp.set_defaults(func=cmd_memory_update)

    # memory delete
    sp = mem_sub.add_parser("delete", help="Delete a memory")
    sp.add_argument("--id", required=True, help="Memory ID")
    sp.set_defaults(func=cmd_memory_delete)

    # memory merge
    sp = mem_sub.add_parser("merge", help="Merge two memories")
    sp.add_argument("--id1", required=True, help="First memory ID (keeper if higher confidence)")
    sp.add_argument("--id2", required=True, help="Second memory ID")
    sp.set_defaults(func=cmd_memory_merge)

    feedback = mem_sub.add_parser("feedback", help="Project corrections with explicit scope")
    actions = feedback.add_subparsers(dest="feedback_action", required=True)
    for action in ("record","withdraw","link","guidance","history"):
        sub = actions.add_parser(action)
        sub.add_argument("--workspace")
        sub.set_defaults(func=cmd_memory_feedback)
        if action in ("record", "withdraw", "link"):
            sub.add_argument("--confirm", dest="confirmed", action="store_true",
                             help="Commit an explicitly user-confirmed change, otherwise preview")
            sub.add_argument("--ref", help="Unique evidence reference for this change")
            sub.add_argument("--start", help="Effective date YYYY-MM-DD")
        if action == "record":
            sub.add_argument("quote", help="Correction using quoted original and replacement")
            sub.add_argument("--scene",required=True)
            sub.add_argument("--aspect",required=True)
            scope = sub.add_mutually_exclusive_group(required=True)
            scope.add_argument("--item", help="Only for this item ID")
            scope.add_argument("--reuse",action="store_true",help="Confirmed for other items in the scene")
            sub.add_argument("--alias",dest="aliases",action="append",default=[])
            sub.add_argument("--end",help="Inclusive last valid day")
            sub.add_argument("--review",help="Stop and ask for review from this date")
            sub.add_argument("--replaces",help="Prior correction ID in the same scope")
        elif action == "withdraw":
            sub.add_argument("target",help="Correction or scene link ID to stop using")
        elif action == "link":
            sub.add_argument("target",help="Reusable correction ID")
            sub.add_argument("--alias",required=True,help="Additional explicitly approved scene")
        elif action == "guidance":
            sub.add_argument("--scene",required=True)
            sub.add_argument("--item")
            sub.add_argument("--aspect")
            sub.add_argument("--as-of")
            sub.add_argument("--semantic",action="store_true",help="Suggest nearby scenes for review only")

    sp = mem_sub.add_parser("recall", help="Resolve confirmed aliases and check a Chinese question")
    sp.add_argument("query", help="One question about a single subject")
    sp.add_argument("--workspace", help="Project workspace name")
    sp.add_argument("--as-of", help="Effective date YYYY-MM-DD")
    sp.add_argument("--semantic", action="store_true", help="Allow optional local BGE quote retrieval")
    sp.set_defaults(func=cmd_memory_recall)

    sp = mem_sub.add_parser("evidence", help="Check a single-valued field against confirmed records")
    sp.add_argument("query", nargs="?", help="Simple Chinese question, e.g. 海报的主色是什么")
    sp.add_argument("--entity", help="Exact entity instead of a question")
    sp.add_argument("--field", help="Exact single-valued field, requires --entity")
    sp.add_argument("--workspace", help="Project workspace name")
    sp.add_argument("--as-of", help="Effective date YYYY-MM-DD")
    sp.set_defaults(func=cmd_memory_evidence)

    # memory context
    sp = mem_sub.add_parser("context", help="Get context for injection (token-optimized)")
    sp.add_argument("query", help="Context query")
    sp.add_argument("--limit", type=int, default=5, help="Max memories in context")
    sp.add_argument("--min-score", type=float, help="Minimum score filter (v2.1.0)")
    sp.add_argument("--workspace-only", action="store_true",
                    help="v3.6.0: restrict to global-workspace (promoted) memories only")
    sp.add_argument("--workspace", help="Workspace name (defaults to current)")
    sp.add_argument("--as-of", help="Only facts effective on YYYY-MM-DD")
    sp.add_argument("--retrieval", choices=("bm25", "dense", "hybrid", "rerank"), default="bm25")
    sp.add_argument("--scene",help="Include applicable project corrections for this scene")
    sp.add_argument("--item",help="Item ID for exceptions, requires --scene")
    sp.add_argument("--aspect",help="Restrict to a feedback aspect, requires --scene")
    sp.set_defaults(func=cmd_memory_context)

    # memory stats
    sp = mem_sub.add_parser("stats", help="Show memory statistics")
    sp.set_defaults(func=cmd_memory_stats)

    # graph
    sp_graph = subparsers.add_parser("graph", help="Knowledge graph operations")
    graph_sub = sp_graph.add_subparsers(dest="graph_command")

    # graph add-node
    sp = graph_sub.add_parser("add-node", help="Add a graph node")
    sp.add_argument("--name", required=True, help="Node name")
    sp.add_argument("--type", default="concept", choices=NODE_TYPES, help="Node type")
    sp.add_argument("--aliases", help="Comma-separated aliases (e.g. --aliases \"AI,机器学习,人工智能\")")
    sp.add_argument("--description", help="Node description")
    sp.set_defaults(func=cmd_graph_add_node)

    # graph add-edge
    sp = graph_sub.add_parser("add-edge", help="Add a graph edge")
    sp.add_argument("--source", required=True, help="Source node name or ID")
    sp.add_argument("--target", required=True, help="Target node name or ID")
    sp.add_argument("--type", default="related_to", choices=EDGE_TYPES, help="Edge type")
    sp.add_argument("--weight", type=float, default=1.0, help="Edge weight")
    sp.set_defaults(func=cmd_graph_add_edge)

    # graph query
    sp = graph_sub.add_parser("query", help="Query graph from a node")
    sp.add_argument("name", help="Starting node name or ID")
    sp.add_argument("--depth", type=int, default=2, help="Traversal depth")
    sp.set_defaults(func=cmd_graph_query)

    # graph list
    sp = graph_sub.add_parser("list", help="List graph nodes or edges")
    sp.add_argument("--type", help="Filter by type")
    sp.add_argument("--limit", type=int, default=20, help="Max results")
    sp.add_argument("--edges", action="store_true", help="List edges instead of nodes")
    sp.set_defaults(func=cmd_graph_list)

    # graph delete
    sp = graph_sub.add_parser("delete", help="Delete a graph node")
    sp.add_argument("--name", required=True, help="Node name or ID")
    sp.set_defaults(func=cmd_graph_delete)

    # graph build (v3.11.2 P0-I: 从记忆自动建图)
    sp = graph_sub.add_parser("build", help="Auto-build graph from memory entities")
    sp.add_argument("--floor", type=float, default=None,
                    help="Min edge similarity (default: sb_graph.GRAPH_BUILD_FLOOR=0.05)")
    sp.add_argument("--top", type=int, default=None,
                    help="Top-K neighbors per entity (default: sb_graph.GRAPH_BUILD_TOP_K=3)")
    sp.add_argument("--dry-run", action="store_true",
                    help="Compute stats without writing graph.json/memories.json")
    sp.set_defaults(func=cmd_graph_build)

    # graph stats
    sp = graph_sub.add_parser("stats", help="Show graph statistics")
    sp.set_defaults(func=cmd_graph_stats)

    sp = graph_sub.add_parser("mermaid", help="导出知识图谱为 Mermaid 图（v3.8.x）")
    sp.add_argument("--workspace", default=None, help="工作空间名（默认当前）")
    sp.add_argument("--direction", default="LR", help="布局方向 LR/TB")
    sp.set_defaults(func=cmd_graph_mermaid)

    # selfcheck
    sp = subparsers.add_parser("selfcheck", help="Run self-diagnostics")
    sp.add_argument("--fix", action="store_true", help="Auto-fix safe issues")
    sp.set_defaults(func=cmd_selfcheck)

    # drift（v3.15，2026-10-20 借鉴 AOCI 漂移四态；只读）
    sp = subparsers.add_parser(
        "drift", help="Memory drift quad-state check (read-only): Stale/Orphan/Missing/Unbaselined"
    )
    sp.add_argument("--workspace", default=None, help="工作空间名（默认当前）")
    sp.add_argument("--repo-root", default=None, help="路径存在性检查基准目录")
    sp.add_argument("--json", action="store_true", help="输出 JSON（供看板/守护消费）")
    sp.add_argument("--limit", type=int, default=10, help="每子类展示条数，0=不限")
    sp.add_argument("--out", default=None, help="同时写 markdown 报告到文件")
    sp.add_argument("--no-fail", action="store_true", help="恒退出 0（交互用）；默认有漂移退出 1")
    sp.set_defaults(func=cmd_drift)

    # health
    sp = subparsers.add_parser("health", help="Show health score")
    sp.set_defaults(func=cmd_health)

    # workspace
    sp_ws = subparsers.add_parser("workspace", help="Workspace management")
    ws_sub = sp_ws.add_subparsers(dest="workspace_command")

    sp = ws_sub.add_parser("list", help="List workspaces")
    sp.set_defaults(func=cmd_workspace_list)

    sp = ws_sub.add_parser("create", help="Create a workspace")
    sp.add_argument("--name", required=True, help="Workspace name")
    sp.set_defaults(func=cmd_workspace_create)

    sp = ws_sub.add_parser("switch", help="Switch workspace")
    sp.add_argument("--name", required=True, help="Workspace name")
    sp.set_defaults(func=cmd_workspace_switch)

    # v3.8.0: workspace persona — 配置常驻身份记忆层
    sp = ws_sub.add_parser("persona", help="v3.8.0: Configure persona workspace (常驻身份记忆层)")
    sp.add_argument("--path", help="Set persona workspace path (absolute path)")
    sp.add_argument("--show", action="store_true", help="Show current persona configuration")
    sp.set_defaults(func=cmd_workspace_persona)

    # v3.9.8: domain — 项目术语表（CONTEXT.md 共享语言，借鉴 mattpocock/skills）
    sp_dom = subparsers.add_parser("domain", help="v3.9.8: Project domain glossary (术语表/共享语言)")
    dom_sub = sp_dom.add_subparsers(dest="domain_command")

    sp = dom_sub.add_parser("add", help="Add or update a term")
    sp.add_argument("term", help="Term name")
    sp.add_argument("definition", help="Domain meaning (no implementation details)")
    sp.add_argument("--status", choices=["proposed", "accepted", "deprecated"], default="accepted")
    sp.add_argument("--avoid", help="Comma-separated synonyms to avoid")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_domain)

    sp = dom_sub.add_parser("get", help="Get a single term")
    sp.add_argument("term", help="Term name")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_domain)

    sp = dom_sub.add_parser("list", help="List terms (optionally by status)")
    sp.add_argument("--status", choices=["proposed", "accepted", "deprecated"], default=None)
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_domain)

    sp = dom_sub.add_parser("remove", help="Remove a term")
    sp.add_argument("term", help="Term name")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_domain)

    sp = dom_sub.add_parser("ambiguity", help="Flag a term ambiguity and its resolution")
    sp.add_argument("term", help="Term name")
    sp.add_argument("--conflict", required=True, help="Description of the conflicting usage")
    sp.add_argument("--resolution", required=True, help="Final ruling (which meaning survives)")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_domain)

    sp = dom_sub.add_parser("ambiguities", help="List flagged ambiguities")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_domain)

    sp = dom_sub.add_parser("export", help="Export CONTEXT.md to file")
    sp.add_argument("--path", help="Output path (default: <workspace>/CONTEXT.md)")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_domain)

    sp = dom_sub.add_parser("stats", help="Glossary statistics")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_domain)

    # stats
    sp = subparsers.add_parser("stats", help="Show overall statistics")
    sp.set_defaults(func=cmd_stats)

    # v3.4.0: token-roi
    sp_roi = subparsers.add_parser("token-roi", help="Quantify token savings ROI")
    sp_roi.add_argument("--summary", action="store_true", default=True, help="Show human-readable summary")
    sp_roi.add_argument("--json", action="store_true", help="Output full JSON data")
    sp_roi.add_argument("--days", type=int, default=None, help="Only count recent N days")
    sp_roi.add_argument("--quickline", action="store_true", help="One-line summary for dialog injection")
    sp_roi.add_argument("--dashboard", type=str, nargs="?", const="token-roi-dashboard.html",
                        help="Generate interactive HTML dashboard (optional: output path)")
    sp_roi.add_argument("--trend-days", type=int, default=30,
                        help="Number of days for dashboard trend chart (default: 30)")
    sp_roi.set_defaults(func=cmd_token_roi)

    # version
    sp = subparsers.add_parser("version", help="Show version information")
    sp.set_defaults(func=cmd_version)

    # === SkillOpt subparser ===
    sp_skillopt = subparsers.add_parser("skillopt", help="SkillOpt self-evolution engine")
    skillopt_sub = sp_skillopt.add_subparsers(dest="skillopt_command")

    # skillopt optimize
    sp = skillopt_sub.add_parser("optimize", help="Optimize an external skill")
    sp.add_argument("--skill-path", required=True, help="Path to SKILL.md to optimize")
    sp.add_argument("--validation-tasks", help="Path to validation tasks JSON file")
    sp.add_argument("--epochs", type=int, default=3, help="Number of optimization epochs")
    sp.add_argument("--workspace", help="Workspace for optimization state")
    sp.set_defaults(func=cmd_skillopt_optimize)

    # skillopt self-evolve
    sp = skillopt_sub.add_parser("self-evolve", help="Self-evolve super-brain's own SKILL.md")
    sp.add_argument("--epochs", type=int, default=3, help="Number of optimization epochs")
    sp.add_argument("--validation-tasks", help="Path to validation tasks JSON file")
    sp.add_argument("--workspace", help="Workspace for optimization state")
    sp.set_defaults(func=cmd_skillopt_self_evolve)

    # skillopt history
    sp = skillopt_sub.add_parser("history", help="Show optimization history")
    sp.add_argument("--limit", type=int, default=10, help="Max entries to show")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_skillopt_history)

    # skillopt rejected
    sp = skillopt_sub.add_parser("rejected", help="Show rejected edit buffer")
    sp.add_argument("--limit", type=int, default=10, help="Max entries to show")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_skillopt_rejected)

    # skillopt status
    sp = skillopt_sub.add_parser("status", help="Show SkillOpt status")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_skillopt_status)

    # skillopt rollback
    sp = skillopt_sub.add_parser("rollback", help="Rollback to a previous epoch")
    sp.add_argument("--epoch", type=int, required=True, help="Epoch number to rollback to")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_skillopt_rollback)

    # === Trace subparser ===
    sp_trace = subparsers.add_parser("trace", help="Execution trace recording")
    trace_sub = sp_trace.add_subparsers(dest="trace_command")

    # trace record
    sp = trace_sub.add_parser("record", help="Record an execution trace")
    sp.add_argument("--command", required=True, help="Subcommand executed")
    sp.add_argument("--input", help="Input arguments as JSON")
    sp.add_argument("--output", help="Output result as JSON")
    sp.add_argument("--rating", choices=["satisfied", "dissatisfied"], help="Explicit user rating")
    sp.add_argument("--error", action="store_true", help="Execution had an error")
    sp.add_argument("--validation-score", type=float, help="Validation score (0-1)")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_trace_record)

    # trace feedback
    sp = trace_sub.add_parser("feedback", help="Add explicit feedback to a trace")
    sp.add_argument("--trace-id", required=True, help="Trace ID")
    sp.add_argument("--rating", required=True, choices=["satisfied", "dissatisfied"], help="User rating")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_trace_feedback)

    # trace list
    sp = trace_sub.add_parser("list", help="List execution traces")
    sp.add_argument("--limit", type=int, default=20, help="Max traces to show")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_trace_list)

    # trace stats
    sp = trace_sub.add_parser("stats", help="Show trace statistics")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_trace_stats)

    # trace export
    sp = trace_sub.add_parser("export", help="Export traces for SkillOpt")
    sp.add_argument("--output", help="Output file path")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_trace_export)

    # === v3.0.0 Subparsers ===

    # memory auto-store
    sp = mem_sub.add_parser("auto-store", help="Auto-store important info from text (v3.0.0)")
    sp.add_argument("--text", required=True, help="Text to extract and store")
    sp.add_argument("--source", help="Source session identifier")
    sp.add_argument("--workspace", help="Workspace name")
    sp.add_argument("--force", action="store_true",
                    help="[已废弃 v3.13.0] 保留仅为向后兼容，现为无操作；硬步骤门控已移除")
    sp.set_defaults(func=cmd_memory_auto_store)

    # memory correct
    sp = mem_sub.add_parser("correct", help="Fuzzy-correct a query (v3.0.0)")
    sp.add_argument("query", help="Query to correct")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_memory_correct)

    # memory learn-expr
    sp = mem_sub.add_parser("learn-expr", help="Learn user expression pattern (v3.0.0)")
    sp.add_argument("--input", required=True, help="User's actual phrasing")
    sp.add_argument("--standard", help="Standard/canonical form (optional)")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_memory_learn_expr)

    # memory search-corrected
    sp = mem_sub.add_parser("search-corrected", help="Search with typo correction (v3.0.0)")
    sp.add_argument("query", help="Search query")
    sp.add_argument("--limit", type=int, default=10, help="Max results")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_memory_search_corrected)

    # perceive
    sp_perceive = subparsers.add_parser("perceive", help="Perception: learn vs query (v3.0.0)")
    perceive_sub = sp_perceive.add_subparsers(dest="perceive_command")

    sp = perceive_sub.add_parser("check", help="Check if text should be learned or queried")
    sp.add_argument("--text", required=True, help="Text to analyze")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_perceive)

    sp = perceive_sub.add_parser("batch", help="Batch perception analysis")
    sp.add_argument("--messages", help="JSON array of messages")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_perceive_batch)

    sp = perceive_sub.add_parser("stats", help="Perception statistics")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_perceive_stats)

    # pipeline
    sp_pipeline = subparsers.add_parser("pipeline", help="Classification pipeline (v3.0.0)")
    pipeline_sub = sp_pipeline.add_subparsers(dest="pipeline_command")

    sp = pipeline_sub.add_parser("classify", help="Classify content")
    sp.add_argument("--text", required=True, help="Text to classify")
    sp.set_defaults(func=cmd_pipeline_classify)

    sp = pipeline_sub.add_parser("stats", help="Pipeline statistics")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_pipeline_stats)

    sp = pipeline_sub.add_parser("cleanup", help="Clean up decayed memories (v3.1.0)")
    sp.add_argument("--workspace", help="Workspace name")
    sp.add_argument("--dry-run", action="store_true", help="Report only, no changes")
    sp.add_argument("--force", action="store_true", help="Skip confirmation")
    sp.set_defaults(func=cmd_pipeline_cleanup)

    # reason
    sp_reason = subparsers.add_parser("reason", help="Reasoning engine (v3.0.0)")
    reason_sub = sp_reason.add_subparsers(dest="reason_command")

    sp = reason_sub.add_parser("extract", help="Extract key points from text")
    sp.add_argument("--text", required=True, help="Text to analyze")
    sp.add_argument("--max-points", type=int, default=5, help="Max key points")
    sp.set_defaults(func=cmd_reason_extract)

    sp = reason_sub.add_parser("analyze", help="Analyze logical structure")
    sp.add_argument("--text", required=True, help="Text to analyze")
    sp.set_defaults(func=cmd_reason_analyze)

    sp = reason_sub.add_parser("conclude", help="Derive conclusion from memories")
    sp.add_argument("query", help="Query to derive conclusion for")
    sp.add_argument("--max-premises", type=int, default=5, help="Max premises")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_reason_conclude)

    sp = reason_sub.add_parser("decide", help="Assist decision-making")
    sp.add_argument("--options", help="JSON array of options")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_reason_decide)

    sp = reason_sub.add_parser("capture", help="Capture a reasoning chain (v3.6.0)")
    sp.add_argument("--text", required=True, help="Reasoning text to capture")
    sp.add_argument("--source-id", help="Optional source memory ID")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_reason_capture)

    # gating — Global Workspace gating layer (v3.6.0)
    sp_gating = subparsers.add_parser(
        "gating", help="Global Workspace gating layer (v3.6.0): promote/demote/salience"
    )
    gating_sub = sp_gating.add_subparsers(dest="gating_command")

    sp = gating_sub.add_parser("status", help="Show gating status (threshold, cap, ratio)")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_gating_status)

    sp = gating_sub.add_parser("active", help="List promoted (global-workspace) memories")
    sp.add_argument("--limit", type=int, default=50, help="Max active memories")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_gating_active)

    sp = gating_sub.add_parser("promote", help="Force-promote a memory into the workspace")
    sp.add_argument("--id", required=True, help="Memory ID")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_gating_promote)

    sp = gating_sub.add_parser("demote", help="Force-demote a memory out of the workspace")
    sp.add_argument("--id", required=True, help="Memory ID")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_gating_demote)

    sp = gating_sub.add_parser("threshold", help="Get/set promotion salience threshold")
    sp.add_argument("--value", type=float, help="New threshold in [0, 1] (switches to manual mode)")
    sp.add_argument("--auto", action="store_true",
                    help="Clear manual threshold, switch to relative gating (auto mode)")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_gating_threshold)

    sp = gating_sub.add_parser("calibrate", help="Report promotion ratio across thresholds")
    sp.add_argument("--threshold", type=float, help="Specific threshold to report")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_gating_calibrate)

    sp = gating_sub.add_parser("audit", help="v3.7: View recent gating audit trail")
    sp.add_argument("--limit", type=int, default=20, help="Max entries")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_gating_audit)

    sp = gating_sub.add_parser("rollback", help="v3.7: Rollback last N reversible auto-actions")
    sp.add_argument("--n", type=int, default=1, help="Number of actions to roll back")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_gating_rollback)

    sp = gating_sub.add_parser("explain", help="v3.7: Explain a memory's gating state")
    sp.add_argument("--mem-id", required=True, dest="mem_id", help="Memory ID")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_gating_explain)

    # forgetting — 遗忘治理 v1.0.0（规模×活跃度二维，软切）
    sp_forget = subparsers.add_parser(
        "forgetting", help="遗忘治理 v1.0.0: 项目档位(active/warm/dormant) + 软切降权"
    )
    forget_sub = sp_forget.add_subparsers(dest="forgetting_command")

    sp = forget_sub.add_parser("status", help="项目档位 + 豁免/候选统计")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_forgetting_status)

    sp = forget_sub.add_parser("scan", help="dry-run 扫描：预览将降权的记忆（不写库）")
    sp.add_argument("--limit", type=int, default=20, help="Max candidates to show")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_forgetting_scan)

    sp = forget_sub.add_parser("apply", help="执行治理：dormant 项目记忆批量 demote（幂等）")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_forgetting_apply)

    # capability — v3.7: Capability-aware router (Karpathy 锯齿状智能)
    sp_cap = subparsers.add_parser("capability", help="Capability-aware router (v3.7)")
    cap_sub = sp_cap.add_subparsers(dest="cap_command")

    sp = cap_sub.add_parser("list", help="List all known capabilities with scores")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_capability_list)

    sp = cap_sub.add_parser("check", help="Check a single capability's reliability")
    sp.add_argument("cap_id", help="Capability ID")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_capability_check)

    sp = cap_sub.add_parser("update", help="Update a capability's score or metadata")
    sp.add_argument("cap_id", help="Capability ID")
    sp.add_argument("--score", type=float, help="New reliability score 0-1")
    sp.add_argument("--evidence", help="Updated evidence description")
    sp.add_argument("--strategy", help="New degradation strategy")
    sp.add_argument("--ask-user", dest="ask_user", choices=["true", "false"], help="Whether to ask user")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_capability_update)

    # entangle
    sp_entangle = subparsers.add_parser("entangle", help="Entanglement field (v3.0.0)")
    entangle_sub = sp_entangle.add_subparsers(dest="entangle_command")

    sp = entangle_sub.add_parser("mine", help="Mine entanglement for a concept")
    sp.add_argument("concept", help="Concept to mine")
    sp.add_argument("--min-strength", type=float, default=0.1, help="Minimum strength")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_entangle_mine)

    sp = entangle_sub.add_parser("build", help="Build the entanglement field")
    sp.add_argument("--min-strength", type=float, default=0.1, help="Minimum strength")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_entangle_build)

    sp = entangle_sub.add_parser("query", help="Query entanglement")
    sp.add_argument("query", help="Search query")
    sp.add_argument("--max-results", type=int, default=10, help="Max results")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_entangle_query)

    sp = entangle_sub.add_parser("reinforce", help="Reinforce a link")
    sp.add_argument("--token1", required=True, help="First token")
    sp.add_argument("--token2", required=True, help="Second token")
    sp.add_argument("--strength", type=float, default=0.1, help="Reinforcement strength")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_entangle_reinforce)

    sp = entangle_sub.add_parser("stats", help="Entanglement statistics")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_entangle_stats)

    # context
    sp_context = subparsers.add_parser("context-mem", help="Context memory (v3.0.0)")
    context_sub = sp_context.add_subparsers(dest="context_command")

    sp = context_sub.add_parser("cluster", help="Cluster memories by topic")
    sp.add_argument("--min-similarity", type=float, default=0.3, help="Min similarity for clustering")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_context_cluster)

    sp = context_sub.add_parser("trace", help="Trace a conversation thread")
    sp.add_argument("topic", help="Topic or memory ID to trace")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_context_trace)

    sp = context_sub.add_parser("recall", help="Cross-session recall")
    sp.add_argument("query", help="Query for recall")
    sp.add_argument("--days-back", type=int, help="How many days to look back")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_context_recall)

    sp = context_sub.add_parser("topic", help="Get topic context")
    sp.add_argument("topic", help="Topic to get context for")
    sp.add_argument("--limit", type=int, default=10, help="Max memories")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_context_topic)

    sp = context_sub.add_parser("stats", help="Context memory statistics")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_context_stats)

    # longterm
    sp_longterm = subparsers.add_parser("longterm", help="Long-term memory (v3.0.0)")
    longterm_sub = sp_longterm.add_subparsers(dest="longterm_command")

    sp = longterm_sub.add_parser("ingest", help="Auto-ingest: dialogue as storage")
    sp.add_argument("--text", required=True, help="Text to ingest")
    sp.add_argument("--source", help="Source session identifier")
    sp.add_argument("--workspace", help="Workspace name")
    sp.add_argument("--force", action="store_true",
                    help="[已废弃 v3.13.0] 保留仅为向后兼容，现为无操作；硬步骤门控已移除")
    sp.set_defaults(func=cmd_longterm_ingest)

    sp = longterm_sub.add_parser("index", help="Build retrieval index")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_longterm_index)

    sp = longterm_sub.add_parser("retrieve", help="Zero-cost retrieval")
    sp.add_argument("query", help="Query to retrieve")
    sp.add_argument("--limit", type=int, default=5, help="Max results")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_longterm_retrieve)

    sp = longterm_sub.add_parser("associate", help="Cross-session association")
    sp.add_argument("--memory-id", required=True, help="Memory ID to associate")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_longterm_associate)

    sp = longterm_sub.add_parser("stats", help="Long-term memory statistics")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_longterm_stats)

    # v3.1.0: Session lifecycle protocols
    sp_session = subparsers.add_parser("session", help="Session lifecycle (v3.1.0)")
    session_sub = sp_session.add_subparsers(dest="session_command")

    sp = session_sub.add_parser("start", help="T1: Session start briefing")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_session_start)

    sp = session_sub.add_parser("end", help="T2: Session end wrap-up")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_session_end)

    sp = session_sub.add_parser("health", help="T3: Periodic 7-dimension health scan")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_session_health)

    # v3.1.0: Obsidian bidirectional sync
    sp_obsidian = subparsers.add_parser("obsidian", help="Obsidian sync (v3.7.2)")
    obsidian_sub = sp_obsidian.add_subparsers(dest="obsidian_command")

    sp = obsidian_sub.add_parser("export", help="Export all memories to .md + [[wikilinks]]")
    sp.add_argument("--workspace", help="Workspace name")
    sp.add_argument("--vault-path", help="Obsidian vault path (defaults to ~/ObsidianVault; override via OBSIDIAN_VAULT_PATH)")
    sp.add_argument("--no-graph", action="store_true", help="Skip graph edges")
    sp.set_defaults(func=cmd_obsidian_export)

    sp = obsidian_sub.add_parser("sync", help="Reverse sync .md changes back to JSON")
    sp.add_argument("--workspace", help="Workspace name")
    sp.add_argument("--vault-path", help="Obsidian vault path")
    sp.add_argument("--apply", action="store_true", help="Apply changes (default: dry-run)")
    sp.set_defaults(func=cmd_obsidian_sync)

    sp = obsidian_sub.add_parser("stats", help="Obsidian sync statistics")
    sp.add_argument("--workspace", help="Workspace name")
    sp.add_argument("--vault-path", help="Obsidian vault path")
    sp.set_defaults(func=cmd_obsidian_stats)

    sp = obsidian_sub.add_parser("canvas", help="Export knowledge graph as .canvas (json-canvas)")
    sp.add_argument("--workspace", help="Workspace name")
    sp.add_argument("--vault-path", help="Obsidian vault path")
    sp.set_defaults(func=cmd_obsidian_canvas)

    # v3.2.0: Sub-Agent Orchestrator
    sp_orch = subparsers.add_parser("orchestrate", help="Sub-agent orchestrator (v3.2.0)")
    orch_sub = sp_orch.add_subparsers(dest="orchestrate_command")

    sp = orch_sub.add_parser("assess", help="Assess task complexity and orchestration need")
    sp.add_argument("task", help="Task description")
    sp.add_argument("--context-size", type=int, default=0, help="Estimated current context tokens")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_orch_assess)

    sp = orch_sub.add_parser("decompose", help="Decompose task into sub-tasks")
    sp.add_argument("task", help="Task description")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_orch_decompose)

    sp = orch_sub.add_parser("spec", help="Generate complete sub-agent specifications")
    sp.add_argument("task", help="Task description")
    sp.add_argument("--context-size", type=int, default=0, help="Estimated current context tokens")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_orch_spec)

    sp = orch_sub.add_parser("spawn", help="Record sub-agent spawn")
    sp.add_argument("--orchestration-id", help="Orchestration ID")
    sp.add_argument("--sub-count", type=int, required=True, help="Number of sub-agents")
    sp.add_argument("--profiles", help="Comma-separated profile names")
    sp.add_argument("--task", required=True, help="Task summary")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_orch_spawn)

    sp = orch_sub.add_parser("complete", help="Record orchestration completion")
    sp.add_argument("--orchestration-id", required=True, help="Orchestration ID")
    sp.add_argument("--results", help="JSON array of sub-results")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_orch_complete)

    sp = orch_sub.add_parser("stats", help="Orchestrator statistics")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_orch_stats)

    sp = orch_sub.add_parser("reset", help="Reset circuit breaker")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_orch_reset)

    sp = orch_sub.add_parser("profiles", help="List tool profiles")
    sp.set_defaults(func=cmd_orch_profiles)

    # v3.3.0: Goal Continuation commands
    sp = orch_sub.add_parser("evaluate", help="Evaluate goal completion status")
    sp.add_argument("--results", required=True, help="JSON array of sub-results")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_orch_evaluate)

    sp = orch_sub.add_parser("continue", help="Check if continuation is warranted and re-orchestrate")
    sp.add_argument("--orchestration-id", required=True, help="Orchestration ID")
    sp.add_argument("task", help="Original or refined task description")
    sp.add_argument("--results", required=True, help="JSON array of previous sub-results")
    sp.add_argument("--context-size", type=int, default=0)
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_orch_continue)

    sp = orch_sub.add_parser("goal-status", help="Get goal continuation status")
    sp.add_argument("--orchestration-id", required=True, help="Orchestration ID")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_orch_goal_status)

    sp = orch_sub.add_parser("continuation-reset", help="Reset continuation state")
    sp.add_argument("--workspace", help="Workspace name")
    sp.set_defaults(func=cmd_orch_continuation_reset)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    from sb_local_runtime import setup
    setup(args)

    if not hasattr(args, 'func'):
        parser.print_help()
        sys.exit(1)

    # v3.15（2026-10-20）：让子命令可通过返回值控制退出码——drift 用它表达「存在漂移」。
    # 其余命令均返回 None，`or 0` 兜底为 0，行为与改动前完全一致。
    #
    # v3.16.1 (SB-03)：存储损坏必须以非零退出码失败，且不能被任何 catch-all
    # 吞掉。原版损坏后追加仍返回 0，调用方以为写入成功。
    try:
        sys.exit(args.func(args) or 0)
    except MemoryPolicyError as e:
        parser.error(str(e))
    except CorruptStoreError as e:
        print(f"✗ 存储损坏，已拒绝写入：{e.path}", file=sys.stderr)
        print(f"  原因：{e.reason}", file=sys.stderr)
        print("  请保留原文件，检查文件格式和读取权限，必要时从已验证的备份恢复。",
              file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
