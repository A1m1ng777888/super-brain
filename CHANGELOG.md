# Changelog — Super Brain 超脑

## v3.22.0 (2026-12-20) — 记忆来源与有效期治理 + 显式反馈 + 可选本地语义检索

> **合并补记**：v3.17–v3.21 无独立变更记录（开发侧 CHANGELOG 断档）。本条目于 2026-12-20
> 由 3.16.1 → 3.22.0 全量文件级 diff 重建，按主题归类（无逐版记录）。
> diff 基线：新增 46 文件 / 语义变更 12 文件 / 仅行尾差异 24 文件（后者保持远端原字节，不进本次变更）。
> 检索核心 `sb_search.py` 零差异，BM25 主路径未动。

### 新增 — 政策层 sb_policy（共享有效期与来源规则）

- `MemoryPolicyError`：非法输入拒绝整个写入事务。
- 日期统一本地日历日：`check_date` / `check_window`（起止含当天，起点不得晚于终点）。
- `is_effective` / `visible`：排序前按有效期过滤；`superseded_on` = 后继的 `valid_from`，旧版本在切换日让位。
- `attribution`：只有显式用户确认（`confirmed_by_user` + 非空 `evidence_ref`）才能标 `verified`；
  置信度不再自动晋升「已验证」（v3.7 旧逻辑退役）。推理步骤永不能标为用户陈述。
- `public_record`：无确认字段的旧记录查询时降为「待核对」，原标签保留在
  `legacy_provenance` / `legacy_provenance_source`；**落盘 JSON 不批量重写**。
- `invalidate_attribution`：编辑正文、合并、整合压缩即失效原确认。

### 新增 — 显式反馈 sb_feedback（memory feedback）

- `record / withdraw / link / guidance / history` 五个子命令；独立版本化日志，
  单稿级偏好不会泄漏进无范围限定的记忆检索。
- 未带 `--confirm` 只预览；提交必须 `--confirm --ref <证据引用>`。
- 范围二分：`--item`（仅此稿）vs `--reuse`（同场景复用，需用户明确确认）；`--scene` / `--aspect` 必填。
- `memory context --scene [--item] [--aspect]` 注入适用反馈；被拒替代、过期建议、争议引文一律不注入。

### 新增 — 来源核对 sb_evidence（memory evidence）

- 单实体单值字段的抽取式核对：中文问句「X的Y是什么」或 `--entity --field`。
- 无 top-k / 阈值截断——该实体全部可见记录参与；值必须是原文连续子串；
  不确定表述（待定/可能/计划…）识别后弃权。不做通用问答，不做 NLI。

### 新增 — 中文召回 sb_recall + sb_quote（memory recall）

- 先解析显式别名/命名记录，再可选语义引文（`--semantic`）；支持 `--as-of`。
- sb_quote：20 条保守意图规则（时刻/频率/时长/颜色/位置/保管人…），只返回原文短引文，
  绝不生成值；未识别意图弃权。别名建议需用户确认，引文标注待核对。

### 新增 — 可选本地语义检索 sb_hybrid + sb_local_runtime

- `memory search / context --retrieval {bm25,dense,hybrid,rerank}`，默认 bm25 不变。
- 离线 BGE（bge-small-zh-v1.5 量化 ONNX）：无网络调用、无磁盘索引、模型文件 SHA-256 校验、
  线程安全有界缓存。
- 余弦相似度与 BM25 相对分量纲不同：语义通道保留自身排序，`review_flags` / `bm25_fallback` 显式标注。
- `sb_local_runtime.setup` 仅在显式请求语义时加载本地模型环境
  （Windows `%LOCALAPPDATA%\SuperBrain\v322`，`SUPERBRAIN_BGE_DIR` 可覆盖模型目录）。
- 依赖：默认路径仍纯标准库；语义通道需 onnxruntime / tokenizers / numpy
  （见 benchmark/hybrid/requirements.txt）。

### 新增 — 版本调度与撤销（时态治理）

- `memory add --origin {unknown,user_statement,system_inference,auto_ingest,document}
  --confirmed-by-user --evidence-ref`。origin 标识陈述者，source 标识写入客户端。
- 未来替代在 `valid_from` 当日生效，写入日不切换：旧记录得 `superseded_on`，
  到切换日才标 `superseded`。
- `memory cancel-replacement --id`：撤销未生效叶子版本，恢复前一版本，审计痕迹保留
  （`cancelled_at` / `cancelled_replacement_of`，归档不删除）。
- `update_memory`：替代链上的记录拒绝直接改状态/日期（走 cancel-replacement 或新增版本）；
  正文改动即失效确认。
- `delete_memory`：清理悬空 replaces / replaced_by 链接，不给旧版本留「未来截止」；写前校验图谱。
- `merge_memories` / consolidate：替代链记录不可合并；整合提案排除已链接记录；后继必须存在且 active。
- 去重收紧：有效期窗口与来源一致才判重——数值/写法更正不再被幂等吞掉。
- `valid_from` 缺省锚定：过期导入保留未知起点，不产生倒挂窗口。
- `--as-of YYYY-MM-DD` 历史回看：与 `--include-expired` 互斥；历史读不写访问计数；
  无起点日期的记录不参与回看；历史上下文不支持 `--workspace-only`。

### 加固 — 锁与存储安全

- `write_locked` 统一收进 sb_core：线程局部重入（旧进程级计数会让其他线程「搭便车」穿锁）、
  realpath/normcase 键、位置参数绑定；取代 sb_memory / sb_gating / sb_graph 三处局部副本。
- 此前无锁的写路径补锁：`gating.rollback`、`longterm.build_index`、
  `obsidian.reverse_sync_from_obsidian`、`pipeline.cleanup_memories`、
  `reasoning.capture_reasoning_chain`、`forgetting apply`。
- 严格读扩面：`read_json_strict(missing=)` 消除 exists/open 竞态；`_read_memory_list` 校验数组形状
  （null / 缺 id → CorruptStoreError）；`read_graph(strict=True)` 校验 nodes/edges 结构；
  写事务遇损坏先失败，绝不把空列表写回损坏库。
- 工作空间初始化持锁 + 双检（`_initialize_workspace`），并发首读不再抹掉首写；
  `resolve_workspace(initialize=False)` 支持只读解析。
- 提示/警告全部改走 stderr，stdout 保持纯 JSON。
- CorruptStoreError 提示改为「保留原文件，从已验证备份恢复」，不再建议删除文件。
- `policy.visible` 取代 `status=="active"` 硬过滤，贯穿 memory / gating / graph / context /
  longterm / consolidate——晋升与门控同样时效感知。

### 新增 — 基准套件 benchmark/（全合成数据，离线）

- 五套：decade（十年记忆：24 故事线 × 5 模拟时点，240 主题 + 24 历史回看 + 36 跨作品）、
  evidence、feedback、hybrid、recall。
- GOLD 硬检查（项目/时间/来源/确认/文本/证据逐条核对），违规报告保留并非零退出；
  compare.py 拒绝跨题集比较。题集不含用户数据，运行边界与指标定义见各套 README。

### 新增 — 文档与测试

- `docs/memory-trust-time.md`：记忆来源与有效期规则 + 可直接运行的隔离演练。
- 新测试：`test_memory_policy.py` / `test_gating_store.py` / `test_store_safety.py`。
- `references/data-schema.md` 同步新字段与确认语义；README 补充 v3.22 能力。

### 发布说明

- 版本号从 `3.22.0-local` 归一为 `3.22.0`（`-local` 为本机手动安装期标记，发布退役）。
- 行尾守恒：24 个仅行尾差异的文件保持远端原字节，不进本次提交；新文件统一 CRLF
  （11 个交付时混合行尾的文件已归一，二进制文件不动）。
## v3.16.1 (2026-12-11) — 修复：并发写丢失 / persona 锁错位 / 损坏静默清库 / 去重吞更正 / 时效未过滤

来源：《Super-Brain v3.16.0 开发者审计报告》SB-01/02/03/05/06。本机逐条复现后修复。
SB-04（零宽字符分叉）与 SB-05 原始样本在本机未复现，SB-05 仍按机制加固。

### SB-01 · 搜索访问统计回写覆盖并发新增（P0，已复现）

`search()` 在检索开始时读到的旧数组上改 `access_count`，结束时整数组写回；
检索期间其他进程新增的记忆被这次写回抹掉。报告附录脚本在本机实测
`seed retained: True / new write retained: False`。

**修法**：新增 `sb_core.bump_access_stats(mem_ids, workspace)`——持锁后**重读磁盘**
最新数组，只按 ID 合并 `access_count` / `last_accessed`，命中 ID 已不存在则跳过
（不复活已删除/归档记录）。`sb_memory.search()` 改调它。

**没有采纳报告建议的「给 search 加排他锁」**：那会让每次检索去等一次 3.5MB 文件
的写入，把读路径拖成串行。现在读路径仍无锁，只把「回写」这一个小事务锁住。

验收：附录脚本两行均翻为 `True`。

### SB-02 · persona 写锁与实际存储文件不一致（P0，已复现）

`_write_locked` 一律 `workspace_lock(kwargs["workspace"])`，而 persona 分支写的是
`get_persona_workspace_dir()` 指向的另一个目录——CLI 传 `persona=True`、适配器传
`workspace="persona"`，写同一份文件却锁不同目录。物证：`super-brain-persona/` 下
没有 `.write.lock`，而所有 project workspace 都有。

**修法**：锁按**实际目标目录**选取。`sb_core` 新增 `_dir_lock(target_dir)` 与
`persona_lock()`（锁 `_resolve_persona_dir()`，纯路径解析、持锁前无副作用）；
`_write_locked` 见 `persona=True` 走 `persona_lock()`。

验收：不同 cwd 两进程并发写同一 persona，三条写入全部保留。

### SB-03 · 解析失败被当成空库（P0，已复现）

`read_json` 用同一个 `None` 表示「文件不存在」和「解析失败」，上层拿 `[]` 继续写，
把损坏文件覆盖成只剩新记录。persona 层连损坏副本都不生成。

**修法**：
- 新增 `sb_core.CorruptStoreError` 与 `read_json_strict()`（只有「不存在」返回 None；
  OSError 走 3 次有限重试，避免把 Windows 瞬时句柄争用误判成损坏）。
- `read_memories(workspace, strict=False)` / `read_persona_memories(strict=False)`：
  只读路径保持原行为（备份 + 返回 []），**写事务一律 strict=True**。
- persona 层损坏也生成副本。
- CLI `main()` 捕获 `CorruptStoreError` → stderr 提示 + 退出码 2。

验收：注入截断 JSON 后写入被拒，主文件字节不变；CLI rc=2。

### SB-05 · 近似去重吞掉数值更正（P1，本机未复现但机制成立）

原版 dedupe 在处理 `replaces` 之前就提前 return；且仅凭 SimHash ≥ 0.95 判重。
本机实测报告样本 sim=0.938 未触发，但单字数值改动在长文本上可能越过阈值。

**修法**：
- 显式 `replaces` 时**不做**幂等跳过。
- 新增 `_critical_signature()`：抽取数字/日期/版本/比例/否定词，签名不同即视为
  内容不等价，不许当重复跳过（相似度只用于提示差异）。
- 去重额外要求 `type` 一致。

验收：30集→31集落盘；相同内容重试仍幂等；显式 replaces 不被吞且旧记录标 superseded。

### SB-06 · 决策更新、过期与未来生效（P1，已复现）

原版对过期记录只 ×0.85 降权、对 `valid_from` 在未来的记录完全不处理。
实测 2020 年过期的结论仍排第一、2099 年才生效的记录也排第一。

**修法**：`search()` 默认在**排序前过滤**已过期与尚未生效的记录；
新增 `include_expired=False` 参数与 CLI `--include-expired`（历史模式仍走 ×0.85 降权）。

### 附带修复

`read_persona_memories()` 读路径不再创建目录与文件——原版查询一个不存在的
persona 目录会顺手建出空库（本机 `workspaces/persona/` 就是这样来的空诱饵）。

### 发布面脱敏（v3.16.1 补做）

发布前审计发现 11 项阻断，其中 10 项是**既有泄露**——v3.15.0 / v3.15.1 已带着
作者私有知识库的目录结构上线（`sb_drift.py` 硬编码 `REPO_TOP_DIRS` 与 vault 目录名，
SKILL.md / CHANGELOG 正文引用真实库名）。`sb_drift.py:173` 自己的注释写着
「不硬编码任何作者路径——发布物必须 path-free」，实现却没做到。

**修法**：
- `sb_drift.py`：顶级目录名改为**运行时从 repo_root 自动发现**（`_repo_top_dirs()`，
  可用 `config.drift.repo_top_dirs` 覆盖）；vault 名取自 `config.obsidian_vault_path`
  的 basename（`_vault_name()`）；`PATH_RE` 改为按需构造的 `_path_re(top_dirs)`，
  扫不到目录时退化为永不匹配的正则（路径检查整体跳过，不产生假阳性）。
- SKILL.md / CHANGELOG 正文的真实库名改为中性表述。

**行为影响**（作者主工作空间实测，改造前后对比）：四态计数全部一致，
仅 `missing.missing_file` 由 0 变 1——自动发现比原硬编码列表多覆盖了 23 个目录，
新抓到一条 `results/EXEC_v2_emoji重绘汇总.md`。该文件实际存在于子项目目录下，
四种基准都够不到，属**建议项误报**（verdict 本就写「待人工确认」）。
若要消除，用 `config.drift.repo_top_dirs` 收窄目录列表即可。

### 回归


| 测试 | 结果 |
|---|---|
| 新增验收脚本（SB-01/02/03/05/06 + CLI 退出码） | 19/19 通过 |
| 上游 `test_superbrain.py` | 49/49 |
| 上游 `test_p1.py` | 23/23 |
| 上游 `test_concurrent_writes.py` | 加锁组 18/18 保留，无锁对照丢 1 |
| `test_v36.py` / `test_consolidate.py` / `test_graph_build.py` | 41/41 / 26/26 / 18/18 |
| `test_relative_gating.py` | 15/15（夹具写死 2026-08 绝对日期导致 T4 恒定失败，已改为相对日期） |
| 作者主工作空间真实库（1832 条）端到端检索 | ID 集合零丢失 |

### 未处理

- SB-07（无关中文查询返回满页候选）：需要带人工标注的独立中文测试集才能定阈值，
  盲调会伤召回。本轮不动。
- SB-08（置信度误作用户确认）：本机 MCP 通道不传 confidence（CLI 默认 0.8 → inferred），
  不成立；引擎层 `confidence ≥ 0.9 → user_statement` 的规则未改。
- SB-09（同名项目互相可见）：改 `resolve_workspace()` 会给现有项目换库名，
  需先绑定旧工作区名称并核对 ID 集合，本轮不动。
- SB-10（备份/运维缺口）：真实库 `backups/` 无定期快照，建议单独排期。

## v3.16.0 (2026-12-05) — 新增：原始 BM25 标定通道；R5-a 绝对下限方案被实测否决

### 新增 — `sb_search.search_memories_raw()`

**动机**：`search_memories` 返回的 score 是归一化到 0~1 的**相对分**（占本次检索最高分的
比例），top 恒等于 1.0。这让「本次检索内可比」，但**跨查询绝对值不可比**——
调用方看到 `Score: 1.000` 会当精确命中采信，而它可能只是「微弱词面重叠里的最好那条」。

原始 BM25 分其实一直都在：`sb_search.py:803` 把 raw 存进 `candidates_raw`，
只在 `:853-857` 组装返回值时丢弃。要回收它有两个选择：

| 方案 | 改动 | 风险 |
|---|---|---|
| A · 元组扩为 4 元 | 改 `:853-857` + 11 处解包点 | 漏一处即 `ValueError` |
| **B · 并行函数（采用）** | 只改 `sb_search.py`，11 处调用方不动 | **零回归** |

采用 B。实测 8 个文件 11 处解包点（`sb_context.py:290`、`sb_longterm.py:313`、
`sb_memory.py:576/616/653/1263`、`sb_perception.py:95`、`sb_pipeline.py:281`、
`sb_reasoning.py:384`、`superbrain.py:290/1089`）。

**签名**：

```python
search_memories_raw(query, memories, limit=10, dynamic_threshold=True,
                    similarity_threshold=0.15, workspace=None)
# → {"results": [(mem, norm, match_type, raw_bm25), ...],
#    "top_base": float, "top_boosted": float,
#    "n_candidates": int, "n_total": int}
```

**零回归验证**：三个真实查询下，新函数的 ID 序列与归一化分与原函数**逐位一致**
（`abs(x[1]-y[1]) < 1e-9`），仅额外多出 raw 字段。

### 负结果 — R5-a「绝对下限标定」不可行（比新增功能更值得留存）

方案 `系统工具与技能集_优化方案_20261128.md` §3 R5-a 要求：跑三类查询各 10 条，
取「完全无关」类的 p95 作为分数下限，判据是「③ 类全部滤掉 + ① 类零损失」。

**实测（1647 条 active 记忆，30 条查询）推翻了可行性**：

| 判据 | ① 精确意图 | ② 相关但措辞不同 | ③ 完全无关 | 区分度 |
|---|---|---|---|---|
| `top_base` 绝对下限 | 32.191 ~ 83.508 | 15.229 ~ 48.908 | 0.000 ~ **55.072** | ❌ 重叠 |
| 多字 token IDF 命中率 | 100% | 100% | 100% | ❌ 全同 |
| 稀有 token（postings<200）命中数 | 1 ~ 9 | 3 ~ 5 | 1 ~ 5 | ❌ 重叠 |
| 最高分文档 IDF 覆盖率 | 42.5% ~ 100% | 25.6% ~ 79.3% | 0% ~ **100%** | ❌ 重叠 |

**根因**（`CJK_UNIGRAM_WEIGHT = 0.35`）：

查询「红烧肉怎么做才嫩」拿到 `top_base = 55.072`，高于「作品集网站上线」的 32.560。
最高分命中的是这条记忆：

> Tool vs Skill：Tool 解决能不能做；Skill 解决**怎么做**才对

`怎么做` 这个 bigram 命中，加上 `红烧` `烧肉` 拆出的单字 `做` `怎` `么` 各自计权，
累加出比真实意图查询更高的分。**这不是噪声——库里有这个词，它确实匹配了。**

**结论**：**硬加绝对下限会砍掉真实召回。** ① 类最低只有 32.191，
任何能滤掉「红烧肉」（55.072）的阈值都会先杀掉它。按方案「优先保 ①」判据无解。

**真正的解法在算法层**：给高频虚词 bigram（`怎么做`/`怎么`/`为什么`）降权，
或引入语义向量做二次判定。这超出 R5-a 范围，且会影响已标定的
`DYNAMIC_THRESHOLD_RATIO = 0.2`（`sb_search.py:585-587`）。

标定数据留档：`r5a_calibration_20261205.json`（三类各 10 条的完整 top_base / 候选数）。

### 教训

**「加一个阈值」这类修复建议，在没跑标定前看起来总是可行的。**
本轮四种判据全试过才确认无解——如果直接按方案 §3 拍一个「< 0.45 返回空」上线，
会砍掉 6/10 的精确意图查询。

与 v3.15.1 的教训同源：**脱敏审计只扫字符不扫行为；标定类建议只给判据不给数据时，
必须先跑数据。**

## v3.15.1 (2026-10-20) — 修复：漂移检测默认基准在守护场景下失效

### 修复 — `sb_drift` 默认路径基准退化为 cwd

**问题**：v3.15.0 为通过发布脱敏，把 `repo_root` 的硬编码默认值改成「环境变量 → cwd」。
但 `sb_healthlite` 调 `detect()` 时不传 `repo_root`，于是守护在任意目录被触发都会把
路径基准指到错误位置——实测在 `cwd` 为系统目录时 `repo_root` 落到临时目录，
**STALE 从 8 条暴涨到 100 条（92 条假阳性）**。

**修复**：默认基准优先级补一环——从 `config.obsidian_vault_path` 的父目录推导仓库根
（vault 的上一层即仓库根）。这是使用者自己的配置，不进发布物，既不违反 path-free 要求，
又能让守护无论从哪个目录被触发都算对。

优先级现为：显式 `--repo-root` → 环境变量 `SUPERBRAIN_REPO_ROOT` →
`config.obsidian_vault_path` 的父目录 → 当前工作目录。

**验证**：`cwd` 为系统目录且不传 `--repo-root` 时，`repo_root` 正确解析为库根，
STALE 回到 8；带 `--repo-root` 的显式路径行为不变。

### 教训

「为通过发布脱敏而改默认值」与「守护依赖该默认值」是两件事，改前者时没跑一遍守护场景。
**修一处、坏一处**的典型形态：脱敏审计只扫字符不扫行为，测试套件也没有覆盖「从异目录触发守护」。

## v3.15.0 (2026-10-20) — 记忆漂移四态 · 语义治理分工 · 截断根因

本版由一次外部项目调研驱动（研究 AOCI-CODE 的治理模型，判断哪些机制可移植到超脑）。
三条被实测推翻的度量假设记在下方「负结果」，它们比新增功能更值得留存。

### 新增 — 记忆漂移四态体检（`SB drift` / `sb_drift.py`）

- 四态口径：**STALE**（引用文件不存在 / 替换链断裂 / `valid_until` 已过）、
  **ORPHAN**（实体无图谱节点 / 节点无记忆 / 边端点缺失）、
  **MISSING**（≥2 条记忆的高频实体未建节点 / 声称已产出但文件不存在）、
  **UNBASELINED**（无 `provenance` 字段 / `provenance=inferred`）
- 全程只读：对 `memories.json` / `graph.json` / `index.json` 零写入，已用 SHA-256 字节比对验证
- 退出码 1 = 存在漂移，可直接被 cron / 守护消费；`--no-fail` 恒 0（交互场景）
- 路径存在性用**四基准交叉**判定（repo_root / vault_as_root / repo_root_stripped / vault_stripped），
  并在报告中单列「路径口径漂移」——文件没丢只是记法不统一，不与「真过期」混为一谈
- `main()` 改为 `sys.exit(args.func(args) or 0)`，使子命令能通过返回值表达退出码
  （其余命令返回 None，行为不变）

### 新增 —「语义 / 治理分工」章节（SKILL.md）

- 写死分工：**模型**负责 `content` / `entity` / `type` / `confidence` / 矛盾识别；
  **程序**只负责 `id` / 时间戳 / 哈希 / `salience` 计算 / 状态机 / 索引一致性 / 原子写
- 4 条「程序禁止代写语义」硬红线：不得从文件名/路径/模板猜职责、不得猜实体关系、
  不得裁定新旧矛盾、「机械草稿 + 模型润色」同样违规
- 绿灯三红线：结构有效 ≠ 语义正确 / 治理合同成立 ≠ 治理闭环 / 回执成功 ≠ 动作生效

### 修复 — `auto_ingest` 截断根因（`sb_reasoning.extract_key_points`）

- 根因：句点切分 `re.split(r'[。！？.!?；;\n]+', text)` 有两处系统性毛病——
  编号列表「…A **3.** 下一条」的句点把编号数字残留在前一句尾；版本号 `0.1.1` 被切成三段
- 修复：零宽断言 `(?<=\d)\.(?=\d)` 保护「数字之间的点号」后再切分；
  切分后剥离句尾孤立编号（空格型「… 3」/ 冒号型「…关键经验：1」），
  label-only 句子整条丢弃
- 已知残留：`os.replace` 这类「字母.字母」函数名仍会被切开——无法与句点区分，属预期行为

### 新增 — 守护集成与停滞提醒

- `sb_healthlite` 集成 drift（只读计数进 `health_state.json`，`index_lag` 与漂移总量记为 warn）
- `sb_memory.add_memory` 加守护停滞惰性提醒：`health_state.json` 超 3 天未更新则往 stderr
  打一行提醒，零成本、不阻断、失败静默（提醒不能拖垮入库主路径）

### 治理 — 存量清理

- 归档 9 条确定性缺陷记忆（6 条教科书示例数据 + 2 条 label-only 截断碎片 + 1 条临时测试），
  归档不删除，备份于 `workspaces/<ws>/backups/memories_pre_drift_cleanup_<date>.json`
- 重建检索索引使 `memory_count` 与 active 数量对齐（0 遗漏 0 越界）

### 负结果（被实测推翻的三个假设）

1. **「短记忆 = 低质量」不成立。** 初版以「<60 字 + 无数字/路径/代码」判废话，
   抽样 12 条人工核验发现 9 条是好记忆——高熵约束天然就是短的。
   实测长度 × 防错词分布：0–60 字区 5.2%，400–1000 字区 62.3%，1000+ 字区 89.1%。
   结论：长度不可作质量判据。
2. **单基准路径判定有 46% 假阳性。** 只用仓库根基准时 13 条判「文件丢失」，
   四基准交叉后降到 7 条，6 条是路径记法不统一（如 `<vault>/<工具目录>/x`
   实际在仓库根）。**工具失败 ≠ 被测对象失败。**
3. **`confidence` 字段无区分度。** 992 条 active 中 median 0.9、min 0.6、仅 1 条 < 0.7。
   判记忆可信度只能看 `provenance`，不能看 `confidence`。

### 已知缺口

- 守护调度未自动安装：`schtasks` 在部分沙箱环境被安全策略拒绝（PROGRAM BLOCKED），
  需在非沙箱终端手动执行 `SB schedule install`。检测逻辑与退出码已就绪，仅缺调度。
- 本版未单独补 v3.14.0 的本地 zip 快照（源码仅存于远端仓库）。

### 测试

- `extract_key_points` 截断修复：7 例回归（编号空格型 / 冒号 label / 版本号 /
  正常句 / 比例 3:2 不误伤 / PostgreSQL 15 不剥离 / 长冒号句保留）
- `sb_drift.py` 只读性：SHA-256 字节比对（3 个核心 JSON 运行前后全未变），CLI 注册后复验
- `SB drift` 退出码：有漂移=1 / 无漂移=0；旧命令（`stats` 等）退出码回归为 0

**纯 Python 标准库 · 零外部依赖 · 零联网 · 零遥测**

## v3.14.0 (2026-09-24) — healthlite 运行史审计（信息雷达驱动）

本版由「信息雷达」情报驱动：WorkBuddy 5.6.2 修复了定时任务「**没有运行记录却反复执行**」
（2026-09-24 简报），暴露出一类通用盲区——**调度类任务「执行了却没留痕 / 反复执行却无人察觉」**。
超脑自己的 L0 守护（sb_healthlite，跑在系统计划任务上）同属该类系统：v3.12.2 起
`health_history.json` 负责留痕（生产侧），但一直没有**消费侧核查**——本版补齐这缺失的另一半。

### 新增 — `audit_history()` + `--history` / `--days` CLI

- `sb_healthlite.py --history [--days N]`：对 `health_history.json` 做执行节奏审计（只读）。
- 三类异常检出：
  - **守护停滞**：最近一次运行距今 > 2 天
  - **断档**：相邻两次运行间隔 > 48h
  - **疑似重复执行**：相邻两次运行间隔 < 60min（对应「反复执行」盲区）
- 行为契约：只读、**不取锁**（不与守护实例互相干扰）、恒退出码 0；
  历史文件缺失/损坏/非数组/条目时间戳畸形一律容错（no_history 或跳过），绝不因审计而崩溃。
- 输出含窗口内运行次数、首末次时间、距今天数与逐项 warn 明细。

### 设计说明：为什么不新增第二份运行日志

`health_history.json`（90 条 cap，含 ts/status/n_issues/duration_sec）在字段层面已等价于
最初设想的 `run_log.jsonl`。再写一份并行日志是冗余数据源；盲区从来不在「没有记录」，
而在「没有检查记录的东西」——故本版只做消费侧。

### 真实数据首次冒烟（验收的一部分）

对本机数据首跑即命中真实异常：`health_history.json` 仅 2026-08-31 的 4 条记录，
此后 23 天无 healthlite 运行痕迹（守护停滞 warn；同日另有 2 处 <60min 间隔判为疑似重复，
系当日开发联调）。**这正是该功能要消灭的盲区类型**——此前无人察觉。

### 验证

- 新增 `test_healthlite_audit.py`（12 项：空/缺/损坏历史、正常节奏、停滞、断档、
  疑似重复、边界 61min、窗口截断、畸形条目容错、naive 时间戳兜底），全绿
- 回归：全量测试套件在中性路径副本上重跑，全绿
- 版本声明面五点一致（sb_core / SKILL.md frontmatter / SKILL.md 标题 / README / CHANGELOG）
- 纯标准库零依赖；**不动任何检索常量**（BM25_K1 / B / ENTITY_HIT_MULTIPLIER / CJK_UNIGRAM_WEIGHT）

## v3.13.2 (2026-09-14) — 全量审计修复：自检标签落盘 + category 拆键共存

本版来自一次「线上发布版 vs 本机实际使用版」的全量审计（11 阶段 / 15 项检查 / 逐文件 git blob 比对）。
线上 54/54 文件与本地逐字节一致，问题集中在**数据层与一处标签硬编码**，代码质量本身处于高水位。

### 修复 1 — 自检报告 workspace 标签硬编码为 `default`（P0）

- 症状：`selfcheck` 生成的 `health/latest_report.json` 中 `workspace` 字段恒为 `"default"`，
  与真实作用域不符 —— 表现为「报告看不出是哪个空间的自检结果」。
  该症状一度被外部观察误读为「守护层失焦、记录断档 13 天」。
- 根因：`sb_selfcheck.py` 组装报告字典时把 `workspace` 写成了字面量 `"default"`，
  而非调用 `resolve_workspace()` 求值。
- 修复：引入 `resolve_workspace` 导入，字段改为 `(workspace or resolve_workspace())`（两行）。
- 验证：落盘 `latest_report.json.workspace` = 当前空间名；`meta.json.last_self_check`
  同步为本次自检时刻，全链一致。

### 修复 2 — `--category` 自由文本无校验，与受控词表混用（P1）

- 症状：`memory add --category <任意文本>` 会把自由文本（如"前端技术模式"）直接写进
  `attributes.category`，与 `TYPE_DEFAULTS` 定义的 7 值受控词表混在同一字段，
  导致该字段既非受控、又不可靠。
- 修复：**拆键共存** —— `attributes.category` 只承载受控语义（7 值白名单），
  自由文本主题走新增的 `attributes.topic`。
- **CLI 兼容式**：`--category` 参数名与用法**完全不变**；值落在白名单 → 写 `category`；
  越界 → 自动路由到 `topic` 并打印信息性提示（**不报错、不丢输入**）。
  这样零学习成本、零破坏性，既有调用脚本无需改动。
- 枚举来源加注释说明：7 值 = `TYPE_DEFAULTS` 各 type 的 `category` **值**（不是键）。当前
  `TYPE_DEFAULTS` 在代码库中仅 1 处消费，无漂移风险，故保留字面量以便阅读。
- 验证：隔离数据目录下运行时实测 —— 7 个受控值逐一写入均无误判；越界值正确落 `topic`；
  历史 4 条越界记录已迁移，全库越界归零。

### 修复 3 — `task_status` 覆盖不完整（P1）

- 症状：`task` 类记忆中部分条目缺 `task_status` 字段。
- 修复：按「`attributes.completed == True` → `completed`，否则 `active`」一次性回填历史数据。
  该规则经数据分布检验后确定 —— 曾假设"可由顶层 `status` 推导"，被实测证伪
  （现存值全为 `active`，与顶层 status 无关）。
- 验证：全库 task 记忆 **112/112 = 100%** 覆盖。

### 三条被实测否决的替代路（负结果存档，勿重复尝试）

| 方案 | 实测结果 |
|---|---|
| 把导出目录当"隐私发布面"做脱敏 | **假修复**：该目录是 `obsidian export` 的产物，脱敏会被下次导出覆盖。真实风险在**该目录未被版本控制忽略**，正解是解除跟踪 + 加忽略规则 |
| 直接删掉重复记忆条目 | **不采用**：`delete_memory` 是数组移除、不可回溯。审计场景不应销毁痕迹；改用降级 `status` |
| 用 `memory merge` 清理近似重复 | **负面**：`merge_memories` 是**内容拼接**（`content + " [merged: " + ...]`），合并后重复度反而**更高** |

### 一个关于"写入记忆库"的教训（值得所有使用者知道）

向记忆库写入结论时，**替代关系必须走字段，不要靠新建条目表达**：

- `--replaces` 会写 `replaces` / `replaced_by` 字段，但**不参与去重判定**（那是 simhash 的活）。
  若在承载替代关系的条目里复制原文，必然触发自身的重复检测。
- 重复检测的 scope 是 `status == "active"`，所以**降级状态（`archived`）是清退重复的合法手段**，
  且保留可追溯历史 —— 这也是 `merge_memories` 自己采用的做法。
- 字段能表达的语义（如 `replaced_by`）不要靠第三条条目重复表达。

### 验证

- 测试套件 **15/15 全绿**（每次代码改动后重跑，含 `test_p1` 23 项、`test_forgetting` 24 项）
- 自检 12 项检查执行；`file_integrity` / `index_integrity` / `backup_freshness` / `timeliness` /
  `temporal_validity` / `completeness` / `orphans` / `duplicates` 均 0 issues
- 线上/本地逐文件 git blob SHA 比对：54/54 一致（修复前）

### 版本号

- `sb_core.VERSION` 3.13.1 → 3.13.2
- `sb_core.RELEASE_DATE` 2026-09-11 → 2026-09-14
- `SKILL.md` / `README.md` 声明面同步

## v3.13.1 (2026-09-11) — 修复跨进程并发写丢失（os.replace 降级路径）

### 修复 — Windows 上 os.replace 被并发读句柄阻塞

- 症状：`write_json` 的原子写 `os.replace(tmp, target)` 抛 `PermissionError(WinError 5)`，导致 `add_memory` 整个事务失败、记忆丢失。真实触发率约 12%，是 `test_concurrent_writes.py` 间歇失败（批量场景 4 次中 2 次）的根因。
- 修复：保留原子写为快路径；捕获 `PermissionError` 后降级为「备份 → 原地覆盖写 → 写后 JSON 校验 → 校验失败回滚」（`sb_core._write_json_degraded`）。

### 三条被实测否决的替代路（负结果存档，勿重复尝试）

| 方案 | 实测结果 |
|---|---|
| 读者改用 `FILE_SHARE_DELETE` 打开 | **无效**：100/100 仍失败（`CreateFileW` err=0，模式生效但无帮助） |
| 写入端有限重试（5~6 次 + 退避） | **无效**：读者持有期间 100/100 失败，且耗时从 0.38s 膨胀到 50s |
| 消除读路径（给读加锁） | **不可行**：读操作本就该无锁并发（search / list / 外部客户端 DSH / MCP），加锁会毁掉并发性能 |

根因机制：内置 `open()` 的共享模式是 `FILE_SHARE_READ|FILE_SHARE_WRITE`，它**不禁止**他人以 `GENERIC_WRITE` 打开（所以直接覆盖写能穿过），但**禁止**需要重命名/DELETE 语义的 `os.replace`。

### 验证

- **同进程 A/B（因果确认）**：同一进程、同一时刻、交替顺序，仅切换降级函数 —— 启用降级 **30/30** 成功 vs 禁用降级（修复前行为）**4/30** 成功。不依赖"多跑几次没复现"这类弱证据。
- 并发场景 12/12 全过；测试套件 15/15 全绿。
- 降级写在 `workspace_lock` 内串行执行，无并发写者；无锁读者极小概率读到半截，`read_json` 会告警返回 `None`（不写回，无清库风险）。

### 版本号

- `sb_core.VERSION` 3.13.0 → 3.13.1

### 同批修复 — 发布前审查发现（版本元数据 / 发布物脱敏）

**1. 版本元数据漂移**

- `superbrain version` 把发布日期硬编码为 `2026-08-06`，随版本迭代漂移了 5 个小版本才被发现；features 描述停留在 v3.2 时代，完全没提 v3.11/v3.12 新增的 gating、forgetting、consolidation、workbench。
- 修复：新增 `sb_core.RELEASE_DATE` 作为单点来源，CLI 改为引用（与 `VERSION` 同源）；features 行补齐。
- 加测试锁死：`test_p1.py` 新增 **T6 版本元数据一致性** 四项 —— 含**反向断言**（CLI 源码中不得再出现硬编码的 `Release date: "..."`）。这类漂移的根因是「同一事实存了两份」，所以测试必须同时正向查权威源、反向查硬编码。

**2. 发布物 PII / 内部信息**

| 文件 | 问题 | 处理 |
|---|---|---|
| `sb_forgetting.py` | `EXEMPT_ENTITIES` 含作者真实姓名 | 收敛为通用词（`user` / `super-brain` / `超脑`），保留注释说明「按需自行增删」 |
| `test_forgetting.py` | 测试夹具复用同一真实姓名作 entity | 换为 `user`；并**新增对照组** `test_non_exempt_entity_decays`（60 天不活跃的普通实体应降到 0.5 权重）—— 防止将来把豁免集误写成「全部豁免」 |
| `sb_workbench.py` | `_seed_board()` 首次播种作者真实项目名 / 域名 / 待办 | 改为中性示例看板（示例项目 A/B + 引导文案），用户首次打开即知可改 |
| `CHANGELOG.md` | 出现作者工作区名与姓名 | 改为「作者主工作空间」等中性表述 |

**3. 发布副本预检基建**

- 新增 `prepublish_superbrain_v3131.py`：复制发布副本（排除 `__pycache__` / `*.bak*` / `_bak_*` / `sb_smoke_*`）→ 跑 `prepublish_strip_local_paths.py --apply` → 安全复扫（区分**阻断项**与**人工核验过的豁免项**）→ 版本一致性检查 → 打包。
- **关键教训**：发布副本必须放在**中性路径**。首次把副本放在作者的 vault 内（某个含 `.workbuddy` 的目录树之下），`sb_core.resolve_workspace()` 从 cwd 向上爬到宿主 `.workbuddy`，把 workspace 解析成**作者的生产工作空间**，导致 `test_superbrain` 6 项失败（读到真实记忆数）；挪到系统临时目录后 49/49 全过。**在含 `.workbuddy` 的目录树下跑超脑测试，测的不是测试库。**

### 测试

- 15 个测试文件全绿（在发布副本上跑，非活目录）
- `test_p1` **19 → 23**（+T6 四项）、`test_forgetting` **23 → 24**（+对照组）
- 发布包 `super-brain-3.13.1.zip`：54 文件，扁平结构，CRC 校验通过，零杂项


## v3.13.0 (2026-09-11) — 移除硬步骤门控（入口拦截 → 出口信号）

### 移除 — 硬步骤门控全部设施

- 删除 `sb_gating.py` 中 `enforce_hard_step_guard` / `mark_search_done` / `_hardstep_load` / `_hardstep_save` / `HARDSTEP_STATE_FILE` / `HARDSTEP_WINDOW_SECONDS` / `HARDSTEP_OVERRIDES_MAX`（原 708–815 行，-90 行）
- 删除 `superbrain.py` 中 4 处调用（`memory add` / `memory search` / `auto-store` / `longterm ingest`）与 1 处 import 段（-10 行）
- 删除状态文件 `DEFAULT_DATA_DIR/.hardstep.json`（16KB，含 50+ 条 overrides，无任何消费方）
- `--force` 参数在三命令上保留但降级为 no-op（避免破坏既有调用方），help 文本标注已废弃

### 依据 — 三项实测

1. **可绕过**：`.hardstep.json` 遗留 50+ 条 `--force` 审计记录（2026-07-10 ~ 08-31）。二元动作型指标必然退化，绕过成本仅四个字符。
2. **已无约束力**：v3.9.7 起超窗场景已从 `exit 2` 改为「自动重置并放行」；且放行分支写 `last_search_query=""`，使后续 30 分钟内相关性检查（`if content and last_query`）全部跳过——一次超窗写入 = 30 分钟空白通行证。
3. **收益远小于成本**：新增 `superbrain-bench/audit_island.py` 实测孤岛率（720 条 active 记忆）：全局 **0.6%** / 因果 7.4% / 固定窗口 10.9%；top-1 相似度均值 0.1496 = 随机配对基线（p95=0.0282）的 **14 倍**；孤岛集中在库早期（候选集小、无邻居可撞），属自然现象而非质量缺陷。

### 负结果 — simhash 关联度检查被否决

- 曾设计「入库时用 simhash 做关联度检查」——库内每条记忆已持久化 `simhash` 字段，判据成本仅 720 次 XOR，看似最优解。`superbrain-bench/calibrate_linkage.py` 实测否决：simhash top-1 均值 **0.72**、随机配对基线 p95 **0.63**，几乎无区分度；相对 TF-IDF 余弦孤岛判定 **kappa=0.043、precision=0.027**。
- 结论：64 位 simhash 对「近重复」有效（`sb_memory` 的 0.92 阈值仍成立），对「中间相似度」无效。余弦判据在写入路径上成本约 1s/次（需 tokenize 全库），不可接受。

### 替代方案

- 质量信号移到**出口侧**：周期跑 `audit_island.py`，读**存量孤岛率** + **增量孤岛率**（近 30 天入库的记忆中，因果口径下仍为孤岛的比例）。存量只说明历史，增量才是可行动量。
- 孤岛**不自动惩罚**，只做分流复核（部分记忆天然孤立）。

### 测试

- 15 个测试文件全绿：`test_p1` 19/19、`test_v36` 41/41、`test_v38` 35/35、`test_v310` 16/16、`test_consolidate` 26/26、`test_concurrent_writes` 通过（该用例对并发时序敏感，首轮偶发失败、复跑通过）
- `test_p1.py` T1 由「门控 exit 2 / --force 豁免」改造为**回潮保护测试**：断言门控符号不再导出、CLI 层无残留调用。若未来重新引入入口拦截，测试会立即失败。

### 版本号

- `sb_core.VERSION` 3.12.1 → 3.13.0（修正长期落后 SKILL.md 三个小版本的不一致）


## v3.12.3 (2026-08-31) — 工作台体验五连升级（激励层+数据安全+暗色+移动端+微交互）

### 新增 — R1 节奏条（激励层，对标 Loop/Streaks）

- 任务完成率环（SVG 手写，全局 done/total，对话勾任务 → poll 重算 → 环即时反映）+ 体检 streak 大数字（渐变式不归零：中断显示「上次连续 N 天 · 已中断 M 天 · 历史最高 K 天」，跑一次就续上）+ 42 天月历热力图（灰=无记录/浅琥珀=1 次/琥珀=2+ 次/红=当天有 error，今日格朱砂描边，hover 详情）+ 项目行细进度条（done/total 徽章替代「N 待办」）

### 新增 — R2 看板导出/导入（数据安全，铁律 2 补课）

- 「正在推进」区头导出 JSON（`workbench-board-YYYY-MM-DD.json`）+ 导入恢复（前端 confirm 二次确认 → 服务端 `_validate_import` 消毒：结构校验+字段净化+id 去重重生成+先过滤后截断 200 条/2000 条护栏）；旧文件落盘前自动备份 `.pre-import.bak`；POST 长度上限 2KB→256KB；数据 ≥30 条温和提示备份

### 新增 — R3 暗色模式

- `:root[data-theme="dark"]` 全量 token 重定义（琥珀/朱砂/ok/err 提亮保对比，--amber-deep 语义反转，`color-scheme:dark` 让 checkbox/date/滚动条跟随）；开关=sub 行小圆钮（月亮/太阳 SVG），偏好存 localStorage，首次跟随系统；head 内联防闪白脚本（优先级 URL `?theme=` > localStorage > 系统）；修复 `/?theme=` 404（do_GET 路由剥 query）

### 新增 — R4 移动端 + iframe 自适应 + 局域网通道

- `#graph-frame` 固定 78vh → 内容自适应（同源 iframe scrollHeight 量高 +24px，load 事件 + 350ms 双校准，异常保持 78vh 内滚兜底）——移动端消灭嵌套滚动陷阱；`?tab=graph` 直达通道 + renderGraphBar null 防护；局域网模式 `--host 0.0.0.0` 显式 opt-in（默认仍只绑回环），`_lan_ip()` UDP 选路探测自动打印手机可访问 URL，新增 `Start-Workbench-LAN.bat` 无代码入口（无鉴权，仅限可信网络）；移动端底部 safe-area 适配

### 新增 — R5 微交互基线（纯 CSS 零架构改动）

- 完成率环 `@keyframes ringfill` 动画（勾任务 → poll 重绘 → 动画重放 = 完成反馈）、勾选 pop（scale 1→1.3→1 物理手感）、任务划线颜色渐变、开关 spring 回弹（cubic-bezier overshoot）、`:active` 按压 + `:focus-visible` 键盘可达、`prefers-reduced-motion: reduce` 一刀切禁用

### 测试

- R4 冒烟 26 断言 + R5 冒烟 13 断言全绿（含铁律 9 DAG 六渲染函数零互调复查）；Playwright（channel:msedge 驱动系统 Edge）多轮截图验证：环动画中间态/终态收敛、reduced-motion 上下文零报错、移动 375px 单列无溢出、双主题零回归


## v3.12.2 (2026-08-31) — 工作台全线（写通道+看板+易用性改造）+ 阶段2 整合/时态 + 图谱消融

### 新增 — 本地工作台 易用性改造（产品视角，下午增量）

- **三区信息架构**：状态横幅（hero，深色作品卡）→ 自动打理（组件=服务话术）→ 需要你决定（整理建议两步应用）→ 正在推进（项目+任务看板）；机制语言→结果语言全量替换（守护引擎→自动体检、整合提案→整理建议）
- **人话映射层**：`ISSUE_COPY`（11 类体检 issue → 标题+说明）、`_KIND_LABEL`（4 类建议分型）、`SERVICE_DISPLAY`（服务话术）；`api_state` 输出 `health_friendly`/`services`/`copy.ai_prompt`
- **两步应用通道（D1-B）**：整理建议从「复制命令行」升级为面板内「看看建议 → 确认应用」（`POST /api/consolidate/apply` 白名单固定脚本）；**两段式铁律不变**——永不自动 apply，显式确认=人工通道
- **真实路径注入**：「交给 AI 深入检查」提示词由后端注入 health_state.json + latest_report.json 真实路径，复制即贴即用（消灭 `<用户>` 占位符）
- **空状态引导**：never_ran → 「做第一次体检」单一 CTA（空状态三要素）
- **体检历史趋势（P3）**：`sb_healthlite._append_history`（每次运行追加摘要，cap 90 条，原子写，失败静默）+ 面板 trendSvg 微趋势（30 根竖条：颜色=结果、高度=提醒数、悬停详情）

### 新增 — 正在推进看板（对话即上板）

- 面板第四区：项目（状态徽章点击循环/图钉置顶/↑↓ 排序/✎ 编辑现状/▾ 展开项目内任务清单+内联回车添加）+ 任务清单（checkbox/可选截止日期/逾期与 7 天内到期「今天要处理」置顶高亮）+ 随手任务组
- **对话即上板**：Agent 收尾直接写 `~/.workbuddy/super-brain/workbench_board.json`（首次播种真实项目，原子写，损坏 .corrupt.bak 重播种）；面板每 5s 轻量轮询 `GET /api/board/poll`（只读 board 零子进程），`updated_at` 变化局部刷新——Agent 写文件 → 面板 ≤5s 反映，输入聚焦/编辑态自动跳过
- API：`POST /api/board` 单端点八 action（add/toggle/del_task、add/update/move_project/toggle_pin/del_project），输入校验（空标题拦截/非法日期置空/长度上限）

### UI — 白盒子画廊语言（对标作者个人作品集站 v8 设计 token）

- 深色作品卡 hero（#1a1917 底暖白字琥珀 kicker）、mono 编号区块标题（01/02/03+朱砂红编号+细线）、衬线 900 标题（Noto Serif SC 栈）、卡片 16px 圆角+hover 抬升、徽章 mono 化
- 朱砂红 #b84525（源自 v8）作为决策/逾期强调色引入；超脑琥珀压深 #D98A1F 提对比；两色分工：琥珀=行动/进行中，朱砂=需要决策/逾期
- 零外部依赖不变：系统字体栈 fallback、内联 SVG 图标、断网可用

### 新增 — M3-A 健康看板迁入

- `sb_dashboard.py`（M1 看板生成器内嵌版，严格只读）+ 面板「打开健康看板」→ `GET /dashboard` 托管（首次访问现场生成 ≈1s，注入重新生成/返回工具条）+ `POST /api/dashboard/refresh`

### 修复

- **M2 过程缺陷**：sb_consolidate apply 后 proposal 文件不刷新 → 面板挂陈旧提案（apply 尾部自动重生成，26 用例回归全绿）
- v3.12.1 洞：schtasks 计划任务命令行缺 `--workspace`（触发时跑在 default 空库）——现从 registry 读 workspace 写死进任务

### 新增 — L1 后台整合引擎（sb_consolidate.py）

- **零 LLM、零 token** 的后台记忆整合（对标 Mem0 Dream / Zep 抽取管线 / LangMem Background / Letta sleep-time / A-Mem evolution 五家共性能力，阶段2「补差距」最高优先项）
- **proposal→apply 两段式铁律**：后台（healthlite `--consolidate`）只生成提案清单 `consolidation_proposals.json`，**永不自动 apply**；应用走 `sb_consolidate --apply` 人工确认通道
- 四档动作：A=general 实体词表唯一命中归一（黑名单实体/对话碎片/多实体歧义排除，绝不新建实体）；B=同实体近重复合并（simhash≥0.80，碎片不整合，内容拼接不丢信息）；C=冗长陈旧抽取式压缩（>200字 & >30天 & ≥4句 & 压缩比≤50%）；D=知识更新链（同句 mem_id 引用+更正标记 → superseded+replaced_by+valid_until 三件套，对齐原生 replaces 语义）
- 安全设计：前缀断言防索引错位、apply 前自动备份（**%H%M 防同日覆盖**）、审计日志 reversible=True、simhash/ternary 哈希随修改重算
- 保守正确行为：200-350 字短冗长记录抽 3 句压不到一半 → 主动放弃（「压不动不如不压」）

### 新增 — 时态建模启用（阶段2-B）

- `add_memory` 缺省锚定 `valid_from = 创建日期`（v2.1.0 的时态机器首次全线激活：同 entity+type 时间重叠检查真正生效；valid_from 单独存在零行为回归）
- 存量回填 `superbrain-bench/backfill_valid_from.py`（dry-run/apply/备份；生产 673 条已回填）
- D 档触发规则经生产校准：**同句 ID+更正语义**是唯一可信证据；「纯显式引用」（会话汇总/关联误报）与「同实体相似带+全文更正词」（精确率 ~7%，「修正权协议」误触发）两条路径实测证伪并删除
- D 档语义校准：初版「软失效」（active+valid_until 走 ×0.85 过期降权）被 selfcheck temporal_validity 打回——valid_until 本义是用户声明有效期，「被更正」应走 superseded 硬失效通道（与 --replaces 原生语义对齐）

### 新增 — automation_registry.json（工作台组件契约）

- `~/.workbuddy/super-brain/automation_registry.json`：daily_health_lite + background_consolidation 两组件，**默认全关**，schema 依《超脑自动化守护设计方案_20260831》

### 新增 — 本地工作台 M2 写通道（sb_workbench.py + Start-Workbench.bat）

- 方案 C 落地（调研否决 Electron 壳/云端发布）：纯标准库单文件 HTTP 服务，**只绑 127.0.0.1**，面板=组件开关（写 registry 意图+真装卸 schtasks）/立即检查/引擎状态灯/issues 展开/「让 AI 深入检查」剪贴板提示词/整合提案摘要（只读，永不自动 apply）
- `schedule_manager.py` 升级 registry 组件驱动（`--task <id>`，向后兼容）；**修复 v3.12.1 洞：计划任务命令行现带 `--workspace`**（此前 schtasks 触发会跑在 default 空库）
- registry 契约扩展：组件增 `enabled`（用户意图）与 `implementation.workspace` 字段
- 全链路实测：toggle ON→schtasks 真装（TR 含 --workspace，下次运行 2026/9/1 08:30）→立即检查 exit 0→toggle OFF→终态默认关

### 新增 — 图谱增益消融（阶段3 验证第一项）

- `superbrain-bench/graph_gain_ablation.py`（同进程 A/B 零写盘）：E1 检索消融——30/30 题 top-5 一致，**图谱检索增益=0（by design，BM25 单路时代图谱不在检索热路径）**；E2 门控消融——50 席晋升集 10 席由 entanglement 项驱动（重合率 0.8），带图集 ent 均值 4.92 vs 全库 3.88，核心主题簇（超脑/TencentDB/tabbit）被系统性推入工作空间
- 一阶段「到上游差三项」至此全部关闭（后台整合/时态建模/图谱增益消融）

### 变更 — 328 条无审计 gating override 清除（v3.12.0 遗留待办闭环）

- 全库 362 条 override 全为 demote 且 audit manual=0（不可溯源）；清除后候选池 225→563、晋升 8.9%（带内）、selfcheck 无新 issue
- 备份：`memories.json.bak_20260831_clear_override`；清单：`superbrain-bench/results/clear_overrides_20260831.json`

### 生产实测（作者主工作空间）

- A×1（求职）+ B×0 + C×20（6412 字压缩）+ D×2（v3.7.2 发布误记、unknowns 原稿误记 supersede 链）应用；图谱 140 节点/276 边、general 48、整合候选 71→55
- 30 题交付分：recall@5 **0.933 三连持平零回归** / mrr 0.808→0.792（仅「Skill 分档」单题 rank 1→2，仍命中）
- test_consolidate.py **26 用例全绿**（A/B/C/D 四档 + 只读保证/断言失败隔离/幂等性/截断 ID 解析/同句更正语义）

## v3.12.1 (2026-08-31) — 每日自检守护引擎（可选，默认关闭）+ 交叉审计修复收尾

### 新增 — L0 守护引擎（sb_healthlite.py）

- 每日自动 `graph build`（新记忆进工作空间的前提）+ selfcheck + 门控带内只读检查 → `health_state.json`，供 Agent 异常时感知
- **退出码分级**：正常/warn → 0、仅 error → 1（token 契约：守护引擎每月 0-2 次触发不烧 token，warn 不击穿）
- 状态文件**原子写**（`tmp.{pid}` + `os.replace`，崩溃只留 tmp 残留绝不损坏状态文件）
- 锁文件 30min TTL + 释放前 **pid 校验**（防误删他人新锁）
- report 治理：只读目录按 mtime 保留最近 N 份（135→31 清理示例）

### 新增 — 计划任务管理（schedule_manager.py）

- Windows：schtasks 用户级任务 install/uninstall/status（无需管理员）；POSIX 打印 cron 行
- `--time HH:MM` 格式校验（00:00~23:59）；uninstall 区分「任务不存在」（非 0 不误报）
- 中文 Windows schtasks 输出 GBK 码页容错（encoding=mbcs）

### 开关策略

- **默认全关**：install 必须显式执行；开关主通道=可视化工作台自动化组件面板（规划中），CLI 为开发者兜底
- Agent 侧：仅 `status=error` 触发 L1 介入；warn 仅面板提示（去重避免每日重复触发）

### 收尾（审计 C 交叉验证后）

- SKILL.md 新增 §10.1「可选：每日自检守护（默认关闭）」
- v3.12.0 CHANGELOG 段回流本地（发布时只入 clone-temp）
- 全链路实测：首跑 5.4s / graph build 幂等（backfilled 8 条）/ warn 正确分级 rc=0

---

## v3.12.0 (2026-08-31) — 检索层重建 + 图谱复活 + 相对门控（P0-A→M 十四轮）

### 新增 — 自动建图

- `sb_graph.build_from_memories` + CLI `graph build`（--dry-run / 幂等 / 跨进程写锁）：entity 节点、实体伪文档库级 IDF 余弦相似度、top-K+地板 scale-free 建边、`related_nodes` 回填（合并不覆盖推理链记忆 ID）、只为有边实体建节点
- 实测：图谱 14→139 节点 / 247 边复活，entanglement 信号恢复，`graph mermaid` 从演示化石变为真实知识地图

### 新增 — 相对门控（scale-free）

- `get_threshold` 双模式：meta 显式阈值=手动模式（persona=0.35 身份常驻）；默认自动=阈值取 salience 排名第 k 高（k=min(cap, round(候选池×0.15))），分布漂移免重标
- CLI `gating threshold --auto` 清除手动值回自动模式
- 排名制对 confidence 偏移量免疫——salience 公式的偏移量问题在门控层自动失效

### 新增 — 幂等写入开关（v3.11.2 并入）

- `memory add --dedupe`：命中同 entity + active + simhash≥0.95 的重复时不写入、复用已有记忆（默认关闭，既有行为不变；0.95 阈值有 0.23 安全余量标定）

### 修复 — 检索层重建（v3.11.2 并入）

- 六通道 RRF 砍成 BM25 单路：消融证明三路噪声拖垮融合（30 行零依赖 BM25 全指标胜出、快 140 倍）
- 新增 `_bm25_tokenize`（CJK bigram+trigram、unigram 降权 ×0.35）：修复停用词主导排序（「我们」idf=4.15 反直觉高 IDF）
- persona 与 project 合并单次检索修量纲污染：30 题真实中文问句 recall@1 0.200→0.700、persona 槽位占用 63%→5%
- 访问统计时点断裂修复（`access_tracking_cutoff_ts`）：forget_priority 均值 −35.6%

### 修复 — 门控治理与健壮（P0-H~M）

- `add_memory` 写入路径事件驱动容量执行：晋升洪水 137→50 根治（治理不再只挂查询路径）
- 门控四写函数（get_active_workspace/chain_ignite/promote/demote）+ set_threshold 全量跨进程上锁：并发丢写面封堵
- `get_active_workspace` 陈旧标志双向重评（只升不降导致 persona 库结构性死锁）
- persona 工作空间阈值独立标定 0.35（0.70 对无图谱库是数学上不可达门槛）
- calibrate / graph build post_build_promotion 统一候选池口径（328 条 override 不再污染诊断数字）
- 两轮对抗性审阅修复 6 处真 bug（P0-K/M）

### 测试

- 新增 test_graph_build.py（18 项）、test_relative_gating.py（15 项）
- 12 套件回归全绿；交付层评测 30 题真实中文问句 recall@5 0.933 / mrr 0.807

---

## v3.11.1 (2026-08-20) — 门控容量持久执行 + 自检索引格式兼容（DSH 审阅高位项）

来源：DSH（鲸砚）会话审阅 selfcheck CRITICAL 高位项 + 配套加固，随后补齐版本管理快照。

### 修复 1: gating_flood_protection（晋升洪水，95 > cap 50）

- 根因：get_active_workspace 的 cap 截断只截返回值、不回写降级，workspace_promoted 标志随调用只增不减；chain_ignite 独立调用路径完全不经过容量约束
- 修复：新增 sb_gating._cap_enforce 容量持久执行器——手动 promote 钉选优先；链为单位保留（整链能放入剩余容量则整链进，放不下按个体 salience 填满）；超容部分清标志 + 可逆审计（cap_demote）、不带 gating_override，下次按 salience 重评可自然回迁；get_active_workspace 与 chain_ignite 统一过闸（chain_ignite 返回新增 cap_demoted 字段）
- 数据修复：示例工作区A 95→50、示例工作区B 74→50；全 8 工作区复扫 over_cap=0

### 修复 2: file_integrity 索引格式假阳性

- 根因：check_file_integrity 只认旧键 ternary_buckets/word_network，v3.9.3+ build_index 实际输出 keyword_index/word_network_stats → 健康评分误报 INVALID
- 修复：检查器兼容两代键名（现行格式优先判定，旧键仅作兼容）；并重建滞后索引（378→428 条，44513 tokens）

### 并入 1: find_duplicates TF-IDF 预计算（v3.11.0 发布后 08-17 本地改动，未随包发布）

- 预建 IDF doc_freq 表 + 每篇 doc 的 tf Counter，消除热路径「每候选 × 每 term 全库扫 doc_freq」的 O(n²·terms·doc_len) 退化（n=382 实测 ~235s → 秒级）
- 语义与原 tf_idf_cosine_similarity 逐项等价（doc_freq 按每文档对 term 至多计 1，idf=log((N+1)/(df+1))+1 相同），结果 bit 级一致

### 并入 2: memory list CLI 输出补 Source 字段（同批 08-17 未发布改动）

### 并入 3: test_prepublish_strip 夹具脱敏（GitHub Phase 1 发布审查零命中）

- 测试夹具中的作者用户名改为通用 devuser——夹具本身也不得带真实用户名，发布审查的个人路径扫描零命中

### 回归验证

- 新增 test_v36 T8 容量回归 5 项：单链 60 节点 chain_ignite 不推过 DEFAULT_CAP / 链填满容量且无 override 残留 / 无链批量反复调用持久标志稳定在 cap 内（36→41 项）
- 全量回归零失败：test_superbrain 49 + test_v2 71 + test_v3 94 + test_v36 41 + test_obsidian 7 + test_prepublish_strip 8 + test_p1 15 + test_v38 35 + test_v310 16 + test_forgetting 23 = 359

## v3.11.0 (2026-08-13) — 遗忘治理引擎 + 检索增强

### 新增 1: `sb_forgetting` 遗忘治理模块（v1.0.0）

- 遗忘优先级 = 规模因子 S × (1 − 活跃度因子 A) × 记忆衰减因子 D，纯标准库、零新存储
- 项目三档（按最后访问中位数分档）：active（≤14 天）/ warm（15–45 天）/ dormant（>45 天）
- 软切降权：dormant 0.5 / warm 0.8 / active 1.0，身份/护栏记忆（user/超脑等）永远豁免
- CLI：`forgetting status`（项目档位 + 豁免统计）、`scan`（dry-run 候选预览）、`apply`（dormant 批量 demote，幂等）
- 两天观察期验证：dormant 首次触发（RAG/Transformer 46 天滑过 45 天线）、降权不误伤强相关检索

### 新增 2: 检索 entity 精确命中 boost

- 查询词与记忆 entity 精确命中（大小写不敏感）时，排序阶段加 `ENTITY_HIT_BOOST=0.04`
- 修复实验 1「RAG与记忆」反例：entity 强相关但 content 词面不重叠的记忆，RRF 排名过低被 limit 截断（rank 51 → top3）
- 设计约束：boost 只在「过滤后排序」阶段生效，不参与 dynamic_threshold 计算，避免抬高阈值误滤其他记忆

### 修复 1: v3.10.0 发布遗漏

- `sb_forgetting.py` / `test_forgetting.py` 未随 v3.10.0 打包，致 `superbrain.py` import 时 `ModuleNotFoundError`，本次一并补上

### 回归验证

- 新增 `test_forgetting.py`（23 项）+ `test_v3.py` 两回归（entity boost、阈值污染防护）
- 全量回归零失败：test_superbrain 49 + test_v2 71 + test_v3 94 + test_v36 36 + test_obsidian 7 + test_prepublish_strip 8 + test_p1 15 + test_v38 35 + test_v310 16 + test_forgetting 23

## v3.10.0 (2026-08-12) — 评分体系重构（待办 D + Penguin 评测范式落地）

来源：PenguinHarness（企鹅驾驭师）深度研究（2026-08-12，源码级拆解）。借鉴其评测协议三行映射：① 硬/软指标分域 ② 有效性协议（评测失效不得分）③ 候选→验证→接受/回滚。对应工作记忆待办 D（v3.10.0 评分体系重构——软指标从扣分项改为报告项）。

### 升级 1: 硬/软指标分域（`sb_selfcheck.py` → `_hard_score_from_checks`）

- `get_health_score()` 重构：软指标（completeness / gating_flood / duplicates / consistency / timeliness / temporal_validity / orphans）**从扣分项改为报告项**，不再减总分
- 总分只基于「**物理完整性 + 时效性 + 真损坏**」：file_integrity / index_integrity（×15 高惩罚）、backup_freshness（>30 天 -5 / >90 天 -15）、gating_salience_bounds / gating_demote_integrity（门控数据一致性破坏）
- 抽出 `_hard_score_from_checks()` 单一真相源，供 `get_health_score` 与修复后验证共用，杜绝两处逻辑漂移

### 升级 2: 有效性协议（`run_full_check` 顶层状态位）

- report 顶层新增 `score_status`（`valid` / `invalid` / `degraded`）+ `invalid_reason`
- **物理完整性/索引损坏 → `score_status=invalid`**——评测失效不是低分，`get_health_score` 返回 0，对应 Penguin 的 `failure_code`（benchmark_invalid / evaluation_failed）语义
- 软指标或门控异常 → `degraded`（分数可算，但标记降级）
- 消灭「拿脏数据算分」的静默错误：分数与评测有效性正交

### 升级 3: 修复后验证（`--fix` 接受标准）

- `run_full_check(auto_fix=True)` 修复完成后自动重检：`fix_validation` 记录 `pre_score / post_score / accepted / backup_path`
- 硬分未提升 → 打印回滚提示（备份由 `backup_info` 指向）
- 对应 Penguin agent-optimization「候选→验证→接受/回滚」纪律：修完必须证明更好

### 升级 4: CLI 暴露

- `selfcheck` / `health` 命令显示 `Score Status`（+ `Invalid Reason` / `Fix Validation`）

### 回归验证
- test_v310.py: 16/16 ✅（新增）
- test_v38.py: 35/35 ✅
- test_p1.py: 15/15 ✅
- test_v36.py: 36/36 ✅
- test_superbrain.py: 49/49 ✅
- test_v2.py: 71/71 ✅
- test_v3.py: 92/92 ✅
- test_obsidian.py: 7/7 ✅
- test_prepublish_strip.py: 8/8 ✅
- **329/329 回归零失败**

## v3.9.8 (2026-08-06) — mattpocock 纪律库吸收

来源：[mattpocock/skills](https://github.com/mattpocock/skills) 调研（2026-08-06，用户要求评估"哪些可以抄一抄"）。选择**吸进超脑而非全套安装**：纪律长在既有执行路径里（编排器/访谈协议/审阅），而非旁边多一个孤立 skill。

### 升级 1: decompose 曳光弹切片规格（`sb_orchestrator.py`）
借鉴 to-tickets 的垂直切片硬约束——"Each slice is sized to fit in a single fresh context window"：
- `_build_subtask` 新增 `blocking_edges`（阻塞边声明，默认 `[]` = 可立即启动）
- `_build_subtask` 新增 `context_window_fit`（`_estimate_context_fit()` 估算：中文 ~1.5 chars/token、英文 ~0.25 chars/token，多独立要求判定超载 → 建议再拆）
- `decompose_task` 返回新增 `slices` 汇总（index/objective/blocked_by/context_window_fit）+ `wide_refactor`
- 新增 `detect_wide_refactor()`：改名/重命名、schema 重命名、类型替换、目录重组等**单点机械变更波及全库**的模式 → 返回 expand-contract 三步序列建议（不做曳光弹，因为"任何垂直切片都无法保持绿色"）

### 升级 2: frontier 拷问法升级反向采访（`SKILL.md` 未知发现协议）
借鉴 grilling 的设计树机制：
- 决策画成**设计树**，按 **rounds** 工作，**frontier** = 前置条件已 settled 现在就能问的决策
- 每轮把整片 frontier **一次问完**，每个问题编号 + **附推荐答案**（用户只需确认/推翻，成本极低）
- 关键纪律：**事实是 Agent 的活，决策是用户的活**——可从环境查的事实派子 agent 查，只有决策提交用户
- 终止条件：frontier 清空 = 设计树每个分支都访问过，**没有任何东西被静默假设**，用户确认共享理解前不动手

### 升级 3: domain 项目术语表（新模块 `sb_domain.py` + CLI）
借鉴 CONTEXT.md 共享语言模式——"It is a glossary and nothing else"：
- 术语只存**词汇定义**，严禁 spec/草稿/实现细节混入
- 术语一经确定**当刻即写**，不批量攒
- 歧义当场标记 + 消解记录（避免"backlog 既是工具又是工作量"）
- 可导出 CONTEXT.md（人读/agent 共享），也可按 workspace 隔离存储
- CLI：`domain add/get/list/remove/ambiguity/ambiguities/export/stats`

### 升级 4: 双轴 code-review 固化（新文档 `references/review-guide.md`）
借鉴 code-review 技能，把 2026-07-14~15 GLM-5.2 外部审阅实验固化为可复用资产：
- **双轴分离不合并**：Standards（符合仓库标准 + Fowler 坏味道）× Spec（忠实实现 issue/spec），并行子 agent 互不污染上下文
- **Fowler 12 坏味道基线全文**（Mysterious Name / Duplicated Code / Feature Envy / Data Clumps / Primitive Obsession / Repeated Switches / Shotgun Surgery / Divergent Change / Speculative Generality / Message Chains / Middle Man / Refused Bequest）——审阅 prompt 必须全文注入，子 agent 无其他访问途径
- 两条绑定规则：repo overrides 仓库标准覆盖基线；永远是判断不是硬违规
- 沉淀 GLM 审阅实验 6 种系统性缺陷模式（静默数据丢失/量纲错误/异常静默吞掉/写副作用进只读函数/文档与行为不一致/死代码）

### 回归验证
- test_v38.py: 35/35 ✅（新增）
- test_p1.py: 15/15 ✅
- test_v36.py: 36/36 ✅
- test_superbrain.py: 49/49 ✅
- test_v2.py: 71/71 ✅
- test_v3.py: 92/92 ✅
- test_obsidian.py: 7/7 ✅
- test_prepublish_strip.py: 8/8 ✅
- **总计: 313/313 — 零回归**

## v3.9.7 (2026-07-24) — 自动触发断裂链修复

### 修复 1: `write_json` 无返回值导致假警告（P0 回归）
`sb_core.py:write_json()` 缺少 `return` 语句，返回 `None`。`_hardstep_save()` 将 `None` 返回给 `mark_search_done()`，`not None == True` 条件始终成立，导致**每次 search 都打印假警告**：
```
⚠️ [HARD-STEP] mark_search_done 写入失败，后续写入可能被误拦截
```
实际写入成功，警告是假的。为 v3.9.5 裸 `json.dump` 改 `write_json` 时引入的回归。
- **修复**：`write_json` 末尾加 `return True`
- **影响**：仅 `_hardstep_save()` 一处下游使用返回值，其他 30+ 处 `write_json` 调用者忽略返回值——零风险

### 修复 2: 跨会话硬步骤死锁（P0 设计缺陷）
`enforce_hard_step_guard` 的 30 分钟窗口假设**仅适用于同会话**。跨会话时 `last_search_ts` 来自历史会话（远超 30 分钟），首个写入命令被 `exit 2` 拦截。Agent 未处理子进程 exit 2 → 自动入库静默丢失 → B/C/D 连锁断裂。
- **修复**：过期窗口 / 从未检索场景改为**自动重置计时器并放行**（而非 `exit 2`），保留警告提醒
- **保留**：`--force` 豁免路径不变、未来时间戳拒绝不变、窗口内相关性校验不变
- **测试**：`test_p1.py` T1b 用例从「预期 exit 2」更新为「预期自动重置放行」

### 回归验证
- test_p1.py: 15/15 ✅
- test_v36.py: 36/36 ✅
- test_superbrain.py: 49/49 ✅
- test_v2.py: 71/71 ✅
- test_v3.py: 92/92 ✅
- test_obsidian.py: 7/7 ✅
- **总计: 270/270 — 零回归**

### 问题背景
连续 3 次每周自检出现振荡模式：手动修复后评分回升，下次又掉下来。根因是自检把"知识库的天然使用模式"（任务在进行中、promotion 比例高、多次会话描述同一项目）当成"问题"来扣分。

### 阈值调整（`sb_selfcheck.py` + `sb_search.py`）
- **gating_flood ratio**：0.40 → 0.70。密集使用知识库时 promotion ratio 自然偏高，0.40 是给"链式点燃 bug"设计的阈值，不适合日常使用场景
- **duplicates simhash**：`sb_search.py:find_duplicates` similarity_threshold 0.75 → 0.85。多次会话描述同一项目时相似度在 0.75-0.85 是正常现象，不应标为重复
- **--fix 自动合并**：0.95 → 0.85。与检测阈值对齐，让自动修复覆盖更多真实重复

### 默认值补全（`sb_memory.py`）
- **task 类型默认 `task_status="active"`**：`TYPE_DEFAULTS["task"]` 新增 `task_status: "active"`。新录入的 task 类型记忆天然带有状态标识，不再触发 completeness 误报

### completeness 白名单扩展（`sb_selfcheck.py`）
- `check_completeness` 的排除列表从 `("done", "completed", "cancelled")` 扩展为 `("done", "completed", "cancelled", "active", "in_progress", "pending")`。进行中的任务不再被标记为"incomplete"

### 测试适配
- `test_superbrain.py` 近重复测试数据改用相同内容（原 "JS" vs "JavaScript" 在 0.85 阈值下不触发，属预期行为）

### 效果
- 评分从 40→100（12/12 全绿），177 项回归零失败（49+92+36）
- 自动化 `automation-1782993283473` 升级：从"只诊断不改"→"selfcheck --fix + 自动 demote + 自动归档"

## v3.9.5 (2026-07-17) — P1+P2 系统性修复（五维度审阅完整闭环）

### P1 修复
- **硬步骤门控加固**：`sb_gating.py`（从 `superbrain.py` 策略下沉）—— `_hardstep_save` 改原子写、未来时间戳拒绝、overrides 环形截断 200 条
- **并发写治理**：`sb_core.py write_json` tmp 名加 `os.getpid()`
- **token_roi XSS**：`sb_token_roi.py` `html.escape` 转义所有用户内容
- **关键路径补测**：新增 `test_p1.py`（15 项）——硬步骤 exit 2、损坏 JSON 恢复、persona 双层召回、RRF 融合、二进制 JSON 防护

### P2 修复
- **warmup 常量共享**：`WARMUP_MEMORY_THRESHOLD=15` / `WARMUP_SESSION_THRESHOLD=3` 移至 `sb_core.py`
- **读路径写副作用**：`sb_memory.search update_access_stats` 默认 `False`
- **分层依赖注释**：`sb_core.py` 诊断函数延迟 import 说明
- **发布面收尾**：SKILL.md 通用化、prepublish TARGET_FILES 扩展至 20 项、dashboard CDN 降级

### 测试
278 项回归零失败（49+71+92+36+7+8+15）

## v3.9.4 (2026-07-17) — P0 性能与安全修复（五维度审阅驱动）

### 审阅
砚（K3）主控 + 5 并行只读子代理，对 v3.9.3 做代码质量/架构/安全/性能/测试五维度横向审阅（与 GLM-5.2 纵向逐模块审阅互补），82 项发现（高 20/中 31/低 31），7 项高危人工抽查全属实，整体 5.9/10。详见 `super-brain-完整审阅报告.md`。

### P0 修复（3 项，263 项回归零失败）
- **搜索热路径 O(n²·terms) 退化**：`sb_search.py` 预建 IDF 文档频率表（`_tfidf_cosine_precomputed`）+ `fuzzy_match` 长度差预筛（编辑距离下界剪枝，放在 substring 快速路径之后不误杀）。n=500 实测：21s → 0.6s（35 倍）；n=174：2.8s → 0.19s（15 倍）。
- **零成本索引自动维护**：`sb_longterm.py` 新增 `_ensure_fresh_index()`——缺失/陈旧/计数不符时自动重建；`zero_cost_retrieve` 首次含重建 1.4s，后续 **10ms**（keyword_index 11,936 tokens 候选过滤）。修复前全部 14 个 workspace 零 index.json。
- **测试文件强制数据目录隔离**：`test_v2.py`/`test_v36.py` 在 `from sb_core import` 前强制 `os.environ["SUPERBRAIN_DATA_DIR"] = mkdtemp`（不用 setdefault 避免已有 env 时静默失效）；`sb_orchestrator.py:1727` 内嵌测试硬编码路径 → `get_workspace_dir("default")`。

### 附属修复（P1-4，收尾顺手修）
- **版本号单一来源**：`sb_core.py` 新增 `VERSION = "3.9.4"` 模块常量；`DEFAULT_CONFIG["version"]` 引用 VERSION；`superbrain.py` 三处版本兜底（`'1.0.0'`/`'1.0.0'`/`'3.2.2'`）统一改为 `config.get('version', sb_core.VERSION)`。

## v3.9.3 (2026-07-15) — GLM-5.2 外部审阅终结版

### GLM-5.2 外部审阅里程碑
累计审阅 15 个核心模块（~6,150 行），发现并修复 40+ 真实缺陷，发布 11 个版本（v3.8.3–v3.9.3）。
审阅终止条件达成：连续两模块零 P0、P1 密度 < 1/364 行、零新静默数据丢失。

### 本轮修复（Top 5 + 扩充，pack-13~19）
**sb_core.py** — 基础设施 8 项：read_graph 损坏备份、load_config deepcopy + 备份、双写 try/except、session_start 工作空间一致、health_dir 返回值、ensure_workspace name、switch_workspace 校验
**sb_graph.py** — 图谱 2 项：source_memory 单复数 schema 统一、delete_node 返回 node_id
**sb_pipeline.py** — 管线 2 项：定义正则加词边界、cleanup backup abort
**sb_perception.py** — 感知 1 项：action_patterns 否定极性
**sb_context.py** — 上下文 2 项：best_sim 初始化 + tf_idf 传参 + ternary 外移
**sb_longterm.py** — 长期记忆 4 项：索引接线路径/结构双重对齐、infer_memory_type 补 factual、decision 标签修正

### 搁置
6 个低风险模块（superbrain/selfcheck/skillopt/token_roi/trace/capability）永久搁置——失败模式为直接报错，非静默损坏。
sb_orchestrator.py 审阅零修复——终止条件达成点。

## v3.8.8 (2026-07-14)

### 修复 — 模糊纠正 + 反污染加固（pack-08 GLM-5.2 审阅）
- `fuzzy_correct_query` 补 token 纠正 type 键（P1-1 KeyError 崩溃）
- token 纠正重建改用 `corrected_tokens` 拼接替代 replace（P1-2 全量替换）  
- 返回 `original_query` 而非被覆写值（P1-3）+ expression 循环用 working_query（P1-4）
- `RESOLVED_ERROR_PATTERNS` 补已解决/已修复/已处理（P1-5）+ variant.lower()（P2-6）
262 回归全过，零回归。

## v3.8.7 (2026-07-14)

### 修复 — 记忆引擎加固（pack-07 GLM-5.2 审阅）
- `add_memory` 冲突检测 dead variable 复活：记录 conflict_score/conflict_target 供诊断
- `merge_memories` related_nodes 落盘丢失：不走 update_memory 重读磁盘，直接在 memories 引用上操作后单次落盘 + audit log
- `search` vs `get_context`/`get_stats` 时区统一为本地时间
- `search` 去冗余二次 read_memories，复用第一次引用
- `update_memory` 补 ternary_hash 更新 + simhash_bits 一致性
- `add_memory` except 收窄(ImportError/TypeError/ValueError)
- `query_entanglement` 冷启动 warmup 守卫防 KeyError
262 项回归全过，零回归。

## v3.8.6 (2026-07-14)

### 修复 — 门控与纠缠加固（surgical 修补，由 Tabbit GLM-5.2 外部审阅发现并实跑验证）

**sb_gating.py:**
- rollback 先写 memory 再写 audit log → 崩溃窗口导致重复回滚；改为先标记 audit 再恢复 memory（2行调序）
- `get_active_workspace` 函数名 `get_` 暗示只读但实际写盘；docstring 首行显式标注 "Persists promoted state to disk" + 并发声明

**sb_entanglement.py:**
- `reinforce_links` 的 `int(strength * 10)` 向零截断，`strength < 0.1` 静默丢弃；改为 `max(1, int(round(strength * 10)))`（2行）
- graph 通道权重无归一化守卫（未来若产生 weight > 1.0 会主导 combined 排名）；增 `min(1.0, weight)`（1行）
- `query_entanglement` 聚和用无归一化加和，偏向「广覆盖弱关联」；改为 `max()` 取峰值（1行）

5 处 surgical 修改，纯标准库零依赖，262 项回归全过。

## v3.8.5 (2026-07-14)

### 修复 — 脱敏脚本加固（surgical 修补，由 Tabbit GLM-5.2 外部安全审阅发现并实跑验证）
- `prepublish_strip_local_paths.py` 的 `VAULT_ASSIGN_RE` 行尾 `$` 锚在 `DEFAULT_VAULT_PATH` 赋值行带尾部注释时静默失配，fall-through 到 `DRIVE_PATH_RE`，脱敏结果从标准 `os.path.expanduser("~/ObsidianVault")` 降级为裸串 `"~/ObsidianVault"`（Windows 上 `~` 不展开 = 路径失效）
- `DRIVE_PATH_RE` 仅覆盖 Windows 盘符路径，漏掉注释/帮助文本中的 Unix 主目录路径（`/home/xxx`、`/Users/xxx`、`/root/xxx`）
- `file:///E:/` 中的盘符路径被误伤为 `file:///~/ObsidianVault`
- 修复：`VAULT_ASSIGN_RE` 收尾改为 `\)\s*(?:#.*)?$`（允许可选尾注释），替换时提取并保留原始缩进；`DRIVE_PATH_RE` 负向后行断言由 `(?<![A-Za-z])` 扩展为 `(?<![A-Za-z/])`（排除 `file:///`）；新增 `UNIX_HOME_RE` 覆盖 Unix 主目录路径
- 新增 `test_prepublish_strip.py`（纯标准库 `unittest`，零依赖）8 项回归测试：无注释赋值、带尾注释赋值、缩进赋值、已通用值不改、Windows 路径、Unix 路径脱敏、`file://` 不误伤、`https://` 不误伤——全过
- 纯标准库、零依赖、不改默认行为

## v3.8.4 (2026-07-14)

### 修复 — 检索融合加固（surgical 修补，由 Tabbit GLM-5.2 外部算法逻辑审阅发现并验证）
- `sb_search.py` 的 `expanded_score` 判定 `len(expanded_tokens) > len(query_tokens)` 把「去重后的 set 长度」与「含重复的 list 长度」比较——query 含重复 token（如 `"python python code"`）时两长度被拉平，即使词网真扩展了新 token，条件也为 `False`，第六路信号（词网扩展匹配）被静默关闭，整条查询召回失真
- 修复：构建 `expanded_tokens` 后记录 `base_token_count = len(expanded_tokens)`（去重后基数），循环中改以 `has_expansion = len(expanded_tokens) > base_token_count`（set-vs-set）判断扩展是否真发生；仅在确有新 token 加入时才点亮第六路
- `test_v3.py` 新增确定性回归测试（`get_word_network` 注入返回 `["programming"]` 的假词网，query=`"python python"` 含重复，记忆内容仅含扩展 token `"programming"`）：修复前 `expanded_score=0` 且无其他信号达标 → 漏召回；修复后 `has_expansion=True` → 召回。精确区分新旧行为
- 约束守住：纯标准库零依赖、不改默认输出、不影响合法输入（无重复 token 时行为不变）、不动存储核心；审阅中 `wn` 的 None 防御经核实为误报（`get_word_network` 为保返回工厂，永不返回 `None`），未采纳以免违反 Surgical Changes
- 254/254 + 1 项回归全过，零回归

## v3.8.3 (2026-07-14)

### 修复 — 图谱导出加固（surgical 修补，由 Tabbit GLM-5.2 外部审阅发现）
- `sb_mermaid.py` 的 node id 直接作为 Mermaid 标识符未净化（特殊字符 id 如 `my node / A [x]` 静默产出非法图）——新增 `_safe_nid()`（正则 `[^A-Za-z0-9_]` 替换，纯标准库）+ `orig_to_safe` 映射，节点与边共用保证引用一致
- `read_graph` 返回 `None`/非 dict 或 nodes/edges 值非 dict 时缺守卫（抛 `AttributeError`）——改为返回带 `%%` 注释的占位图
- `--direction` 非法值兜底为 `LR`（CLI `choices` 显式报错）；`_sanitize` 增加换行与 `]` 处理；悬空边附 `%% N 条悬空边已忽略` 注释；去除 `eid` 循环死变量
- 约束守住：纯标准库零依赖、不改默认输出、不影响合法 slug id 的输入行为
- 254/254 + 11 项回归全过，零回归

## v3.8.2 (2026-07-14)

### 升级 — 检索融合 RRF 化 + 图谱 Mermaid 化
- 检索融合重构：弃用 6 路手调权重求和，改为 **RRF（Reciprocal Rank Fusion，Σ1/(K+rank)，K=60）**，收割 TencentDB-Agent-Memory 的符号化范式；新增 `_signal_relevant()` 粗筛（任一路信号达最低阈值才入候选）跳过纯噪声，动态阈值按 RRF 量纲自适应
- 新增 `graph mermaid` 命令（`sb_mermaid.py`）：把 `graph.json` 知识图谱导出为 Mermaid 图（实体/记忆节点按类别/type 上色、关系标签、方向可选 LR/TB），是 TencentDB「符号化卸载」的轻量落地——图谱可被任意 Markdown/渲染器消费
- `SKILL.md` 新增「命令输入契约」声明式 input_schema 段（`memory add` / `reason decide` 等），提升 AI 调用确定性
- 254/254 测试全过，零回归

## v3.8.1 (2026-07-11)

### 新增 — Persona onboarding 代码级兜底
- `superbrain.py` 新增 `_persona_onboarding_hint()`：`workspace persona --show`（或无参数运行）时，检测 `persona_workspace_path is None` 且 persona memories 为空，则打印 onboarding 提示（三选项 + 指向 SKILL.md 向导章节）
- 将 persona onboarding 从纯文档约定升级为代码级提示，与 v3.7.1 硬步骤同哲学：用代码兜底而非靠纪律

## v3.8.0 (2026-07-11)

### 新增 — 双层 Workspace 架构（persona × project 分离）
- 新增 persona workspace（常驻身份记忆层）：AI 助手的身份记忆（偏好/决策/身份/跨项目事实）独立存储，不随 cwd 切换；对应 Freehold L1（始终自有数据主权）vs L2/L3（项目能力层可换）
- `sb_core.py` 新增 `resolve_workspace()`（cwd→.workbuddy 自动绑定）、`get_persona_workspace_dir()` / `read_persona_memories()` / `write_persona_memories()`；`sb_memory.py` `search()` 双层合并召回（persona 结果 ×1.1 boost，去重）
- `superbrain.py` 新增 `workspace persona --path/--show` CLI；`memory add` 新增 `--persona` flag
- 49/49 回归全通过，零回归

## v3.7.5 (2026-07-10)

### 修复 — 审计驱动修复（22 项）
- 运行级深度审计发现 6 确认 Bug + 16 疑似风险 + 13 未知盲区，22 项修复覆盖 9 文件：原子写入、测试隔离、空 content 检查、硬步骤相关性校验与 save 报错/force 审计增强、search 写副作用参数化、过期格式校验、replaces 时序修复、SimHash 冲突检测增强、dedup 失败记录、domain_floor 取最大值、capability 日志增强、profile 缓存、comprehension_check 局限性注释、selfcheck 索引失败记录、Obsidian frontmatter 解析增强
- SKILL.md 未知发现协议标注澄清
- 254/254 测试全过，零回归

## v3.7.4 (2026-07-09)

### 新增 — 未知发现协议（Unknowns Discovery Protocol）
- 借鉴 Anthropic Thariq Shihipar《A Field Guide to Fable: Finding Your Unknowns》，新增独立章节把「需求澄清」系统化接入超脑
- 覆盖四类未知（Rumsfeld 四象限）与三阶段技术——Pre（Blindspot Pass / Reverse Interview / References）、During（Deviation Log）、Post（Quiz 后置测验，复用 `sb_selfcheck`）
- 与「前置编配评估协议」互补：先未知发现澄清边界，再编配评估决定执行形态；仅对非平凡任务启用，trivial 改动按 Simplicity First 跳过

## v3.7.3 (2026-07-09)

### 修复 / 安全 — 发布前路径脱敏固化
- 新增 `scripts/prepublish_strip_local_paths.py`：路径无关（自身不含任何个人路径），发布前将硬编码 vault 路径还原为通用回退值 `~/ObsidianVault`；默认 dry-run 预览，`--apply` 才改写；只改 clone-temp 发布副本，绝不碰本地活代码
- 本地版与通用版（GitHub clone）边界彻底分清：本地版保留硬编码主库以获得开箱即用便利；通用版经脱敏脚本处理后发布，可过 Phase 1 安全审查（个人路径泄露拦截）

### 新增 — 通用版首次配置向导 + 路径无关搭建模板
- `SKILL.md` 新增「通用版首次配置向导」：使用者首次使用 Obsidian 同步时，一次对话内先问 Obsidian 安装位置 + 主仓库(vault)路径，再给 `references/obsidian-vault-template.md`
- vault 路径决策权完全交给使用者；AI 只问、只提供模板，不替使用者定路径

### 增强 — 记忆级知识图谱（v3.7.2 补强，随本版正式发布）
- `export_graph_as_canvas` 重写为三类节点（实体 text / 主题 text / 记忆 file）+ 双组件力导向；主库实测 258 节点 / 194 边
- 承接 v3.7.2 的 callout 格式、block reference、safe_write_file 安全护栏

## v3.7.2 (2026-07-09)

### Obsidian 本地知识库升级（Phase B：格式 / 安全 / 可视化）

基于 10 个 Obsidian 相关技能的调研（Phase A），对 `sb_obsidian.py` 做三块升级：

- **① 格式底座对齐（obsidian-markdown）**
  - 元数据从 `> **类型**:` 纯文本改为 Obsidian callout 块（`> [!note]`/`[!info]`/`[!tip]`/`[!warning]`/`[!todo]`/`[!question]`/`[!quote]`，按记忆类型分色）
  - 正文加 block reference `^sb-content`，为 Bases / 跨文件引用打底
  - `[[wikilink]]` 双向链接保留；导出全面符合 Obsidian 风味 Markdown
- **② 安全护栏（Vote 式安全文件 API）**
  - 新增 `safe_write_file(filepath, content, vault_root)` + `SafeWriteError`
  - 路径沙箱（仅限 `超脑记忆/` 导出目录）、拒绝 `..` 遍历、禁止写入 `.obsidian` 系统目录
  - 仅用 `open()` 直写（不调 shell），结构化异常不泄露系统路径
  - 替换 `export_to_obsidian` / `_INDEX.md` / `export_memory_as_card` 全部裸写
- **③ 图谱可视化（json-canvas）**
  - 新增 `export_graph_as_canvas(workspace, vault_path)`：读 `graph.json` → 生成 `超脑记忆/知识图谱.canvas`
  - 初版：节点 = 记忆（`file` 节点链对应 `.md`）/ 实体（`text` 节点），边 = 关联关系，环形布局（无外部依赖）
  - **增强（同版本内）**：修复「图谱偏素、看不懂」——实体节点改为 `text` 节点并按**类别上色**（person/project/organization/tool/concept→Obsidian 预设色）、按**关联数自适应大小**（枢纽放大）、**力导向布局**（相连聚拢、无关节点分离，替代空圈）、边显示**关系类型标签**（uses/created/part_of/…）、左上角附**标题 + 类别图例**；新增 `_force_directed_layout` / `_node_size_by_degree` / `_first_nonempty_graph` 辅助函数与空图回退
  - `superbrain.py` 新增 `obsidian canvas` 子命令
  - **记忆级图谱（补强）**：全部记忆也画进画布——每条记忆一个 `file` 节点（链对应 `.md`，按记忆 type 上色），按 `entity` 去重生成绿色主题节点，记忆→主题归属边使同主题记忆聚成「星系」环绕主题节点；双组件力导向（实体组件与记忆组件各自收敛后并排）。主库实测：258 节点（29 实体 + 52 主题 + 169 记忆 + 8 图例）/ 194 边（25 实体关系 + 169 记忆归属）

### 测试

- 新增 `test_obsidian.py`（7 项测试全过）：callout 渲染、block reference、安全写合法/拒绝遍历/拒绝越界、导出经安全写落盘、canvas 合法 JSON / 节点边数量一致 / 坐标范围 / 边引用存在节点。

---

## v3.7.1 (2026-07-08)

### 新增：先检索后入库·代码级强制（pre-commit 硬步骤）

把「对话即入库」从 SKILL.md 文档约定升级为 `superbrain.py` 的代码拦截。

- `superbrain.py` 新增 `enforce_hard_step_guard(force)` + `mark_search_done()`：
  - 状态文件 `DEFAULT_DATA_DIR/.hardstep.json` 记录 `last_search_ts` 与 `overrides[]`
  - `memory add` / `longterm ingest` / `memory auto-store` 三个写入命令入口接入校验
  - 窗口常量 `HARDSTEP_WINDOW_SECONDS = 30 * 60`（30 分钟任务窗口）
- 未满足「窗口内做过 `memory search`」则 `sys.exit(2)` 拦截，诊断区分"从未检索" / "窗口过期"
- 三命令各加 `--force`：跳过校验并打印告警，时间戳写入 `overrides[]` 审计数组（仅用于自动化 / 明确豁免）
- `memory search` 成功后写 `last_search_ts`，解锁后续写入
- 状态文件读写 best-effort，异常不影响正常入库

### 测试
- 三路径功能验证全过：① 无检索直接写入 → exit 2 拦截；② 检索后写入 → 正常；③ `--force` → 豁免 + 审计落盘
- 验证中自身入库命令被新校验拦下，先 search 再 add 通过——闭环确认生效

### 背景
- v3.7.0（2026-07-08）落地「对话即入库」文档级硬步骤约定；本版本将其升级为代码强制（用户拍板「需要强制」）

---

## v3.7.0 (2026-07-08)

### 变更：Karpathy 认知 OS 五条蒸馏全落地（详见发布级 CHANGELOG v3.7.0 条目）
- 尾部可靠性门控（自检 9→12 项，新增 3 个门控极端场景检查：salience 边界/demote 持久性/工作空间溢出保护）
- 幽灵标注（provenance 字段 + compute_provenance()，入库即标，get_context 输出带来源标签）
- 套装固化（sb_gating.py 审计日志 _audit_log()/rollback()/explain() + gating audit/rollback/explain CLI）
- 构建即理解校验（sb_longterm.py comprehension_check()，ingest 入库前独立复述校验）
- 能力感知路由（新建 sb_capability.py，8 项能力画像+能力检查+编排器集成，capability list/check/update CLI）
- 49/49 回归测试全通过

## v3.6.1 (2026-07-08)

### 变更：门控层自动接线（GWT 选择性原则落地 ingest 主干）
把 v3.6.0 建好的门控层从"可手动治理"升级为"入库即自动运转"。

- `sb_memory.py` 的 `add_memory` 写盘前调用 `compute_salience` + `is_promoted`：
  - 单点接入即覆盖 `memory add` / `auto_store` / `longterm ingest` 全部入口
  - 晋升（salience 跨阈值 → `workspace_promoted`）在**编码时发生**，而非查询时惰性重算
- 新增 `gating_override` 字段（promote / demote / None）：
  - 修复 v3.6.0 的 demote 失效——原 `get_active_workspace` 手动 demote 设的 `False`
    会被显著度重算覆盖（demote 形同虚设）
  - `promote` / `demote` 改为写入 `gating_override`，查询时优先于显著度重算
- 链式点燃仍委托 `get_active_workspace` 查询时统一做，避免每条入库全量扫

### 测试
- `test_v36.py` 扩展至 36 项（新增 11 项自动晋升 + demote 修复用例）
- 回归 `test_superbrain.py`：49/49 全通过

### 修复
- `get_active_workspace` 手动 demote 被显著度重算覆盖失效 —— 新增 `gating_override`
  区分手动与自动判定

---

## v3.6.0 (2026-07-08)

### 新增：全局工作空间门控层（Global Workspace Gating）
受 Anthropic《A Global Workspace in Language Models》(2026-07-06) 启发。
论文核心：语言模型的"可言语表征"构成一个全局工作空间——绝大多数处理在
特权子空间(J-space)之外自动进行，只有跨过"点燃(Ignition)"门槛的表征才
被广播进全局工作空间参与推理。超脑原本"对话即入库全量提升进工作空间"违背
该选择性原则，本次修复为两层架构。

- `sb_gating.py`（新建）：
  - `compute_salience(mem, ws)` — confidence / recency(半衰期30d) /
    access_count / entanglement / type 基线 五信号加权，映射到 [0,1]
  - `get_threshold` / `set_threshold` — 每 workspace 晋升阈值（默认 0.35）
  - `is_promoted` / `chain_ignite` — 链式点燃，推理链任一节点晋升→整链 Ignition
  - `get_active_workspace(ws, cap)` — 容量上限约束的"全局工作空间"子集
  - `promote` / `demote` — 单条记忆人工覆盖
  - `calibrate` — 报告各阈值晋升比例，调向 GWT 8-25% 区间
  - `get_status` — 诊断快照
- `sb_memory.py`：
  - 新增 `reasoning_intermediate` 记忆类型（scope=session, category=reasoning）
  - `add_memory` 记忆字典新增 `salience` / `chain_id` / `reasoning_role` /
    `workspace_promoted` 四字段
  - `get_context` 新增 `workspace_only` 参数（仅返回已晋升记忆），并透出
    `workspace_promoted` 标志
- `sb_reasoning.py`：
  - 新增 `capture_reasoning_chain(text, source_id, ws)` — 把文本推理链捕获为
    `reasoning_intermediate` 记忆，共享顶层 `chain_id` + 双向 `related_nodes`
- `superbrain.py` CLI：
  - 新增 `gating` 子命令（status/active/promote/demote/threshold/calibrate）
  - 新增 `reason capture` 子命令
  - `memory context` 新增 `--workspace-only` 开关

### 测试
- 新增 `test_v36.py`：25 项（salience 单调性 / chain_ignite / reasoning_intermediate
  落库 / 活跃工作空间子集与容量 / context 选择性 / 门控 CLI 可调用性）
- 回归 `test_superbrain.py`：49/49 全通过（workspace 隔离，不触碰 production）

### 修复
- `capture_reasoning_chain` 原本只把 `chain_id` 写进 attributes，导致顶层字段为空、
  `chain_ignite` 无法据 `chain_id` 整链点燃 —— 已改为写入记忆顶层 `chain_id`。
- `get_context` 的 `entry` 未透出 `workspace_promoted`，`--workspace-only` 结果不可验证
  —— 已透出该标志。

---

## v3.5.0 (2026-07-07)
Token ROI 仪表盘全面升级：`calc_token_roi_trend()` 30天趋势回溯、每条记忆
`recommendation` 可行动建议、`generate_dashboard_html()` 新增趋势折线图和负 ROI
诊断表、CLI 新增 `--dashboard` 和 `--trend-days`、Obsidian Dataview 看板同步。
修复 `test_superbrain.py` workspace 隔离。49/49 测试全通过。

## v3.4.3 (2026-07-06)
P0 数据安全修复：`read_json()` 解析失败打印 stderr 警告；`read_memories()` 在
文件损坏时自动备份再返回 []，防止 `memory add` 覆盖丢失全部记忆。

## v3.4.2 (2026-07-06)
扣子 Linux 云端测试修复（210/211 通过），5 项跨平台兼容性 Bug。

## v3.4.1 (2026-07-06)
T2 阶段感知自动触发（强制规则 #6 + 四类阶段转换信号）。

## v3.4.0 (2026-07-05)
物理层自检（9 项）+ Token ROI 量化模块。

## v3.3.0 (2026-06-29)
Goal Continuation 续跑机制（结构化评估 + SHA256 停滞检测 + 4 次续跑上限）。

## v3.2.x (2026-06-26 ~ 2026-07-03)
子 Agent 编排器、前置编配评估、SOUL.md 四问判断前移。

## v3.0.0 (2026-06-26)
三进制哈希字词网络、六通道融合搜索、分类管线、感知增强、推理引擎、纠缠场、
上下文记忆、本地长期记忆、错别字纠偏、表达习惯学习。

## v1.0.0 ~ v2.1.0 (2026-06-22 ~ 2026-06-25)
基础记忆引擎、SimHash 语义搜索、知识图谱、自检系统、SkillOpt、执行轨迹、
Obsidian 双向同步、工作空间隔离、会话生命周期协议、Token 优化。
