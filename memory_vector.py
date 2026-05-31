# -*- coding: utf-8 -*-
"""向量记忆存储 — ChromaDB 后端，提供语义搜索能力"""

import json
import os
import threading
from pathlib import Path

import chromadb
from chromadb.config import Settings


class VectorMemoryStore:
    """ChromaDB 向量记忆存储"""

    def __init__(self, storage_dir: Path):
        self._dir = storage_dir / "chroma_db"
        self._dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

        self._client = chromadb.PersistentClient(
            path=str(self._dir),
            settings=Settings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name="xiaoman_memories",
            metadata={"hnsw:space": "cosine"},
        )

    def add(self, doc_id: str, text: str, metadata: dict = None):
        with self._lock:
            try:
                self._collection.add(
                    ids=[doc_id],
                    documents=[text],
                    metadatas=[metadata or {}],
                )
            except Exception as e:
                print(f"[VectorMemory] add failed for {doc_id}: {e}")

    def update(self, doc_id: str, text: str, metadata: dict = None):
        with self._lock:
            try:
                self._collection.update(
                    ids=[doc_id],
                    documents=[text],
                    metadatas=[metadata or {}],
                )
            except Exception:
                self.add(doc_id, text, metadata)

    def remove(self, doc_id: str):
        with self._lock:
            try:
                self._collection.delete(ids=[doc_id])
            except Exception:
                pass

    def search(self, query: str, top_k: int = 10) -> list[tuple[str, float, dict]]:
        """返回 [(doc_id, score, metadata), ...] — score 为余弦相似度"""
        with self._lock:
            try:
                results = self._collection.query(
                    query_texts=[query],
                    n_results=min(top_k, self._collection.count()),
                    include=["metadatas", "distances"],
                )
                if not results["ids"] or not results["ids"][0]:
                    return []
                out = []
                for i, doc_id in enumerate(results["ids"][0]):
                    distance = results["distances"][0][i] if results["distances"] else 0
                    # ChromaDB 使用余弦距离，转换为相似度
                    score = 1.0 - min(distance, 2.0) / 2.0
                    meta = results["metadatas"][0][i] if results["metadatas"] else {}
                    out.append((doc_id, score, meta))
                return out
            except Exception as e:
                print(f"[VectorMemory] search failed: {e}")
                return []

    def count(self) -> int:
        try:
            return self._collection.count()
        except Exception:
            return 0
