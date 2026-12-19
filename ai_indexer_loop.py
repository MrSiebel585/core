#!/usr/bin/env python3
"""
OffensiveCTL Recursive Self-Improving AI Documentation & Indexing Loop
Path: /opt/offensive/core/ai_indexer_loop.py
"""

import ast
import fcntl
import json
import logging
import logging.handlers
import os
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT_DIR = Path("/opt/offensive")
LOCK_PATH = Path("/tmp/ai_indexer_loop.lock")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434/api/generate")
MODEL = os.environ.get("OLLAMA_INDEXER_MODEL", "qwen2.5:1.5b")

SKIP_DIRS = {
    "venv", ".venv", "workspace", "vendors", "home-import",
    "__pycache__", "node_modules", "backups", "archive", "staging", "queue"
}
SCRIPT_SUFFIXES = {".py", ".sh", ".zsh", ".bash"}
MAX_INDEX_ENTRIES = 120


def setup_logger() -> logging.Logger:
    logger = logging.getLogger("offensivectl-indexer")
    logger.setLevel(logging.INFO)
    if logger.handlers:
        return logger

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    logger.addHandler(console)

    if os.path.exists("/dev/log"):
        syslog_h = logging.handlers.SysLogHandler(address="/dev/log")
        syslog_h.setFormatter(logging.Formatter("offensivectl-indexer: %(levelname)s - %(message)s"))
        logger.addHandler(syslog_h)

    return logger


log = setup_logger()


def acquire_lock() -> object:
    lock_fd = open(LOCK_PATH, "w")
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log.warning("Skipped run because another indexing session is already active.")
        sys.exit(0)
    return lock_fd


def query_ollama(prompt: str, system_prompt: str = "") -> str:
    payload = {
        "model": MODEL,
        "prompt": prompt,
        "system": system_prompt,
        "stream": False,
    }
    req = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("response", "")
    except Exception as e:
        log.error(f"Ollama model '{MODEL}' failed to respond: {e}")
        return ""


def is_text_entrypoint(path: Path) -> bool:
    if path.suffix in SCRIPT_SUFFIXES:
        return True
    if path.suffix == "" and os.access(path, os.X_OK):
        try:
            with open(path, "rb") as f:
                header = f.read(64)
            return header.startswith(b"#!")
        except OSError:
            return False
    return False


def index_entrypoints() -> dict:
    index = {}
    py_count = 0
    sh_count = 0
    log.info(f"Started scanning {ROOT_DIR} for active Python and shell entrypoints.")

    for root, dirs, files in os.walk(ROOT_DIR):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS)
        for fname in sorted(files):
            if fname.startswith(".") or fname.endswith(("~", ".bak", ".pyc")):
                continue
            path = Path(root) / fname
            if not path.is_file() or not is_text_entrypoint(path):
                continue

            rel_path = str(path.relative_to(ROOT_DIR))
            if path.suffix == ".py":
                try:
                    tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
                    functions = [
                        n.name for n in ast.walk(tree)
                        if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")
                    ][:15]
                    classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)][:10]
                    doc = (ast.get_docstring(tree) or "").strip().splitlines()
                    index[rel_path] = {
                        "type": "python",
                        "functions": functions,
                        "classes": classes,
                        "summary": doc[0][:160] if doc else "",
                    }
                    py_count += 1
                except Exception as e:
                    log.warning(f"Skipped unparseable Python file '{rel_path}': {e}")
            else:
                index[rel_path] = {
                    "type": "shell/script",
                    "size": path.stat().st_size,
                }
                sh_count += 1

            if len(index) >= MAX_INDEX_ENTRIES:
                log.info(f"Reached index cap of {MAX_INDEX_ENTRIES} files ({py_count} Python, {sh_count} shell).")
                return index

    log.info(f"Completed codebase scan: indexed {py_count} Python scripts and {sh_count} shell tools.")
    return index


def atomic_write(target: Path, content: str) -> None:
    if target.exists():
        shutil.copy2(target, target.with_suffix(".md.bak"))
    with tempfile.NamedTemporaryFile("w", dir=target.parent, delete=False, encoding="utf-8") as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)
    os.replace(tmp_path, target)


def self_improve_loop(max_iterations: int = 3) -> None:
    _lock = acquire_lock()
    entrypoints = index_entrypoints()
    summary_json = json.dumps(entrypoints, indent=2)

    readme_path = ROOT_DIR / "README.md"
    current_readme = readme_path.read_text(encoding="utf-8") if readme_path.exists() else ""

    system_prompt = (
        "You are an expert offensive security automation developer and technical writer. "
        "Your task is to generate and iteratively improve documentation, cheat sheets, and tldr pages for offensivectl."
    )

    for iteration in range(1, max_iterations + 1):
        log.info(f"Running documentation refinement pass {iteration} of {max_iterations} using model '{MODEL}'.")

        prompt = f"""Analyze the following codebase entrypoints index for offensivectl:
{summary_json}

Existing README State:
{current_readme[:1500]}

Task: Generate a fully DETAILED, professional README.md for offensivectl.
Ensure it covers architecture, menu system, CLI flags, Ollama automation integration, and safety guidelines.
Provide ONLY the markdown content."""

        generated_readme = query_ollama(prompt, system_prompt)
        if len(generated_readme.strip()) < 200:
            log.warning(f"Pass {iteration} produced incomplete draft ({len(generated_readme.strip())} chars); skipping.")
            continue

        critique_prompt = f"""Review the following generated README.md for technical accuracy, completeness of entrypoints, and clarity:
{generated_readme}

Does it miss any critical entrypoints or usage instructions? Provide a refined, finalized version of the README.md."""

        refined_readme = query_ollama(critique_prompt, system_prompt)
        if len(refined_readme.strip()) >= 200:
            current_readme = refined_readme
            log.info(f"Pass {iteration} succeeded: refined draft updated ({len(current_readme)} chars).")
        else:
            current_readme = generated_readme
            log.info(f"Pass {iteration} kept initial draft ({len(current_readme)} chars).")

    if len(current_readme.strip()) >= 200:
        atomic_write(readme_path, current_readme.strip() + "\n")
        log.info(f"Finished updating {readme_path} ({len(current_readme.strip())} chars) and saved backup.")
    else:
        log.error("Aborted README.md update because no pass produced a valid document.")


if __name__ == "__main__":
    self_improve_loop()
