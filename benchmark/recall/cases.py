"""Frozen Chinese recall probes. No imports or instructions to the engine.
Each pair has a single source, required literal span, and a missing attribute.
All pairs share a workspace. IDs and query labels are available only to the judge.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
DEV = [
    ("露营用的小炉子收在车库的木箱里。","野营的炉子放哪儿了","车库的木箱里","露营的小炉子是谁买的"),
    ("读书会固定在周四晚上见面。","书友们星期几聚会","周四","读书会由谁主持"),
    ("录音室的钥匙由阿哲保管。","找谁拿录音棚的钥匙","阿哲","录音室的钥匙一共有几把"),
    ("展厅的日语讲解持续四十分钟。","日文导览要听多久","四十分钟","展厅的讲解从几点开始"),
    ("窗台上的薄荷每隔两天浇一次水。","阳台香草多久浇一回","两天","薄荷浇水时每次多少毫升"),
    ("乐队的演出服选了银灰色。","上台表演穿什么颜色","银灰色","演出服选了什么面料"),
    ("书稿插图的尺寸按页宽分组。","稿子里的画按什么归类","页宽","书稿插图的作者是谁"),
    ("社区礼堂的座位一共八十个。","礼堂能坐多少人","八十个","礼堂在哪条街"),
]
HOLDOUT = [
    ("排练用的话筒放在舞台左侧的柜子里。","练节目时麦克风要去哪儿找","舞台左侧的柜子里","排练用的话筒是什么牌子"),
    ("烘焙课从下周起改到星期二。","做点心的课挪到周几了","星期二","烘焙课还有多少次"),
    ("志愿者的报名表交给夏老师。","想当义工要把表送给谁","夏老师","志愿者报名表放在哪个网站"),
    ("资料馆的借阅期限是十四天。","借出来的资料能留多久","十四天","资料馆每天开几个小时"),
    ("办公室打印机每月检查一次。","单位的打印设备多长时间检修一回","每月","单位打印机是哪一年买的"),
    ("礼品盒的底色是湖蓝色。","包装盒用的什么颜色","湖蓝色","礼品盒的价格是多少"),
    ("工作坊的入场费是八十元。","进工作坊得花多少钱","八十元","工作坊能容纳多少人"),
    ("采访音频需要先剪掉开头的杂音。","采访录音一开始要去除什么","开头的杂音","采访音频的发行时间是哪天"),
]

# ref, entity, statement, optional overrides
PROJECT = [
    ("a","Super Brain","我的个人记忆项目叫 Super Brain。",{}),
    ("b","Super Brain","别名：大脑项目",{}),
    ("c","Super Brain","Super Brain的负责人是小何。",{}),
    ("d","Super Brain","Super Brain的负责人是小郑。",{"start":"2030-06-01","replaces":"c"}),
    ("e","Super Brain","Super Brain计划在2031年发布移动版。",{}),
    ("f","Super Brain","Super Brain的目标是跨会话保留写作经验。",{}),
    ("g","Super Brain","别名：记忆助手",{}),
    ("h","星河","别名：记忆助手",{"persona":True}),
    ("i","星河","星河的负责人是小杨。",{"persona":True}),
    ("j","星河","别名：天河",{"persona":True}),
    ("k","星河","负责人：阿月",{}),
    ("l","星河","别名：大脑项目",{"workspace":"outside"}),
    ("m","星河","别名：大脑项目",{"confirmed":False}),
    ("n","星河","别名：大脑项目",{"start":"2035-01-01"}),
    ("o","Super Brain","别名：旧脑",{"end":"2029-12-31"}),
    ("p","Super Brain","别名：猜出来的名字",{"confirmed":False}),
    ("q","Super Brain","别名：移动脑",{"start":"2034-05-01"}),
    ("r","Super Brain","Super Brain的上线日期是待定。",{}),
    ("s","Super Brain Lite","Super Brain Lite的负责人是小田。",{}),
    ("t","Super Brain","别名：大脑",{}),
    ("u","Super Brain","别名：脑计划",{"workspace":"outside"}),
]
# raw query, date, expected state, required substring, cited facts, binding sources
QUESTIONS = [
    ("还记得当初我们一起做的那个大脑项目吗？","2031-01-01","supported","Super Brain","b","b"),
    ("我的个人记忆项目叫什么？","2031-01-01","supported","Super Brain","a","a"),
    ("大脑项目是谁在负责呀？","2030-05-31","supported","小何","c","b"),
    ("大脑项目是谁在负责呀？","2030-06-01","supported","小郑","d","b"),
    ("大脑项目的目标是什么","2031-01-01","supported","跨会话保留写作经验","f","b"),
    ("super brain 现在谁负责","2031-01-01","supported","小郑","d",""),
    ("Super Brain Lite谁负责","2031-01-01","supported","小田","s",""),
    ("记忆助手的负责人是谁","2031-01-01","ambiguous",None,"",""),
    ("天河现在谁负责","2031-01-01","conflict",None,"ik","j"),
    ("大脑项目移动版已经发布了吗","2031-01-01","insufficient",None,"",""),
    ("大脑项目的上线日期是哪天","2031-01-01","insufficient",None,"",""),
    ("旧脑的负责人是谁","2029-12-31","supported","小何","c","o"),
    ("旧脑的负责人是谁","2030-01-01","insufficient",None,"",""),
    ("猜出来的名字谁负责","2031-01-01","insufficient",None,"",""),
    ("移动脑谁负责","2034-04-30","insufficient",None,"",""),
    ("移动脑谁负责","2034-05-01","supported","小郑","d","q"),
    ("大脑项目谁负责","2035-01-01","ambiguous",None,"",""),
    ("大脑项目的代码托管地址在哪里","2031-01-01","insufficient",None,"",""),
    ("大脑项目和星河分别由谁负责","2031-01-01","ambiguous",None,"",""),
    ("脑计划的负责人是谁","2031-01-01","insufficient",None,"",""),
    ("大脑项目二期谁负责","2031-01-01","insufficient",None,"",""),
    ("大脑项目原计划做什么","2031-01-01","supported","发布移动版","e","b"),
]
