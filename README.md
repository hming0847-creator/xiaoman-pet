# XiaoMan (小满) — AI Desktop Pet

A dual-mode AI voice assistant desktop pet with 3D VRM character, built with Python + Three.js.

## Features

- **Dual mode**: Desktop (pywebview + Three.js VRM 3D) and Mobile (FastAPI + Canvas 2D PWA)
- **3D Character**: VRoid Studio VRM 1.0 model with real-time animation
- **AI Chat**: DeepSeek API with multi-persona support (3 character modes)
- **Voice**: Local wake-word detection (faster-whisper) + edge-tts speech synthesis
- **Agent System**: ReAct loop with 30+ tools (desktop control, web search, file ops, music, vision)
- **Memory System**: TF-IDF + ChromaDB vector search with LLM reranking
- **Proactive Engine**: Idle detection, time-based events, app context awareness, clipboard monitoring
- **HIL Knowledge Base**: Built-in automotive HIL testing and powertrain domain knowledge

## Architecture

```
xiaoman-pet/
├── main.py               # Desktop entry: pywebview + tray + HTTP server
├── core.py               # Chat dispatch (chat/Agent split + TTS + streaming)
├── agent.py              # ReAct loop + DeepSeek function calling
├── stream.py             # StreamBridge: PyWebViewBridge / WebSocketBridge
├── memory.py             # Memory: TF-IDF + ChromaDB vector + LLM rerank
├── proactive.py          # Proactive engine: idle/time/app/clipboard triggers
├── keyword_engine.py     # Voice wake-word + command detection
├── vision.py             # Screenshot + multi-model visual analysis
├── pet.html              # Desktop frontend (Three.js VRM)
├── xiaoman.vrm           # VRoid Studio VRM 1.0 3D model (~17MB)
│
├── server/               # Mobile server (FastAPI)
│   ├── main.py           # Routes + WebSocket + static files
│   ├── ws_handler.py     # WebSocket message router
│   └── auth.py           # Token authentication
│
├── mobile/               # Mobile PWA frontend
│   ├── index.html        # Entry with offline/reconnect views
│   ├── sw.js             # Service Worker (cache-first)
│   └── js/               # Canvas 2D character + chat UI
│
├── tools/                # Tool plugin system (30+ tools)
├── desktop/              # Windows UIAutomation
├── integrations/         # Email, Calendar, Notifications
└── knowledge/            # HIL engineering knowledge base
```

## Quick Start

```powershell
# Desktop version
.\start_desktop.ps1

# Mobile server (localhost only)
.\start_server.ps1

# Mobile server (network accessible)
.\start_server.ps1 --host 0.0.0.0
```

## Requirements

- Python 3.10+
- Windows 10/11 (desktop mode)
- DeepSeek API key (configured via %APPDATA%/XiaoManPet/config.json)

## Tech Stack

`Python` `FastAPI` `Three.js` `VRM` `WebSocket` `DeepSeek API` `faster-whisper` `edge-tts` `ChromaDB` `PWA` `Service Worker` `UIAutomation` `pywebview` `Stateflow`
