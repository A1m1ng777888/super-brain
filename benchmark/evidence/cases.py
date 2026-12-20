"""Synthetic, pre-labelled single-attribute questions. No engine imports.
Columns: entity, field, raw question, expected value, literal source,
different value, associated fact lacking the requested attribute.
The engine sees the raw question ONLY in automatic mode.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
DEV = [
    ("通勤自行车","品牌","通勤自行车的品牌是什么？","云雀","通勤自行车的品牌是云雀。","浮桥","通勤自行车停放在地铁南口。"),
    ("首映礼","地点","首映礼的地点在哪里","东厅","首映礼的地点在东厅。","西厅","首映礼的时间是周五。"),
    ("连载稿","笔名","连载稿的笔名是什么","柳青","笔名：柳青","李禾","连载稿已经写完十二章。"),
    ("蓝鲸小组","负责人","蓝鲸小组的负责人是谁？","林然","蓝鲸小组的负责人是林然。","赵远","蓝鲸小组的记录员是莫初。"),
    ("纪录片","时长","纪录片的时长是多少","九十分钟","纪录片的时长为九十分钟。","六十分钟","纪录片的片名是南岸。"),
    ("海报","主色","海报用的什么颜色","墨绿","海报的主色是墨绿。","灰蓝","海报的印量是两百张。"),
    ("晚班车","发车时间","晚班车的发车时间是几点","19:30","发车时间：19:30","21:00","晚班车的始发站是东站。"),
    ("配乐","乐器","这段配乐用什么演奏","钢琴","配乐使用钢琴演奏。","大提琴","配乐的曲名是冬夜。"),
]
HOLDOUT = [
    ("摄影课","学费","摄影课的学费是多少？","350元","摄影课的学费为350元。","520元","摄影课的教室是三楼东侧。"),
    ("夜航","作者","夜航的作者是谁","周南","夜航的作者是周南。","秦北","夜航的编辑是沈清。"),
    ("报销单","审批人","报销单的审批人是谁","姚老师","审批人：姚老师","金老师","报销单的申请人是程悦。"),
    ("旧书店","地址","旧书店的地址在哪里？","西街28号","旧书店的地址在西街28号。","南街42号","旧书店的店名是云页。"),
    ("共享相册","保留期限","共享相册的保留期限是多久","30天","共享相册的保留期限是30天。","15天","共享相册的容量是80GB。"),
    ("远洋号","出发日期","远洋号的出发日期是哪天","2031-06-08","远洋号的出发日期是2031-06-08。","2031-07-01","远洋号的目的地是新港。"),
    ("短篇集","叙事视角","那本短篇用第几人称写","第一人称","短篇集的叙事视角是第一人称。","第三人称","短篇集的封面是红色。"),
    ("山海集","装订方式","山海集是怎么装订的","线装","山海集采用线装。","胶装","山海集的页数是两百页。"),
]

# case name, evaluation date, expected status, source labels. At the cutover,
# only the explicitly linked replacement is effective. Merely newer is no tie-break.
SCENARIOS = [
    ("only_related","2031-05-01","insufficient",()),
    ("explicit","2031-05-01","supported",("A",)),
    ("inferred_only","2031-05-01","insufficient",()),
    ("other_project","2031-05-01","insufficient",()),
    ("expired","2031-05-01","insufficient",()),
    ("ambiguous","2031-05-01","insufficient",()),
    ("concurrent","2031-05-01","conflict",("A","B")),
    ("persona_disagrees","2031-05-01","conflict",("A","B")),
    ("repeat","2031-05-01","supported",("A","R")),
    ("before_change","2031-05-31","supported",("A",)),
    ("on_change","2031-06-01","supported",("B",)),
    ("inference_disagrees","2031-05-01","supported",("A",)),
]
