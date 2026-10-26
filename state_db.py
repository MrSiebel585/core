#!/usr/bin/env python3
import os
import sqlite3
import json
from datetime import datetime

DB_PATH = os.path.expanduser("~/.offensivectl_state.db")

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Target telemetry table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS target_telemetry (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp TEXT,
        target_host TEXT,
        module_name TEXT,
        data_json TEXT
    )
    """)
    
    # Key-value persistent context store
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS global_context (
        key TEXT PRIMARY KEY,
        value TEXT,
        updated_at TEXT
    )
    """)
    
    conn.commit()
    conn.close()

def set_context(key, val):
    init_db()
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    val_str = json.dumps(val) if isinstance(val, (dict, list)) else str(val)
    cursor.execute("""
    INSERT INTO global_context (key, value, updated_at) VALUES (?, ?, ?)
    ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
    """, (key, val_str, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def get_context(key):
    init_db()
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM global_context WHERE key=?", (key,))
    row = cursor.fetchone()
    conn.close()
    if row:
        try:
            return json.loads(row[0])
        except Exception:
            return row[0]
    return None

if __name__ == "__main__":
    init_db()
    print(f"[+] Framework state database initialized at: {DB_PATH}")
    set_context("last_sweep_status", {"status": "clean", "timestamp": datetime.now().isoformat()})
    print(f"[*] Last Sweep Context: {get_context('last_sweep_status')}")
