# -*- coding: utf-8 -*-
"""小满桌宠 - 视觉引擎 (截图 + Gemini 分析 + 图像生成)"""

import base64
import io
import json
import os
import urllib.parse
from pathlib import Path

from PIL import Image, ImageGrab

from config import get_api_key, get_model_config

APP_DIR = Path(os.environ.get("APPDATA", os.path.expanduser("~"))) / "XiaoManPet"


class VisionEngine:
    """视觉引擎: 截图 + 多模型视觉分析 (DeepSeek/Gemini)"""

    def __init__(self):
        self._orchestrator = None

    def _get_orchestrator(self):
        if self._orchestrator is None:
            from orchestrator import ModelOrchestrator
            self._orchestrator = ModelOrchestrator()
        return self._orchestrator

    @property
    def available(self) -> bool:
        try:
            self._get_orchestrator()._get_or_create_client("vision")
            return True
        except Exception:
            return False

    def set_api_key(self, key: str):
        from config import load_config, save_config
        cfg = load_config()
        cfg.setdefault("secrets", {})["deepseek_api_key"] = key
        save_config(cfg)
        self._orchestrator = None

    def capture_screen(self) -> Image.Image:
        return ImageGrab.grab()

    def capture_region(self, x: int = 0, y: int = 0, w: int = 800, h: int = 600) -> Image.Image:
        return ImageGrab.grab(bbox=(x, y, x + w, y + h))

    @staticmethod
    def image_to_base64(image: Image.Image, fmt: str = "JPEG", quality: int = 60) -> str:
        """PIL Image → base64 data URI"""
        w, h = image.size
        if max(w, h) > 1920:
            ratio = 1920 / max(w, h)
            image = image.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)
        buf = io.BytesIO()
        image.convert("RGB").save(buf, format=fmt, quality=quality)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/{fmt.lower()};base64,{b64}"

    def analyze(self, image: Image.Image, prompt: str = "请详细描述这张图片/截图的内容") -> str:
        """多模态图片分析，通过 orchestrator 路由到配置的 vision 模型"""
        orch = self._get_orchestrator()

        w, h = image.size
        if max(w, h) > 1600:
            ratio = 1600 / max(w, h)
            image = image.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)

        b64_uri = self.image_to_base64(image, fmt="JPEG", quality=60)

        try:
            result = orch.analyze_image(b64_uri, prompt, task="vision")
            return result
        except Exception as e:
            return json.dumps({"error": f"视觉分析失败: {e}"}, ensure_ascii=False)


class ImageGenerator:
    """图像生成: Pollinations.ai 免费 API"""

    @staticmethod
    def generate(prompt: str, width: int = 512, height: int = 512) -> str:
        """返回生成图片的 URL"""
        encoded = urllib.parse.quote(prompt)
        return f"https://image.pollinations.ai/prompt/{encoded}?width={width}&height={height}&nologo=true"

    @staticmethod
    def generate_anime(prompt: str) -> str:
        """动漫风格图片"""
        full = f"anime style, cute, high quality, {prompt}"
        return ImageGenerator.generate(full)

    @staticmethod
    def generate_realistic(prompt: str) -> str:
        """写实风格图片"""
        full = f"photorealistic, high quality, detailed, {prompt}"
        return ImageGenerator.generate(full)
