// ═══════════════════════════════════════
// character.js — 2D 角色 Canvas 渲染
// 精灵图动画：待机漂浮 + 表情切换 + 说话口型
// ═══════════════════════════════════════

const Character = {
  _canvas: null,
  _ctx: null,
  _emotion: "neutral",
  _speaking: false,
  _speakTimer: 0,
  _floatPhase: 0,
  _animId: null,
  _w: 280, _h: 320,

  init() {
    this._canvas = document.getElementById("character-canvas");
    this._ctx = this._canvas.getContext("2d");
    this._draw();
    this._animId = requestAnimationFrame(() => this._loop());
  },

  setEmotion(emotion) {
    this._emotion = emotion;
  },

  setSpeaking(speaking) {
    this._speaking = speaking;
    if (speaking) this._speakTimer = 0;
  },

  setSpeechBubble(text) {
    const el = document.getElementById("character-speech");
    if (text) {
      el.textContent = text.length > 30 ? text.slice(0, 30) + "..." : text;
      el.classList.remove("hidden");
    } else {
      el.classList.add("hidden");
    }
  },

  _loop() {
    this._floatPhase += 0.03;
    this._speakTimer += 0.05;
    this._draw();
    this._animId = requestAnimationFrame(() => this._loop());
  },

  _draw() {
    const ctx = this._ctx;
    const w = this._w, h = this._h;
    const cx = w / 2, cy = h / 2;
    const floatY = Math.sin(this._floatPhase) * 6;

    ctx.clearRect(0, 0, w, h);

    const colors = this._getColors();

    // 光晕
    const glow = ctx.createRadialGradient(cx, cy + floatY - 10, 20, cx, cy + floatY - 10, 130);
    glow.addColorStop(0, colors.glow + "30");
    glow.addColorStop(1, "transparent");
    ctx.fillStyle = glow;
    ctx.beginPath(); ctx.arc(cx, cy + floatY - 10, 130, 0, Math.PI * 2); ctx.fill();

    // 头部
    ctx.fillStyle = colors.skin;
    ctx.beginPath();
    ctx.arc(cx, cy + floatY - 50, 48, 0, Math.PI * 2);
    ctx.fill();

    // 头发 (简化)
    ctx.fillStyle = colors.hair;
    ctx.beginPath();
    ctx.arc(cx, cy + floatY - 65, 52, Math.PI, Math.PI * 2);
    ctx.fill();
    ctx.fillRect(cx - 52, cy + floatY - 65, 104, 20);

    // 刘海
    ctx.beginPath();
    ctx.ellipse(cx, cy + floatY - 90, 48, 18, 0, 0, Math.PI * 2);
    ctx.fill();

    // 双马尾 (萝莉模式)
    if (colors.hairStyle === "twin_tails") {
      ctx.fillStyle = colors.hair;
      // 左马尾
      ctx.beginPath();
      ctx.ellipse(cx - 50, cy + floatY - 60, 16, 36, -0.3, 0, Math.PI * 2);
      ctx.fill();
      // 右马尾
      ctx.beginPath();
      ctx.ellipse(cx + 50, cy + floatY - 60, 16, 36, 0.3, 0, Math.PI * 2);
      ctx.fill();
    }

    // 眼睛
    const eyeY = cy + floatY - 56;
    this._drawEye(cx - 18, eyeY, colors.eye);
    this._drawEye(cx + 18, eyeY, colors.eye);

    // 眉毛
    ctx.strokeStyle = colors.hair;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(cx - 26, eyeY - 14);
    ctx.lineTo(cx - 10, eyeY - 12);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(cx + 10, eyeY - 12);
    ctx.lineTo(cx + 26, eyeY - 14);
    ctx.stroke();

    // 嘴
    const mouthY = cy + floatY - 35;
    ctx.strokeStyle = "#c97a6a";
    ctx.lineWidth = 1.5;
    if (this._speaking) {
      const open = Math.abs(Math.sin(this._speakTimer * 3)) * 7;
      ctx.beginPath();
      ctx.ellipse(cx, mouthY + 2, 6, Math.max(2, open), 0, 0, Math.PI * 2);
      ctx.fillStyle = "#d4897a";
      ctx.fill();
    } else {
      ctx.beginPath();
      ctx.arc(cx, mouthY, 7, 0.1, Math.PI - 0.1);
      ctx.stroke();
    }

    // 身体
    ctx.fillStyle = colors.theme;
    ctx.beginPath();
    ctx.moveTo(cx - 30, cy + floatY - 5);
    ctx.lineTo(cx + 30, cy + floatY - 5);
    ctx.lineTo(cx + 22, cy + floatY + 60);
    ctx.lineTo(cx - 22, cy + floatY + 60);
    ctx.closePath();
    ctx.fill();

    // 领口装饰
    ctx.fillStyle = colors.accent;
    ctx.beginPath();
    ctx.moveTo(cx - 20, cy + floatY - 5);
    ctx.lineTo(cx + 20, cy + floatY - 5);
    ctx.lineTo(cx, cy + floatY + 12);
    ctx.closePath();
    ctx.fill();
  },

  _drawEye(x, y, color) {
    const ctx = this._ctx;
    // 眼白
    ctx.fillStyle = "#fff";
    ctx.beginPath(); ctx.ellipse(x, y, 10, 12, 0, 0, Math.PI * 2); ctx.fill();
    // 虹膜
    ctx.fillStyle = color;
    ctx.beginPath(); ctx.ellipse(x + 1, y, 6, 8, 0, 0, Math.PI * 2); ctx.fill();
    // 瞳孔
    ctx.fillStyle = "#1a1a2e";
    ctx.beginPath(); ctx.arc(x + 1, y, 3.5, 0, Math.PI * 2); ctx.fill();
    // 高光
    ctx.fillStyle = "#fff";
    ctx.beginPath(); ctx.arc(x - 2, y - 3, 2.5, 0, Math.PI * 2); ctx.fill();
  },

  _getColors() {
    const map = {
      happy:   { hair: "#F8C8D8", eye: "#5B8DEF", skin: "#FFF0F0", theme: "#f0a0c0", accent: "#fff", glow: "#f0a0c0", hairStyle: "twin_tails" },
      sad:     { hair: "#D4CDE4", eye: "#4A3058", skin: "#FFF5F5", theme: "#9a8ab0", accent: "#c0b0d0", glow: "#9a8ab0", hairStyle: "long_straight" },
      neutral: { hair: "#F8C8D8", eye: "#5B8DEF", skin: "#FFF0F0", theme: "#f0a0c0", accent: "#fff", glow: "#f0a0c0", hairStyle: "twin_tails" },
      angry:   { hair: "#D4CDE4", eye: "#8B1A2B", skin: "#FFF5F5", theme: "#d44050", accent: "#ff6060", glow: "#d44050", hairStyle: "long_silver" },
      concerned: { hair: "#D4CDE4", eye: "#4A3058", skin: "#FFF5F5", theme: "#b0a0c0", accent: "#d0c0e0", glow: "#b0a0c0", hairStyle: "long_straight" },
    };
    return map[this._emotion] || map.neutral;
  }
};
