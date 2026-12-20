# 记忆来源和有效期

本分支使用本地日历日。案例为虚构内容，建议只在临时库演练。可运行 `python -B scripts/test_memory_policy.py`，它会建立隔离目录，不需修改当前库。

## 谁记录，谁陈述，谁确认

- `--source` 标识录入客户端或会话。Python API 对应 `source`，存储字段为 `source_session`。
- `--origin` 允许 unknown、user_statement、system_inference、auto_ingest、document。默认 unknown。即使置信度为 1，也不能据此推断用户说过什么。
- 只有确有用户确认时才使用 `--confirmed-by-user --evidence-ref <引用>`。引用建议采用消息 ID 或本地文档位置。勿填秘密或整段聊天。系统校验引用非空，不验证其真实性。verified 表示客户端记录了用户确认，不能担保客观事实正确。
- 更改正文、拼接不同正文或整合压缩时取消原确认。希望保留过去版本时，请新增并显式替代，避免原地编辑。
- 旧版可能根据置信度生成来源。查询时未带确认字段的旧记录会降为待核对，原标签在查询结果的 legacy_provenance / legacy_provenance_source 可见。原始 JSON 不批量重写。直接读取原始文件的程序应使用新查询接口。

## 一个可以直接运行的演练

在仓库根目录、Python 3.12 的 PowerShell 中执行。示例只修改当前进程的环境变量，在 finally 中恢复。数据放在独立临时目录。

~~~powershell
$before = $env:SUPERBRAIN_DATA_DIR
$env:SUPERBRAIN_DATA_DIR = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
try {
    $tool = "scripts/superbrain.py"
    $old = python -X utf8 $tool memory add --content "叙述视角采用第一人称" --source demo --origin user_statement --confirmed-by-user --evidence-ref demo-1 --valid-from 2025-01-01
    if ($LASTEXITCODE -ne 0) { throw "写入失败" }
    $id = (($old | Select-Object -Skip 1) -join [Environment]::NewLine | ConvertFrom-Json).id
    python -X utf8 $tool memory add --content "叙述视角采用第三人称" --valid-from 2099-01-01 --replaces $id
    python -X utf8 $tool memory context "叙述视角" --as-of 2098-12-31
    python -X utf8 $tool memory context "叙述视角" --as-of 2099-01-01
} finally {
    $env:SUPERBRAIN_DATA_DIR = $before
}
~~~

预期前一天命中第一人称、切换日命中第三人称。第二条没有明确确认，不能继承第一条的证据。

## 版本规则

- valid_from、valid_until 都含当天。新版本的 valid_from 是旧版本的排他上限 superseded_on。旧版本更早结束时不会自动填补中间空档。一个新版本到期后不会自动恢复旧版本。
- 替代目标必须来自同一存储文件、状态为 active、没有后继。日期不得早于前一版本起点。可以顺序安排多次变化。临时例外应独立记录，避免用永久替代表示。相同文字在不同有效区间可以再次写入。
- 取消未生效的计划可用 `python scripts/superbrain.py memory cancel-replacement --id 新版本ID`。撤销链尾后可以继续撤销上一个未生效计划。共享层加 `--persona`。保留归档记录。已生效的错误用新版本更正。
- 查询层按日期计算，不依赖后台定时任务。原始 status 是存储状态，单独看它可能包含已到切换日的旧版本。默认 search、context 和晋升列表按有效期过滤。管理端按 ID 可检查原记录。
- `--as-of YYYY-MM-DD` 查询根据现存记录推算的当日有效内容。不会更新访问计数。没有有效起点的记录不参与指定日期的回溯。旧替代链接无法可靠还原时不猜测。无法还原当时收到的信息、当时的排序或已删除的版本。历史上下文不支持 --workspace-only。
- `memory search --include-expired` 用于审阅过期、未来、已替代记录，与 --as-of 互斥。请勿将全部历史结果直接当作当前指令。
- 旧引擎无法识别 superseded_on。试运行先用副本，避免混用不同版本的客户端核心。回退时一起恢复配套引擎与升级前数据副本。
