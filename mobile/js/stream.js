// ═══════════════════════════════════════
// stream.js — WebSocket 流式消息处理
// ═══════════════════════════════════════

const StreamHandler = {
  _currentBubble: null,
  _onToken: null,
  _onDone: null,
  _onAudio: null,
  _onError: null,
  _active: false,

  init({ onToken, onDone, onAudio, onError }) {
    this._onToken = onToken;
    this._onDone = onDone;
    this._onAudio = onAudio;
    this._onError = onError;
  },

  handleMessage(msg) {
    switch (msg.type) {
      case "token":
        this._active = true;
        if (this._onToken) this._onToken(msg.data);
        break;
      case "audio":
        if (this._onAudio) this._onAudio(msg.data);
        break;
      case "done":
        this._active = false;
        if (this._onDone) this._onDone(msg);
        break;
      case "error":
        this._active = false;
        if (this._onError) this._onError(msg.data);
        break;
      case "mode_changed":
        if (msg.data && msg.data.mode) {
          document.getElementById("mode-badge").textContent = msg.data.mode;
        }
        break;
      case "transcript":
        if (msg.data) ChatUI.onVoiceResult(msg.data);
        break;
    }
  },

  isActive() { return this._active; }
};
