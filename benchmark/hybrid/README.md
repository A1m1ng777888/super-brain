# Super Brain v3.19 实验报告 · 换个说法还能想起来吗

**建议保留 BM25 默认设置，下一轮用 dense 研究证据是否足够。** 原来只凭关键词检索，108 次有答案的口语提问中，42 次把正确记录排在第一位。本地中文向量检索增加了 41 次，原来答对的 42 次仍排在首位。混合排序在这组指标上没有额外收益。

## 结果

| 测试 | BM25 | 限定候选再排序 rerank | 纯向量 dense | 混合 hybrid |
|---|---:|---:|---:|---:|
| 原词首位 / 108 | 108 | 108 | 108 | 108 |
| 口语首位 / 108 | 42 | 68 | 83 | 83 |
| 口语前五 / 108 | 77 | 80 | 105 | 105 |
| 主测有答案题 MRR@5 / 216 题 | 0.754 | 0.843 | 0.931 | 0.931 |
| 主测无答案题仍返回候选 / 24 | 21 | 21 | 24 | 24 |
| 新增口语题首位 / 24 | 14 | 19 | 22 | 22 |
| 新增口语题前五 / 24 | 20 | 21 | 24 | 24 |
| 新增缺失属性题仍返回候选 / 24 | 24 | 24 | 24 | 24 |

首位和前五看的是标注证据的位置。MRR@5 对前五名取名次倒数后求平均，没找到计零。没有执行生成模型问答。无答案时有候选代表需要判断能否引用，无法直接推算误答率。

- 问“大家星期几碰头”，dense 将例会时间排到首位。问“别人拿去改代码要遵循哪份条款”，同一问题在三个日期仍未进前五。
- 在同一项目的新稿中找回过去的修改意见，首位从 1/12 提至 10/12。另一个项目的对照也从 1/12 提至 10/12。可回答的历史题均为 22/22。
- BM25 和 rerank 各返回 724 条，dense 和 hybrid 各返回 1,500 条。评测没有发现跨项目、日期或来源标注违规。结果只适用于这批样本。
- 反例是“通勤用的自行车是什么牌子”。首条只记了自行车寄存在地铁南口，品牌仍然未知。即使用户确认过寄存地点，也不能推出品牌。

**不要用 review_flags 决定能否回答。** dense 的 24 道缺失属性题中，16 道首条没有任何提示，却都缺少所需信息。22 道首位正确的新题又都带有提示。当前提示只检查用户确认、相似度低于 0.55 或缺少连续词片段。下一轮应单独标注问题所需属性及证据原文，同时统计无依据作答和误拒有据问题。

## 实验边界

十年回放使用 24 条虚构故事线、5 个日期，共 240 道主测、24 道历史、36 道写作迁移题。相同事实和问法会跨日期重复。旧题已公开，预留组口语首位从 30/54 提升至 46/54，属于回归检查。额外 24 对正反问题在 7a459a2 固定。合计 348 道合成题，未使用个人记忆。没有验证真实多年数据、超大库延迟或跨语言表现。

四组使用相同的项目、共享 persona 及日期筛选。dense 用正文的归一化 CLS 向量和查询计算余弦相似度。hybrid 在存在 BM25 得分且匹配连续三个汉字或至少两个字符的英文数字片段时，按向量 90%、词法 10% 加权。rerank 仅对 BM25 前 20 条候选使用该规则。向量模式不再叠加原有 persona 加权和遗忘衰减，结果反映整条排序流程的变化。开发组初版融合口语首位为 33/54，限制词法匹配后为 37/54，和 dense 持平。

使用 [BAAI 中文 BGE](https://huggingface.co/BAAI/bge-small-zh-v1.5) 的 [Xenova 量化 ONNX 版本](https://huggingface.co/Xenova/bge-small-zh-v1.5)，CPU 运行。每条输入截断至 512 个 token。进程内最多缓存 4096 条向量，不落盘。首次遍历成本随可见记录增加，独立命令之间不会共享缓存。

## 在独立审阅工作树中复跑

在仓库根目录用 PowerShell、Python 3.12。依赖安装和首次下载需要联网，模型与环境保存在仓库外。prepare_model.py 默认从 ModelScope 下载，附加 --source hf 可使用 Hugging Face。两份文件须通过 scripts/sb_hybrid.py 中固定的 SHA256 校验，已存在的文件不会被覆盖。模型就绪后可断网评测。

~~~powershell
$ErrorActionPreference = 'Stop'
$lab = Join-Path (Get-Location).Path '../sb319-local'
python -m venv "$lab/.venv"
if ($LASTEXITCODE) { throw "创建虚拟环境失败" }
$py = Join-Path $lab '.venv/Scripts/python.exe'
& $py -m pip install -r benchmark/hybrid/requirements.txt
if ($LASTEXITCODE) { throw "请检查 Python 版本和依赖源" }
$env:SUPERBRAIN_BGE_DIR = Join-Path $lab 'model'
& $py -B -X utf8 benchmark/hybrid/prepare_model.py $env:SUPERBRAIN_BGE_DIR
if ($LASTEXITCODE) { throw "模型准备失败" }
& $py -B -X utf8 benchmark/hybrid/test_retrieval.py
if ($LASTEXITCODE) { throw "检索测试失败" }
$out = New-Item -ItemType Directory -Path (Join-Path $lab ([guid]::NewGuid().ToString()))
foreach ($mode in 'bm25','dense','hybrid','rerank') {
    & $py -B -X utf8 benchmark/decade/run.py --split all --retrieval $mode --out "$out/$mode.json"
    if ($LASTEXITCODE) { throw "回放失败 $mode" }
}
& $py -B -X utf8 benchmark/hybrid/fresh.py "$out/fresh.json"
if ($LASTEXITCODE) { throw "新增对照测试失败" }
& $py -B -X utf8 benchmark/decade/compare.py "$out/bm25.json" "$out/dense.json"
& $py -B -X utf8 benchmark/decade/report.py "$out/dense.json" "$out/dense.html"
~~~

日常命令 memory search 和 memory context 可显式附加 --retrieval dense、--retrieval hybrid 或 --retrieval rerank。省略时使用 BM25，不需额外依赖。模型不可用时发出警告并回退。Python 接口 search 和 get_context 支持 strict_retrieval=True，评测使用严格模式，模型异常会停止执行。
