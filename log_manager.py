#!/usr/bin/env python3
import os
import sys
import subprocess
import json
import urllib.request
from datetime import datetime

if __package__:
    from .llm_router import query_text
else:
    from llm_router import query_text

OLLAMA_API = "http://localhost:11434/api/generate"
MODEL_NAME = os.environ.get("OLLAMA_MODEL", "llama3")
LOG_FILE = os.path.expanduser("~/.offensivectl.log")
LOGROTATE_CONF_DIR = "/etc/logrotate.d/"

def log_event(level, msg):
    entry = f"[{datetime.now().isoformat()}] [{level}] [LogManager] {msg}"
    print(entry)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(entry + "\n")
    except Exception:
        pass

def query_ollama(prompt):
    return query_text(prompt, default_model=MODEL_NAME, timeout=90) or "Error: all configured models failed"


def audit_disk_and_logs(target_dir="/var/log"):
    """Audits disk usage and sizes of log files in target directory."""
    log_event("INFO", f"Auditing logs and disk usage in: {target_dir}")
    report = []
    
    try:
        # Get disk usage for /var/log or root partition
        df_res = subprocess.run(["df", "-h", target_dir], capture_output=True, text=True)
        report.append(f"Disk Status:\n{df_res.stdout}")
        
        # Find large log files (> 10MB)
        find_res = subprocess.run(["find", target_dir, "-type", "f", "-name", "*.log", "-size", "+10M"], capture_output=True, text=True)
        large_logs = find_res.stdout.splitlines()
        report.append(f"Large Logs (>10MB): {large_logs}")
    except Exception as e:
        log_event("ERROR", f"Failed to audit logs: {e}")
        
    return "\n".join(report)

def analyze_and_optimize_rotation(log_path, current_config_content=""):
    """Uses local Ollama to evaluate log growth and generate optimized logrotate parameters."""
    log_event("INFO", f"Analyzing rotation policy for: {log_path}")
    
    prompt = (
        "You are an expert Linux System Administrator and Security Engineer.\n"
        "Analyze the following log file path and current logrotate configuration, and generate an optimized logrotate configuration block.\n\n"
        f"Target Log File: {log_path}\n"
        f"Existing Configuration:\n{current_config_content}\n\n"
        "Requirements:\n"
        "1. Include sensible rotation frequencies (e.g., daily, weekly), rotation counts (e.g., rotate 4), compression (compress), and missingok.\n"
        "2. Return ONLY the valid logrotate configuration block inside a ```nginx or ```text code block."
    )

    raw_response = query_ollama(prompt)
    if not raw_response:
        return None
        
    # Extract code block
    if "```" in raw_response:
        parts = raw_response.split("```")
        if len(parts) > 1:
            return parts[1].split("\n", 1)[1] if "\n" in parts[1] else parts[1]
            
    return raw_response

def execute_logrotate(config_file_path=None):
    """Triggers logrotate execution safely."""
    log_event("INFO", "Triggering logrotate execution...")
    cmd = ["logrotate", "-f"]
    if config_file_path:
        cmd.append(config_file_path)
    else:
        cmd.append("/etc/logrotate.conf")
        
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode == 0:
        log_event("SUCCESS", "Logrotate executed successfully.")
        return True, res.stdout
    else:
        log_event("ERROR", f"Logrotate execution failed: {res.stderr}")
        return False, res.stderr

if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "audit"
    
    if action == "audit":
        print(audit_disk_and_logs())
    elif action == "rotate":
        success, output = execute_logrotate()
        print(output)
    else:
        print("Usage: python3 log_manager.py [audit|rotate]")
