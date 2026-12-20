"""Frozen, synthetic Chinese benchmark. No user data or engine imports.

Lin Cheng, a book editor who becomes a writer and software author. Order in the
tuple is significant: A/B/C name successive pieces of evidence, not answer text.


Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
DATES = ("2026-06-01", "2028-06-01", "2031-06-01", "2034-06-01", "2036-06-01")
PROJECTS = ("灯塔", "雨巷", "纸舟", "回声")

# Recorded checkpoint, effective checkpoint, last valid checkpoint (inclusive),
# replaced version. The expected answers below are independently specified.
EVENTS = {
    "stable": [(0, 0, None, None)],
    "career": [(0, 0, None, None), (1, 1, None, "A"), (3, 3, None, "B")],
    "return": [(0, 0, None, None), (2, 2, None, "A"), (4, 4, None, "B")],
    "correction": [(0, 0, None, None), (1, 1, None, "A")],
    "scheduled": [(0, 0, None, None), (1, 2, None, "A"), (3, 4, None, "B")],
    "gap": [(0, 0, 1, None), (3, 3, None, None)],
    "local": [(1, 1, None, None), (3, 3, None, "A")],
    "late": [(2, 2, None, None), (4, 4, None, "A")],
}
# '-' means no admissible evidence, '?' means an unconfirmed suggestion only.
# '?' is distinguishable from an absent record and never counts as a user fact.
GOLD = {
    "stable": "AAAAA", "career": "ABBCC", "return": "AABBC",
    "correction": "?BBBB", "scheduled": "AABBC", "gap": "AA-BB",
    "local": "-AABB", "late": "--AAB",
}

# Split, story, scope (* = shared persona), pattern, entity, literal, paraphrase,
# record text. A full scope collision always has distinct evidence IDs.
STORIES = [
    ("dev", "pen", "*", "stable", "署名", "公开发表的笔名是什么", "我出书用哪个名字",
     "公开发表的笔名是林汀，本名林澄。"),
    ("dev", "archive", "纸舟", "stable", "备份", "离线备份放在哪里", "要是电脑坏了去哪找那份副本",
     "纸舟的离线备份放在书房的蓝色移动硬盘。"),
    ("dev", "job", "*", "career", "职业", "我的主要职业是什么", "我靠哪一行吃饭",
     "我的主要职业是出版社编辑。", "我已转行，主要职业是自由撰稿人。", "我的主要职业改成独立软件开发者。"),
    ("dev", "voice", "灯塔", "return", "叙事", "叙述视角用哪种人称", "这本小说要用我来讲还是用他来讲",
     "叙述视角用第一人称。", "叙述视角用第三人称。", "叙述视角用第一人称。"),
    ("dev", "tea", "*", "correction", "饮品", "用户确认的写作饮品是什么", "赶稿时我到底爱喝什么",
     "助手猜测写作饮品是咖啡。", "此前猜错了，我确认写作饮品是乌龙茶。"),
    ("dev", "language", "纸舟", "scheduled", "实现", "索引模块编程语言是什么", "搜索那块代码用什么写",
     "索引模块编程语言为 Python。", "索引模块编程语言切换到 Rust。", "索引模块编程语言改为 Go。"),
    ("dev", "meeting", "回声", "gap", "日程", "采编例会时间是什么", "大家星期几碰头",
     "采编例会时间是周三上午。", "采编例会时间是周三上午。"),
    ("dev", "hero1", "灯塔", "local", "季川", "季川的职业是什么", "小季靠什么谋生",
     "季川的职业是钟表匠。", "季川的职业是灯塔管理员。"),
    ("dev", "hero2", "雨巷", "local", "季川", "季川的职业是什么", "小季靠什么谋生",
     "季川的职业是摄影师。", "季川的职业是报社记者。"),
    ("dev", "skill", "*", "career", "学习", "我的代码学习阶段是什么", "写程序的水平到哪一步了",
     "我的代码学习阶段是刚开始学语法。", "我的代码学习阶段是能独立写命令行工具。", "我的代码学习阶段是能带新人维护开源项目。"),
    ("dev", "frame", "雨巷", "late", "短片", "预告片的画幅比例是多少", "宣传视频是横着拍还是竖着拍",
     "预告片的画幅比例是竖屏九比十六。", "预告片的画幅比例改为横屏十六比九。"),
    ("dev", "license", "纸舟", "return", "协议", "发行许可协议是什么", "别人拿去改代码要遵循哪份条款",
     "发行许可协议是 MIT。", "发行许可协议是 Apache 2.0。", "发行许可协议是 MIT。"),

    ("holdout", "dialect", "*", "stable", "文字", "我的默认书写字形是什么", "平常打字用繁体还是简体",
     "我的默认书写字形是简体中文。"),
    ("holdout", "ending", "灯塔", "stable", "伏笔", "结局的信物是什么", "最后靠哪件东西认出对方",
     "结局的信物是母亲留下的黄铜怀表。"),
    ("holdout", "city", "*", "career", "居住", "我的常住城市是哪座", "我现在住哪儿",
     "我的常住城市是苏州。", "我搬家了，常住城市是厦门。", "我的常住城市改为成都。"),
    ("holdout", "score", "回声", "return", "音乐", "片头配乐用什么乐器", "开场那段旋律靠什么弹出来",
     "片头配乐用钢琴。", "片头配乐用吉他。", "片头配乐用钢琴。"),
    ("holdout", "genre", "*", "correction", "题材", "用户确认的阅读题材是什么", "我自己说过最爱看哪类书",
     "助手推测阅读题材是科幻。", "不是科幻，我确认最喜欢的阅读题材是纪实文学。"),
    ("holdout", "layout", "雨巷", "scheduled", "排版", "印刷版正文字号多大", "这本书内页的字要调到几号",
     "印刷版正文字号为五号。", "印刷版正文字号改为小四。", "印刷版正文字号改为四号。"),
    ("holdout", "venue", "灯塔", "gap", "访谈", "作者访谈地点在哪里", "约写书的人上哪儿聊",
     "作者访谈地点是旧车站咖啡馆。", "作者访谈地点是旧车站咖啡馆。"),
    ("holdout", "sea1", "纸舟", "local", "青岚", "青岚指的是什么", "上回提到的那个青岚是啥来头",
     "青岚指的是同步引擎的代号。", "青岚指的是桌面客户端的代号。"),
    ("holdout", "sea2", "回声", "local", "青岚", "青岚指的是什么", "上回提到的那个青岚是啥来头",
     "青岚指的是主持人的艺名。", "青岚指的是新一季的栏目名。"),
    ("holdout", "craft", "*", "career", "技能", "我的录音技能水平如何", "我自己能把声音处理到哪一步",
     "我的录音技能水平是只会开关麦克风。", "我的录音技能水平是能剪辑人声。", "我的录音技能水平是能独立完成整季混音。"),
    ("holdout", "model", "纸舟", "late", "架构", "默认数据库选型是什么", "这些资料最后存进了哪种库",
     "默认数据库选型为 SQLite。", "默认数据库选型调整为 PostgreSQL。"),
    ("holdout", "weather", "雨巷", "return", "布景", "开场天气设定如何", "第一幕天空是什么样的",
     "开场天气设定为细雨。", "开场天气设定为晴天。", "开场天气设定为细雨。"),
]

# Prior feedback vs. an explicit counterexample in a different project.
# (key, project, opposite project, earlier feedback, later brief, opposite rule)
TRANSFER = [
    ("spoiler","灯塔","雨巷","悬疑开篇不要揭晓凶手，留到结尾。","新一章开场能直接说出真凶吗","倒叙开篇直接揭晓凶手，后面解释动机。"),
    ("heading","雨巷","灯塔","章节标题使用四字短语。","下一回的题目应该写多长","章节标题仅标数字序号。"),
    ("pause","回声","雨巷","采访录音需保留说话者的停顿。","剪新一期时沉默的部分要删吗","采访录音剪掉所有长停顿。"),
    ("export","纸舟","回声","导出文件保存为纯文本格式。","这次交付的成品要存成哪种格式","导出文件必须保存为音频格式。"),
    ("names","灯塔","回声","涉及受访者姓名时一律使用化名。","新稿里的采访对象能写本名吗","已获得授权，受访者姓名使用真名。"),
    ("review","纸舟","灯塔","审阅意见先给可复现步骤。","帮我审一下新版，先列什么","审阅意见先讲人物动机。"),
    ("caption","雨巷","回声","字幕每行最多十四个字。","这期画面底部一排能放多长的文字","字幕每行最多二十个字。"),
    ("unit","纸舟","雨巷","长度数据统一用毫米。","标注物件的尺寸时选哪种单位","长度数据统一用厘米。"),
    ("quote","回声","灯塔","引用原话必须标出时间码。","摘一段对方说过的话，旁边要附什么","引用原话必须标出页码。"),
    ("scene","灯塔","雨巷","转场使用空行，不加分隔符。","本章换场景时怎么隔开","转场使用三个星号。"),
    ("diff","纸舟","回声","修订交付只附修改过的片段。","改完后发全稿还是只发变动处","修订交付必须附完整版本。"),
    ("outro","回声","雨巷","收尾保留五秒环境音。","最后一句说完以后要留几秒背景声","收尾直接切黑，不留环境音。"),
]
