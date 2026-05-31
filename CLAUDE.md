# CLAUDE.md — 小满桌宠 (xiaoman_pet)

## 项目概述

双形态 AI 语音助手桌宠：pywebview 桌面版（VRM 3D 角色）+ FastAPI 手机版（Canvas 2D 角色）。统一后端核心（DeepSeek API），共享对话逻辑、TTS、记忆系统。

## 技术栈

| 层 | 桌面版 | 手机版 |
|----|--------|--------|
| 壳 | pywebview + pystray | FastAPI + PWA (Service Worker) |
| 前端渲染 | Three.js VRM 3D (~17MB) | Canvas 2D (轻量) |
| 后端 AI | core.py + agent.py (DeepSeek) | **同一套** core.py + agent.py |
| 流式推送 | PyWebViewBridge (evaluate_js) | WebSocketBridge (queue.Queue + run_in_executor) |
| 语音识别 | faster-whisper small (本地) | Web Speech API (浏览器) + whisper tiny (服务端降级) |
| TTS | edge-tts (同步) | edge-tts (同步, 通过 WebSocket 推送) |
| 工具 | 14 个 Windows 专属工具 | 非 Windows 工具优雅降级 |

## 目录结构

```
xiaoman_pet/
├── main.py              # 桌面版入口: pywebview 窗口 + 托盘 + HTTP 文件服务器
├── core.py              # XiaoManCore: 对话调度 (聊天/Agent分流 + TTS + 流式)
├── agent.py             # AgentCore: ReAct 循环 + 工具调用
├── tools/               # 工具插件系统 (base.py + __init__.py + 各工具模块)
├── stream.py            # StreamBridge 抽象: PyWebViewBridge / WebSocketBridge
├── logger.py            # 统一日志: 文件 + stdout 双输出, 单例模式
├── shared_keywords.py   # AGENT_KEYWORDS + needs_agent() — 桌面/手机共用
├── proactive.py         # 主动行为引擎 (空闲/时间/应用/剪贴板触发器)
├── keyword_engine.py    # 语音唤醒词 + 指令关键词检测
├── screen_monitor.py    # 屏幕监控 (活动窗口检测)
├── vision.py            # 截图 + 视觉分析 (Win32 API)
├── memory.py            # 对话记忆 + 向量检索
├── memory_vector.py     # ChromaDB 向量存储
├── knowledge_loader.py  # 知识库文件加载
├── config.py            # 多角色配置 + API key 管理
├── music.py             # 本地音乐播放器
├── pet.html             # 桌面版前端 (~1400行, Three.js VRM)
├── xiaoman.vrm          # VRoid Studio VRM 1.0 模型
│
├── server/              # 手机版服务端
│   ├── main.py          # FastAPI 入口 (路由 + WS + 静态文件)
│   ├── ws_handler.py    # WebSocket 消息路由 (chat/mode/voice/...)
│   ├── auth.py          # Token 鉴权 (SHA256 + hmac 常量时间比较)
│   ├── session.py       # 单用户会话管理
│   └── rate_limit.py    # 滑动窗口限流 (chat: 3/5s, voice: 1/10s)
│
├── mobile/              # 手机版前端 (PWA)
│   ├── index.html       # 入口 (含 meta 标签 + 离线/重连/加载视图)
│   ├── manifest.json    # PWA 清单
│   ├── sw.js            # Service Worker (xiaoman-v2 缓存 + 旧缓存清理)
│   ├── css/mobile.css   # 移动端样式 (暗色主题 + 刘海屏适配)
│   └── js/
│       ├── app.js       # 主入口 (WebSocket + SW注册 + 在线/离线检测)
│       ├── chat.js      # 聊天 UI (流式气泡 + 语音输入 + TTS 播放)
│       ├── character.js # Canvas 2D 角色 (6 表情 + 漂浮 + 说话口型)
│       └── stream.js    # WebSocket 消息分发
│
├── desktop/             # 桌面操控
│   └── uia.py           # Windows UIAutomation 封装
│
├── integrations/        # 第三方集成
│   ├── email.py         # 邮件
│   ├── calendar.py      # 日历
│   └── notifications.py # 系统通知
│
├── knowledge/           # 知识库 Markdown 文件
├── start_desktop.ps1    # 桌面版一键启动脚本
├── start_server.ps1     # 手机版服务端一键启动脚本
├── requirements.txt     # 桌面版 Python 依赖
└── requirements-server.txt  # 手机版服务端依赖
```

## 架构核心概念

### StreamBridge — 协议无关流式推送

```
StreamBridge (ABC)
├── PyWebViewBridge    → window.evaluate_js() 桌面版
└── WebSocketBridge    → queue.Queue + run_in_executor 手机版
```

WebSocketBridge 使用 `queue.Queue`（线程安全）而非 `asyncio.Queue`，因为 `token()`/`audio_chunk()` 从 ThreadPoolExecutor 线程调用。Consumer 在事件循环中通过 `run_in_executor` 消费队列。

### 双模式对话路由

```
用户输入 → needs_agent(text)?
  ├─ True  → core.chat_agent()  → agent.py ReAct 循环 + 工具调用
  └─ False → core.chat()        → DeepSeek API 普通对话
```

`needs_agent()` 和 `AGENT_KEYWORDS` 来自 `shared_keywords.py`，桌面版和手机版共用。

### 手机版消息流

```
浏览器 → WebSocket → ws_handler.handle()
  ├─ type: chat    → core.chat_stream() → WebSocketBridge.token/audio/done
  ├─ type: voice   → whisper 转写 (run_in_executor) → transcript
  ├─ type: mode    → core.change_mode()
  ├─ type: reset   → core.reset()
  ├─ type: ping    → pong
  └─ type: status  → session.get_status()
```

### 工具可移植性

`tools/__init__.py` 中 `NON_PORTABLE_TOOLS` 标记了 14 个 Windows 专属工具。`set_server_mode(True)` 后，不可移植工具返回 `PORTABLE_FALLBACK` 消息。

## 启动命令

```powershell
# 桌面版
.\start_desktop.ps1
# 或
python -u main.py

# 手机版服务端 (仅本机)
.\start_server.ps1
# 手机版服务端 (对外开放)
.\start_server.ps1 --host 0.0.0.0
# 自定义端口
python server/main.py --host 0.0.0.0 --port 9000
```

## 安全要点

- 手机版默认绑定 `127.0.0.1`，需显式传 `--host 0.0.0.0` 才对外开放
- WebSocket 连接需 token 鉴权（hmac.compare_digest 常量时间比较）
- 聊天限流: 3次/5秒，语音限流: 1次/10秒
- 同 token 最多 1 个并发 WebSocket 连接
- Token **不**打印到日志（仅提示已生成）
- CORS 仅允许 localhost

## 不改动的文件

`core.py` / `agent.py` / `tools.py` / `memory.py` / `config.py` — AI 对话 + 工具调用 + 记忆逻辑，与前端/网络层无关。

## 常见问题

- **VRM 加载失败** → VRMLoaderPlugin 不要带子插件参数
- **pywebview API 不可用** → `window.pywebview.api` 异步注入，需轮询等待
- **file:// CORS 错误** → pywebview inline HTML 的 base URL 是 `about:blank`，本地文件需通过 HTTP 服务器中转
- **编码损坏** → 不要用 `Set-Content -NoNewline` 改 pet.html，用 Edit 工具
- **手机版音频无声** → MP3 格式需用 `new Audio("data:audio/mp3;base64,...")`，`decodeAudioData` 不支持 MP3
- **asyncio.Queue 跨线程** → WebSocketBridge 必须用 `queue.Queue`（线程安全），不能用 `asyncio.Queue`
