# -*- coding: utf-8 -*-
"""小满桌宠 - 工具注册表 (Agent 可调用的外部能力)"""

import json
import os
import platform
import re
import subprocess
import threading
import urllib.request
import urllib.error
from datetime import datetime
from typing import Any, Callable, Optional

import psutil

# ── 桌面操控库 ──
try:
    import pyautogui
    _PYAUTOGUI = True
except ImportError:
    pyautogui = None
    _PYAUTOGUI = False

try:
    import pygetwindow as gw
    _PYGETWINDOW = True
except ImportError:
    gw = None
    _PYGETWINDOW = False

try:
    import pyperclip
    _PYPERCLIP = True
except ImportError:
    pyperclip = None
    _PYPERCLIP = False

import webbrowser
import shutil
import ctypes

# ── 安全确认机制 ──
_dangerous_ops_approved = False


def approve_dangerous_ops():
    global _dangerous_ops_approved
    _dangerous_ops_approved = True


def reject_dangerous_ops():
    global _dangerous_ops_approved
    _dangerous_ops_approved = False


def _require_approval(action_desc: str, details: str = ""):
    """危险操作安全门。返回 None=放行，返回 JSON=需确认"""
    global _dangerous_ops_approved
    if _dangerous_ops_approved:
        _dangerous_ops_approved = False
        return None
    return json.dumps({
        "requires_confirmation": True,
        "action": action_desc,
        "details": details,
        "message": f"[安全确认] 即将执行: {action_desc}。请回复'可以'或'确认'来继续。",
    }, ensure_ascii=False)

# ═══════════════════════════════════════
# 记忆管理器引用 (由 core.py 初始化时注入)
# ═══════════════════════════════════════

_memory_manager = None

def set_memory_manager(mgr):
    global _memory_manager
    _memory_manager = mgr

# ═══════════════════════════════════════
# 工具定义 → DeepSeek function calling 格式
# ═══════════════════════════════════════

SHELL_WHITELIST = {
    "dir", "echo", "type", "find", "where", "ipconfig", "ping",
    "systeminfo", "whoami", "hostname", "ver", "date", "time",
    "tasklist", "netstat", "nslookup", "tracert", "pathping",
    "getmac", "arp", "route", "chcp", "set", "title",
}

SAFE_PATHS = [
    os.path.expandvars(r"%USERPROFILE%\Desktop"),
    os.path.expandvars(r"%USERPROFILE%\Documents"),
    os.path.expandvars(r"%USERPROFILE%\Downloads"),
]


def _is_safe_path(path: str) -> bool:
    """检查路径是否在安全范围内"""
    abs_path = os.path.abspath(path)
    for safe in SAFE_PATHS:
        if abs_path.startswith(os.path.abspath(safe)):
            return True
    return False


# ═══════════════════════════════════════
# 工具实现
# ═══════════════════════════════════════

def _tool_get_current_time() -> str:
    now = datetime.now()
    weekday_cn = ["一", "二", "三", "四", "五", "六", "日"]
    return json.dumps({
        "datetime": now.strftime("%Y-%m-%d %H:%M:%S"),
        "weekday": f"星期{weekday_cn[now.weekday()]}",
        "timestamp": int(now.timestamp()),
    }, ensure_ascii=False)


def _tool_get_system_status() -> str:
    cpu = psutil.cpu_percent(interval=0.5)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("C:\\")
    return json.dumps({
        "cpu_percent": cpu,
        "memory_total_gb": round(mem.total / (1024**3), 1),
        "memory_used_gb": round(mem.used / (1024**3), 1),
        "memory_percent": mem.percent,
        "disk_total_gb": round(disk.total / (1024**3), 1),
        "disk_used_gb": round(disk.used / (1024**3), 1),
        "disk_percent": disk.percent,
    }, ensure_ascii=False)


def _tool_search_web(query: str) -> str:
    try:
        from ddgs import DDGS
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=5))
        if not results:
            return json.dumps({"results": [], "message": "未找到相关结果"}, ensure_ascii=False)
        out = []
        for r in results:
            out.append({
                "title": r.get("title", ""),
                "snippet": r.get("body", "")[:300],
                "url": r.get("href", ""),
            })
        return json.dumps({"results": out}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": str(e), "results": []}, ensure_ascii=False)


def _extract_text(html: str) -> str:
    """使用 trafilatura 专业提取正文，正则作为降级"""
    text = ""
    try:
        import trafilatura
        text = trafilatura.extract(html, include_links=False, include_images=False,
                                    include_tables=False, favor_precision=True) or ""
    except Exception:
        pass
    if text and len(text) > 100:
        return text.strip()
    # 降级: 正则提取
    html = re.sub(r'<(script|style|noscript|header|nav|footer|aside)[^>]*>.*?</\1>', '', html, flags=re.DOTALL | re.IGNORECASE)
    html = re.sub(r'<!--.*?-->', '', html, flags=re.DOTALL)
    html = re.sub(r'<[^>]+>', ' ', html)
    html = html.replace('&nbsp;', ' ').replace('&lt;', '<').replace('&gt;', '>')
    html = html.replace('&amp;', '&').replace('&quot;', '"')
    html = re.sub(r'[ \t]+', ' ', html)
    html = re.sub(r'\n{3,}', '\n\n', html)
    return html.strip()


def _fetch_page(url: str, timeout: int = 8) -> str:
    """抓取网页 HTML 并返回提取的文本"""
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "text/html,application/xhtml+xml",
        })
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except Exception:
        return ""
    for enc in ("utf-8", "gbk", "gb2312", "latin-1"):
        try:
            return _extract_text(raw.decode(enc))
        except (UnicodeDecodeError, LookupError):
            continue
    return ""


def _tool_fetch_webpage(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        return json.dumps({"error": "URL 必须以 http:// 或 https:// 开头"}, ensure_ascii=False)
    text = _fetch_page(url)
    if not text or len(text) < 30:
        return json.dumps({"url": url, "content": text or "", "warning": "页面内容较少或无法访问"}, ensure_ascii=False)
    truncated = text[:4000]
    if len(text) > 4000:
        truncated += f"\n\n... (共 {len(text)} 字符，已截断前 4000)"
    return json.dumps({"url": url, "content": truncated, "length": len(text)}, ensure_ascii=False)


def _tool_deep_search(query: str, sub_queries: str = "") -> str:
    """升级版深度搜索: 多查询词 + 5结果/查询 + 专业正文提取 + 去重"""
    all_queries = [query.strip()]
    if sub_queries:
        all_queries.extend([q.strip() for q in sub_queries.split(",") if q.strip() and q.strip() != query.strip()])

    # Step 1: 多查询搜索，去重
    seen_urls = set()
    all_results = []
    try:
        from ddgs import DDGS
        with DDGS() as ddgs:
            for q in all_queries[:3]:  # 最多 3 个查询
                try:
                    for r in ddgs.text(q, max_results=5):
                        url = r.get("href", "")
                        if url and url.startswith("http") and url not in seen_urls:
                            seen_urls.add(url)
                            all_results.append({
                                "title": r.get("title", ""),
                                "url": url,
                                "snippet": r.get("body", "")[:300],
                            })
                except Exception:
                    continue
    except Exception as e:
        return json.dumps({"error": f"搜索失败: {e}", "query": query}, ensure_ascii=False)

    if not all_results:
        return json.dumps({"query": query, "results": [], "message": "未找到相关结果"}, ensure_ascii=False)

    # Step 2: 批量抓取页面 (最多 8 个来源)
    sources = []
    for r in all_results[:8]:
        content = _fetch_page(r["url"])
        if content and len(content) > 100:
            sources.append({
                "title": r["title"],
                "url": r["url"],
                "snippet": r["snippet"],
                "content": content[:3500],
                "length": len(content),
            })

    if not sources:
        # 所有页面都抓取失败，返回摘要
        return json.dumps({
            "query": query,
            "searched_queries": all_queries,
            "source_count": 0,
            "sources": [{"title": r["title"], "url": r["url"], "snippet": r["snippet"], "content": ""} for r in all_results[:5]],
            "summary": "页面抓取失败，以下为搜索摘要：\n" + "\n".join(
                f"- {r['title']}: {r['snippet'][:150]}" for r in all_results[:5]
            ),
        }, ensure_ascii=False)

    # Step 3: 按信息量排序（内容越长排越前）
    sources.sort(key=lambda s: s["length"], reverse=True)

    # Step 4: 生成综合摘要
    summary_parts = []
    for i, s in enumerate(sources[:5]):
        preview = s["content"][:400].replace("\n", " ").strip()
        summary_parts.append(f"[{i+1}] {s['title']}\n  {preview}...")

    return json.dumps({
        "query": query,
        "searched_queries": all_queries,
        "source_count": len(sources),
        "sources": sources,
        "summary": "\n\n".join(summary_parts),
    }, ensure_ascii=False)


def _tool_open_application(app_name: str) -> str:
    common_apps = {
        "记事本": "notepad.exe",
        "notepad": "notepad.exe",
        "计算器": "calc.exe",
        "calculator": "calc.exe",
        "画图": "mspaint.exe",
        "paint": "mspaint.exe",
        "资源管理器": "explorer.exe",
        "explorer": "explorer.exe",
        "任务管理器": "taskmgr.exe",
        "cmd": "cmd.exe",
        "终端": "cmd.exe",
        "浏览器": "start msedge.exe",
        "edge": "start msedge.exe",
        "chrome": "start chrome.exe",
        "vscode": "code",
        "code": "code",
    }
    cmd = common_apps.get(app_name.lower(), app_name)
    try:
        if cmd.startswith("start "):
            os.system(cmd)
        else:
            subprocess.Popen(cmd, shell=True)
        return json.dumps({"success": True, "app": app_name, "message": f"已启动 {app_name}"}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"success": False, "app": app_name, "error": str(e)}, ensure_ascii=False)


def _tool_set_reminder(minutes: int, message: str) -> str:
    seconds = max(1, min(minutes, 120)) * 60  # 最多 2 小时

    def _notify():
        try:
            from win10toast import ToastNotifier
            ToastNotifier().show_toast("小满提醒", message, duration=8, threaded=True)
        except Exception:
            pass

    timer = threading.Timer(seconds, _notify)
    timer.daemon = True
    timer.start()
    return json.dumps({
        "success": True,
        "minutes": minutes,
        "message": message,
        "will_notify_at": datetime.now().strftime("%H:%M:%S"),
    }, ensure_ascii=False)


def _tool_run_shell(command: str) -> str:
    exe_name = command.strip().split()[0].lower() if command.strip() else ""
    if exe_name and exe_name not in SHELL_WHITELIST:
        return json.dumps({
            "blocked": True,
            "command": command,
            "reason": f"命令 '{exe_name}' 不在安全白名单中。允许的命令: {', '.join(sorted(SHELL_WHITELIST))}",
        }, ensure_ascii=False)

    try:
        result = subprocess.run(
            command, shell=True, capture_output=True, text=True,
            timeout=15, cwd=SAFE_PATHS[0],
        )
        output = (result.stdout + result.stderr)[:3000]
        return json.dumps({
            "success": True,
            "command": command,
            "exit_code": result.returncode,
            "output": output or "(无输出)",
        }, ensure_ascii=False)
    except subprocess.TimeoutExpired:
        return json.dumps({"success": False, "command": command, "error": "命令执行超时(>15秒)"}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"success": False, "command": command, "error": str(e)}, ensure_ascii=False)


from vision import VisionEngine, ImageGenerator
from music import search_music, get_audio_url

_vision = VisionEngine()

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
ALLOWED_DIRS = [
    PROJECT_DIR,
    os.path.expandvars(r"%USERPROFILE%\Desktop"),
    os.path.expandvars(r"%USERPROFILE%\Documents"),
    r"D:\小满",
]


def _check_path(path: str) -> str:
    """检查路径安全性，返回绝对路径或空字符串"""
    abs_path = os.path.abspath(os.path.expandvars(path))
    for allowed in ALLOWED_DIRS:
        if abs_path.startswith(os.path.abspath(allowed)):
            return abs_path
    return ""


def _tool_read_file(path: str = "", start_line: int = 0, num_lines: int = 200) -> str:
    """读取文件内容，返回带行号的内容"""
    abs_path = _check_path(path)
    if not abs_path:
        return json.dumps({"error": f"安全限制: 只能读取以下目录的文件: {', '.join(ALLOWED_DIRS)}"}, ensure_ascii=False)
    if not os.path.isfile(abs_path):
        return json.dumps({"error": f"文件不存在: {path}"}, ensure_ascii=False)
    if os.path.getsize(abs_path) > 2 * 1024 * 1024:
        return json.dumps({"error": "文件过大 (>2MB)，请用 run_shell 查看部分内容"}, ensure_ascii=False)
    try:
        with open(abs_path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        total = len(lines)
        chunk = lines[start_line:start_line + num_lines]
        numbered = []
        for i, line in enumerate(chunk):
            numbered.append(f"{start_line + i + 1:4d}| {line.rstrip()}")
        return json.dumps({
            "path": abs_path,
            "total_lines": total,
            "start_line": start_line + 1,
            "end_line": start_line + len(chunk),
            "content": "\n".join(numbered),
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"读取失败: {e}"}, ensure_ascii=False)


def _tool_write_file(path: str = "", content: str = "") -> str:
    """写入文件内容（仅限项目目录），自动备份"""
    abs_path = _check_path(path)
    if not abs_path:
        return json.dumps({"error": f"安全限制: 只能写入以下目录的文件: {', '.join(ALLOWED_DIRS)}"}, ensure_ascii=False)
    # 备份
    backup_path = abs_path + ".bak"
    try:
        if os.path.isfile(abs_path):
            with open(abs_path, "r", encoding="utf-8", errors="replace") as f:
                original = f.read()
            with open(backup_path, "w", encoding="utf-8") as f:
                f.write(original)
        with open(abs_path, "w", encoding="utf-8") as f:
            f.write(content)
        size = os.path.getsize(abs_path)
        return json.dumps({
            "success": True,
            "path": abs_path,
            "size": size,
            "backup": backup_path,
            "message": f"已写入 {abs_path} ({size} 字节)，备份保存至 {backup_path}",
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"写入失败: {e}", "path": abs_path}, ensure_ascii=False)


def _tool_take_screenshot() -> str:
    """截取当前屏幕并返回 base64 图片"""
    try:
        img = _vision.capture_screen()
        b64 = _vision.image_to_base64(img, quality=50)
        # 返回缩略信息（完整 base64 太长不适合传给 LLM，前端直接显示用）
        return json.dumps({
            "success": True,
            "width": img.size[0],
            "height": img.size[1],
            "base64_preview": b64[:200] + "...",
            "message": f"已截取屏幕 ({img.size[0]}x{img.size[1]})，可以让我分析图片内容了",
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"截图失败: {e}"}, ensure_ascii=False)


def _tool_analyze_image(prompt: str = "请描述这张截图的内容") -> str:
    """截取屏幕并用 Gemini 分析"""
    try:
        img = _vision.capture_screen()
        result = _vision.analyze(img, prompt)
        return json.dumps({
            "analysis": result,
            "screen_size": f"{img.size[0]}x{img.size[1]}",
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"图片分析失败: {e}"}, ensure_ascii=False)


def _tool_generate_image(prompt: str = "", style: str = "anime") -> str:
    """使用 Pollinations.ai 生成图片"""
    if not prompt:
        return json.dumps({"error": "请提供图片描述"}, ensure_ascii=False)
    try:
        if style == "realistic":
            url = ImageGenerator.generate_realistic(prompt)
        else:
            url = ImageGenerator.generate_anime(prompt)
        return json.dumps({
            "success": True,
            "prompt": prompt,
            "style": style,
            "url": url,
            "message": f"已生成{style}风格图片: {url}",
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"图片生成失败: {e}"}, ensure_ascii=False)


def _tool_save_image(url: str = "", filename: str = "", base64_data: str = "") -> str:
    """保存图片到 D:\\小满，支持 URL 下载或 base64 数据"""
    if not filename:
        filename = f"image_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    if not filename.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")):
        filename += ".png"
    save_path = os.path.join(r"D:\小满", filename)
    abs_path = _check_path(save_path)
    if not abs_path:
        return json.dumps({"error": f"保存路径不安全: {save_path}"}, ensure_ascii=False)

    try:
        if url:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            })
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
        elif base64_data:
            # 支持 data URI 或纯 base64
            if base64_data.startswith("data:"):
                _, b64_part = base64_data.split(",", 1)
            else:
                b64_part = base64_data
            import base64 as b64_module
            data = b64_module.b64decode(b64_part)
        else:
            return json.dumps({"error": "请提供 url 或 base64_data"}, ensure_ascii=False)

        with open(abs_path, "wb") as f:
            f.write(data)
        size_kb = round(len(data) / 1024, 1)
        return json.dumps({
            "success": True,
            "path": abs_path,
            "size_kb": size_kb,
            "message": f"图片已保存到 {abs_path} ({size_kb} KB)",
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"保存图片失败: {e}"}, ensure_ascii=False)


def _tool_save_screenshot(filename: str = "") -> str:
    """截图并直接保存到 D:\\小满"""
    if not filename:
        filename = f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    if not filename.endswith(".png"):
        filename += ".png"
    save_path = os.path.join(r"D:\小满", filename)
    abs_path = _check_path(save_path)
    if not abs_path:
        return json.dumps({"error": f"保存路径不安全: {save_path}"}, ensure_ascii=False)

    try:
        img = _vision.capture_screen()
        img.save(abs_path, "PNG")
        size_kb = round(os.path.getsize(abs_path) / 1024, 1)
        return json.dumps({
            "success": True,
            "path": abs_path,
            "size_kb": size_kb,
            "width": img.size[0],
            "height": img.size[1],
            "message": f"截图已保存到 {abs_path} ({img.size[0]}x{img.size[1]}, {size_kb} KB)",
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"保存截图失败: {e}"}, ensure_ascii=False)


def _tool_search_music(query: str = "", max_results: int = 5) -> str:
    """搜索音乐"""
    if not query:
        return json.dumps({"error": "请提供歌曲名称或关键词"}, ensure_ascii=False)
    try:
        songs = search_music(query, max_results)
        if songs and "error" in songs[0]:
            return json.dumps({"error": songs[0]["error"], "query": query}, ensure_ascii=False)
        return json.dumps({
            "query": query,
            "count": len(songs),
            "songs": songs,
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"搜索失败: {e}"}, ensure_ascii=False)


def _tool_get_play_url(video_id: str = "") -> str:
    """获取歌曲的播放链接"""
    if not video_id:
        return json.dumps({"error": "请提供 video_id"}, ensure_ascii=False)
    try:
        url = get_audio_url(video_id)
        if not url:
            return json.dumps({"error": "获取播放链接失败，请尝试其他歌曲"}, ensure_ascii=False)
        return json.dumps({
            "success": True,
            "video_id": video_id,
            "audio_url": url,
            "message": "已获取播放链接，正在播放...",
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"获取播放链接失败: {e}"}, ensure_ascii=False)


def _tool_remember(content: str = "", memory_type: str = "user_fact", importance: int = 5) -> str:
    """记住一条用户信息"""
    if not content:
        return json.dumps({"error": "请提供要记住的内容"}, ensure_ascii=False)
    if not _memory_manager:
        return json.dumps({"error": "记忆系统未初始化"}, ensure_ascii=False)
    try:
        mid = _memory_manager.add_memory(content, memory_type, importance)
        return json.dumps({
            "success": True,
            "id": mid,
            "content": content,
            "type": memory_type,
            "message": f"已记住: {content}",
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"记忆保存失败: {e}"}, ensure_ascii=False)


def _tool_recall(query: str = "", memory_type: str = "", top_k: int = 5) -> str:
    """回忆关于用户的信息"""
    if not _memory_manager:
        return json.dumps({"error": "记忆系统未初始化"}, ensure_ascii=False)
    try:
        mt = memory_type if memory_type else None
        results = _memory_manager.search(query, top_k, mt)
        simplified = []
        for r in results:
            simplified.append({
                "id": r["id"],
                "text": r["text"],
                "type": r["type"],
                "importance": r["importance"],
                "score": r.get("score", 0),
            })
        return json.dumps({
            "query": query,
            "count": len(simplified),
            "memories": simplified,
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"回忆失败: {e}"}, ensure_ascii=False)


def _tool_search_memory(query: str = "", memory_type: str = "") -> str:
    """搜索记忆库"""
    if not query:
        return json.dumps({"error": "请提供搜索关键词"}, ensure_ascii=False)
    return _tool_recall(query, memory_type, 10)


def _tool_forget(memory_id: str = "") -> str:
    """删除一条记忆"""
    if not memory_id:
        return json.dumps({"error": "请提供要删除的记忆 ID"}, ensure_ascii=False)
    if not _memory_manager:
        return json.dumps({"error": "记忆系统未初始化"}, ensure_ascii=False)
    try:
        ok = _memory_manager.delete_memory(memory_id)
        return json.dumps({
            "success": ok,
            "id": memory_id,
            "message": "已删除" if ok else "未找到该记忆",
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"删除失败: {e}"}, ensure_ascii=False)


def _tool_memory_stats() -> str:
    """查看记忆统计"""
    if not _memory_manager:
        return json.dumps({"total": 0, "message": "记忆系统未初始化"}, ensure_ascii=False)
    try:
        stats = _memory_manager.stats()
        return json.dumps(stats, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"获取统计失败: {e}"}, ensure_ascii=False)


def _tool_learn(content: str = "", path: str = "") -> str:
    """从文本或文件批量学习知识"""
    if not _memory_manager:
        return json.dumps({"error": "记忆系统未初始化"}, ensure_ascii=False)

    if path:
        abs_path = _check_path(path)
        if not abs_path:
            return json.dumps({"error": f"安全限制: 只能读取以下目录的文件: {', '.join(ALLOWED_DIRS)}"}, ensure_ascii=False)
        if not os.path.isfile(abs_path):
            return json.dumps({"error": f"文件不存在: {path}"}, ensure_ascii=False)
        if os.path.getsize(abs_path) > 500 * 1024:
            return json.dumps({"error": "文件过大 (>500KB)，请分段学习"}, ensure_ascii=False)
        try:
            with open(abs_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            source = path
        except Exception as e:
            return json.dumps({"error": f"读取文件失败: {e}"}, ensure_ascii=False)
    elif content:
        source = "用户提供"
    else:
        return json.dumps({"error": "请提供 content（学习内容）或 path（文件路径）"}, ensure_ascii=False)

    if len(content) < 20:
        return json.dumps({"error": "内容太短，至少需要 20 个字符"}, ensure_ascii=False)

    try:
        result = _memory_manager.learn_from_text(content, source)
        return json.dumps({
            "success": True,
            "learned": result.get("learned", 0),
            "source": source,
            "message": f"已从材料中学习并记住 {result.get('learned', 0)} 条知识",
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"学习失败: {e}"}, ensure_ascii=False)


# ═══════════════════════════════════════
# 桌面操控工具 — 小满 Pro
# ═══════════════════════════════════════

# 常见应用名 → exe 映射
_COMMON_APPS = {
    "记事本": "notepad.exe", "notepad": "notepad.exe",
    "计算器": "calc.exe", "calculator": "calc.exe",
    "画图": "mspaint.exe", "paint": "mspaint.exe",
    "资源管理器": "explorer.exe", "explorer": "explorer.exe",
    "任务管理器": "taskmgr.exe",
    "cmd": "cmd.exe", "终端": "cmd.exe", "命令提示符": "cmd.exe",
    "powershell": "powershell.exe", "ps": "powershell.exe",
    "edge": "start msedge.exe", "浏览器": "start msedge.exe",
    "vscode": "code", "code": "code",
    "设置": "start ms-settings:", "控制面板": "control",
    "截图工具": "snippingtool.exe",
}

# 常见应用安装路径搜索列表
_APP_SEARCH_DIRS = [
    os.path.expandvars("%ProgramFiles%"),
    os.path.expandvars("%ProgramFiles(x86)%"),
    os.path.expandvars("%LOCALAPPDATA%"),
    os.path.expandvars("%LOCALAPPDATA%\\Programs"),
    os.path.expandvars("%APPDATA%"),
    os.path.expandvars("%USERPROFILE%\\Documents"),
    "D:\\",
]

# 应用名到子路径的搜索映射 (没有固定路径时用)
_APP_SEARCH_PATHS = {
    "微信": [r"Tencent\WeChat\WeChat.exe", r"Tencent\WeChat\Weixin.exe"],
    "wechat": [r"Tencent\WeChat\WeChat.exe", r"Tencent\WeChat\Weixin.exe"],
    "steam": [r"Steam\Steam.exe"],
    "qq": [r"Tencent\QQ\Bin\QQ.exe", r"Tencent\QQNT\QQ.exe"],
    "chrome": [r"Google\Chrome\Application\chrome.exe"],
    "谷歌": [r"Google\Chrome\Application\chrome.exe"],
    "wps": [r"Kingsoft\WPS Office\wps.exe"],
    "word": [r"Microsoft Office\root\Office16\WINWORD.EXE", r"Microsoft Office\WINWORD.EXE"],
    "excel": [r"Microsoft Office\root\Office16\EXCEL.EXE", r"Microsoft Office\EXCEL.EXE"],
    "网易云": [r"Netease\CloudMusic\cloudmusic.exe"],
    "网易云音乐": [r"Netease\CloudMusic\cloudmusic.exe"],
    "vscode": [r"Microsoft VS Code\Code.exe"],
}

# 额外搜索的 exe 名称（处理名称不匹配的情况）
_ALT_EXE_NAMES = {
    "微信": ["WeChat.exe", "Weixin.exe", "wechat.exe", "weixin.exe"],
    "wechat": ["WeChat.exe", "Weixin.exe", "wechat.exe", "weixin.exe"],
    "steam": ["Steam.exe", "steam.exe"],
    "qq": ["QQ.exe", "qq.exe"],
}


def _find_app(app_name: str) -> Optional[str]:
    """智能搜索应用路径"""
    key = app_name.lower().strip()
    # 1. 查映射表
    if key in _COMMON_APPS:
        cmd = _COMMON_APPS[key]
        # 如果是 start 开头的，先尝试搜索实际路径
        if cmd.startswith("start "):
            inner = cmd[6:]
            found = _search_app_path(inner)
            if found:
                return found
        # 如果映射结果是短名，尝试用 shutil.which 找到完整路径
        if cmd and not os.path.isabs(cmd) and not cmd.startswith("start "):
            full = shutil.which(cmd)
            if full:
                return full
        return cmd
    # 2. PATH 搜索
    found = shutil.which(app_name)
    if found:
        return found
    found = shutil.which(app_name + ".exe")
    if found:
        return found
    # 3. 搜索已知安装路径
    if key in _APP_SEARCH_PATHS:
        for subpath in _APP_SEARCH_PATHS[key]:
            for base in _APP_SEARCH_DIRS:
                full = os.path.join(base, subpath)
                if os.path.isfile(full):
                    return full
    # 4. 按替代名称广泛搜索
    search_names = _ALT_EXE_NAMES.get(key, [])
    if not search_names:
        search_names = [app_name if app_name.lower().endswith(".exe") else app_name + ".exe"]
    for name in search_names:
        found = _search_app_path(name)
        if found:
            return found
    # 5. 最后尝试 startfile（通过 Windows 文件关联打开）
    return None


def _search_app_path(name: str) -> Optional[str]:
    """在常见目录中搜索应用（限制深度，避免全盘扫描）"""
    search_name = name if name.lower().endswith(".exe") else name + ".exe"
    search_lower = search_name.lower()
    for base in _APP_SEARCH_DIRS:
        if not os.path.isdir(base):
            continue
        try:
            for root, dirs, files in os.walk(base):
                depth = root.replace(base, "").count(os.sep)
                if depth > 3:
                    del dirs[:]
                    continue
                # 跳过明显不相关的目录以加速
                dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "bin", "logs")]
                for f in files:
                    if f.lower() == search_lower:
                        return os.path.join(root, f)
        except PermissionError:
            continue
    return None


def _tool_launch_application(app_name: str = "", wait: bool = False) -> str:
    """智能启动应用"""
    if not app_name:
        return json.dumps({"error": "请指定要启动的应用名称"}, ensure_ascii=False)
    try:
        cmd = _find_app(app_name)
        if cmd and cmd.startswith("start "):
            os.system(cmd)
            return json.dumps({"success": True, "app": app_name, "message": f"已启动 {app_name}"}, ensure_ascii=False)
        elif cmd:
            if wait:
                subprocess.run(cmd, shell=True, timeout=30)
            else:
                subprocess.Popen(cmd, shell=True)
            return json.dumps({"success": True, "app": app_name, "message": f"已启动 {app_name}"}, ensure_ascii=False)
        else:
            # 最后尝试 startfile
            try:
                os.startfile(app_name)
                return json.dumps({"success": True, "app": app_name, "message": f"已打开 {app_name}"}, ensure_ascii=False)
            except Exception:
                return json.dumps({
                    "error": f"找不到应用 '{app_name}'，请确认应用已安装或提供完整路径。可尝试的映射: {', '.join(list(_COMMON_APPS.keys())[:15])}...",
                }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"启动失败: {e}"}, ensure_ascii=False)


def _tool_list_windows(filter: str = "") -> str:
    """列出所有可见窗口"""
    if not _PYGETWINDOW:
        return json.dumps({"error": "窗口管理库未安装，请运行: pip install pygetwindow"}, ensure_ascii=False)
    try:
        all_wins = gw.getAllWindows()
        visible = []
        for w in all_wins:
            if not w.title.strip():
                continue
            if filter and filter.lower() not in w.title.lower():
                continue
            visible.append({
                "title": w.title[:80],
                "left": w.left, "top": w.top,
                "width": w.width, "height": w.height,
                "minimized": w.isMinimized,
                "maximized": w.isMaximized,
            })
        visible.sort(key=lambda x: x["title"].lower())
        if filter and not visible:
            return json.dumps({"windows": [], "message": f"没有标题包含 '{filter}' 的窗口"}, ensure_ascii=False)
        return json.dumps({"windows": visible[:30], "count": len(visible)}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"获取窗口列表失败: {e}"}, ensure_ascii=False)


def _tool_focus_window(title: str = "") -> str:
    """聚焦/切换到指定窗口"""
    if not _PYGETWINDOW:
        return json.dumps({"error": "窗口管理库未安装"}, ensure_ascii=False)
    if not title:
        return json.dumps({"error": "请指定窗口标题"}, ensure_ascii=False)
    try:
        matches = gw.getWindowsWithTitle(title)
        if not matches:
            return json.dumps({"error": f"找不到标题包含 '{title}' 的窗口，先用 list_windows 查看"}, ensure_ascii=False)
        win = matches[0]
        if win.isMinimized:
            win.restore()
        win.activate()
        return json.dumps({
            "success": True, "title": win.title,
            "message": f"已切换到: {win.title}",
            "matches": len(matches),
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"切换窗口失败: {e}"}, ensure_ascii=False)


def _tool_control_window(title: str = "", action: str = "") -> str:
    """窗口控制：最小化/最大化/恢复/关闭"""
    if not _PYGETWINDOW:
        return json.dumps({"error": "窗口管理库未安装"}, ensure_ascii=False)
    if not title or action not in ("minimize", "maximize", "restore", "close"):
        return json.dumps({"error": "请指定 title 和 action(minimize/maximize/restore/close)"}, ensure_ascii=False)
    # 关闭操作需要确认
    if action == "close":
        gate = _require_approval(f"关闭窗口: {title}", f"将关闭标题包含 '{title}' 的窗口")
        if gate:
            return gate
    try:
        matches = gw.getWindowsWithTitle(title)
        if not matches:
            return json.dumps({"error": f"找不到标题包含 '{title}' 的窗口"}, ensure_ascii=False)
        win = matches[0]
        if action == "minimize":
            win.minimize()
        elif action == "maximize":
            win.maximize()
        elif action == "restore":
            win.restore()
        elif action == "close":
            win.close()
        return json.dumps({"success": True, "action": action, "title": win.title}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"窗口操作失败: {e}"}, ensure_ascii=False)


def _tool_open_url(url: str = "") -> str:
    """在默认浏览器打开网页"""
    if not url:
        return json.dumps({"error": "请指定网址"}, ensure_ascii=False)
    if not url.startswith("http"):
        # 拒绝非 HTTP 协议
        if "://" in url and not url.startswith("https://"):
            return json.dumps({"error": f"安全限制: 不支持的协议"}, ensure_ascii=False)
        url = "https://" + url
    try:
        webbrowser.open(url)
        return json.dumps({"success": True, "url": url, "message": f"已在浏览器打开 {url}"}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"打开网页失败: {e}"}, ensure_ascii=False)


def _tool_clipboard_control(action: str = "read", text: str = "") -> str:
    """读写剪贴板"""
    if not _PYPERCLIP:
        return json.dumps({"error": "剪贴板库未安装，请运行: pip install pyperclip"}, ensure_ascii=False)
    try:
        if action == "read":
            content = pyperclip.paste()
            if not content:
                return json.dumps({"content": "", "message": "剪贴板为空"}, ensure_ascii=False)
            return json.dumps({"content": content[:5000], "length": len(content)}, ensure_ascii=False)
        elif action == "write":
            pyperclip.copy(text)
            return json.dumps({"success": True, "message": f"已写入 {len(text)} 个字符到剪贴板"}, ensure_ascii=False)
        else:
            return json.dumps({"error": "action 必须为 read 或 write"}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"剪贴板操作失败: {e}"}, ensure_ascii=False)


def _tool_volume_control(action: str = "up", value: int = 5) -> str:
    """控制系统音量"""
    if not _PYAUTOGUI:
        return json.dumps({"error": "pyautogui 未安装"}, ensure_ascii=False)
    try:
        if action == "up":
            times = max(1, min(value, 50))
            for _ in range(times):
                pyautogui.press("volumeup")
            return json.dumps({"success": True, "action": "up", "times": times, "message": f"音量提高约 {times * 2}%"}, ensure_ascii=False)
        elif action == "down":
            times = max(1, min(value, 50))
            for _ in range(times):
                pyautogui.press("volumedown")
            return json.dumps({"success": True, "action": "down", "times": times, "message": f"音量降低约 {times * 2}%"}, ensure_ascii=False)
        elif action == "mute":
            pyautogui.press("volumemute")
            return json.dumps({"success": True, "action": "mute", "message": "已切换静音状态"}, ensure_ascii=False)
        elif action == "set_level":
            # 近似设置：先静音再调高
            pyautogui.press("volumemute")
            pyautogui.press("volumemute")  # 取消静音
            target = max(0, min(value, 100))
            presses = target // 2
            for _ in range(presses):
                pyautogui.press("volumeup")
            return json.dumps({"success": True, "action": "set_level", "target": target, "message": f"音量已近似设置为 {target}%（约 {presses} 次按键）"}, ensure_ascii=False)
        else:
            return json.dumps({"error": "action 必须为 up/down/mute/set_level"}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"音量控制失败: {e}"}, ensure_ascii=False)


def _tool_mouse_move(x: int = 0, y: int = 0, duration: float = 0.3) -> str:
    """移动鼠标到指定坐标"""
    if not _PYAUTOGUI:
        return json.dumps({"error": "pyautogui 未安装"}, ensure_ascii=False)
    try:
        screen_w, screen_h = pyautogui.size()
        x = max(0, min(x, screen_w))
        y = max(0, min(y, screen_h))
        pyautogui.moveTo(x, y, duration=duration)
        return json.dumps({"success": True, "position": {"x": x, "y": y}, "screen": f"{screen_w}x{screen_h}"}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"鼠标移动失败: {e}"}, ensure_ascii=False)


def _tool_mouse_click(button: str = "left", clicks: int = 1, x: int = -1, y: int = -1) -> str:
    """鼠标点击"""
    if not _PYAUTOGUI:
        return json.dumps({"error": "pyautogui 未安装"}, ensure_ascii=False)
    if button not in ("left", "right", "middle"):
        return json.dumps({"error": "button 必须为 left/right/middle"}, ensure_ascii=False)
    try:
        if x >= 0 and y >= 0:
            pyautogui.click(x, y, clicks=clicks, button=button)
            pos = {"x": x, "y": y}
        else:
            pyautogui.click(clicks=clicks, button=button)
            pos = {"x": pyautogui.position().x, "y": pyautogui.position().y}
        return json.dumps({"success": True, "button": button, "clicks": clicks, "position": pos}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"鼠标点击失败: {e}"}, ensure_ascii=False)


def _tool_mouse_scroll(amount: int = 3) -> str:
    """鼠标滚轮滚动"""
    if not _PYAUTOGUI:
        return json.dumps({"error": "pyautogui 未安装"}, ensure_ascii=False)
    try:
        amount = max(-100, min(amount, 100))
        pyautogui.scroll(amount)
        direction = "上" if amount > 0 else "下"
        return json.dumps({"success": True, "amount": amount, "direction": direction}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"滚轮失败: {e}"}, ensure_ascii=False)


def _tool_mouse_drag(x: int = 0, y: int = 0, duration: float = 0.5, button: str = "left") -> str:
    """鼠标拖拽"""
    if not _PYAUTOGUI:
        return json.dumps({"error": "pyautogui 未安装"}, ensure_ascii=False)
    try:
        screen_w, screen_h = pyautogui.size()
        x = max(0, min(x, screen_w))
        y = max(0, min(y, screen_h))
        pyautogui.dragTo(x, y, duration=duration, button=button)
        return json.dumps({"success": True, "to": {"x": x, "y": y}, "button": button}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"拖拽失败: {e}"}, ensure_ascii=False)


def _tool_type_text(text: str = "", interval: float = 0.02) -> str:
    """模拟键盘输入文字"""
    gate = _require_approval(f"输入文本: {text[:60]}{'...' if len(text) > 60 else ''}", f"将在当前焦点窗口输入 {len(text)} 个字符")
    if gate:
        return gate
    if not _PYAUTOGUI:
        return json.dumps({"error": "pyautogui 未安装"}, ensure_ascii=False)
    if not text:
        return json.dumps({"error": "请指定要输入的文本"}, ensure_ascii=False)
    try:
        # 给用户 0.3 秒确认焦点
        pyautogui.sleep(0.3)
        pyautogui.write(text, interval=interval)
        return json.dumps({"success": True, "length": len(text), "message": f"已输入 {len(text)} 个字符"}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"输入失败: {e}"}, ensure_ascii=False)


def _tool_press_keys(keys: str = "") -> str:
    """模拟键盘快捷键"""
    gate = _require_approval(f"按下快捷键: {keys.upper()}", "")
    if gate:
        return gate
    if not _PYAUTOGUI:
        return json.dumps({"error": "pyautogui 未安装"}, ensure_ascii=False)
    if not keys:
        return json.dumps({"error": "请指定组合键，如 'ctrl+c'"}, ensure_ascii=False)
    try:
        parts = [k.strip().lower() for k in keys.split("+")]
        # 标准化键名
        key_map = {
            "control": "ctrl", "cmd": "win", "command": "win", "windows": "win",
            "escape": "esc", "return": "enter", "pageup": "pgup", "pagedown": "pgdn",
            "arrowup": "up", "arrowdown": "down", "arrowleft": "left", "arrowright": "right",
        }
        normalized = [key_map.get(p, p) for p in parts]
        # 检查不可模拟的系统组合键
        if "ctrl" in normalized and "alt" in normalized and "del" in normalized:
            return json.dumps({"error": "Ctrl+Alt+Del 被 Windows 系统拦截，无法模拟"}, ensure_ascii=False)
        pyautogui.hotkey(*normalized)
        return json.dumps({"success": True, "keys": keys, "normalized": "+".join(normalized)}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"按键失败: {e}"}, ensure_ascii=False)


def _tool_system_operation(action: str = "lock", force: bool = False) -> str:
    """系统操作：锁屏/休眠/关机/重启"""
    if action not in ("lock", "sleep", "shutdown", "restart"):
        return json.dumps({"error": "action 必须为 lock/sleep/shutdown/restart"}, ensure_ascii=False)

    action_names = {"lock": "锁定屏幕", "sleep": "休眠", "shutdown": "关机", "restart": "重启"}
    desc = action_names.get(action, action)

    # 锁屏不需要确认，其他都要
    if action != "lock" and not force:
        gate = _require_approval(desc, "此操作影响系统运行状态")
        if gate:
            return gate

    try:
        if action == "lock":
            ctypes.windll.user32.LockWorkStation()
            return json.dumps({"success": True, "action": "lock", "message": "屏幕已锁定"}, ensure_ascii=False)
        elif action == "sleep":
            subprocess.run("rundll32.exe powrprof.dll,SetSuspendState 0,1,0", shell=True, timeout=10)
            return json.dumps({"success": True, "action": "sleep", "message": "系统正在进入休眠"}, ensure_ascii=False)
        elif action == "shutdown":
            subprocess.run('shutdown /s /t 60 /c "小满发起的关机操作，60秒后执行"', shell=True, timeout=10)
            return json.dumps({
                "success": True, "action": "shutdown",
                "message": "已发起关机倒计时(60秒)，如需取消请运行 shutdown /a",
            }, ensure_ascii=False)
        elif action == "restart":
            subprocess.run('shutdown /r /t 60 /c "小满发起的重启操作，60秒后执行"', shell=True, timeout=10)
            return json.dumps({
                "success": True, "action": "restart",
                "message": "已发起重启倒计时(60秒)，如需取消请运行 shutdown /a",
            }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"系统操作失败: {e}"}, ensure_ascii=False)


# ═══════════════════════════════════════
# 工具注册表
# ═══════════════════════════════════════

class ToolInfo:
    """工具元数据 + 执行器"""
    def __init__(self, name: str, description: str, parameters: dict, executor: Callable):
        self.name = name
        self.description = description
        self.parameters = parameters
        self.executor = executor

    def to_openai_spec(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    def execute(self, **kwargs) -> str:
        return self.executor(**kwargs)


TOOLS = [
    ToolInfo(
        name="get_current_time",
        description="获取当前日期时间、星期几。当用户问'几点了''今天几号''星期几'时调用。",
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
        },
        executor=_tool_get_current_time,
    ),
    ToolInfo(
        name="get_system_status",
        description="获取电脑系统状态：CPU使用率、内存使用量、磁盘剩余空间。当用户问'内存够不够''电脑卡不卡''还有多少空间'时调用。",
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
        },
        executor=_tool_get_system_status,
    ),
    ToolInfo(
        name="deep_search",
        description="""深度搜索：多查询词搜索 + 自动抓取 + 专业正文提取 + 去重排序。
大杀器 - 一次调用完成搜索和内容提取，返回最多8个来源的完整内容(每篇3500字符)。
特别适合'查资料''研究''了解新事物''搜索并整理''汇报'等需要深入信息的场景。

**多轮深挖策略**：
1. 先用一个宽泛查询调用 deep_search
2. 分析结果中缺少什么信息
3. 再用 sub_queries 参数填入 1-2 个精准补充查询词，再次调用 deep_search
4. 最后综合两轮结果形成完整汇报""",
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "主搜索关键词，建议用空格分隔多个关键词（如'自动驾驶 最新进展 2026'）",
                },
                "sub_queries": {
                    "type": "string",
                    "description": "补充查询词，逗号分隔。用于多角度搜索（如'自动驾驶 法规政策, 自动驾驶 商业化'）。留空则只搜主查询词",
                },
            },
            "required": ["query"],
        },
        executor=_tool_deep_search,
    ),
    ToolInfo(
        name="fetch_webpage",
        description="抓取指定网页的完整文本内容。当你知道具体 URL 需要阅读时使用，例如 deep_search 结果中的某个来源需要更详细内容时。",
        parameters={
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "要抓取的网页 URL，必须以 http:// 或 https:// 开头",
                },
            },
            "required": ["url"],
        },
        executor=_tool_fetch_webpage,
    ),
    ToolInfo(
        name="launch_application",
        description="打开 Windows 应用程序。智能搜索常用应用路径。支持: 记事本、计算器、画图、任务管理器、cmd、终端、浏览器、Chrome、Edge、VS Code、微信、QQ、Steam、WPS、Word、Excel、设置、控制面板等。用户说'打开XX''启动XX'时调用。",
        parameters={
            "type": "object",
            "properties": {
                "app_name": {
                    "type": "string",
                    "description": "应用名称，如 '记事本'、'Chrome'、'微信'、'VS Code'。支持常用名或完整路径。",
                },
                "wait": {
                    "type": "boolean",
                    "description": "是否等待程序启动完成再返回，默认 false",
                },
            },
            "required": ["app_name"],
        },
        executor=_tool_launch_application,
    ),
    ToolInfo(
        name="list_windows",
        description="列出桌面上所有可见窗口。用户说'看看开了哪些窗口''列出窗口''有哪些程序在运行'时调用。可选的 filter 参数可过滤窗口标题。",
        parameters={
            "type": "object",
            "properties": {
                "filter": {
                    "type": "string",
                    "description": "可选，过滤标题包含该关键词的窗口。留空返回所有可见窗口。",
                },
            },
            "required": [],
        },
        executor=_tool_list_windows,
    ),
    ToolInfo(
        name="focus_window",
        description="切换/聚焦到指定窗口。用户说'切换到XX''打开XX窗口''调到XX'时调用。",
        parameters={
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "窗口标题关键词，支持部分匹配，如 '记事本'、'Chrome'、'VS Code'",
                },
            },
            "required": ["title"],
        },
        executor=_tool_focus_window,
    ),
    ToolInfo(
        name="control_window",
        description="控制窗口状态：最小化、最大化、恢复、关闭。用户说'最小化这个窗口''最大化''关闭窗口'时调用。",
        parameters={
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "窗口标题关键词",
                },
                "action": {
                    "type": "string",
                    "enum": ["minimize", "maximize", "restore", "close"],
                    "description": "minimize=最小化, maximize=最大化, restore=恢复, close=关闭",
                },
            },
            "required": ["title", "action"],
        },
        executor=_tool_control_window,
    ),
    ToolInfo(
        name="open_url",
        description="在默认浏览器打开网址。用户说'打开XX网站''帮我打开链接''浏览器打开XX'时调用。",
        parameters={
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "要打开的完整网址，如 'https://www.bilibili.com'",
                },
            },
            "required": ["url"],
        },
        executor=_tool_open_url,
    ),
    ToolInfo(
        name="clipboard_control",
        description="读写系统剪贴板。用户说'帮我复制''读取剪贴板''把这段文字复制到剪贴板'时调用。",
        parameters={
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["read", "write"],
                    "description": "read=读取剪贴板当前文本, write=写入文本到剪贴板",
                },
                "text": {
                    "type": "string",
                    "description": "action=write 时要写入的文本内容",
                },
            },
            "required": ["action"],
        },
        executor=_tool_clipboard_control,
    ),
    ToolInfo(
        name="volume_control",
        description="控制系统音量。用户说'声音大一点''音量调小''静音''音量调到50'时调用。使用虚拟媒体键操作。",
        parameters={
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["up", "down", "mute", "set_level"],
                    "description": "up=提高, down=降低, mute=切换静音, set_level=近似设置到指定级别",
                },
                "value": {
                    "type": "integer",
                    "description": "action=up/down 时表示按压次数(每次约2%)，action=set_level 时表示目标级别 0-100",
                },
            },
            "required": ["action"],
        },
        executor=_tool_volume_control,
    ),
    ToolInfo(
        name="mouse_move",
        description="移动鼠标到指定屏幕坐标。用户说'把鼠标移到XX''移动到屏幕中间'时调用。",
        parameters={
            "type": "object",
            "properties": {
                "x": {"type": "integer", "description": "目标 X 坐标(像素)"},
                "y": {"type": "integer", "description": "目标 Y 坐标(像素)"},
                "duration": {"type": "number", "description": "移动动画持续秒数，默认 0.3"},
            },
            "required": ["x", "y"],
        },
        executor=_tool_mouse_move,
    ),
    ToolInfo(
        name="mouse_click",
        description="鼠标点击。用户说'点击''左键/右键''双击'时调用。可指定坐标也可在当前位置点击。",
        parameters={
            "type": "object",
            "properties": {
                "button": {"type": "string", "enum": ["left", "right", "middle"], "description": "鼠标按键，默认 left"},
                "clicks": {"type": "integer", "description": "1=单击, 2=双击，默认 1"},
                "x": {"type": "integer", "description": "X 坐标(可选)，不指定则在当前位置点击"},
                "y": {"type": "integer", "description": "Y 坐标(可选)，不指定则在当前位置点击"},
            },
            "required": [],
        },
        executor=_tool_mouse_click,
    ),
    ToolInfo(
        name="mouse_scroll",
        description="鼠标滚轮滚动。用户说'往下滚''往上翻''滚动页面'时调用。",
        parameters={
            "type": "object",
            "properties": {
                "amount": {
                    "type": "integer",
                    "description": "滚动量。正数向上滚，负数向下滚，如 5 表示上滚 5 格，-3 下滚 3 格",
                },
            },
            "required": ["amount"],
        },
        executor=_tool_mouse_scroll,
    ),
    ToolInfo(
        name="mouse_drag",
        description="鼠标拖拽。用户说'拖过去''把XX拖到'时调用。",
        parameters={
            "type": "object",
            "properties": {
                "x": {"type": "integer", "description": "目标 X 坐标"},
                "y": {"type": "integer", "description": "目标 Y 坐标"},
                "duration": {"type": "number", "description": "拖拽秒数，默认 0.5"},
                "button": {"type": "string", "enum": ["left", "right"], "description": "默认 left"},
            },
            "required": ["x", "y"],
        },
        executor=_tool_mouse_drag,
    ),
    ToolInfo(
        name="type_text",
        description="模拟键盘输入文字到当前焦点窗口。用户说'帮我打字''输入XX''帮我填'时调用。注意：执行前会请求用户确认，并提示用户先点击目标输入框。",
        parameters={
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "要输入的文本内容"},
                "interval": {"type": "number", "description": "每个字符之间的间隔秒数，默认 0.02。中文输入建议 0.05"},
            },
            "required": ["text"],
        },
        executor=_tool_type_text,
    ),
    ToolInfo(
        name="press_keys",
        description="模拟键盘快捷键。用户说'复制''粘贴''截图''撤销''显示桌面''切换窗口'或任何快捷键操作时调用。执行前会请求用户确认。",
        parameters={
            "type": "object",
            "properties": {
                "keys": {
                    "type": "string",
                    "description": "组合键，用+连接。如 'ctrl+c'(复制)、'ctrl+v'(粘贴)、'alt+tab'(切换窗口)、'win+d'(显示桌面)、'ctrl+z'(撤销)、'alt+f4'(关闭窗口)、'win+shift+s'(截图)",
                },
            },
            "required": ["keys"],
        },
        executor=_tool_press_keys,
    ),
    ToolInfo(
        name="system_operation",
        description="系统操作：锁定屏幕、休眠、关机、重启。用户说'锁屏''关机''重启''休眠'时调用。关机/重启有60秒延迟可取消。锁屏无需确认，其他操作会请求用户确认。",
        parameters={
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["lock", "sleep", "shutdown", "restart"],
                    "description": "lock=锁定屏幕, sleep=休眠, shutdown=关机(60秒延迟), restart=重启(60秒延迟)",
                },
                "force": {
                    "type": "boolean",
                    "description": "用户已在对话中确认时设为 true 跳过二次确认，默认 false",
                },
            },
            "required": ["action"],
        },
        executor=_tool_system_operation,
    ),
    ToolInfo(
        name="set_reminder",
        description="设置定时提醒，到时间后会弹出 Windows 桌面通知。当用户说'提醒我''过X分钟叫我''别忘了'时调用。",
        parameters={
            "type": "object",
            "properties": {
                "minutes": {
                    "type": "integer",
                    "description": "多少分钟后提醒，例如 3 表示 3 分钟后",
                },
                "message": {
                    "type": "string",
                    "description": "提醒内容，例如 '该喝水了' 或 '会议时间到了'",
                },
            },
            "required": ["minutes", "message"],
        },
        executor=_tool_set_reminder,
    ),
    ToolInfo(
        name="run_shell",
        description="执行安全的 Windows 命令（仅白名单命令）。支持: dir, echo, type, ipconfig, ping, systeminfo, tasklist 等查看类命令。",
        parameters={
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "要执行的命令，例如 'ipconfig' 或 'dir C:\\Users'",
                },
            },
            "required": ["command"],
        },
        executor=_tool_run_shell,
    ),
    ToolInfo(
        name="read_file",
        description="读取文件内容，返回带行号的内容。用于查看代码、配置文件、日志等。可以指定起始行和读取行数。当需要'查看代码''读文件''看看源码''检查错误''调试bug'时使用。",
        parameters={
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "文件路径，可以是绝对路径或相对于项目目录的路径。例如 'core.py' 或 'C:\\Users\\xhcat\\Desktop\\test.txt'",
                },
                "start_line": {
                    "type": "integer",
                    "description": "起始行号(0-based)，默认 0 表示从第一行开始",
                },
                "num_lines": {
                    "type": "integer",
                    "description": "读取行数，默认 200 行。如果要看的代码很短可以设小一点",
                },
            },
            "required": ["path"],
        },
        executor=_tool_read_file,
    ),
    ToolInfo(
        name="write_file",
        description="写入文件内容。会自动创建 .bak 备份文件。**仅限项目目录**下的文件才能写入。用于'修复bug''修改配置''保存代码'等场景。**注意: 必须先用 read_file 阅读文件，并告知用户你准备怎么改，获得同意后再调用此工具。**",
        parameters={
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "要写入的文件路径，仅限项目目录。例如 'tools.py' 或 'core.py'",
                },
                "content": {
                    "type": "string",
                    "description": "文件的完整新内容（不是diff，是完整文件内容）",
                },
            },
            "required": ["path", "content"],
        },
        executor=_tool_write_file,
    ),
    ToolInfo(
        name="take_screenshot",
        description="截取当前电脑屏幕。用于'截图''看看屏幕''你看到了什么'等场景。截取后可以用 analyze_image 来分析截图内容。",
        parameters={"type": "object", "properties": {}, "required": []},
        executor=_tool_take_screenshot,
    ),
    ToolInfo(
        name="analyze_image",
        description="截取屏幕并分析内容（使用视觉AI）。自动截图→分析→返回描述。用于'帮我看看这个''屏幕这是什么''分析一下当前界面''报错什么意思'等需要理解屏幕内容的场景。能识别中英文文字、图标、界面布局等。",
        parameters={
            "type": "object",
            "properties": {
                "prompt": {
                    "type": "string",
                    "description": "分析的侧重点，如'注意报错信息'、'识别所有文字'、'这是什么应用'。默认全面分析",
                },
            },
            "required": [],
        },
        executor=_tool_analyze_image,
    ),
    ToolInfo(
        name="generate_image",
        description="生成图片（AI绘画）。用于'帮我画''生成图片''画一个'等请求。免费服务，生成速度较快。支持 anime（动漫）和 realistic（写实）两种风格。",
        parameters={
            "type": "object",
            "properties": {
                "prompt": {
                    "type": "string",
                    "description": "图片描述，越详细越好。如'一只粉色的可爱猫咪坐在樱花树下'",
                },
                "style": {
                    "type": "string",
                    "description": "风格: anime（动漫风，默认）或 realistic（写实风）",
                },
            },
            "required": ["prompt"],
        },
        executor=_tool_generate_image,
    ),
    ToolInfo(
        name="save_image",
        description="保存图片到 D:\\小满 文件夹。支持两种方式：1) 提供图片URL下载保存；2) 提供base64数据直接保存。用于'保存这张图片''把图片存下来''下载图片到小满文件夹'等场景。生成图片后用户要求保存时也调用此工具。",
        parameters={
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "图片的URL地址，用于下载保存。如 generate_image 返回的图片URL",
                },
                "filename": {
                    "type": "string",
                    "description": "保存的文件名（可选），如 'cat.png'。默认自动生成时间戳文件名",
                },
                "base64_data": {
                    "type": "string",
                    "description": "图片的base64数据（可选），与 url 二选一。当有截图base64数据时使用",
                },
            },
            "required": [],
        },
        executor=_tool_save_image,
    ),
    ToolInfo(
        name="save_screenshot",
        description="截取屏幕并直接保存到 D:\\小满 文件夹。用于'帮我截个图保存''截屏存下来''把屏幕保存到小满文件夹'等场景。比先 take_screenshot 再 save_image 更方便。",
        parameters={
            "type": "object",
            "properties": {
                "filename": {
                    "type": "string",
                    "description": "保存的文件名（可选），如 'error_screen.png'。默认自动生成时间戳文件名",
                },
            },
            "required": [],
        },
        executor=_tool_save_screenshot,
    ),
    ToolInfo(
        name="search_music",
        description="搜索歌曲。当用户说'播放''放首歌''搜歌''听歌''来点音乐'等时调用此工具。支持中文歌曲名、歌手名、歌词关键词搜索。返回歌曲列表（标题、歌手、时长、视频ID）。",
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "搜索关键词，如'周杰伦 晴天'、'夜曲'、'起风了'、安静的背景音乐",
                },
                "max_results": {
                    "type": "integer",
                    "description": "返回结果数量，默认5条",
                },
            },
            "required": ["query"],
        },
        executor=_tool_search_music,
    ),
    ToolInfo(
        name="get_play_url",
        description="获取歌曲的播放链接并开始播放。先通过 search_music 搜索歌曲，用户选择后，用此工具获取音频流直接播放。注意：search_music 返回结果后，让用户确认想听哪首，再调用此工具。",
        parameters={
            "type": "object",
            "properties": {
                "video_id": {
                    "type": "string",
                    "description": "歌曲视频ID，来自 search_music 返回结果中的 video_id 字段",
                },
            },
            "required": ["video_id"],
        },
        executor=_tool_get_play_url,
    ),
    ToolInfo(
        name="remember",
        description="记住用户的重要信息。用户说'记住''别忘了''记一下'或分享了个人信息时调用。content 用第三人称简洁描述，如'用户叫小明'。",
        parameters={
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "第三人称简洁陈述，如'用户叫小明，是一名软件工程师'"},
                "memory_type": {"type": "string", "description": "类型: user_fact(事实), preference(偏好), plan(计划), emotional_pattern(情绪模式), conversation_knowledge(知识). 默认 user_fact"},
                "importance": {"type": "integer", "description": "重要程度 1-10. 名字/职业=10, 一般喜好=5, 闲聊=3. 默认 5"},
            },
            "required": ["content"],
        },
        executor=_tool_remember,
    ),
    ToolInfo(
        name="recall",
        description="查询关于用户的记忆。当你需要了解用户的背景、偏好、之前说过的事情时调用。用于个性化回复，自然地引用记忆。",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "查询关键词，如'职业''喜欢的音乐''旅行计划'"},
                "memory_type": {"type": "string", "description": "可选过滤类型"},
            },
            "required": [],
        },
        executor=_tool_recall,
    ),
    ToolInfo(
        name="search_memory",
        description="搜索整个记忆库。当用户问'你记得什么''我有没有提过XX''找一下关于XX的记忆'时调用。返回匹配的记忆列表。",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "memory_type": {"type": "string", "description": "可选过滤类型"},
            },
            "required": ["query"],
        },
        executor=_tool_search_memory,
    ),
    ToolInfo(
        name="forget",
        description="删除一条记忆。用户说'忘记XX''不要记住XX''删除关于XX的记忆'时调用。需先通过 recall 或 search_memory 找到要删除的记忆 ID。",
        parameters={
            "type": "object",
            "properties": {
                "memory_id": {"type": "string", "description": "记忆 ID，来自 recall/search_memory 返回结果中的 id 字段"},
            },
            "required": ["memory_id"],
        },
        executor=_tool_forget,
    ),
    ToolInfo(
        name="memory_stats",
        description="查看记忆统计：总共记住了多少条信息，各类记忆数量。用户问'你记得多少事''记了多少''记忆有多少'时调用。",
        parameters={"type": "object", "properties": {}, "required": []},
        executor=_tool_memory_stats,
    ),
    ToolInfo(
        name="learn",
        description="批量学习知识！用户说'学一下这个''帮我记住这些内容''把这段知识记下来''学一下这个文件'时调用。支持两种方式：1) 直接粘贴文本内容（content参数）；2) 指定文件路径（path参数）。会自动从中提取关键知识点并记忆。适用场景：投喂学习资料、笔记、技术文档、重要对话记录。",
        parameters={
            "type": "object",
            "properties": {
                "content": {
                    "type": "string",
                    "description": "要学习的文本内容。用户直接粘贴的资料、笔记、文章等。与 path 二选一",
                },
                "path": {
                    "type": "string",
                    "description": "要学习的文件路径。如 'D:\\小满\\HIL笔记.txt'。与 content 二选一",
                },
            },
            "required": [],
        },
        executor=_tool_learn,
    ),
]

TOOL_MAP = {t.name: t for t in TOOLS}


def get_tool_specs() -> list[dict]:
    """返回 OpenAI/DeepSeek function calling 格式的工具列表"""
    return [t.to_openai_spec() for t in TOOLS]


def execute_tool(name: str, arguments: dict) -> str:
    """按名称执行工具，返回 JSON 字符串结果"""
    tool = TOOL_MAP.get(name)
    if not tool:
        return json.dumps({"error": f"未知工具: {name}"}, ensure_ascii=False)
    try:
        return tool.execute(**arguments)
    except Exception as e:
        return json.dumps({"error": str(e), "tool": name}, ensure_ascii=False)
