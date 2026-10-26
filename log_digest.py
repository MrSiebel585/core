#!/usr/bin/env python3
import os
import sys
import json
import re
import urllib.request
from datetime import datetime

if __package__:
    from .llm_router import query_text
else:
    from llm_router import query_text

OLLAMA_API = "http://localhost:11434/api/generate"
MODEL_NAME = os.environ.get("OLLAMA_MODEL", "llama3")
LOG_FILE = os.path.expanduser("~/.offensivectl.log")

def log_event(level, msg):
    entry = f"[{datetime.now().isoformat()}] [{level}] [LogDigest] {msg}"
    print(entry)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(entry + "\n")
    except Exception:
        pass

def query_ollama(prompt):
    return query_text(prompt, default_model=MODEL_NAME, timeout=90) or "Error: all configured models failed"


def extract_anomalies(file_path, max_lines=500):
    """Streams a massive log file efficiently, extracting error/warning lines or recent entries."""
    log_event("INFO", f"Scanning and filtering high-signal entries from: {file_path}")
    matched_lines = []
    
    # Error pattern matchers for system logs
    error_patterns = re.compile(r"(error|crit|fail|warn|alert|emergency|segfault|denied|exception)", re.IGNORECASE)
    
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            # Read lines in reverse or tail if it's huge, or stream through
            all_lines = f.readlines()
            
        # First pass: try to grab error matching lines
        for line in all_lines:
            if error_patterns.search(line):
                matched_lines.append(line.strip())
                
        # If too many errors, take the tail of errors; if too few, grab the latest log tail
        if len(matched_lines) > max_lines:
            matched_lines = matched_lines[-max_lines:]
        elif len(matched_lines) < 20:
            # Fallback to last N lines of the file for recent context
            matched_lines = [l.strip() for l in all_lines[-200:]]
            
    except Exception as e:
        log_event("ERROR", f"Failed to parse log file: {e}")
        return []
        
    return matched_lines

def digest_log(file_path):
    """Digests a large log file and produces an AI remediation report."""
    if not os.path.exists(file_path):
        print(f"[!] Log file not found: {file_path}")
        return
        
    print(f"[*] Digesting log file: {file_path} (Size: {os.path.getsize(file_path) / (1024*1024):.2f} MB)...")
    
    anomalies = extract_anomalies(file_path)
    if not anomalies:
        print("[!] No significant anomalies or entries extracted from log.")
        return
        
    print(f"[+] Filtered down to {len(anomalies)} high-signal log entries. Requesting AI analysis...")

    prompt = (
        "You are the Senior Systems Security & Incident Response Engineer for offensivectl.\n"
        "Analyze the following filtered log entries from a system log file and generate a structured remediation report.\n\n"
        f"Target Log File: {file_path}\n"
        "Filtered Log Entries / Anomalies:\n```text\n" + "\n".join(anomalies[-150:]) + "\n```\n\n"
        "Report Requirements:\n"
        "1. **Executive Summary**: Brief overview of system health or security posture based on these logs.\n"
        "2. **Critical Errors / Anomalies Detected**: Bulleted breakdown of core failures or recurring issues.\n"
        "3. **Root Cause Hypothesis**: Technical analysis of why these errors are occurring.\n"
        "4. **Actionable Remediation Steps**: Specific terminal commands or configuration fixes to resolve the issues."
    )

    report = query_ollama(prompt)
    print("\n" + "="*50 + "\nAI LOG REMEDIATION REPORT\n" + "="*50 + "\n")
    print(report)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 log_digest.py <path_to_log_file>")
        sys.exit(1)
        
    digest_log(sys.argv[1])
