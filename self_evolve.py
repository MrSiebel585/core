#!/usr/bin/env python3
import os
import sys
import json
import ast
import subprocess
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
    entry = f"[{datetime.now().isoformat()}] [{level}] [SelfEvolve] {msg}"
    print(entry)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(entry + "\n")
    except Exception:
        pass

def query_ollama(prompt):
    return query_text(prompt, default_model=MODEL_NAME, timeout=90) or None


def extract_python_code(llm_output):
    """Extracts clean python code blocks from markdown responses."""
    if "```python" in llm_output:
        parts = llm_output.split("```python")
        if len(parts) > 1:
            code_block = parts[1].split("```")[0]
            return code_block.strip()
    elif "```" in llm_output:
        parts = llm_output.split("```")
        if len(parts) > 1:
            return parts[1].strip()
    return llm_output.strip()

def test_syntax(file_path):
    """Validates that a python file compiles cleanly without syntax errors."""
    res = subprocess.run([sys.executable, "-m", "py_compile", file_path], capture_output=True, text=True)
    return res.returncode == 0, res.stderr.strip()

def evolve_module(target_path, optimization_goal="Refactor and optimize code for maximum resilience, performance, and clean Python practices."):
    """Recursively analyzes, improves, and updates a target script using local LLM reasoning."""
    if not os.path.exists(target_path):
        log_event("ERROR", f"Target script not found: {target_path}")
        return False

    log_event("INFO", f"Initiating self-improvement cycle for: {target_path}")
    
    try:
        with open(target_path, "r", encoding="utf-8") as f:
            original_code = f.read()
    except Exception as e:
        log_event("ERROR", f"Failed to read file: {e}")
        return False

    prompt = (
        "You are the Autonomous Self-Improving Code Architect for offensivectl.\n"
        "Your task is to review, refactor, and improve the following Python script.\n\n"
        f"Optimization Goal: {optimization_goal}\n\n"
        f"Target File: {target_path}\n"
        "Original Source Code:\n```python\n" + original_code + "\n```\n\n"
        "Instructions:\n"
        "1. Fix any potential bugs, edge cases, or inefficiencies.\n"
        "2. Ensure robust exception handling and clean documentation.\n"
        "3. Return ONLY the complete, executable refactored Python code inside a ```python markdown block. Do not include introductory text."
    )

    log_event("INFO", "Querying local Ollama model for code evolution...")
    raw_response = query_ollama(prompt)
    if not raw_response:
        log_event("ERROR", "No response received from local LLM.")
        return False

    new_code = extract_python_code(raw_response)
    if not new_code or len(new_code) < 10:
        log_event("ERROR", "Extracted code block was invalid or empty.")
        return False

    backup_path = target_path + ".bak"
    try:
        with open(backup_path, "w", encoding="utf-8") as f:
            f.write(original_code)
    except Exception:
        pass

    try:
        with open(target_path, "w", encoding="utf-8") as f:
            f.write(new_code)
    except Exception as e:
        log_event("ERROR", f"Failed to write evolved code to disk: {e}")
        return False

    is_valid, compile_err = test_syntax(target_path)
    if not is_valid:
        log_event("WARN", f"Evolved code failed syntax compilation: {compile_err}. Reverting from backup.")
        with open(target_path, "w", encoding="utf-8") as f:
            f.write(original_code)
        return False

    log_event("SUCCESS", f"Successfully evolved and verified code for {target_path}!")
    return True

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 self_evolve.py <path_to_script> [optimization_goal]")
        sys.exit(1)
    
    target = sys.argv[1]
    goal = sys.argv[2] if len(sys.argv) > 2 else "Enhance performance, add clean error handling, and optimize logic."
    evolve_module(target, goal)
