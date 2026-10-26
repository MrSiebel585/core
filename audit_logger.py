#!/usr/bin/env python3
"""
Centralized Audit Logger & Evidence Locker for offensivectl
Maintains SQLite chain-of-custody logs, locks immutable reports, 
and mirrors them to the OffensiveControlPanel reporting directory.
"""

import os
import sys
import sqlite3
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

WORKSPACE_DIR = Path("/opt/offensive/workspace")
DB_PATH = WORKSPACE_DIR / "evidence.db"
LOCAL_REPORTS_DIR = WORKSPACE_DIR / "reports"
CONTROL_PANEL_REPORTS = Path.home() / "OffensiveControlPanel" / "reports"

class AuditEvidenceLocker:
    def __init__(self):
        WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
        LOCAL_REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        CONTROL_PANEL_REPORTS.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        """Initializes the SQLite evidence database schema."""
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS execution_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT,
                    module TEXT,
                    command TEXT,
                    exit_code INTEGER,
                    stdout TEXT,
                    stderr TEXT
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS evidence_reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT,
                    report_name TEXT,
                    file_path TEXT,
                    sha256 TEXT
                )
            """)
            conn.commit()

    def log_execution(self, module: str, command: str, exit_code: int, stdout: str = "", stderr: str = ""):
        """Logs a tool or module execution into the SQLite evidence ledger."""
        timestamp = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO execution_logs (timestamp, module, command, exit_code, stdout, stderr) VALUES (?, ?, ?, ?, ?, ?)",
                (timestamp, module, command, exit_code, stdout, stderr)
            )
            conn.commit()

    def lock_evidence_report(self, report_title: str = "security_engagement_report") -> str:
        """Generates an immutable snapshot of all logged executions, hashes it, and syncs to control panel."""
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        report_name = f"{report_title}_{timestamp}.json"
        local_report_path = LOCAL_REPORTS_DIR / report_name
        control_panel_path = CONTROL_PANEL_REPORTS / report_name

        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM execution_logs ORDER BY id DESC")
            logs = [dict(row) for row in cursor.fetchall()]

        report_data = {
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "framework": "offensivectl",
            "total_executions": len(logs),
            "logs": logs
        }

        report_json = json.dumps(report_data, indent=2)
        with open(local_report_path, "w", encoding="utf-8") as f:
            f.write(report_json)
        os.chmod(local_report_path, 0o444)

        sha256_hash = hashlib.sha256(report_json.encode("utf-8")).hexdigest()

        with open(control_panel_path, "w", encoding="utf-8") as f:
            f.write(report_json)
        os.chmod(control_panel_path, 0o444)

        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO evidence_reports (timestamp, report_name, file_path, sha256) VALUES (?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(), report_name, str(local_report_path), sha256_hash)
            )
            conn.commit()

        print(f"[+] Evidence report locked: {local_report_path}")
        print(f"[+] Mirrored copy piped to: {control_panel_path}")
        print(f"[+] Chain-of-custody SHA256: {sha256_hash}")
        return str(local_report_path)


if __name__ == "__main__":
    locker = AuditEvidenceLocker()
    if len(sys.argv) > 1:
        action = sys.argv[1].lower()
        if action == "log" and len(sys.argv) >= 5:
            locker.log_execution(sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5] if len(sys.argv) > 5 else "")
        elif action == "lock":
            title = sys.argv[2] if len(sys.argv) > 2 else "audit_report"
            locker.lock_evidence_report(report_title=title)
        else:
            print("Usage: audit_logger.py [log <module> <cmd> <exit_code> | lock <title>]")
    else:
        locker.lock_evidence_report()
