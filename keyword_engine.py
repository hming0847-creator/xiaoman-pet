# -*- coding: utf-8 -*-
"""关键词引擎 — 提示词数据库 + 模糊纠错 + 自学习

功能：
1. 从 keyword_db.json 加载热词库
2. 生成 initial_prompt 给 whisper 做识别偏向
3. 识别结果后置模糊纠错
4. 记录使用统计，持续学习
"""

import json
import os
import re
from pathlib import Path
from difflib import SequenceMatcher

DB_PATH = Path(__file__).parent / "keyword_db.json"


class KeywordEngine:
    def __init__(self):
        self._db = None
        self._prompt_cache = ""
        self._load()

    def _load(self):
        if DB_PATH.exists():
            with open(DB_PATH, "r", encoding="utf-8") as f:
                self._db = json.load(f)
        else:
            self._db = {"hotwords": {}, "fuzzy_corrections": {}, "stats": {}}
        self._rebuild_prompt()

    def _save(self):
        with open(DB_PATH, "w", encoding="utf-8") as f:
            json.dump(self._db, f, ensure_ascii=False, indent=2)

    def _rebuild_prompt(self):
        """从 hotwords 构建 initial_prompt 字符串"""
        words = []
        hotwords = self._db.get("hotwords", {})
        # 按类别拼接，唤醒词和打断词优先
        priority_cats = ["唤醒词", "打断词", "桌面操控", "软件应用"]
        for cat in priority_cats:
            for w in hotwords.get(cat, []):
                if w not in words:
                    words.append(w)
        for cat, lst in hotwords.items():
            if cat in priority_cats:
                continue
            for w in lst:
                if w not in words:
                    words.append(w)
        self._prompt_cache = " ".join(words[:200])  # 限制长度防止 prompt 过长
        self._word_set = set(words)

    # ── initial_prompt 生成 ──

    def get_prompt(self) -> str:
        return self._prompt_cache

    # ── 后置模糊纠错 ──

    def correct(self, text: str) -> tuple:
        """对 whisper 识别结果进行模糊纠错。
        返回 (修正后文本, 是否修正过)
        """
        if not text or not text.strip():
            return text, False

        original = text
        corrections = self._db.get("fuzzy_corrections", {})

        # 1. 精确匹配纠错表
        for wrong, right in corrections.items():
            if wrong == text:
                print(f"[KeywordEngine] 精确纠错: '{wrong}' → '{right}'")
                self._record_correction()
                return right, True
            # 部分匹配：如果文本中包含误识别词，替换
            if wrong in text and len(wrong) >= 2:
                text = text.replace(wrong, right)
                if text != original:
                    print(f"[KeywordEngine] 部分纠错: '{wrong}' → '{right}'")

        # 2. 模糊匹配：编辑距离 < 30% 且长度相近的同类别词汇
        if text != original:
            self._record_correction()
            return text, True

        # 3. 检查是否与已知热词高度相似（>80%）但拼写不同
        best_match = None
        best_ratio = 0
        for word in self._word_set:
            if len(word) < 2 or len(text) < 2:
                continue
            ratio = SequenceMatcher(None, text, word).ratio()
            if ratio > 0.75 and ratio > best_ratio:
                # 额外检查：长度差异不能太大
                len_ratio = min(len(text), len(word)) / max(len(text), len(word))
                if len_ratio > 0.5:
                    best_ratio = ratio
                    best_match = word

        if best_match and best_ratio > 0.8:
            print(f"[KeywordEngine] 模糊纠错: '{text}' → '{best_match}' ({best_ratio:.0%})")
            self._record_correction()
            return best_match, True

        return text, False

    def _record_correction(self):
        stats = self._db.setdefault("stats", {})
        stats["total_corrected"] = stats.get("total_corrected", 0) + 1

    # ── 学习 ──

    def learn_correction(self, recognized: str, actual: str):
        """用户纠正：记录 whisper 误识别 → 正确文本的映射"""
        if recognized == actual:
            return
        if len(recognized) < 2 or len(actual) < 2:
            return

        corrections = self._db.setdefault("fuzzy_corrections", {})
        corrections[recognized] = actual
        print(f"[KeywordEngine] 学习纠错: '{recognized}' → '{actual}'")
        self._save()

    def add_hotword(self, word: str, category: str = "常用指令"):
        """添加新热词到数据库"""
        hotwords = self._db.setdefault("hotwords", {})
        cat_list = hotwords.setdefault(category, [])
        if word not in cat_list:
            cat_list.append(word)
            print(f"[KeywordEngine] 新增热词: [{category}] {word}")
            self._rebuild_prompt()
            self._save()

    def record_utterance(self):
        """记录一次语音交互"""
        stats = self._db.setdefault("stats", {})
        stats["total_utterances"] = stats.get("total_utterances", 0) + 1
        # 每 50 次自动保存
        if stats["total_utterances"] % 50 == 0:
            self._save()

    def get_stats(self) -> dict:
        return self._db.get("stats", {})

    def save(self):
        self._save()
