# -*- coding: utf-8 -*-
"""Agent 模式触发关键词 — 桌面版和手机版共用"""

import re

AGENT_KEYWORDS = [
    "帮我", "查", "搜", "搜索", "研究", "了解", "整理", "汇报",
    "打开", "启动", "提醒", "几点", "几号", "日期", "时间", "星期",
    "天气", "内存", "空间", "磁盘", "cpu", "系统", "状态",
    "运行", "执行", "命令", "ip", "网络", "ipconfig", "ping",
    "任务", "进程", "文件", "文件夹", "桌面", "文档",
    "修bug", "修复", "报错", "出错", "错误",
    "放歌", "播放", "听歌", "音乐", "唱", "来首", "来点", "点歌",
    "窗口", "切换", "最小化", "最大化", "关闭窗口",
    "点击", "右键", "双击", "拖", "拖拽", "滚动", "鼠标",
    "输入", "打字", "快捷键", "复制", "粘贴", "撤销",
    "音量", "声音", "静音", "锁屏", "关机", "重启", "休眠",
    "剪贴板", "浏览器打开", "网址", "链接打开",
]

# 短 ASCII 关键词（<=3 字符）需词边界匹配，避免 "ip" 匹配 "strip" 等
_SHORT_ASCII_RE = re.compile(
    r'(?<![a-z])(?:' + '|'.join(
        re.escape(kw) for kw in AGENT_KEYWORDS if kw.isascii() and len(kw) <= 3
    ) + r')(?![a-z])'
) if any(kw.isascii() and len(kw) <= 3 for kw in AGENT_KEYWORDS) else None


def needs_agent(text: str) -> bool:
    tl = text.lower()
    for kw in AGENT_KEYWORDS:
        # 短 ASCII 关键词由正则统一处理
        if kw.isascii() and len(kw) <= 3:
            continue
        if kw in tl:
            return True
    if _SHORT_ASCII_RE and _SHORT_ASCII_RE.search(tl):
        return True
    if text.strip().endswith("?") or text.strip().endswith("？"):
        return True
    return False
