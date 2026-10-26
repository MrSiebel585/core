#!/usr/bin/env python3
import os
import sqlite3
import json
from datetime import datetime
from contextlib import closing
from pathlib import Path

# A lightweight SQLite-backed vector store wrapper for local RAG
class LocalVectorMemory:
    def __init__(self, db_path=None):
        self.db_path = str(Path(db_path or os.environ.get(
            "OFFENSIVE_MEMORY_PATH", "~/.offensivectl_vector.db"
        )).expanduser())
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS memory_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_module TEXT,
            content TEXT,
            metadata TEXT,
            timestamp TEXT
        )
        """)
        conn.commit()
        conn.close()

    def store(self, module, content, metadata=None):
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            cursor = conn.execute(
                "INSERT INTO memory_chunks (source_module, content, metadata, timestamp) VALUES (?, ?, ?, ?)",
                (module, content, json.dumps(metadata or {}), datetime.now().isoformat())
            )
            return cursor.lastrowid

    def search_keyword(self, query, limit=20):
        """Basic keyword/semantic retrieval fallback for lightweight environments."""
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("limit must be a positive integer")
        # Treat SQL LIKE metacharacters as literal user text.
        query = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        with closing(sqlite3.connect(self.db_path)) as conn:
            return conn.execute(
                "SELECT source_module, content, timestamp FROM memory_chunks "
                "WHERE content LIKE ? ESCAPE '\\' ORDER BY id DESC LIMIT ?",
                (f"%{query}%", limit),
            ).fetchall()

    def retrieve(self, query, limit=5):
        """Retrieve accepted learning records by token overlap, including provenance."""
        import re
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("limit must be a positive integer")
        tokens = set(re.findall(r"\w+", query.casefold()))
        if not tokens:
            return []
        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute(
                "SELECT id, source_module, content, metadata, timestamp "
                "FROM memory_chunks ORDER BY id DESC"
            )
            ranked = []
            for record_id, module, content, raw_metadata, timestamp in rows:
                if module != "self-learning":
                    continue
                try:
                    metadata = json.loads(raw_metadata)
                except (ValueError, TypeError):
                    continue
                if not isinstance(metadata, dict) or metadata.get("status") != "accepted":
                    continue
                score = len(tokens & set(re.findall(r"\w+", content.casefold())))
                if score:
                    ranked.append(dict(id=record_id, module=module, content=content,
                                       metadata=metadata, timestamp=timestamp, score=score))
                    ranked.sort(key=lambda row: (row["score"], row["id"]), reverse=True)
                    del ranked[limit:]
            return ranked

    def has_lesson(self, content):
        """Check exact accepted content without substring search or result limits."""
        with closing(sqlite3.connect(self.db_path)) as conn:
            for (raw,) in conn.execute(
                "SELECT metadata FROM memory_chunks WHERE source_module = ? AND content = ?",
                ("self-learning", content),
            ):
                try:
                    metadata = json.loads(raw)
                except (ValueError, TypeError):
                    continue
                if isinstance(metadata, dict) and metadata.get("status") == "accepted":
                    return True
        return False

if __name__ == "__main__":
    mem = LocalVectorMemory()
    mem.store("port_monitor", "Detected new listening port 4444 on eth0", {"risk": "HIGH"})
    print("[+] Vector memory initialized and tested.")
