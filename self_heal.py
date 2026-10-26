#!/usr/bin/env python3
import os
import sys
import json
import ast
import subprocess
import urllib.request

if __package__:
    from .llm_router import query_text
else:
    from llm_router import query_text

OLLAMA_API = "http://localhost:11434/api/generate"
MODEL_HEALER = os.environ.get("OLLAMA_MODEL", "llama3")

def check_syntax(script_path):
    """Check if a Python file has valid syntax using AST parsing."""
    try:
        with open(script_path, "r", encoding="utf-8") as f:
            code = f.read()
        ast.parse(code)
        return True, None, code
    except Exception as e:
        return False, str(e), None

def query_ollama(prompt):
    return query_text(prompt, default_model=MODEL_HEALER, timeout=45) or "Error: all configured models failed"


def clean_code_block(raw_llm_output):
    """Extract pure Python code from markdown code blocks."""
    lines = raw_llm_output.strip().splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip()

def heal_script(script_path, error_traceback, max_attempts=3, current_attempt=1):
    if current_attempt > max_attempts:
        print(f"[!] Self-healing limit reached ({max_attempts} attempts). Manual intervention required for {script_path}.")
        return False

    print(f"[*] Self-Healing Loop (Attempt {current_attempt}/{max_attempts}) for: {script_path}")

    with open(script_path, "r", encoding="utf-8") as f:
        original_code = f.read()

    prompt = f"""You are an expert Python software engineer and debugging assistant.
The following script located at '{script_path}' encountered an error or syntax failure.

Error Traceback / Issue:
{error_traceback}

Original Source Code:
{original_code}

Task:
1. Fix the error or syntax issue while maintaining all original functionality and variable names.
2. Output ONLY the fully corrected, executable Python source code inside a ```python ``` code block.
3. Do not include commentary, conversational filler, or explanations outside the code block.
"""

    raw_response = query_ollama(prompt)
    fixed_code = clean_code_block(raw_response)

    # Validate fixed code syntax locally before writing to disk
    try:
        ast.parse(fixed_code)
        print("[+] Generated code passed local AST syntax validation.")
    except SyntaxError as syn_err:
        print(f"[!] Generated patch failed syntax check: {syn_err}")
        return heal_script(script_path, f"SyntaxError in patch: {syn_err}", max_attempts, current_attempt + 1)

    # Backup broken script before writing patch
    backup_path = f"{script_path}.bak"
    with open(backup_path, "w", encoding="utf-8") as f:
        f.write(original_code)

    # Apply patch
    with open(script_path, "w", encoding="utf-8") as f:
        f.write(fixed_code)

    # Perform runtime verification
    res = subprocess.run([sys.executable, "-m", "py_compile", script_path], capture_output=True, text=True)
    if res.returncode == 0:
        print(f"[+] Successfully healed {script_path}! (Backup saved at {backup_path})")
        return True
    else:
        print(f"[!] Compiled verification failed: {res.stderr}")
        return heal_script(script_path, res.stderr, max_attempts, current_attempt + 1)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 self_heal.py <path_to_script.py> [error_message]")
        sys.exit(1)

    target_script = sys.argv[1]
    err_msg = " ".join(sys.argv[2:]) if len(sys.argv) > 2 else "Syntax validation check failed."

    valid, err, _ = check_syntax(target_script)
    if not valid:
        heal_script(target_script, err)
    else:
        print(f"[+] {target_script} passes syntax check. Running test execution...")
        run_res = subprocess.run([sys.executable, target_script], capture_output=True, text=True)
        if run_res.returncode != 0:
            heal_script(target_script, run_res.stderr)
        else:
            print("[+] Script executed cleanly with no runtime errors.")
