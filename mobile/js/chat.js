// ═══════════════════════════════════════
// chat.js — 聊天 UI + 流式渲染 + 语音输入
// ═══════════════════════════════════════

const ChatUI = {
  _container: null,
  _streamingBubble: null,
  _streamingText: "",
  _recognition: null,
  _listening: false,

  init() {
    this._container = document.getElementById("chat-messages");
    this._initVoice();

    StreamHandler.init({
      onToken: (text) => this._appendStreamToken(text),
      onDone: (msg) => this._finishMessage(msg),
      onAudio: (b64) => this._playAudio(b64),
      onError: (msg) => this.addSystemMessage(msg),
    });
  },

  // ── 发送消息 ──

  send(text) {
    if (!text || !text.trim()) return;
    const trimmed = text.trim();
    this._addBubble(trimmed, "user");
    App.sendChatMessage(trimmed);
    Character.setSpeechBubble("");
  },

  // ── 消息气泡 ──

  _addBubble(text, role) {
    const div = document.createElement("div");
    div.className = `message ${role}`;
    div.textContent = text;
    this._container.appendChild(div);
    this._scrollDown();
    return div;
  },

  // ── 流式 token ──

  _appendStreamToken(text) {
    Character.setSpeaking(true);
    Character.setSpeechBubble((this._streamingText + text).slice(-25));

    if (!this._streamingBubble) {
      this._streamingBubble = document.createElement("div");
      this._streamingBubble.className = "message bot streaming";
      this._container.appendChild(this._streamingBubble);
    }
    this._streamingText += text;
    this._streamingBubble.textContent = this._streamingText;
    this._scrollDown();
  },

  _finishMessage(msg) {
    Character.setSpeaking(false);
    Character.setSpeechBubble("");

    if (this._streamingBubble) {
      this._streamingBubble.classList.remove("streaming");
      this._streamingBubble = null;
    }
    this._streamingText = "";

    const emotionMap = {
      "开心积极": "happy", "暧昧甜蜜": "happy", "撩拨调情": "happy",
      "悲伤难过": "sad", "焦虑担忧": "concerned", "恐惧害怕": "concerned",
      "愤怒委屈": "angry", "孤独寂寞": "sad", "自我怀疑": "concerned",
      "疲惫倦怠": "concerned", "平静中性": "neutral",
    };
    Character.setEmotion(emotionMap[msg.emotion] || "neutral");

    if (msg.music_url && window.App) {
      App.playMusic(msg.music_url);
    }
  },

  // ── 音频播放 ──

  _playAudio(b64Data) {
    try {
      const audio = new Audio("data:audio/mp3;base64," + b64Data);
      audio.play().catch(() => {});
    } catch (e) {}
  },

  // ── 语音输入 (Web Speech API) ──

  _initVoice() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      document.getElementById("voice-btn").style.display = "none";
      return;
    }
    this._recognition = new SpeechRecognition();
    this._recognition.lang = "zh-CN";
    this._recognition.continuous = false;
    this._recognition.interimResults = false;
    this._recognition.maxAlternatives = 1;

    this._recognition.onresult = (e) => {
      const text = e.results[0][0].transcript.trim();
      if (text) {
        document.getElementById("text-input").value = text;
        this.onVoiceResult(text);
      }
    };
    this._recognition.onerror = (e) => {
      const msgs = {
        "not-allowed": "麦克风权限被拒绝",
        "no-speech": "未检测到语音",
        "network": "语音识别网络错误",
      };
      this.addSystemMessage(msgs[e.error] || "语音识别失败");
      this._stopListening();
    };
    this._recognition.onend = () => this._stopListening();
  },

  toggleVoice() {
    if (this._listening) {
      this._stopListening();
    } else {
      this._startListening();
    }
  },

  _startListening() {
    if (!this._recognition) return;
    try {
      this._recognition.start();
      this._listening = true;
      const btn = document.getElementById("voice-btn");
      btn.textContent = "⏹";
      btn.classList.add("listening");
    } catch (e) {}
  },

  _stopListening() {
    this._listening = false;
    const btn = document.getElementById("voice-btn");
    btn.textContent = "🎤";
    btn.classList.remove("listening");
  },

  onVoiceResult(text) {
    this.send(text);
  },

  // ── 辅助 ──

  _scrollDown() {
    const area = document.getElementById("chat-area");
    requestAnimationFrame(() => {
      area.scrollTop = area.scrollHeight;
    });
  },

  addSystemMessage(text) {
    const div = document.createElement("div");
    div.style.cssText = "text-align:center;color:var(--text-dim);font-size:12px;padding:4px 0";
    div.textContent = text;
    this._container.appendChild(div);
    this._scrollDown();
  },
};
