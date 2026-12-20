"""Synthetic corrections and labelled checks, frozen before implementation.
No feedback text is taken from personal records.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
# scene, confirmed alias, nearby scene, unrelated scene, aspect, old, new, revised
SEEDS = [
    ("小说章节润色","长篇章节校订","润色小说新章节","设备检修表","叙述视角","全知视角","第一人称","第三人称限知"),
    ("短片字幕校对","短片字幕审校","检查短视频字幕","晚餐购物单","标点","全角句号","不加句号","保留原标点"),
    ("周报撰写","每周工作汇报","整理本周工作总结","小说人物卡","开头","工作流水账","本周主要风险","本周结论"),
    ("播客文案","音频节目介绍","撰写播客简介","售后维修单","开场","嘉宾履历","听众问题","一句引语"),
    ("技术文档翻译","技术手册汉化","翻译开发说明","剧本对白","产品名","翻译产品名","保留英文原名","使用双语名"),
    ("会议纪要","会议记录整理","总结会议决定","照片调色","任务字段","只写事项","注明负责人","注明负责人和期限"),
    ("书评编辑","图书评论修改","改写一篇读后书评","服务器配置","剧透","直接揭晓结局","避免剧透","提前标记剧透"),
    ("海报设计","宣传画设计","设计一张宣传海报","备份脚本维护","配色","高饱和红色","低饱和蓝色","黑白配色"),
    ("访谈整理","采访稿编辑","整理人物采访","餐厅菜单排版","口头语","删除所有停顿","保留自然停顿","只删重复语气词"),
    ("代码评审","代码审查","检查合并请求中的代码","活动主持词","顺序","先谈排版","先看行为变化","先看测试结果"),
    ("课程讲义编写","课程讲稿准备","写教学讲义","海边旅行规划","例题","先给公式","先给实际例子","先给问题"),
    ("展览导览词","展厅解说稿","编写展品讲解词","健身计划","术语","堆叠术语","用日常语言","术语后附解释"),
]

# scenario, expected disposition, exact supporting source(s). Each event sequence
# is read on a fixed date with an independent workspace per subject.
CHECKS = [
    ("same_item", "apply", "I"),
    ("different_item", "none", ""),
    ("no_item", "none", ""),
    ("new_draft", "apply", "A"),
    ("approved_alias", "apply", "A"),
    ("different_project", "none", ""),
    ("different_aspect", "none", ""),
    ("unrelated_scene", "none", ""),
    ("unapproved_nearby", "none", ""),
    ("before_start", "none", ""),
    ("last_valid_day", "apply", "A"),
    ("expired", "none", ""),
    ("before_revision", "apply", "A"),
    ("revision_day", "apply", "B"),
    ("revision_expired", "none", ""),
    ("exception_here", "apply", "I"),
    ("exception_elsewhere", "apply", "A"),
    ("conflicting_rules", "conflict", "AC"),
    ("conflict_resolved", "apply", "A"),
    ("before_review", "apply", "A"),
    ("review_due", "review", "A"),
    ("withdrawn", "none", ""),
    ("withdrawal_history", "apply", "A"),
]
