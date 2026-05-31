# -*- coding: utf-8 -*-
"""知识库自动加载器 — 启动时自动将 knowledge/ 目录下的文档注入记忆系统"""

import json
import os
from pathlib import Path
from datetime import datetime


class KnowledgeLoader:
    """启动时自动扫描并加载知识文档到长期记忆"""

    def __init__(self, knowledge_dir: Path, memory_manager):
        self._dir = knowledge_dir
        self._mm = memory_manager
        self._dir.mkdir(parents=True, exist_ok=True)
        self._state_file = self._dir / ".load_state.json"
        self._state = self._load_state()

    def _load_state(self) -> dict:
        if self._state_file.exists():
            try:
                with open(self._state_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _save_state(self):
        try:
            with open(self._state_file, "w", encoding="utf-8") as f:
                json.dump(self._state, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def scan_and_load(self) -> int:
        """扫描知识目录，加载新/修改过的文档，返回学习的知识条数"""
        total_learned = 0
        files = list(self._dir.glob("*.md")) + list(self._dir.glob("*.txt"))
        if not files:
            return 0

        for filepath in files:
            try:
                mtime = filepath.stat().st_mtime
                key = filepath.name
                last_mtime = self._state.get(key, 0)

                if mtime <= last_mtime:
                    continue  # 未修改，跳过

                with open(filepath, "r", encoding="utf-8") as f:
                    content = f.read()

                if len(content) < 50:
                    continue

                result = self._mm.learn_from_text(
                    content,
                    source=f"knowledge/{key}",
                )
                learned = result.get("learned", 0)
                if learned > 0:
                    print(f"[Knowledge] 从 {key} 学习了 {learned} 条知识")
                    total_learned += learned

                self._state[key] = mtime

            except Exception as e:
                print(f"[Knowledge] 加载 {filepath.name} 失败: {e}")

        self._save_state()
        return total_learned
