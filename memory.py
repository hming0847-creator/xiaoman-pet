# -*- coding: utf-8 -*-
"""小满桌宠 - 长期记忆引擎 (TF-IDF 检索 + LLM 重排序 + 自动提取)"""

import json
import math
import os
import re
import threading
import time
import uuid
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Optional

import jieba
from memory_vector import VectorMemoryStore

# ═══════════════════════════════════════
# 纯 Python TF-IDF 检索引擎
# ═══════════════════════════════════════

def _tokenize(text: str) -> list[str]:
    """中文分词：jieba 分词 + 2-gram 子串增强召回"""
    tokens = []
    cleaned = re.sub(r'[^一-鿿\w]', '', text.lower())
    # jieba 分词作为主要 token
    try:
        for word in jieba.cut(cleaned):
            word = word.strip()
            if word and len(word) >= 1:
                tokens.append(word)
    except Exception:
        pass
    # 2-gram 子串增强短词召回
    for i in range(len(cleaned) - 1):
        tokens.append(cleaned[i:i+2])
    # 单个中文字符补充
    for ch in cleaned:
        if '一' <= ch <= '鿿':
            tokens.append(ch)
    # 英文/数字词
    for word in re.findall(r'[a-zA-Z0-9]+', cleaned):
        tokens.append(word)
    return tokens


class TfidfIndex:
    """纯 Python TF-IDF 索引"""

    def __init__(self):
        self._docs: dict[str, list[str]] = {}  # doc_id → tokens
        self._df: dict[str, int] = defaultdict(int)  # document frequency

    @property
    def doc_count(self) -> int:
        return len(self._docs)

    def add(self, doc_id: str, text: str):
        if doc_id in self._docs:
            self.remove(doc_id)
        tokens = _tokenize(text)
        self._docs[doc_id] = tokens
        for tok in set(tokens):
            self._df[tok] += 1

    def remove(self, doc_id: str):
        if doc_id not in self._docs:
            return
        for tok in set(self._docs[doc_id]):
            self._df[tok] -= 1
            if self._df[tok] <= 0:
                del self._df[tok]
        del self._docs[doc_id]

    def search(self, query: str, top_k: int = 10) -> list[tuple[str, float]]:
        """返回 [(doc_id, score), ...]"""
        qtokens = _tokenize(query)
        if not qtokens or not self._docs:
            return []

        scores = {}
        N = self.doc_count
        for doc_id, doc_tokens in self._docs.items():
            tf = defaultdict(float)
            for t in doc_tokens:
                tf[t] += 1
            total = len(doc_tokens) or 1
            score = 0.0
            seen = set()
            for qt in qtokens:
                if qt in seen:
                    continue
                seen.add(qt)
                if qt in tf:
                    idf = math.log((N + 1) / (self._df.get(qt, 0) + 1)) + 1
                    score += (tf[qt] / total) * idf
            if score > 0:
                scores[doc_id] = score

        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return ranked[:top_k]


# ═══════════════════════════════════════
# 记忆数据模型
# ═══════════════════════════════════════

MEMORY_TYPES = {
    "user_fact": 9,
    "plan": 8,
    "preference": 7,
    "emotional_pattern": 6,
    "conversation_knowledge": 5,
}

EXTRACT_FACTS_PROMPT = """你是一个主动学习助手。你的任务是从对话中挖掘关于用户的一切信息，让你的 AI 伙伴能更了解用户。

## 提取规则（激进模式 — 宁可多提取，不可遗漏）
1. 提取范围广：姓名、职业、年龄、地点、喜好、厌恶、计划、目标、习惯、作息、情绪状态、人际关系、工作内容、学习科目、兴趣爱好、消费偏好、饮食口味、健康状况、最近经历、烦恼、梦想
2. 每条信息写成一句简洁的第三人称陈述，如"用户叫小明""用户喜欢喝咖啡""用户最近在准备面试"
3. 分类: user_fact(事实), preference(偏好), plan(计划), emotional_pattern(情绪模式), conversation_knowledge(知识)
4. 重要程度 1-10：名字/职业=10，偏好/计划=7-8，兴趣/习惯=5-6，一般话题=3-4
5. 置信度 0-1：明确说出的=1.0，推测但合理的=0.7-0.8，不太确定=0.5
6. **重要**: 即使是小的偏好、随口提的事也要提取。你提取的信息会被用于个性化回复，越多越好
7. 不要提取：对 AI 的指令（"帮我""查一下"）、纯寒暄（"你好""在吗"）

## 已有记忆（避免重复）
{existing_summary}

## 对话内容
{conversation}

## 输出格式（仅输出 JSON，不要其他文字）
[
  {{"content": "简洁的第三人称陈述", "type": "user_fact", "importance": 8, "confidence": 1.0}},
  ...
]

尽量提取 3-8 条。如果确实没有任何新信息，输出 []"""

CONSOLIDATE_PROMPT = """以下两条记忆内容相似，请合并为一条更精炼的陈述：

记忆A: {text_a}
记忆B: {text_b}

合并后的陈述（保持第三人称，简洁准确）："""

LEARN_PROMPT = """你是信息提取助手。从以下用户提供的学习材料中提取知识要点。

## 提取规则
1. 每条知识写成一句简洁的陈述句，像百科全书条目
2. 分类: user_fact(关于用户的事实), preference(偏好), plan(计划), emotional_pattern(情绪模式), conversation_knowledge(通用知识/学习内容)
3. 重要程度 1-10：核心知识=9, 重要细节=7, 背景信息=5, 补充=3
4. 每条最多 80 字，保持精炼
5. 用中文提取（材料是英文则翻译成中文要点）
6. **最多提取 15 条**，宁缺毋滥

## 材料内容
{content}

## 输出格式（仅输出 JSON，不要其他文字）
[
  {{"content": "简洁的知识陈述", "type": "conversation_knowledge", "importance": 7}},
  ...
]"""

RERANK_PROMPT = """从以下记忆列表中，选出与用户当前消息最相关的 5 条（按相关性排序）。

用户消息: {user_message}

记忆列表:
{memory_list}

只输出相关记忆的 ID 列表（如: mem_001, mem_003, mem_007），最多 5 个，不要其他文字。"""


# ═══════════════════════════════════════
# MemoryManager
# ═══════════════════════════════════════

class MemoryManager:
    """长期记忆管理器"""

    def __init__(self, storage_dir: Path, client=None):
        self._dir = storage_dir
        self._client = client
        self._dir.mkdir(parents=True, exist_ok=True)
        self._memories: dict[str, dict] = {}  # id → {text, type, importance, ...}
        self._index = TfidfIndex()
        self._vector_store: Optional[VectorMemoryStore] = None
        self._extraction_count = 0
        self._lock = threading.Lock()
        self._load()
        self._init_vector()

    # ── 向量存储 ──

    def _init_vector(self):
        try:
            self._vector_store = VectorMemoryStore(self._dir)
            # 迁移已有记忆到向量库
            existing = self._vector_store.count()
            if existing < len(self._memories):
                print(f"[Memory] 同步向量库 ({existing}/{len(self._memories)})...")
                for mid, mem in self._memories.items():
                    self._vector_store.add(
                        mid, mem.get("text", ""),
                        {"type": mem.get("type", ""), "importance": mem.get("importance", 5)},
                    )
                print(f"[Memory] 向量库同步完成 ({self._vector_store.count()} 条)")
            else:
                print(f"[Memory] 向量库已就绪 ({existing} 条)")
        except Exception as e:
            print(f"[Memory] 向量库初始化失败 (离线模式): {e}")
            self._vector_store = None

    # ── 持久化 ──

    def _file_path(self) -> Path:
        return self._dir / "memory_metadata.json"

    def _load(self):
        try:
            path = self._file_path()
            if path.exists():
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for mem in data:
                    mid = mem["id"]
                    self._memories[mid] = mem
                    self._index.add(mid, mem.get("text", ""))
        except Exception:
            self._memories = {}

    def _save(self):
        """原子写入防损坏"""
        with self._lock:
            try:
                data = list(self._memories.values())
                tmp = str(self._file_path()) + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                os.replace(tmp, str(self._file_path()))
            except Exception as e:
                print(f"[Memory] Save failed: {e}")

    # ── CRUD ──

    def add_memory(self, text: str, memory_type: str = "conversation_knowledge",
                   importance: int = 5, confidence: float = 1.0, metadata: dict = None) -> str:
        """添加一条记忆，返回记忆 ID"""
        mid = f"mem_{uuid.uuid4().hex[:8]}"
        now = datetime.now().isoformat()
        mem = {
            "id": mid,
            "text": text,
            "type": memory_type,
            "importance": max(1, min(10, importance)),
            "confidence": max(0.0, min(1.0, confidence)),
            "access_count": 0,
            "created_at": now,
            "updated_at": now,
            "metadata": metadata or {},
        }
        with self._lock:
            # 检查重复 (Jaccard 相似度 > 0.85 则提升已有记忆重要性)
            existing_id = self._find_duplicate(text)
            if existing_id:
                old = self._memories[existing_id]
                old["importance"] = min(10, old["importance"] + 1)
                old["confidence"] = max(old["confidence"], confidence)
                old["updated_at"] = now
                old["access_count"] += 1
                self._save()
                return existing_id

            self._memories[mid] = mem
            self._index.add(mid, text)
            if self._vector_store:
                self._vector_store.add(mid, text, {
                    "type": memory_type, "importance": importance,
                })
        self._save()
        return mid

    def search(self, query: str = "", top_k: int = 10,
               memory_type: str = None, min_score: float = 0.0) -> list[dict]:
        """TF-IDF 搜索记忆，可选 LLM 重排序"""
        if not query:
            # 无查询时返回最高优先级的记忆
            ranked = sorted(self._memories.values(),
                            key=lambda m: (MEMORY_TYPES.get(m["type"], 5), m["importance"]),
                            reverse=True)
            if memory_type:
                ranked = [m for m in ranked if m["type"] == memory_type]
            return ranked[:top_k]

        # TF-IDF 检索
        candidates = self._index.search(query, top_k=min(top_k * 3, 50))
        if not candidates:
            return []

        results = []
        for mid, score in candidates:
            mem = self._memories.get(mid)
            if not mem:
                continue
            if memory_type and mem["type"] != memory_type:
                continue
            if score < min_score:
                continue
            mem = dict(mem)
            mem["score"] = round(score, 4)
            results.append(mem)

        # 候选超过 10 条时 LLM 重排序
        if len(results) > 10 and self._client:
            results = self._llm_rerank(results, query, top_k)

        # 更新访问计数
        for r in results[:top_k]:
            if r["id"] in self._memories:
                self._memories[r["id"]]["access_count"] += 1

        return results[:top_k]

    def delete_memory(self, memory_id: str) -> bool:
        if memory_id not in self._memories:
            return False
        with self._lock:
            del self._memories[memory_id]
            self._index.remove(memory_id)
        self._save()
        return True

    # ── Prompt 构建 ──

    _TYPE_NAMES = {
        "user_fact": "关于你", "preference": "偏好", "plan": "计划",
        "emotional_pattern": "情绪", "conversation_knowledge": "知识",
        "emotional_support": "情感话术", "proactive_trigger": "主动事件",
    }

    def _rank_memories(self, memories: list[dict], recency_boost: bool = True) -> list[dict]:
        """通用记忆排序: 类型权重 × 重要性 + 近期访问加成"""
        now = datetime.now()
        ranked = []
        for m in memories:
            score = MEMORY_TYPES.get(m.get("type", ""), 5) * m.get("importance", 5)
            # 近期访问加成 (24小时内访问过的 +20%)
            if recency_boost and m.get("access_count", 0) > 0:
                try:
                    updated = datetime.fromisoformat(m.get("updated_at", ""))
                    hours_ago = (now - updated).total_seconds() / 3600
                    if hours_ago < 24:
                        score *= 1.2
                    elif hours_ago < 72:
                        score *= 1.05
                except (ValueError, TypeError):
                    pass
            ranked.append((score, m))
        ranked.sort(key=lambda x: x[0], reverse=True)
        return [m for _, m in ranked]

    def get_proactive_context(self, count: int = 3) -> str:
        """返回最重要的 N 条记忆 + 最近访问的记忆，确保基础记忆不丢失"""
        if not self._memories:
            return ""

        ranked = self._rank_memories(self._memories.values())
        lines = []
        for m in ranked[:count]:
            tname = self._TYPE_NAMES.get(m.get("type", ""), m.get("type", ""))
            lines.append(f"- [{tname}] {m['text']}")
            if m["id"] in self._memories:
                self._memories[m["id"]]["access_count"] += 1

        if not lines:
            return ""
        return "## 关于用户的重要记忆\n" + "\n".join(lines) + "\n"

    def semantic_search(self, query: str, top_k: int = 10) -> list[dict]:
        """语义搜索 — 使用 ChromaDB 向量检索，返回记忆列表"""
        if not self._vector_store:
            return []
        hits = self._vector_store.search(query, top_k)
        results = []
        for doc_id, score, meta in hits:
            mem = self._memories.get(doc_id)
            if not mem:
                continue
            mem = dict(mem)
            mem["score"] = round(score, 4)
            mem["source"] = "semantic"
            results.append(mem)
        return results

    def get_context_for_prompt(self, user_message: str = "", max_items: int = 5,
                               max_chars: int = 500) -> str:
        """混合搜索构建记忆上下文: 语义优先 + TF-IDF 补充 + 个性化引导"""
        memories = []
        seen_ids = set()

        # 1. 语义搜索（质量高，排前面）
        if self._vector_store and user_message:
            semantic_results = self.semantic_search(user_message, top_k=max_items)
            for m in semantic_results:
                if m["id"] not in seen_ids:
                    memories.append(m)
                    seen_ids.add(m["id"])

        # 2. TF-IDF 补充（填补语义遗漏）
        if user_message:
            tfidf_results = self.search(user_message, top_k=max_items * 2)
            for m in tfidf_results:
                if m["id"] not in seen_ids and len(memories) < max_items:
                    m["source"] = "keyword"
                    memories.append(m)
                    seen_ids.add(m["id"])

        # 3. 兜底: 无匹配时返回最重要的事实和偏好，让 LLM 至少知道用户是谁
        if not memories:
            for m in self._rank_memories(self._memories.values()):
                if m["type"] in ("user_fact", "preference") and m["id"] not in seen_ids:
                    memories.append(m)
                    seen_ids.add(m["id"])
                    if len(memories) >= 3:
                        break

        if not memories:
            return ""

        # 按综合分数排序
        memories = self._rank_memories(memories)

        lines = []
        total = 0
        for m in memories:
            tname = self._TYPE_NAMES.get(m.get("type", ""), m.get("type", ""))
            line = f"- [{tname}] {m['text']}"
            if total + len(line) > max_chars:
                break
            lines.append(line)
            total += len(line)
            # 更新访问计数
            if m["id"] in self._memories:
                self._memories[m["id"]]["access_count"] += 1

        if not lines:
            return ""

        header = "## 关于用户的记忆（请自然地融入对话，不要逐条背诵）\n"
        return header + "\n".join(lines) + "\n"

    # ── LLM 事实提取 ──

    def extract_facts(self, history: list[dict], client=None) -> list[dict]:
        """从对话历史中提取新事实"""
        llm = client or self._client
        if not llm or not history:
            return []

        # 最近 10 条消息
        recent = history[-10:]
        if len(recent) < 2:
            return []

        conv_text = []
        for h in recent:
            role = "用户" if h["role"] == "user" else "小满"
            content = h.get("content", "")[:300]
            conv_text.append(f"{role}: {content}")

        # 已有记忆摘要
        existing = ""
        if self._memories:
            samples = sorted(self._memories.values(),
                             key=lambda m: m["importance"], reverse=True)[:20]
            existing = "\n".join(f"- [{m['type']}] {m['text']}" for m in samples)

        prompt = EXTRACT_FACTS_PROMPT.format(
            existing_summary=existing or "（暂无记忆）",
            conversation="\n".join(conv_text),
        )

        try:
            resp = llm.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3, max_tokens=800,
            )
            raw = resp.choices[0].message.content or ""
            # 提取 JSON
            start = raw.find("[")
            end = raw.rfind("]")
            if start >= 0 and end > start:
                facts = json.loads(raw[start:end + 1])
                self._extraction_count += 1
                return facts
        except Exception as e:
            print(f"[Memory] Extraction failed: {e}")
        return []

    # ── 批量学习 ──

    def learn_from_text(self, content: str, source: str = "", client=None) -> dict:
        """从知识材料中提取要点并记忆，返回 {learned: int, facts: list}"""
        llm = client or self._client
        if not llm or not content:
            return {"learned": 0, "facts": []}

        # 截断过长内容
        truncated = content[:8000] if len(content) > 8000 else content

        prompt = LEARN_PROMPT.format(content=truncated)
        try:
            resp = llm.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3, max_tokens=1500,
            )
            raw = resp.choices[0].message.content or ""
            start = raw.find("[")
            end = raw.rfind("]")
            if start >= 0 and end > start:
                facts = json.loads(raw[start:end + 1])
                learned = 0
                for fact in facts:
                    text = fact.get("content", "")
                    if not text:
                        continue
                    mid = self.add_memory(
                        text,
                        fact.get("type", "conversation_knowledge"),
                        fact.get("importance", 5),
                        fact.get("confidence", 0.95),
                        {"source": source, "learned_at": datetime.now().isoformat()},
                    )
                    if mid:
                        learned += 1
                return {"learned": learned, "facts": facts}
        except Exception as e:
            print(f"[Memory] Learn failed: {e}")
        return {"learned": 0, "facts": [], "error": "LLM 提取失败"}

    # ── 去重合并 ──

    def consolidate(self, threshold: float = 0.65):
        """合并相似记忆"""
        if len(self._memories) < 2:
            return 0

        mem_list = list(self._memories.values())
        merged = 0
        seen_pairs = set()

        for i in range(len(mem_list)):
            for j in range(i + 1, len(mem_list)):
                a, b = mem_list[i], mem_list[j]
                pair = (a["id"], b["id"])
                if pair in seen_pairs:
                    continue
                seen_pairs.add(pair)

                sim = self._jaccard_similarity(a["text"], b["text"])
                if sim > threshold and self._client:
                    try:
                        resp = self._client.chat.completions.create(
                            model="deepseek-chat",
                            messages=[{"role": "user", "content": CONSOLIDATE_PROMPT.format(
                                text_a=a["text"], text_b=b["text"])}],
                            temperature=0.3, max_tokens=200,
                        )
                        merged_text = resp.choices[0].message.content.strip()
                        if merged_text:
                            importance = max(a["importance"], b["importance"])
                            with self._lock:
                                if a["id"] in self._memories:
                                    del self._memories[a["id"]]
                                    self._index.remove(a["id"])
                                if b["id"] in self._memories:
                                    self._memories[b["id"]]["text"] = merged_text
                                    self._memories[b["id"]]["importance"] = importance
                                    self._memories[b["id"]]["updated_at"] = datetime.now().isoformat()
                                    self._index.add(b["id"], merged_text)
                            merged += 1
                    except Exception:
                        pass

        if merged > 0:
            self._save()
        return merged

    # ── 统计 ──

    def stats(self) -> dict:
        by_type = defaultdict(int)
        for m in self._memories.values():
            by_type[m["type"]] += 1
        newest = max(self._memories.values(), key=lambda m: m["created_at"]) if self._memories else None
        most_accessed = max(self._memories.values(), key=lambda m: m["access_count"]) if self._memories else None
        return {
            "total": len(self._memories),
            "by_type": dict(by_type),
            "extraction_runs": self._extraction_count,
            "newest": newest["text"] if newest else "",
            "most_accessed": most_accessed["text"] if most_accessed else "",
        }

    # ── EMOTION_DB 迁移 ──

    def migrate_emotion_db(self, emotion_db: dict):
        """将硬编码的 EMOTION_DB 迁移到动态记忆库（仅首次）"""
        count = 0
        for emotion, phrases in emotion_db.items():
            for phrase in phrases:
                text = phrase.get("text", "")
                if not text:
                    continue
                # 检查是否已存在
                existing = self._find_duplicate(text)
                if existing:
                    continue
                mid = f"emotion_{uuid.uuid4().hex[:6]}"
                self._memories[mid] = {
                    "id": mid,
                    "text": text,
                    "type": "emotional_support",
                    "importance": 7,
                    "confidence": 1.0,
                    "access_count": 0,
                    "created_at": datetime.now().isoformat(),
                    "updated_at": datetime.now().isoformat(),
                    "metadata": {
                        "emotion": emotion,
                        "phrase_type": phrase.get("type", ""),
                        "keywords": phrase.get("keywords", []),
                        "migrated": True,
                    },
                }
                self._index.add(mid, text)
                count += 1
        if count > 0:
            self._save()
        return count

    # ── 内部方法 ──

    def _find_duplicate(self, text: str) -> Optional[str]:
        """Jaccard 相似度查重"""
        tokens_a = set(_tokenize(text))
        if not tokens_a:
            return None
        best_id, best_sim = None, 0.0
        for mid, mem in self._memories.items():
            tokens_b = set(_tokenize(mem["text"]))
            if not tokens_b:
                continue
            intersection = tokens_a & tokens_b
            union = tokens_a | tokens_b
            sim = len(intersection) / len(union) if union else 0
            if sim > best_sim:
                best_sim = sim
                best_id = mid
        return best_id if best_sim > 0.65 else None

    def _jaccard_similarity(self, text_a: str, text_b: str) -> float:
        tokens_a = set(_tokenize(text_a))
        tokens_b = set(_tokenize(text_b))
        if not tokens_a or not tokens_b:
            return 0.0
        return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)

    def _llm_rerank(self, candidates: list[dict], query: str, top_k: int) -> list[dict]:
        """LLM 重排序"""
        mem_list = "\n".join(
            f"{m['id']}: [{m['type']}] {m['text']}" for m in candidates[:30]
        )
        try:
            resp = self._client.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "user", "content": RERANK_PROMPT.format(
                    user_message=query, memory_list=mem_list)}],
                temperature=0.1, max_tokens=200,
            )
            raw = resp.choices[0].message.content or ""
            ranked_ids = [x.strip() for x in raw.replace("\n", ",").split(",") if x.strip().startswith("mem_")]
            if ranked_ids:
                id_map = {m["id"]: m for m in candidates}
                result = []
                for mid in ranked_ids:
                    if mid in id_map:
                        result.append(id_map[mid])
                return result[:top_k] if result else candidates[:top_k]
        except Exception:
            pass
        return candidates[:top_k]
