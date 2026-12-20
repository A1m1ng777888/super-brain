# Super Brain v3.21 · 换个称呼，还能想起同一件事吗

新增独立命令 `memory recall`。保留原有 search、context 和 evidence 的默认行为。实验没有更换已安装的引擎，也没有把题库写入个人库。

## 一个容易混淆的例子

在实体 Super Brain 下，用户确认过“我的个人记忆项目叫 Super Brain”。如果后来只问“还记得当初我们一起做的那个大脑项目吗”，启用语义模式可以提出 Super Brain 供确认。没有自动绑定，也不会因为问过一次就写入记忆。

当用户明确确认“大脑项目”就是它，才可另外记录“别名：大脑项目”。此后问“大脑项目是谁在负责呀”，检索会分别列出别名依据和负责人依据。若两个项目都使用同一简称，返回需澄清的对象。若同一项目有两个有效负责人取值，保留冲突，不按录入顺序猜测。问原计划时返回含计划字样的原文，不能据此断言已经执行。

## 合成回放

| 组别 | 观测结果 |
|---|---|
| 别名和时间共 22 题 | 10 个有依据回答、3 个需澄清、1 个冲突、8 个证据不足，符合标注 22/22。此组已明确提供别名。 |
| v3.19 旧口语 48 题 | v3.20 曾全部拒绝。现在 24 个可答问题找回 18 条正确原文，另 6 个未引用。24 个缺属性问题均未引用。 |
| 新口语 32 题 | 开发组正确引用 8/8，预留组 7/8。两组共 16 个缺属性问题均未引用。 |
| 追加的混淆题 13 题 | 初版误引 9 条。加强限定条件检查后 13 题均拒答。用于调试，不能作为独立验证。 |
| v3.20 原问句 192 题 | 80 个可答场景中，60 个返回确认值、10 个引用原文、10 个拒答。32 个冲突中识别 24 个，4 个需澄清，4 个证据不足。80 个证据不足场景都未给出答案。 |

共 307 个场景。预留题在首次全量回放后未据此调整规则，但题集为同一开发过程编写，非外部盲测。旧口语题及 13 个混淆题均用于开发，原文引用不等价于生成式问答准确率。预留组未能匹配“做点心的课”和“烘焙课”。此前复查还发现“第几人称”被识别成人数、模糊内容被引用，现已分开检查并补充回归。所有人物、项目情节和日期均为合成数据。

## 调用和判读

默认模式只需 Python 3.12。示例在临时目录执行，保留测试数据供查看。正式使用时，确认标志和证据引用只能对应真实的用户确认。

~~~powershell
$old = $env:SUPERBRAIN_DATA_DIR
$env:SUPERBRAIN_DATA_DIR = Join-Path $env:TEMP ("sb321-demo-" + [guid]::NewGuid().ToString())
try {
    python -B -X utf8 scripts/superbrain.py memory add --entity '山雨' --content '别名：雨夜' --origin user_statement --confirmed-by-user --evidence-ref 'example-1'
    python -B -X utf8 scripts/superbrain.py memory add --entity '山雨' --content '负责人：小林' --origin user_statement --confirmed-by-user --evidence-ref 'example-2'
    python -B -X utf8 scripts/superbrain.py memory recall '雨夜现在谁负责'
} finally {
    $env:SUPERBRAIN_DATA_DIR = $old
}
~~~

预期返回小林。可附加 --as-of YYYY-MM-DD、--workspace 工作区名，或使用 Python 接口 sb_recall.recall。可选 --semantic 在本地启用语义引用，需要按 benchmark/hybrid/README.md 准备环境、设置 SUPERBRAIN_BGE_DIR 并使用该环境的解释器。运行时不会下载模型或向外发送问题。

| status | 调用方处理 |
|---|---|
| supported | 已确认的名称、字面取值或计划原文。核对 evidence 与 bindings。reason 为 plan_only 时只描述当时计划。 |
| quoted | answer 为原始短句，review_required 为 true。显示为待核对的引文，先检查对象和属性，不据此自动入库。 |
| ambiguous | 不给单值。choices 或 suggestions 仅供澄清，语义猜测不会自动转为别名。 |
| conflict | 有效记录不一致，需用户核对。 |
| insufficient | 缺少可用记录或规则无法解析，不能据此推断事实不存在。 |

原文要求有生效日期、证据引用、明确的用户陈述及确认标记，限事实、决定、偏好。别名按有效期和更正关系过滤，不做跨层传递推断。相似度只筛选引用和候选。语义模式按已确认记录逐条打分，检查问法、原文关系、修饰语、竞争候选。首条最低 0.48、同类竞争差 0.06、建议别名最低 0.60，均为实验阈值。支持有限中文句型，可能漏掉别名、误判限定语和同名对象。模型冷启动、长库扫描成本以及真实资料上的效果尚未评估。

## 在独立审阅工作树复跑

在仓库根目录用 PowerShell 运行。默认模式可离线执行，缺模型时跳过 2 个集成测试。

~~~powershell
$out = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
python -B -X utf8 benchmark/recall/test_recall.py
python -B -X utf8 benchmark/recall/run.py --out "$out/project.json"
~~~

完整回放需要 v3.19 的本地模型。执行 benchmark/hybrid/README.md 的环境和模型准备部分后，确保 $py 指向虚拟环境解释器且 $env:SUPERBRAIN_BGE_DIR 已设置。输出路径必须是新文件。

~~~powershell
& $py -B -X utf8 benchmark/recall/test_recall.py
if ($LASTEXITCODE) { throw '测试失败' }
& $py -B -X utf8 benchmark/recall/run.py --split all --out "$out/recall.json"
if ($LASTEXITCODE) { throw '主回放失败' }
& $py -B -X utf8 benchmark/recall/regress.py "$out/prior.json"
if ($LASTEXITCODE) { throw '上版回放失败' }
& $py -B -X utf8 benchmark/recall/report.py "$out"
Write-Output "$out/recall.html"
~~~
