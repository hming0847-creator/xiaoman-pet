// ═══════════════════════════════════════
// app.js — 主入口，WebSocket 连接管理 + PWA
// ═══════════════════════════════════════

const App = {
  _ws: null,
  _reconnectTimer: null,
  _reconnectDelay: 1000,
  _maxReconnectDelay: 30000,
  _token: "",
  _musicAudio: null,
  _online: navigator.onLine,

  async init() {
    Character.init();
    ChatUI.init();
    this._bindEvents();
    this._registerSW();
    this._showPairingBanner();
    await this._fetchToken();
    this._connect();
  },

  _registerSW() {
    if (!("serviceWorker" in navigator)) return;
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});
  },

  _showPairingBanner() {
    const info = window.SERVER_INFO;
    if (!info || !info.lan_ip || info.lan_ip === "127.0.0.1") return;
    const url = `http://${info.lan_ip}:${info.port}`;
    const banner = document.getElementById("pairing-banner");
    document.getElementById("pairing-url").textContent =
      `手机浏览器打开 ${url} 即可连接小满`;
    banner.classList.remove("hidden");
    document.getElementById("pairing-dismiss").addEventListener("click", () => {
      banner.classList.add("hidden");
    });
  },

  _bindEvents() {
    window.addEventListener("online", () => {
      this._online = true;
      document.getElementById("offline-banner").classList.add("hidden");
      if (!this._ws || this._ws.readyState !== WebSocket.OPEN) {
        this._connect();
      }
    });

    window.addEventListener("offline", () => {
      this._online = false;
      document.getElementById("offline-banner").classList.remove("hidden");
    });

    document.getElementById("send-btn").addEventListener("click", () => {
      const input = document.getElementById("text-input");
      if (input.value.trim()) {
        ChatUI.send(input.value);
        input.value = "";
      }
    });

    document.getElementById("text-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        const input = document.getElementById("text-input");
        if (input.value.trim()) {
          ChatUI.send(input.value);
          input.value = "";
        }
      }
    });

    document.getElementById("voice-btn").addEventListener("click", () => {
      ChatUI.toggleVoice();
    });
  },

  async _fetchToken() {
    // 优先从 URL 参数获取 token (扫码/链接直连)
    const params = new URLSearchParams(location.search);
    const urlToken = params.get("token") || (window.SERVER_INFO && window.SERVER_INFO.url_token);
    if (urlToken) {
      this._token = urlToken;
      return;
    }
    // 其次从 API 获取
    try {
      const resp = await fetch("/api/token");
      const data = await resp.json();
      this._token = data.token;
    } catch (e) {
      console.warn("Failed to get token, using empty");
    }
  },

  _connect() {
    if (!this._online) return;
    this._reconnectTimer = null;
    // 关闭旧连接，防止 onclose 误触发重连
    if (this._ws) {
      this._ws.onclose = null;
      this._ws.onerror = null;
      if (this._ws.readyState === WebSocket.CONNECTING || this._ws.readyState === WebSocket.OPEN) {
        this._ws.close();
      }
      this._ws = null;
    }
    const protocol = location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${protocol}//${location.host}/ws?token=${this._token}`;

    this._setStatus("connecting", "连接中...");

    try {
      this._ws = new WebSocket(url);
    } catch (e) {
      this._scheduleReconnect();
      return;
    }

    this._ws.onopen = () => {
      this._setStatus("connected", "已连接");
      this._reconnectDelay = 1000;
      ChatUI.addSystemMessage("小满来了~想我了吗？");
    };

    this._ws.onmessage = (e) => {
      try {
        const msg = JSON.parse(e.data);
        if (msg.type === "pong") return;
        if (msg.type === "transcript") {
          ChatUI.onVoiceResult(msg.data);
          return;
        }
        StreamHandler.handleMessage(msg);
      } catch (err) {}
    };

    this._ws.onclose = (e) => {
      this._setStatus("disconnected", "已断开");
      if (!e.wasClean) {
        this._scheduleReconnect();
      }
    };

    this._ws.onerror = () => {
      this._setStatus("disconnected", "连接失败");
    };
  },

  _scheduleReconnect() {
    if (this._reconnectTimer) return;
    this._setStatus("connecting", `重连中 (${Math.round(this._reconnectDelay / 1000)}s)...`);
    this._reconnectTimer = setTimeout(() => {
      this._reconnectTimer = null;
      this._reconnectDelay = Math.min(this._reconnectDelay * 1.5, this._maxReconnectDelay);
      this._connect();
    }, this._reconnectDelay);
  },

  _setStatus(cls, text) {
    const dot = document.getElementById("connection-status");
    const label = document.getElementById("status-text");
    dot.className = "status-dot " + cls;
    label.textContent = text;

    if (cls === "disconnected" || cls === "connecting") {
      document.getElementById("reconnect-view").classList.remove("hidden");
    } else {
      document.getElementById("reconnect-view").classList.add("hidden");
    }
  },

  sendChatMessage(text) {
    if (!this._online) {
      ChatUI.addSystemMessage("当前离线，请检查网络");
      return;
    }
    if (this._ws && this._ws.readyState === WebSocket.OPEN) {
      this._ws.send(JSON.stringify({ type: "chat", text }));
    } else {
      ChatUI.addSystemMessage("连接已断开，正在重连...");
    }
  },

  sendCommand(cmd) {
    if (this._ws && this._ws.readyState === WebSocket.OPEN) {
      this._ws.send(JSON.stringify(cmd));
    }
  },

  playMusic(url) {
    if (this._musicAudio) {
      this._musicAudio.pause();
      this._musicAudio = null;
    }
    if (!url) return;
    this._musicAudio = new Audio(url);
    this._musicAudio.play().catch(() => {});
  },
};

document.addEventListener("DOMContentLoaded", () => App.init());
