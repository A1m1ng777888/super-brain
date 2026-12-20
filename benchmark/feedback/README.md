# Super Brain v3.22 实验 · 纠正如何延续到下一稿

“这次不要先写过程，改为先说结论”和“以后不要先写过程，改为先说结论”只差两个字，适用范围却不同。新命令将这两种反馈分开记录。提出纠正后先预览，用户确认后才写入项目工作区。任务带有明确的场景时，可以从 memory context 取得适用的偏好。

## 实际效果和边界

| 检查 | 合成回放结果 |
|---|---:|
| 应用正确的偏好及来源 | 132 / 132 |
| 场景不符、跨项目、过期、撤销等，应当不带入 | 120 / 120 |
| 冲突时不选单一版本 | 12 / 12 |
| 复核日到达后暂停 | 12 / 12 |
| 可选向量模型提出相似场景供确认 | 11 / 12 |
| 可选向量模型将无关场景列为候选 | 0 / 12 |

测试集在 469e54a 固定。12 类任务各回放 23 种情形，共 276 例，同时校验 guidance 和 context。后两行是同一批情形中的子集。语义建议使用本地 BGE 比较场景名称，相似度门槛 0.60，最多显示三项。模型未能关联“周报撰写”和“整理本周工作总结”，仍可以手动确认这条关联。

**结果只衡量已标明场景、属性、范围的规则执行。** 没有测试从任意聊天中自动判断用户意图，也没有验证生成模型最终写出的稿件是否遵循偏好。近义场景只给建议，不返回可直接套用的改法。调用方需传递场景，使用 item 区分不同稿件，解释 apply、review 和 conflict，并让用户确认新关联。不会训练模型、扫描聊天或替用户确认。

## 在临时工作区体验

在审阅工作树根目录使用 PowerShell 和 Python 3.12。下面的引用是虚构示例，日常使用时必须对应真实的用户确认。第一次不带 --confirm 只预览。确认后保存一条可复用的偏好，再演示一次场景关联和撤销。临时数据保留在输出的目录中。

~~~powershell
$old = $env:SUPERBRAIN_DATA_DIR
$env:SUPERBRAIN_DATA_DIR = Join-Path $env:TEMP ("sb322-demo-" + [guid]::NewGuid().ToString())
try {
    Write-Output $env:SUPERBRAIN_DATA_DIR
    $cli = @('-B','-X','utf8','scripts/superbrain.py','memory')
    $sample = @('feedback','record','以后不要先写过程，改为先说结论。','--scene','周报撰写','--aspect','开头','--reuse','--workspace','演示')
    python @cli @sample
    $saved = python @cli @sample --confirm --ref demo-1 | ConvertFrom-Json
    if (-not $saved.saved) { throw '写入失败' }
    $id = $saved.event.id
    python @cli context '准备下一稿' --scene '周报撰写' --item draft-2 --workspace 演示
    python @cli context '准备下一稿' --scene '整理本周工作总结' --item draft-2 --workspace 演示
    $link = python @cli feedback link $id --alias '整理本周工作总结' --confirm --ref demo-2 --workspace 演示 | ConvertFrom-Json
    if (-not $link.saved) { throw '关联失败' }
    python @cli context '准备下一稿' --scene '整理本周工作总结' --item draft-2 --workspace 演示
    python @cli feedback withdraw $link.event.id --confirm --ref demo-3 --workspace 演示
    python @cli context '准备下一稿' --scene '整理本周工作总结' --item draft-2 --workspace 演示
} finally {
    $env:SUPERBRAIN_DATA_DIR = $old
}
~~~

四次查询的 feedback 依次应为“先说结论”、空、“先说结论”、空。第三次同时列出原纠正和场景关联两个来源。撤销场景关联后，原场景仍能使用该偏好。

## 命令速查

| 入口 | 用法 |
|---|---|
| memory feedback record | 传入单句纠正、--scene 和 --aspect。--item 稿件ID 与 --reuse 必选其一。--alias 可重复指定已确认的同义场景。 |
| memory feedback guidance | 按 --scene 查询，可附 --item、--aspect、--as-of、--semantic。返回匹配依据和可选建议。 |
| memory feedback link | 指定可复用纠正的 ID 和 --alias。只确认这一条纠正的适用场景。 |
| memory feedback withdraw | 指定纠正或关联 ID，按生效日停止使用，保留历史。 |
| memory feedback history | 查看当前项目的完整事件，包括失效版本。不应将完整历史交给生成模型。 |
| memory context | 新增 --scene、--item、--aspect。只给出当前决定、适用值及来源标识，未传场景时保持旧行为。 |

- 记录、关联、撤销都需 --confirm 和唯一的 --ref 才会保存。同一来源、同一内容和日期重复提交会去重，同一来源的不同内容会被拒绝。预览只解析提案，正式保存才校验前序记录。
- 支持“把「旧写法」改为「新写法」”及“不要旧写法，改为新写法”等有限句式。“这次”不能配 --reuse，“以后”不能配 --item。单稿例外只覆盖同属性的通用偏好。不同有效值并存时返回 conflict。不要把错误示范或待确认的改法当成指令。
- --start 指定生效日期，--end 包含结束当天，--review 从当天起暂停。复核或变更用 record --replaces 旧ID 提交新版本，范围、场景和属性须一致。旧版本自新版本生效起永久退出，新版本过期不会让旧版本复活。单独确认的 link 不会自动继承。--as-of 按生效日查询，不重建当时系统已知的所有内容。
- 每个项目单独保存 feedback.json，使用现有目录锁和严格读取。不会写入 persona 或混入普通记忆搜索。该文件包含原话与来源，迁移或备份时需单独保留。原始引用由调用方提供，引擎无法核实外部消息。事件日志按追加方式保留历史，每次写入重写整个文件，未验证大规模长期性能。
- Python 入口为 scripts/sb_feedback.py，任务上下文使用 sb_memory.get_context(query, scene=..., item=..., aspect=...)。不与只看晋升记忆的 workspace_only 模式组合。

## 复跑

~~~powershell
$out = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
python -B -X utf8 benchmark/feedback/test_feedback.py
if ($LASTEXITCODE) { throw '专项测试失败' }
python -B -X utf8 benchmark/feedback/run.py --out "$out/standard.json"
if ($LASTEXITCODE) { throw '回放失败' }
python -B -X utf8 benchmark/feedback/report.py "$out/standard.json" "$out/feedback.html"
Write-Output $out.FullName
~~~

上述流程只需标准库。语义建议为可选项，按 benchmark/hybrid/README.md 准备模型和虚拟环境后，用该环境的解释器运行 run.py --semantic --out 新路径。报告生成器参数依次为输入 JSON、未使用的 HTML 输出路径。
