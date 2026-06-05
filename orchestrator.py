# -*- coding: utf-8 -*-
"""多模型调度器 — 按任务类型路由到不同模型提供商"""

from openai import OpenAI

from config import load_config, get_api_key, get_model_config


_FALLBACK_API_KEYS = {
    # API Key 不再硬编码，从环境变量 DEEPSEEK_API_KEY 或 %APPDATA%/XiaoManPet/config.json 读取
}


class ModelOrchestrator:
    """多模型路由器 — 按 task 类型分发到对应提供商"""

    def __init__(self):
        self._config = load_config()
        self._clients: dict[str, OpenAI] = {}

    def _get_or_create_client(self, task: str = "chat") -> OpenAI:
        cfg = get_model_config(task)
        provider = cfg.get("provider", "deepseek")
        base_url = cfg.get("base_url", "https://api.deepseek.com/v1")

        cache_key = f"{provider}:{base_url}"
        if cache_key not in self._clients:
            api_key = get_api_key(provider)
            if not api_key:
                api_key = _FALLBACK_API_KEYS.get(provider, "")
            if not api_key:
                raise ValueError(
                    f"缺少 {provider} API Key，请在 %APPDATA%/XiaoManPet/config.json "
                    f"的 secrets.{provider}_api_key 中配置，或设置环境变量"
                )
            self._clients[cache_key] = OpenAI(api_key=api_key, base_url=base_url)

        return self._clients[cache_key]

    def get_model_name(self, task: str = "chat") -> str:
        return get_model_config(task).get("model", "deepseek-chat")

    def chat(self, messages: list[dict], task: str = "chat",
             temperature: float = 0.8, max_tokens: int = 600,
             tools: list = None, tool_choice: str = None) -> dict:
        """同步聊天补全"""
        client = self._get_or_create_client(task)
        model = self.get_model_name(task)
        kwargs = dict(model=model, messages=messages, temperature=temperature, max_tokens=max_tokens)
        if tools:
            kwargs["tools"] = tools
        if tool_choice:
            kwargs["tool_choice"] = tool_choice
        return client.chat.completions.create(**kwargs)

    def chat_stream(self, messages: list[dict], task: str = "chat",
                    temperature: float = 0.8, max_tokens: int = 600):
        """流式聊天补全 — 返回迭代器"""
        client = self._get_or_create_client(task)
        model = self.get_model_name(task)
        return client.chat.completions.create(
            model=model, messages=messages, temperature=temperature,
            max_tokens=max_tokens, stream=True,
        )

    def analyze_image(self, image_base64: str, prompt: str, task: str = "vision") -> str:
        """多模态图片分析 — 路由到配置的 vision 模型"""
        cfg = get_model_config(task)
        provider = cfg.get("provider", "deepseek")
        model = self.get_model_name(task)

        if provider == "google":
            return self._vision_google(image_base64, prompt, model)
        else:
            return self._vision_openai(image_base64, prompt, model, task)

    def _vision_openai(self, image_base64: str, prompt: str, model: str, task: str) -> str:
        client = self._get_or_create_client(task)
        mime, b64 = self._parse_data_uri(image_base64)
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
            ]}],
            max_tokens=300,
        )
        return resp.choices[0].message.content

    def _vision_google(self, image_base64: str, prompt: str, model: str) -> str:
        from google import genai
        api_key = get_api_key("google")
        if not api_key:
            return "[视觉分析] Google API Key 未配置"
        _, b64 = self._parse_data_uri(image_base64)
        import base64
        img_bytes = base64.b64decode(b64)
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model,
            contents=[prompt, {"inline_data": {"mime_type": "image/jpeg", "data": img_bytes}}],
        )
        return response.text

    @staticmethod
    def _parse_data_uri(uri: str) -> tuple[str, str]:
        if "," in uri:
            header, b64 = uri.split(",", 1)
            mime = header.split(":")[1].split(";")[0] if ":" in header else "image/jpeg"
            return mime, b64
        return "image/jpeg", uri

    def get_client(self, task: str = "chat") -> OpenAI:
        """获取原始 OpenAI 客户端（兼容旧代码）"""
        return self._get_or_create_client(task)
