# -*- coding: utf-8 -*-
"""小满手机版 — FastAPI 服务入口

启动: python server/main.py 或 uvicorn server.main:app --host 0.0.0.0 --port 8000
"""

import os
import socket
import sys
from pathlib import Path

# 确保项目根目录在 sys.path，方便 import core/agent 等模块
PROJECT_DIR = Path(__file__).parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse
import uvicorn

from core import XiaoManCore
from server.auth import load_auth_token, verify_token
from server.session import SessionManager
from server.ws_handler import WSHandler
from config import APP_DIR
from logger import get_logger
from tools import set_server_mode

log = get_logger()


def _get_lan_ip() -> str:
    """探测本机局域网 IP"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

# ── FastAPI 应用 ──

app = FastAPI(title="小满手机版", version="1.0.0", docs_url=None, redoc_url=None)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# ── 全局状态 (启动时初始化) ──

_core: XiaoManCore = None
_sessions: SessionManager = None
_ws_handler: WSHandler = None
_auth_token: str = ""

STORAGE_DIR = Path(os.environ.get("XIAOMAN_DATA", str(APP_DIR)))


def _init_app():
    global _core, _sessions, _ws_handler, _auth_token
    if _core is None:
        log.info("初始化 XiaoManCore...")
        set_server_mode(True)
        _core = XiaoManCore()
    if _sessions is None:
        _sessions = SessionManager(STORAGE_DIR)
    if _ws_handler is None:
        _ws_handler = WSHandler(_core, _sessions, STORAGE_DIR)
    if not _auth_token:
        _auth_token = load_auth_token(STORAGE_DIR)
        log.info(f"Auth Token 已生成，请扫描或复制到手机端")


# ── 启动事件 ──

@app.on_event("startup")
async def startup():
    _init_app()
    log.info(f"小满手机版服务已启动")
    log.info(f"数据目录: {STORAGE_DIR}")


# ── 路由 ──

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """手机端入口 — 注入服务端信息到页面"""
    _init_app()
    mobile_html = PROJECT_DIR / "mobile" / "index.html"
    if not mobile_html.exists():
        return HTMLResponse(
            "<h1>小满手机版</h1><p>前端文件未找到，请将 mobile/ 目录放在项目根目录。</p>",
            status_code=503,
        )

    html = mobile_html.read_text(encoding="utf-8")
    lan_ip = _get_lan_ip()
    url_token = request.query_params.get("token", "")

    info = {
        "lan_ip": lan_ip,
        "port": request.url.port or 8000,
        "url_token": url_token,
    }
    import json as _json
    inject = f"<script>window.SERVER_INFO={_json.dumps(info)};</script>"
    html = html.replace('<script src="/mobile/js/stream.js"></script>',
                        inject + '\n<script src="/mobile/js/stream.js"></script>')
    return HTMLResponse(html)


@app.get("/sw.js")
async def service_worker():
    """Service Worker — 从根路径提供以控制 / 作用域"""
    sw_file = PROJECT_DIR / "mobile" / "sw.js"
    if sw_file.exists():
        return FileResponse(sw_file, media_type="application/javascript; charset=utf-8")
    return HTMLResponse("", status_code=404)


@app.get("/api/health")
async def health():
    """健康检查"""
    _init_app()
    return {
        "status": "ok",
        "mode": _core.mode,
        "connected": _sessions.connected,
        "version": "1.0.0",
    }


@app.get("/api/token")
async def get_token():
    """获取 auth token (用于手机端连接)"""
    _init_app()
    return {"token": _auth_token}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = Query("")):
    """WebSocket 端点

    连接: ws://host:8000/ws?token=<auth_token>
    消息格式: {"type": "chat", "text": "你好"}
    """
    _init_app()
    if not verify_token(token, _auth_token):
        await websocket.close(code=4001, reason="Invalid token")
        return
    await _ws_handler.handle(websocket)


# ── 静态文件服务 ──

mobile_dir = PROJECT_DIR / "mobile"
if mobile_dir.exists():
    app.mount("/mobile", StaticFiles(directory=str(mobile_dir)), name="mobile")


# ═══════════════════════════════════════
# 主入口
# ═══════════════════════════════════════

def main():
    import argparse
    parser = argparse.ArgumentParser(description="小满手机版服务端")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址 (对外开放用 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8000, help="监听端口")
    parser.add_argument("--reload", action="store_true", help="开发模式热重载")
    args = parser.parse_args()

    log.info(f"小满手机版服务启动中...")
    log.info(f"地址: http://{args.host}:{args.port}")
    log.info(f"数据目录: {STORAGE_DIR}")

    uvicorn.run(
        "server.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info",
    )


if __name__ == "__main__":
    main()
