#!/usr/bin/env python3
import os
import sys
import json
import ast
import urllib.request
from datetime import datetime

if __package__:
    from .llm_router import query_text
else:
    from llm_router import query_text

FRAMEWORK_ROOT = os.environ.get("OFFENSIVE_SOURCE_ROOT", "/opt/offensive")
LOG_FILE = os.path.expanduser("~/.offensivectl.log")
OLLAMA_API = "http://localhost:11434/api/generate"
MODEL_INTROSPECT = os.environ.get("OLLAMA_MODEL", "llama3")

EXCLUDE_DIRS = {".git", ".venv", "venv", "__pycache__", "build", "dist", ".pytest_cache", "vendors", "socketexplode", "pummel", "packages", "home-import", "venv-py314-backup"}

def index_framework_codebase():
    """Recursively scans active framework directories for Python files."""
    codebase_map = {}
    target_dirs = ["core", "modules", "plugins"]
    for d in target_dirs:
        target_path = os.path.join(FRAMEWORK_ROOT, d)
        if not os.path.exists(target_path):
            continue
        for root, dirs, files in os.walk(target_path):
            dirs[:] = sorted(d for d in dirs if d not in EXCLUDE_DIRS)
            for file in files:
                if file.endswith(".py"):
                    full_path = os.path.join(root, file)
                    rel_path = os.path.relpath(full_path, FRAMEWORK_ROOT)
                    try:
                        with open(full_path, "r", encoding="utf-8") as f:
                            content = f.read()
                        parsed = ast.parse(content, filename=rel_path)
                        functions = [node.name for node in parsed.body if isinstance(node, ast.FunctionDef)]
                        classes = [node.name for node in parsed.body if isinstance(node, ast.ClassDef)]
                        imports = []
                        for node in parsed.body:
                            if isinstance(node, ast.Import):
                                imports.extend([alias.name for alias in node.names])
                            elif isinstance(node, ast.ImportFrom) and node.module:
                                imports.append(node.module)

                        codebase_map[rel_path] = {
                            "abs_path": full_path,
                            "line_count": len(content.splitlines()),
                            "functions": functions,
                            "classes": classes,
                            "imports": list(set(imports)),
                            "valid_syntax": True
                        }
                    except Exception as e:
                        codebase_map[rel_path] = {
                            "abs_path": full_path,
                            "valid_syntax": False,
                            "error": str(e)
                        }
    return codebase_map

def parse_recent_log_failures(max_entries=50):
    """Parses ~/.offensivectl.log to detect execution failures and tracebacks."""
    if not os.path.exists(LOG_FILE):
        return []

    failures = []
    try:
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()[-max_entries:]
        for line in lines:
            if "MODULE_EXEC_FAILURE" in line or "MODULE_EXEC_ERROR" in line or "[!]" in line:
                failures.append(line.strip())
    except Exception as e:
        failures.append(f"Error reading log: {e}")
    return failures

def get_introspect_summary():
    """Generates a complete self-awareness snapshot of framework health and recent issues."""
    code_map = index_framework_codebase()
    failures = parse_recent_log_failures()
    
    total_files = len(code_map)
    syntax_errors = [path for path, meta in code_map.items() if not meta.get("valid_syntax", True)]
    
    summary = {
        "timestamp": datetime.now().isoformat(),
        "total_python_files": total_files,
        "syntax_error_files": syntax_errors,
        "recent_log_failures_count": len(failures),
        "recent_log_failures": failures[-5:],
        "codebase_structure": code_map
    }
    return summary

def query_ollama(prompt):
    return query_text(prompt, default_model=MODEL_INTROSPECT, timeout=45) or "Error: all configured models failed"


def generate_remediation_plan():
    """Uses LLM reasoning over the framework's own health state to suggest refactoring or fixes."""
    summary = get_introspect_summary()
    
    prompt = f"""You are the Self-Improving Core AI Architecture Engineer for offensivectl.
Analyze your own framework health summary and recent execution logs below.

Framework Introspection Data:
- Total Python Modules: {summary['total_python_files']}

- Modules with Syntax Errors: {summary['syntax_error_files']}

- Recent System Log Failures ({summary['recent_log_failures_count']} total):

{json.dumps(summary['recent_log_failures'], indent=2)}

Task:
1. Identify root causes for any recurring errors or syntax issues.

2. Provide concrete remediation instructions or code fixes for affected scripts.
3. Output a structured, actionable Markdown remediation report.
"""
    print("[*] Generating self-improving remediation plan via local LLM...")
    return query_ollama(prompt)

if __name__ == "__main__":
    if "--summary" in sys.argv:
        print(json.dumps(get_introspect_summary(), indent=2))
    elif "--plan" in sys.argv:
        print(generate_remediation_plan())
    else:
        summary = get_introspect_summary()
        print(f"[+] Introspection Complete: {summary['total_python_files']} modules mapped.")
        print(f"    Syntax Errors: {len(summary['syntax_error_files'])}")
        print(f"    Recent Log Failures: {summary['recent_log_failures_count']}")
        if summary["syntax_error_files"]:
            print(f"[!] Broken Files Detected: {summary['syntax_error_files']}")
        print("\nUse --summary for full JSON map or --plan to trigger LLM self-remediation.")
