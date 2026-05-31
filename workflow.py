# -*- coding: utf-8 -*-
"""工作流引擎 — JSON 格式定义多步自动化流程"""

import json
from datetime import datetime
from pathlib import Path

WORKFLOW_DIR = Path(__file__).parent / "workflows"


class Step:
    """单个工作流步骤"""

    def __init__(self, data: dict):
        self.tool = data.get("tool", "")
        self.args = data.get("args", {})
        self.action = data.get("action", "")
        self.template = data.get("template", "")

    def to_dict(self) -> dict:
        return {"tool": self.tool, "args": self.args,
                "action": self.action, "template": self.template}


class Workflow:
    """一个工作流定义"""

    def __init__(self, data: dict):
        self.name = data.get("name", "未命名")
        self.description = data.get("description", "")
        self.trigger_type = data.get("trigger", {}).get("type", "manual")
        self.trigger_value = data.get("trigger", {}).get("value", "")
        self.steps = [Step(s) for s in data.get("steps", [])]
        self.enabled = data.get("enabled", True)
        self._last_run: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "trigger": {"type": self.trigger_type, "value": self.trigger_value},
            "steps": [s.to_dict() for s in self.steps],
            "enabled": self.enabled,
        }

    @property
    def last_run(self) -> str:
        return self._last_run

    def mark_run(self):
        self._last_run = datetime.now().isoformat()


class WorkflowEngine:
    """工作流引擎 — 加载/执行/调度"""

    def __init__(self, tool_executor=None):
        WORKFLOW_DIR.mkdir(parents=True, exist_ok=True)
        self._workflows: dict[str, Workflow] = {}
        self._tool_executor = tool_executor
        self._running = False
        self._load_all()

    def _load_all(self):
        self._workflows.clear()
        if not WORKFLOW_DIR.exists():
            return
        for f in WORKFLOW_DIR.glob("*.json"):
            try:
                with open(f, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, list):
                    for item in data:
                        wf = Workflow(item)
                        self._workflows[wf.name] = wf
                else:
                    wf = Workflow(data)
                    self._workflows[wf.name] = wf
            except (json.JSONDecodeError, Exception) as e:
                print(f"[Workflow] 加载 {f.name} 失败: {e}")

    def list_workflows(self) -> list[dict]:
        return [{"name": w.name, "description": w.description,
                 "trigger": w.trigger_type, "steps": len(w.steps),
                 "enabled": w.enabled, "last_run": w.last_run}
                for w in self._workflows.values()]

    def run(self, name: str, variables: dict = None) -> dict:
        wf = self._workflows.get(name)
        if not wf:
            return {"error": f"工作流不存在: {name}", "results": []}

        results = []
        vars_dict = variables or {}

        for i, step in enumerate(wf.steps):
            step_result = {"step": i + 1, "tool": step.tool, "status": "ok"}

            args = dict(step.args)
            for k, v in args.items():
                if isinstance(v, str) and "{" in v:
                    args[k] = v.format(**vars_dict)

            try:
                if step.action == "summarize":
                    output = "".join(r.get("output", "") for r in results)
                    if step.template:
                        step_result["output"] = step.template.format(
                            results=output, **vars_dict,
                        )
                elif self._tool_executor and step.tool:
                    output = self._tool_executor(step.tool, args)
                    step_result["output"] = output
                    vars_dict[f"step{i + 1}"] = output
                else:
                    step_result["status"] = "skipped"
                    step_result["output"] = f"工具 {step.tool} 不可用"
            except Exception as e:
                step_result["status"] = "error"
                step_result["error"] = str(e)

            results.append(step_result)

        wf.mark_run()
        return {"workflow": name, "results": results}

    def get_sample_workflows(self) -> list[dict]:
        """返回内置示例工作流"""
        return [
            {
                "name": "morning_briefing",
                "description": "晨间简报：获取新闻+天气+日程",
                "trigger": {"type": "time", "value": "09:00"},
                "steps": [
                    {"tool": "get_time", "args": {}},
                    {"tool": "deep_search", "args": {"query": "今日重要财经新闻"}},
                    {"action": "summarize", "template": "早上好！{results}"},
                ],
            },
            {
                "name": "market_close_summary",
                "description": "收盘总结：获取当日市场数据",
                "trigger": {"type": "time", "value": "15:05"},
                "steps": [
                    {"tool": "get_time", "args": {}},
                    {"tool": "screenshot_region", "args": {"x": 0, "y": 0, "w": 800, "h": 600}},
                ],
            },
        ]

    def save_sample(self, name: str):
        """将示例工作流保存到 workflows/ 目录"""
        samples = {s["name"]: s for s in self.get_sample_workflows()}
        if name not in samples:
            return f'{{"error": "没有示例: {name}"}}'
        path = WORKFLOW_DIR / f"{name}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(samples[name], f, ensure_ascii=False, indent=2)
        self._load_all()
        return f"已创建示例工作流: {name}"
