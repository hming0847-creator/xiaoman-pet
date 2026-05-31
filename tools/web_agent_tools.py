# -*- coding: utf-8 -*-
"""Web Agent 工具 — Agent 可调用浏览器上网功能"""

from tools.base import BaseTool
from web_agent import WebAgentTool


_agent = None


def _get_agent():
    global _agent
    if _agent is None:
        from orchestrator import ModelOrchestrator
        _agent = WebAgentTool(ModelOrchestrator())
    return _agent


class WebSearch(BaseTool):
    name = "web_search"
    description = "在百度搜索指定关键词并返回结果摘要"
    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "搜索关键词",
            },
        },
        "required": ["query"],
    }

    def execute(self, query: str = "") -> str:
        if not query:
            return '{"error": "缺少 query 参数"}'
        agent = _get_agent()
        if not agent.available:
            return '{"error": "Playwright 未安装，请运行: pip install playwright && playwright install chromium"}'
        return agent.search(query)


class WebReadPage(BaseTool):
    name = "web_read_page"
    description = "打开指定URL并提取页面主要内容，可附带分析提示"
    parameters = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "要打开的网页URL",
            },
            "prompt": {
                "type": "string",
                "description": "可选的分析提示，如'总结这篇文章的要点'",
            },
        },
        "required": ["url"],
    }

    def execute(self, url: str = "", prompt: str = "") -> str:
        if not url:
            return '{"error": "缺少 url 参数"}'
        agent = _get_agent()
        if not agent.available:
            return '{"error": "Playwright 未安装"}'
        return agent.read_page(url, prompt)


class WebBrowse(BaseTool):
    name = "web_browse"
    description = "自主浏览网页完成任务，如'打开GitHub trending页面，列出前5个项目'"
    parameters = {
        "type": "object",
        "properties": {
            "task": {
                "type": "string",
                "description": "要执行的浏览器任务描述",
            },
        },
        "required": ["task"],
    }

    def execute(self, task: str = "") -> str:
        if not task:
            return '{"error": "缺少 task 参数"}'
        agent = _get_agent()
        if not agent.available:
            return '{"error": "Playwright 未安装"}'
        return agent.browse(task)
