#!/usr/bin/env python3
"""
Auto-Discovery & Dynamic Subcommand Loader for /opt/offensive/* Launchers & Zsh Shortcuts
Path: /opt/offensive/core/subdomain_launchers.py
"""

import ast
import os
import re
import subprocess
from pathlib import Path

ROOT = Path("/opt/offensive")
ZSHRC = Path("/home/jeremy/.zshrc")
SKIP_DIRS = {
    "venv", ".venv", "vendors", "backups", "archive", "home-import",
    "workspace", "__pycache__", "node_modules", "elysia_orchestrator",
    "logs", "docs", "docs_and_logs", "registry", "plugins", "tests"
}
SKIP_FILES = {
    "offensivectl.py", "subdomain_launchers.py", "plain_syslog.py",
    "swarm_review_prompt.py", "rsyslog_execution_verifier.py", "__init__.py"
}
ALIAS_RE = re.compile(r"^alias\s+((?:off|olog-|orecover-)[a-zA-Z0-9_-]+)=(['\"])(.*?)\2\s*$")


def has_shebang_or_tag(path: Path) -> bool:
    try:
        head = path.read_text(encoding="utf-8", errors="ignore")[:500]
        return head.startswith("#!") or "@launcher" in head or "@description" in head
    except Exception:
        return False


def extract_meta(path: Path) -> str:
    try:
        head = path.read_text(encoding="utf-8", errors="ignore")[:1000]
        for line in head.splitlines():
            s = line.strip("# \"'")
            if "@description" in s:
                return s.split("@description", 1).strip(" :-")
            if "Description=" in s:
                return s.split("Description=", 1).strip()
        if path.suffix == ".py":
            tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
            doc = ast.get_docstring(tree)
            if doc:
                first = next((l.strip() for l in doc.splitlines() if l.strip() and not l.strip().startswith("Path:")), "")
                if first:
                    return first[:90]
    except Exception:
        pass
    rel = path.parent.relative_to(ROOT)
    return f"Executable entrypoint in /opt/offensive/{rel}"


def discover_launchers() -> dict[str, dict]:
    found: dict[str, dict] = {}
    for root, dirs, files in os.walk(ROOT):
        rel_root = Path(root).relative_to(ROOT)
        if len(rel_root.parts) > 3:
            dirs[:] = []
            continue
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS)

        for fname in sorted(files):
            if fname.startswith(".") or fname.endswith(("~", ".bak", ".pyc", ".md", ".json", ".log")) or fname in SKIP_FILES:
                continue
            p = Path(root) / fname
            if not p.is_file():
                continue

            is_exec = os.access(p, os.X_OK)
            in_bin = rel_root.parts[:1] == ("bin",)
            tagged = p.suffix in {".py", ".sh", ".zsh"} and has_shebang_or_tag(p)

            if not (in_bin or is_exec or tagged):
                continue

            domain = rel_root.parts if rel_root.parts else "root"
            cmd_name = p.stem.replace("_", "-")
            if cmd_name in found:
                cmd_name = f"{domain}-{cmd_name}"

            found[cmd_name] = {
                "command": cmd_name,
                "domain": domain,
                "path": str(p),
                "description": extract_meta(p),
            }
    return found


def discover_zsh_shortcuts() -> list[tuple[str, str]]:
    if not ZSHRC.exists():
        return []
    shortcuts = []
    for line in ZSHRC.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = ALIAS_RE.match(line.strip())
        if m:
            shortcuts.append((m.group(1), m.group(3)))
    return sorted(shortcuts)


def format_launchers_table() -> str:
    items = discover_launchers()
    by_domain: dict[str, list[dict]] = {}
    for info in sorted(items.values(), key=lambda x: (x["domain"], x["command"])):
        by_domain.setdefault(info["domain"], []).append(info)

    out = [
        "=== OffensiveCTL Auto-Discovered Entrypoint Launchers (/opt/offensive/*) ===",
        f"Total discovered: {len(items)} launchers (invoke any via: offensivectl <command> [args])\n",
    ]
    for domain, entries in by_domain.items():
        out.append(f"[{domain.upper()}]")
        for e in entries:
            out.append(f"  offensivectl {e['command']:<28} {e['description']}")
            out.append(f"      -> {e['path']}")
        out.append("")

    shortcuts = discover_zsh_shortcuts()
    if shortcuts:
        out.append("=== Active Zsh Operational Shortcuts (~/.zshrc) ===")
        for name, cmd in shortcuts:
            out.append(f"  {name:<26} -> {cmd}")
    return "\n".join(out).rstrip()


def run_discovered_launcher(cmd_name: str, args: list[str]) -> int:
    items = discover_launchers()
    entry = items.get(cmd_name)
    if not entry:
        return 127
    target = Path(entry["path"])
    if target.suffix == ".py":
        venv_py = target.parent / ".venv/bin/python"
        py_bin = str(venv_py) if venv_py.exists() else "python3"
        return subprocess.run([py_bin, str(target), *args]).returncode
    if target.suffix == ".zsh":
        return subprocess.run(["zsh", str(target), *args]).returncode
    if target.suffix == ".sh":
        return subprocess.run(["bash", str(target), *args]).returncode
    return subprocess.run([str(target), *args]).returncode
