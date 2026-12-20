# Super Brain v3.20 实验报告 · 一条记忆能支持什么回答

本次新增独立命令 `memory evidence`。适合核对已知对象的一个单值属性，如某本书的作者、某场活动的地点。原来的 search 和 context 按原方式返回候选。没有自动改写已有记忆，没有把新命令接到日常回答流程。

## 如何读结果

[题集](cases.py) 在 b724688 固定。16 个主题按主题分为开发组和预留组，各 8 个。每个主题重复 12 种情形，包括有效期、显式更正、同项目冲突、个人层冲突、重复确认、缺失属性和未经确认的推断。预留组在实现后运行，题目由同一开发过程设计。192 个场景之间有关联，不能视为独立真实用户样本。

| 预期 | 直接输入原问句 | 人工给定对象和属性 |
|---|---:|---:|
| 有答案，正确提取并引用 | 60 / 80 | 72 / 80 |
| 有答案，误拒 | 20 / 80 | 8 / 80 |
| 冲突，列出双方证据 | 24 / 32 | 28 / 32 |
| 冲突，未识别而返回证据不足 | 8 / 32 | 4 / 32 |
| 证据不足，未作答 | 80 / 80 | 80 / 80 |
| 在冲突或证据不足时给出单一答案 | 0 / 112 | 0 / 112 |

- 直接输入的开发组与预留组各答对 30/40 个有答案场景，识别 12/16 个冲突。给定对象和属性后两组各为 36/40、14/16。提供标注会绕过问句理解，不能当成自动问答成绩。
- v3.19 的本地向量检索在 192 个场景中均返回了候选。此对照只检查能否找到候选，没有让语言模型作答。新命令按对象扫描全部适用记录，不使用向量分数，也不依赖前五条名单。
- **迁移效果有限。** 旧版 48 个自由问句保留原文与“案例编号”实体。24 道有答案的题全部被拒绝，另外 24 道缺失属性题也全部被拒绝。直接把新命令用于所有对话会丢掉大量有效信息。
- 评分器核对来源 ID、引用标识、原文、取值和所属层，发现错引、错误单值或少引冲突立即报错。误拒单独计数。题集只含合成数据。

## 使用

在审阅工作树根目录打开 PowerShell。以下演示使用临时目录，结束后恢复原来的环境变量。示例记录为虚构，实际存储时只有用户明确确认过的原话才能标记为已确认。命令接受的引用标识由写入方提供，不验证引用所指的外部消息。

~~~powershell
$previous = $env:SUPERBRAIN_DATA_DIR
$env:SUPERBRAIN_DATA_DIR = Join-Path $env:TEMP ("sb-demo-" + [guid]::NewGuid().ToString())
try {
    python -B -X utf8 scripts/superbrain.py memory add --entity '灯塔' --content '灯塔的负责人是小吴。' --origin user_statement --confirmed-by-user --evidence-ref 'demo-1' --valid-from 2025-01-01
    python -B -X utf8 scripts/superbrain.py memory evidence '灯塔的负责人是谁？'
    python -B -X utf8 scripts/superbrain.py memory evidence --entity '灯塔' --field '地址'
    python -B -X utf8 scripts/superbrain.py memory add --entity '灯塔' --content '负责人：小林' --origin user_statement --confirmed-by-user --evidence-ref 'demo-2' --valid-from 2025-02-01
    python -B -X utf8 scripts/superbrain.py memory evidence '灯塔的负责人是谁？'
    python -B -X utf8 scripts/superbrain.py memory evidence '灯塔的负责人是谁？' --as-of 2025-01-31
} finally {
    $env:SUPERBRAIN_DATA_DIR = $previous
}
~~~

依次预期小吴、证据不足、冲突、历史上的小吴。Python 入口为 scripts/sb_evidence.py 中的 check_evidence。返回 JSON 中的 status 是判断依据。

| 状态 | 如何使用 |
|---|---|
| supported | answer 是原文中的连续片段，evidence 附来源和逐条原文。仅在确认问题指向正确对象和属性后使用。 |
| insufficient | answer 为空。根据 reason 区分问法无法识别、没有确认值、句子含糊。可请求澄清或核对原文。 |
| conflict | answer 为空，展示不同取值及其原文，请用户确认。较晚录入不会自动覆盖前一条。 |

### 适用边界

- 实体元数据须完全匹配，属性应为单值。直接问句限“对象的属性是什么／是谁／是多少／在哪里”等有限句式。也可明确传入 --entity 和 --field。后者与原问句互斥。
- 确认原文限“对象的属性是值”“对象的属性为值”“对象的属性在值”或“属性：值”等简短格式。要求用户陈述、显式确认、有来源标识、有生效日期，类型限事实、偏好和决定。按生效日期过滤当前项目与共享个人层，更正使用已有 --replaces 关系。结束日包含当天，更正从新记录生效当天开始。
- 规则识别部分否定和模糊用语。别名、多义句、复杂修饰、复合句、多个合法取值、相同事实的不同写法都可能导致误判。未确认推断不参与裁决。缺日期或不同实体标签的旧记录可能被漏掉。不能依据本次零误答保证真实数据也零误答。
- 下一步优先测口语改写和实体别名。保留旧题作回归对照，另设独立新题同时考察有依据回答率、拒答错误和漏报冲突。

## 复跑方法

在审阅工作树根目录运行以下命令，Python 3.12 标准库即可。评测在临时库生成数据，只接受新输出路径。HTML 可断网查看。

~~~powershell
$out = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
python -B -X utf8 benchmark/evidence/test_evidence.py
if ($LASTEXITCODE) { throw '证据测试失败' }
python -B -X utf8 benchmark/evidence/run.py --split all --out "$out/evidence.json"
if ($LASTEXITCODE) { throw '证据评测失败' }
python -B -X utf8 benchmark/evidence/report.py "$out/evidence.json" "$out/evidence.html"
if ($LASTEXITCODE) { throw '报告生成失败' }
Write-Output $out.FullName
~~~

可选的 --dense 只添加向量候选对照。按 benchmark/hybrid/README.md 准备 v3.19 的模型和依赖后，使用对应虚拟环境解释器运行 run.py，在参数中加 --dense 并更换输出文件名。未配置向量模型时不要加此参数。包内报告包含该对照。
