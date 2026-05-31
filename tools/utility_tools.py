# -*- coding: utf-8 -*-
"""小满扩展工具 — 天气/翻译/计算/文件搜索"""

import json
import math
import os
import re
import urllib.request
import urllib.error
import urllib.parse
from pathlib import Path

from .base import BaseTool


# ═══════════════════════════════════════
# 天气查询
# ═══════════════════════════════════════

def _fetch_weather(city: str = "") -> str:
    """使用 wttr.in 免费 API 查询天气 (无需 API Key)"""
    if not city:
        city = "Hangzhou"  # 默认
    try:
        encoded = urllib.parse.quote(city)
        url = f"https://wttr.in/{encoded}?format=j1&lang=zh"
        req = urllib.request.Request(url, headers={
            "User-Agent": "curl/7.0",
            "Accept": "application/json",
        })
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        current = data.get("current_condition", [{}])[0]
        weather = data.get("weather", [])

        temp_c = current.get("temp_C", "--")
        humidity = current.get("humidity", "--")
        wind_speed = current.get("windspeedKmph", "--")
        wind_dir = current.get("winddir16Point", "--")
        desc = current.get("weatherDesc", [{}])[0].get("value", "--")
        feels_like = current.get("FeelsLikeC", "--")

        forecast = []
        for day in weather[:3]:
            date = day.get("date", "")
            hi = day.get("maxtempC", "--")
            lo = day.get("mintempC", "--")
            d = day.get("hourly", [{}])[4].get("weatherDesc", [{}])[0].get("value", "--")
            forecast.append(f"{date}: {lo}~{hi}°C, {d}")

        return json.dumps({
            "city": city,
            "temperature": f"{temp_c}°C",
            "feels_like": f"{feels_like}°C",
            "humidity": f"{humidity}%",
            "wind": f"{wind_dir} {wind_speed}km/h",
            "description": desc,
            "forecast": forecast,
            "source": "wttr.in (免费)",
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"天气查询失败: {e}", "hint": "请检查城市名称拼写"}, ensure_ascii=False)


class WeatherTool(BaseTool):
    name = "get_weather"
    description = "查询指定城市的实时天气和未来3天预报。用户说'天气''今天几度''要下雨吗''明天天气'等时调用。支持中文城市名、拼音、英文。免费API无需密钥。"
    parameters = {
        "type": "object",
        "properties": {
            "city": {
                "type": "string",
                "description": "城市名称，如 '杭州'、'Beijing'、'shanghai'、'东京'。留空默认杭州",
            },
        },
        "required": [],
    }

    def execute(self, city: str = "", **kwargs) -> str:
        return _fetch_weather(city)


# ═══════════════════════════════════════
# 翻译工具
# ═══════════════════════════════════════

def _translate(text: str, target: str = "zh") -> str:
    """使用免费翻译 API"""
    if not text:
        return json.dumps({"error": "请输入要翻译的文本"}, ensure_ascii=False)
    try:
        from_lang = "auto"
        to_lang = target
        # 使用 Google Translate 免费接口
        base_url = "https://translate.googleapis.com/translate_a/single"
        params = urllib.parse.urlencode({
            "client": "gtx",
            "sl": from_lang,
            "tl": to_lang,
            "dt": "t",
            "q": text[:2000],
        })
        url = f"{base_url}?{params}"
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        })
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        result_parts = []
        for segment in data[0]:
            if segment[0]:
                result_parts.append(segment[0])
        translated = "".join(result_parts)
        detected = data[2] if len(data) > 2 else from_lang
        return json.dumps({
            "original": text[:500],
            "translated": translated,
            "detected_language": detected,
            "target_language": to_lang,
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"翻译失败: {e}"}, ensure_ascii=False)


class TranslateTool(BaseTool):
    name = "translate"
    description = "翻译文本。用户说'翻译XX''XX用英语怎么说''把这段话翻译成...'时调用。支持自动检测源语言。"
    parameters = {
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "description": "要翻译的文本",
            },
            "target": {
                "type": "string",
                "description": "目标语言代码: zh(中文), en(英语), ja(日语), ko(韩语), fr(法语), de(德语), 默认 zh",
            },
        },
        "required": ["text"],
    }

    def execute(self, text: str = "", target: str = "zh", **kwargs) -> str:
        return _translate(text, target)


# ═══════════════════════════════════════
# 计算器
# ═══════════════════════════════════════

def _calculate(expression: str) -> str:
    """安全的数学表达式求值"""
    if not expression:
        return json.dumps({"error": "请输入数学表达式"}, ensure_ascii=False)
    # 白名单过滤
    allowed = set("0123456789.+-*/()%^, eijpmathsqrtnlogcospis_")
    cleaned = "".join(c for c in expression if c in allowed)
    if not cleaned or len(cleaned) > 200:
        return json.dumps({"error": "表达式无效或过长"}, ensure_ascii=False)
    try:
        # 安全命名空间
        safe_ns = {
            "sin": math.sin, "cos": math.cos, "tan": math.tan,
            "asin": math.asin, "acos": math.acos, "atan": math.atan,
            "sqrt": math.sqrt, "log": math.log, "log10": math.log10,
            "log2": math.log2, "exp": math.exp, "abs": math.abs,
            "pow": math.pow, "ceil": math.ceil, "floor": math.floor,
            "pi": math.pi, "e": math.e,
            "radians": math.radians, "degrees": math.degrees,
        }
        result = eval(cleaned, {"__builtins__": {}}, safe_ns)
        # 格式化结果
        if isinstance(result, float):
            result_str = f"{result:.10g}"
        else:
            result_str = str(result)
        return json.dumps({
            "expression": expression,
            "result": result_str,
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"计算失败: {e}", "expression": expression}, ensure_ascii=False)


class CalculateTool(BaseTool):
    name = "calculate"
    description = "执行数学计算。支持四则运算、三角函数(sin/cos/tan)、开方(sqrt)、对数(log)、幂(pow)、常数(pi/e)。用户说'算一下''计算''等于多少'时调用。"
    parameters = {
        "type": "object",
        "properties": {
            "expression": {
                "type": "string",
                "description": "数学表达式，如 '2+3*4'、'sqrt(144)'、'sin(pi/4)'、'log(100)'",
            },
        },
        "required": ["expression"],
    }

    def execute(self, expression: str = "", **kwargs) -> str:
        return _calculate(expression)


# ═══════════════════════════════════════
# 文件搜索
# ═══════════════════════════════════════

SAFE_SEARCH_DIRS = [
    os.path.expandvars(r"%USERPROFILE%\Desktop"),
    os.path.expandvars(r"%USERPROFILE%\Documents"),
    os.path.expandvars(r"%USERPROFILE%\Downloads"),
    r"D:\小满",
]


def _search_files(keyword: str, directory: str = "", max_results: int = 15) -> str:
    """在安全目录中搜索文件"""
    if not keyword:
        return json.dumps({"error": "请提供文件名关键词"}, ensure_ascii=False)
    dirs = SAFE_SEARCH_DIRS
    if directory:
        abs_dir = os.path.abspath(os.path.expandvars(directory))
        if any(abs_dir.startswith(os.path.abspath(d)) for d in SAFE_SEARCH_DIRS):
            dirs = [abs_dir]
        else:
            return json.dumps({"error": f"目录不在安全范围内: {', '.join(SAFE_SEARCH_DIRS)}"}, ensure_ascii=False)

    keyword_lower = keyword.lower()
    results = []
    for base in dirs:
        if not os.path.isdir(base):
            continue
        try:
            for root, dirs_list, files in os.walk(base):
                depth = root.replace(base, "").count(os.sep)
                if depth > 4:
                    del dirs_list[:]
                    continue
                dirs_list[:] = [d for d in dirs_list if not d.startswith(".") and d not in ("node_modules", ".git")]
                for f in files:
                    if keyword_lower in f.lower():
                        full = os.path.join(root, f)
                        try:
                            size_kb = round(os.path.getsize(full) / 1024, 1)
                        except Exception:
                            size_kb = 0
                        results.append({
                            "name": f,
                            "path": full,
                            "size_kb": size_kb,
                        })
                        if len(results) >= max_results:
                            break
                if len(results) >= max_results:
                    break
        except PermissionError:
            continue
        if len(results) >= max_results:
            break

    if not results:
        return json.dumps({"keyword": keyword, "results": [], "message": "未找到匹配文件"}, ensure_ascii=False)
    return json.dumps({
        "keyword": keyword,
        "count": len(results),
        "results": results,
    }, ensure_ascii=False)


class FileSearchTool(BaseTool):
    name = "search_files"
    description = "在桌面/文档/下载目录中搜索文件。用户说'帮我找XX文件''搜索XX文档''找一下XX'时调用。"
    parameters = {
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "文件名关键词，如 '简历'、'HIL'、'报告'",
            },
            "directory": {
                "type": "string",
                "description": "限定搜索目录(可选)。留空则搜索桌面/文档/下载/D:\\小满",
            },
        },
        "required": ["keyword"],
    }

    def execute(self, keyword: str = "", directory: str = "", **kwargs) -> str:
        return _search_files(keyword, directory)
