# -*- coding: utf-8 -*-
"""Web Agent — Playwright 浏览器自动化 Agent（ReAct 循环 + DOM 操作）"""

import json
import re
import urllib.parse


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text)


def _truncate(text: str, max_len: int = 8000) -> str:
    return text[:max_len] + ("...[truncated]" if len(text) > max_len else "")


class WebAgent:
    """自主网页浏览 Agent — ReAct 循环驱动"""

    def __init__(self, orchestrator=None):
        self._orchestrator = orchestrator
        self._browser = None
        self._page = None
        self._history: list[dict] = []
        self._max_steps = 10
        self._safety_mode = True

    @property
    def available(self) -> bool:
        try:
            from playwright.sync_api import sync_playwright
            return True
        except ImportError:
            return False

    def _ensure_browser(self):
        if self._browser is not None:
            return
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=False)
        self._page = self._browser.new_page()

    def close(self):
        if self._browser:
            try:
                self._browser.close()
            except Exception:
                pass
        if hasattr(self, "_pw"):
            try:
                self._pw.stop()
            except Exception:
                pass
        self._browser = None
        self._page = None

    def navigate(self, url: str) -> str:
        if not self.available:
            return '{"error": "Playwright 未安装。请运行: pip install playwright && playwright install chromium"}'
        try:
            self._ensure_browser()
            self._page.goto(url, timeout=30000)
            title = self._page.title()
            self._history.append({"action": "navigate", "url": url, "title": title})
            content = self._get_page_text()
            return json.dumps({"title": title, "url": self._page.url,
                               "content": _truncate(content, 5000)},
                              ensure_ascii=False)
        except Exception as e:
            return json.dumps({"error": f"页面加载失败: {e}"}, ensure_ascii=False)

    def _get_page_text(self) -> str:
        try:
            self._page.wait_for_load_state("domcontentloaded", timeout=10000)
            return self._page.evaluate("""() => {
                const main = document.querySelector('main, article, .content, #content, body');
                if (!main) return '';
                const clone = main.cloneNode(true);
                const remove = clone.querySelectorAll('script, style, nav, footer, header, .sidebar, .ad, noscript, iframe, svg, img, video');
                remove.forEach(el => el.remove());
                return clone.textContent.replace(/\\s{3,}/g, '\\n').trim();
            }""")
        except Exception:
            return self._page.content() or ""

    def find_and_click(self, selector: str) -> str:
        try:
            self._page.wait_for_selector(selector, timeout=5000)
            self._page.click(selector)
            self._history.append({"action": "click", "selector": selector})
            return f"已点击: {selector}"
        except Exception as e:
            return json.dumps({"error": f"点击失败 {selector}: {e}"}, ensure_ascii=False)

    def type_into(self, selector: str, text: str) -> str:
        try:
            self._page.wait_for_selector(selector, timeout=5000)
            self._page.fill(selector, text)
            self._history.append({"action": "type", "selector": selector,
                                  "text": text[:100]})
            return f"已输入: {selector}"
        except Exception as e:
            return json.dumps({"error": f"输入失败 {selector}: {e}"}, ensure_ascii=False)

    def extract_text(self, selector: str = "body") -> str:
        try:
            element = self._page.query_selector(selector)
            if element:
                return element.text_content() or ""
            return f'{{"error": "未找到元素: {selector}"}}'
        except Exception as e:
            return json.dumps({"error": f"提取失败: {e}"}, ensure_ascii=False)

    def screenshot(self) -> bytes:
        if not self._page:
            return b""
        return self._page.screenshot(full_page=False)

    def search_and_summarize(self, query: str) -> str:
        """在百度搜索并总结结果"""
        if not self.available:
            return '{"error": "Playwright 未安装"}'
        try:
            self._ensure_browser()
            encoded = urllib.parse.quote(query)
            url = f"https://www.baidu.com/s?wd={encoded}"
            self._page.goto(url, timeout=15000)
            self._page.wait_for_timeout(2000)
            results = self._page.evaluate("""() => {
                const items = document.querySelectorAll('.result, .c-container, [srcid]');
                return Array.from(items).slice(0, 10).map(el => ({
                    title: el.querySelector('h3')?.textContent || '',
                    snippet: el.querySelector('.c-abstract, .content-right_8Zs40')?.textContent || '',
                    url: el.querySelector('a')?.href || ''
                }));
            }""")
            text_results = "\n\n".join(
                f"{i + 1}. {r['title']}\n   {r['snippet'][:300]}\n   {r['url']}"
                for i, r in enumerate(results) if r["title"]
            )
            self._history.append({"action": "search", "query": query,
                                  "results": len(results)})
            return _truncate(text_results, 5000)
        except Exception as e:
            return json.dumps({"error": f"搜索失败: {e}"}, ensure_ascii=False)

    def read_and_analyze(self, url: str, prompt: str = "") -> str:
        """打开网页，提取内容，可选LLM分析"""
        nav = self.navigate(url)
        try:
            nav_data = json.loads(nav)
            if "error" in nav_data:
                return nav
        except json.JSONDecodeError:
            return nav
        content = self._get_page_text()
        clean = _strip_html(content)
        clean = re.sub(r"\n{3,}", "\n\n", clean).strip()

        if prompt and self._orchestrator:
            try:
                resp = self._orchestrator.chat([{
                    "role": "user",
                    "content": f"分析以下网页内容，按提示回答问题。\n\n提示: {prompt}\n\n网页内容:\n{_truncate(clean, 4000)}",
                }], task="chat", temperature=0.5, max_tokens=500)
                summary = resp.choices[0].message.content
                return json.dumps({"title": self._page.title(),
                                   "url": self._page.url,
                                   "analysis": summary,
                                   "content_length": len(clean)},
                                  ensure_ascii=False)
            except Exception as e:
                pass

        return json.dumps({"title": self._page.title(), "url": self._page.url,
                           "content": _truncate(clean, 5000),
                           "content_length": len(clean)},
                          ensure_ascii=False)

    def execute_task(self, task: str, max_steps: int = 10) -> str:
        """ReAct 循环: 给定自然语言任务，自主规划并执行网页操作"""
        if not self.available:
            return '{"error": "Playwright 未安装"}'
        if not self._orchestrator:
            return '{"error": "需要 LLM orchestrator"}'

        self._ensure_browser()
        self._max_steps = max_steps
        results = []

        for step_num in range(max_steps):
            page_text = self._get_page_text()
            current_url = self._page.url
            current_title = self._page.title()

            prompt = f"""你是网页操作助手。当前任务: {task}

当前页面: {current_title} ({current_url})
页面内容摘要: {_truncate(page_text, 2000)}

请决定下一步操作。输出 JSON:
{{"action": "navigate|click|type|extract|done", "selector": "CSS选择器", "text": "输入的文字", "url": "目标URL", "reason": "操作理由"}}

已完成步骤: {json.dumps(self._history, ensure_ascii=False)}
剩余步数: {max_steps - step_num - 1}"""

            try:
                resp = self._orchestrator.chat([{
                    "role": "user", "content": prompt,
                }], task="chat", temperature=0.3, max_tokens=400)
                decision_text = resp.choices[0].message.content
                decision = json.loads(decision_text)
            except Exception:
                break

            action = decision.get("action", "done")
            reason = decision.get("reason", "")

            if action == "done":
                results.append({"step": step_num + 1, "action": "done",
                                "reason": reason})
                break
            elif action == "navigate":
                url = decision.get("url", "")
                result = self.navigate(url)
                results.append({"step": step_num + 1, "action": "navigate",
                                "url": url, "result": result[:200]})
            elif action == "click":
                selector = decision.get("selector", "")
                result = self.find_and_click(selector)
                results.append({"step": step_num + 1, "action": "click",
                                "selector": selector, "result": result})
            elif action == "type":
                selector = decision.get("selector", "")
                text = decision.get("text", "")
                result = self.type_into(selector, text)
                results.append({"step": step_num + 1, "action": "type",
                                "selector": selector, "result": result})
            elif action == "extract":
                selector = decision.get("selector", "body")
                result = self.extract_text(selector)
                results.append({"step": step_num + 1, "action": "extract",
                                "result": result[:500]})
            else:
                results.append({"step": step_num + 1, "action": "unknown",
                                "raw": decision_text[:200]})

            self._page.wait_for_timeout(1000)

        return json.dumps({"task": task, "steps": len(results),
                           "results": results}, ensure_ascii=False)

    def get_history(self) -> list[dict]:
        return self._history


class WebAgentTool:
    """供 Agent 调用的 Web Agent 工具包装"""

    def __init__(self, orchestrator=None):
        self._agent = WebAgent(orchestrator)

    def search(self, query: str) -> str:
        return self._agent.search_and_summarize(query)

    def read_page(self, url: str, prompt: str = "") -> str:
        return self._agent.read_and_analyze(url, prompt)

    def browse(self, task: str) -> str:
        return self._agent.execute_task(task, max_steps=8)

    @property
    def available(self) -> bool:
        return self._agent.available
