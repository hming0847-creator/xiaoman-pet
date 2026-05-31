# -*- coding: utf-8 -*-
"""小满配置管理 — 集中加载/保存 config.json，密钥不再硬编码"""

import json
import os
from pathlib import Path
from copy import deepcopy

APP_DIR = Path(os.environ.get("APPDATA", os.path.expanduser("~"))) / "XiaoManPet"
CONFIG_PATH = APP_DIR / "config.json"

DEFAULTS = {
    "x": None,
    "y": None,
    "secrets": {
        "deepseek_api_key": "",
        "google_api_key": "",
    },
    "models": {
        "chat":      {"provider": "deepseek", "model": "deepseek-chat",     "base_url": "https://api.deepseek.com/v1"},
        "vision":    {"provider": "deepseek", "model": "deepseek-chat",     "base_url": "https://api.deepseek.com/v1"},
        "reasoning": {"provider": "deepseek", "model": "deepseek-reasoner", "base_url": "https://api.deepseek.com/v1"},
    },
    "tts": {
        "engine": "edge_tts",
        "voice": "zh-CN-XiaoxiaoNeural",
        "rate": "+0%",
        "pitch": "+0Hz",
    },
    "agent": {
        "max_turns": 5,
        "temperature": 0.7,
    },
    "screen_monitor": {
        "enabled": True,
        "interval_seconds": 15,
    },
    "proactive": {
        "idle": {
            "enabled": True,
            "idle_seconds": 300,
            "cooldown_seconds": 600,
        },
        "time_triggers": {
            "enabled": True,
            "cooldown_seconds": 1800,
            "events": [
                {"time": "09:00", "name": "morning", "action": "morning_greeting"},
                {"time": "12:00", "name": "lunch", "action": "lunch_reminder"},
                {"time": "18:00", "name": "evening", "action": "evening_summary"},
            ],
        },
        "app_context": {
            "enabled": True,
            "cooldown_seconds": 900,
            "rules": [
                {"keyword": "Visual Studio Code", "minutes": 30, "action": "offer_code_review"},
                {"keyword": "Word", "minutes": 45, "action": "offer_document_help"},
                {"keyword": "Excel", "minutes": 30, "action": "offer_spreadsheet_help"},
            ],
        },
        "clipboard": {
            "enabled": True,
            "cooldown_seconds": 60,
            "patterns": ["http://", "https://", ".pdf", ".md"],
        },
    },
    "integrations": {
        "email": {
            "imap_server": "",
            "imap_port": 993,
            "smtp_server": "",
            "smtp_port": 465,
            "email": "",
            "password": "",
        },
    },
    "startup": {
        "enabled": False,
    },
    "clipboard_monitor": {
        "enabled": True,
        "max_history": 50,
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    result = deepcopy(base)
    for k, v in override.items():
        if k in result and isinstance(result[k], dict) and isinstance(v, dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def load_config() -> dict:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, Exception):
            data = {}
    else:
        data = {}
    merged = _deep_merge(DEFAULTS, data)
    # Auto-migrate: if old format detected, save merged version
    if "secrets" not in data:
        _save_no_overwrite(merged)
    return merged


def save_config(config: dict):
    APP_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def _save_no_overwrite(config: dict):
    """Save only if file doesn't exist or is in old format"""
    APP_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def get_api_key(provider: str) -> str:
    """获取 API Key: config.json secrets > 环境变量 > 空字符串"""
    env_map = {
        "deepseek": "DEEPSEEK_API_KEY",
        "google": "GOOGLE_API_KEY",
        "openai": "OPENAI_API_KEY",
    }
    config = load_config()
    key = config.get("secrets", {}).get(f"{provider}_api_key", "")
    if key:
        return key
    return os.environ.get(env_map.get(provider, ""), "")


def get_model_config(task: str = "chat") -> dict:
    """获取指定任务的模型配置"""
    config = load_config()
    return config.get("models", {}).get(task, DEFAULTS["models"]["chat"])


def get_tts_config() -> dict:
    return load_config().get("tts", DEFAULTS["tts"])


def get_screen_monitor_config() -> dict:
    return load_config().get("screen_monitor", DEFAULTS["screen_monitor"])


def set_startup(enabled: bool) -> str:
    """设置开机自启（Windows 注册表 Run 键）"""
    import sys
    import subprocess
    app_name = "XiaoManPet"
    script = str(Path(__file__).parent / "main.py")
    python = sys.executable
    cmd = f'"{python}" "{script}"'

    try:
        result = subprocess.run(
            ["reg", "query", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run",
             "/v", app_name],
            capture_output=True, text=True,
        )
        current = result.returncode == 0
    except Exception:
        current = False

    if enabled and not current:
        try:
            subprocess.run(
                ["reg", "add", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run",
                 "/v", app_name, "/t", "REG_SZ", "/d", cmd, "/f"],
                capture_output=True, check=True,
            )
            cfg = load_config()
            cfg.setdefault("startup", {})["enabled"] = True
            save_config(cfg)
            return "已设置开机自启"
        except Exception as e:
            return f'{{"error": "设置失败: {e}"}}'
    elif not enabled and current:
        try:
            subprocess.run(
                ["reg", "delete", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run",
                 "/v", app_name, "/f"],
                capture_output=True, check=True,
            )
            cfg = load_config()
            cfg.setdefault("startup", {})["enabled"] = False
            save_config(cfg)
            return "已取消开机自启"
        except Exception as e:
            return f'{{"error": "取消失败: {e}"}}'
    else:
        return f"开机自启已{'开启' if enabled else '关闭'}"


def is_startup_enabled() -> bool:
    import subprocess
    try:
        result = subprocess.run(
            ["reg", "query", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run",
             "/v", "XiaoManPet"],
            capture_output=True, text=True,
        )
        return result.returncode == 0
    except Exception:
        return False
