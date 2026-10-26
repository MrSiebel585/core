#!/usr/bin/env python3
"""Read-only preflight, filtered traversal, and static source map for /opt/offensive.

This first implementation slice never imports or runs project code. It does
not call Ollama, run tests, modify dispatchers/docs, or touch vector databases.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_ROOTS = ["offensivectl.py", "offensivectl", "core", "modules", "plugins", "bin", "scripts", "tests", "docs", "readme", "README.md", "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt"]
ARCHIVE_RE = re.compile(r"(?i)(?:^|[^a-z0-9])(?:coldswap|archives?|backups?|old|deprecated)(?:$|[^a-z0-9])")
DEPENDENCY_DIRS = {".git", ".venv", "venv", "env", "site-packages", "dist-packages", "node_modules", ".tox", ".nox"}
CACHE_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".cache", "build", "dist", ".awareness", "awareness-state"}
SECRET_DIRS = {".ssh", ".gnupg", ".aws", ".azure", ".kube", "secrets", "credentials", "private_keys", "certificates"}
SECRET_FILE_RE = re.compile(r"(?i)(?:^\.env(?:\..*)?$|(?:^|[._-])(secrets?|credentials?|private[-_]?key)(?:[._-]|$)|\.(?:pem|key|p12|pfx)$)")
TEXT_SUFFIXES = {".py", ".sh", ".bash", ".zsh", ".toml", ".yaml", ".yml", ".json", ".md", ".rst", ".txt", ".ini", ".cfg", ".conf", ".service", ".xml"}
SECRET_VALUE_RE = re.compile(r"(?i)(\b(?:api[_-]?key|access[_-]?token|password|passwd|secret|authorization|bearer)\b\s*[:=]\s*)([^\s,;]+)")

def scrub(value: str) -> str:
    value = SECRET_VALUE_RE.sub(r"\1[REDACTED]", value)
    return re.sub(r"\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,})\b", "[REDACTED_TOKEN]", value)

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def module_path(root: Path, name: str) -> str | None:
    parts = [p for p in name.split(".") if p]
    if not parts:
        return None
    candidates = [root.joinpath(*parts).with_suffix(".py"), root.joinpath(*parts, "__init__.py")]
    for candidate in candidates:
        try:
            if candidate.is_file() and candidate.resolve().is_relative_to(root):
                return candidate.relative_to(root).as_posix()
        except (OSError, ValueError):
            pass
    return None

def parse_python(path: Path, root: Path, raw: bytes) -> dict[str, Any]:
    result: dict[str, Any] = {"language": "python", "symbols": [], "imports": [], "cli_literals": [], "module_dispatch": [], "http_route_decorators": [], "entrypoint_lines": [], "parse_error": None}
    try:
        tree = ast.parse(raw.decode("utf-8", errors="replace"), filename=str(path))
    except (SyntaxError, ValueError, TypeError) as exc:
        result["parse_error"] = f"{type(exc).__name__}: {exc}"
        return result
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            doc = ast.get_docstring(node, clean=True) or ""
            result["symbols"].append({"kind": type(node).__name__, "name": node.name, "line": node.lineno, "end_line": getattr(node, "end_lineno", node.lineno), "docstring": scrub(doc[:500])})
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call):
                    dfunc = decorator.func
                    dname = dfunc.attr if isinstance(dfunc, ast.Attribute) else dfunc.id if isinstance(dfunc, ast.Name) else ""
                    if dname in {"route", "get", "post", "put", "patch", "delete", "options", "head", "websocket"} and decorator.args:
                        first = decorator.args[0]
                        if isinstance(first, ast.Constant) and isinstance(first.value, str):
                            result["http_route_decorators"].append({"method_or_decorator": dname, "route": scrub(first.value), "symbol": node.name, "line": decorator.lineno})
        elif isinstance(node, ast.Import):
            for alias in node.names:
                result["imports"].append({"module": alias.name, "line": node.lineno, "resolved_path": module_path(root, alias.name)})
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level:
                package = path.relative_to(root).parent
                base = list(package.parts[:max(0, len(package.parts) - node.level + 1)])
                module = ".".join(base + ([module] if module else []))
            if module:
                result["imports"].append({"module": module, "line": node.lineno, "resolved_path": module_path(root, module)})
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
            if name in {"add_parser", "add_argument", "add_subparsers"} and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    result["cli_literals"].append({"api": name, "value": scrub(arg.value), "line": node.lineno})
        elif isinstance(node, ast.If):
            test = node.test
            if isinstance(test, ast.Compare) and isinstance(test.left, ast.Name) and test.left.id == "__name__":
                if any(isinstance(c, ast.Constant) and c.value == "__main__" for c in test.comparators):
                    result["entrypoint_lines"].append(node.lineno)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            value = node.value
            if any(isinstance(t, ast.Name) and t.id.upper() in {"MODULES", "COMMANDS", "SUBCOMMANDS"} for t in targets) and isinstance(value, ast.Dict):
                for key, val in zip(value.keys, value.values):
                    if isinstance(key, ast.Constant) and isinstance(key.value, str):
                        target_literals = []
                        if val is not None:
                            for item in ast.walk(val):
                                if isinstance(item, ast.Constant) and isinstance(item.value, str) and Path(item.value).suffix.lower() in {".py", ".sh", ".bash", ".zsh"}:
                                    target_literals.append(scrub(item.value))
                        result["module_dispatch"].append({"command": scrub(key.value), "target_literals": sorted(set(target_literals)), "line": getattr(key, "lineno", node.lineno)})
    result["symbols"].sort(key=lambda x: (x["line"], x["name"]))
    result["imports"].sort(key=lambda x: (x["line"], x["module"]))
    return result

def parse_shell(raw: bytes) -> dict[str, Any]:
    text = raw.decode("utf-8", errors="replace")
    funcs = []
    for number, line in enumerate(text.splitlines(), 1):
        m = re.match(r"\s*(?:function\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*(?:\(\s*\))?\s*\{\s*$", line)
        if m:
            funcs.append({"kind": "shell_function", "name": m.group(1), "line": number})
    commands = []
    for number, line in enumerate(text.splitlines(), 1):
        if re.match(r"\s*(?:case\s+\$\{?[A-Za-z0-9_]+\}?\s+in|[A-Za-z0-9_-]+\)\s*$)", line):
            commands.append({"line": number, "text": scrub(line.strip())[:180]})
    return {"language": "shell", "symbols": funcs, "dispatch_lines": commands}

def excluded_dir(name: str) -> str | None:
    if name.lower() in SECRET_DIRS:
        return "credential_or_private_data_directory"
    if ARCHIVE_RE.search(name):
        return "archive_or_historical_directory"
    if name.lower() in DEPENDENCY_DIRS:
        return "dependency_or_vcs_directory"
    if name.lower() in CACHE_DIRS:
        return "cache_or_generated_directory"
    return None

def git_state(root: Path) -> dict[str, Any]:
    try:
        p = subprocess.run(["git", "-C", str(root), "status", "--short", "--branch"], capture_output=True, text=True, timeout=8, check=False)
        return {"available": p.returncode == 0, "status": p.stdout.strip() if p.returncode == 0 else scrub(p.stderr.strip())[:500]}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"available": False, "status": f"unavailable: {type(exc).__name__}"}

def wrapper_state(root: Path) -> dict[str, Any]:
    wrapper = Path("/usr/local/bin/offensivectl")
    if not wrapper.exists() and not wrapper.is_symlink():
        return {"path": str(wrapper), "present": False}
    try:
        target = wrapper.resolve(strict=True)
        inside = target.is_relative_to(root)
        return {"path": str(wrapper), "present": True, "is_symlink": wrapper.is_symlink(), "resolved_target": str(target), "target_inside_root": inside, "target_read": False}
    except OSError as exc:
        return {"path": str(wrapper), "present": True, "resolution_error": str(exc), "target_read": False}

def scan(root: Path, roots: list[str], max_file_bytes: int, max_files: int, max_total_bytes: int) -> dict[str, Any]:
    root = root.resolve(strict=True)
    inventory: dict[str, Any] = {"schema": "offensive-static-inventory/v1", "root": str(root), "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"), "revision": None, "git": git_state(root), "installed_wrapper": wrapper_state(root), "files": [], "skipped": [], "errors": [], "limits": {"max_file_bytes": max_file_bytes, "max_files": max_files, "max_total_bytes": max_total_bytes}}
    try:
        p = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=8, check=False)
        if p.returncode == 0:
            inventory["revision"] = p.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    seen_real: set[Path] = set()
    seen_files: set[Path] = set()
    count = 0
    total_bytes = 0

    def visit(path: Path, rel: Path) -> None:
        nonlocal count, total_bytes
        if count >= max_files:
            inventory["skipped"].append({"path": rel.as_posix(), "reason": "max_file_count_reached"})
            return
        try:
            if path.is_symlink():
                target = path.resolve(strict=True)
                if not target.is_relative_to(root):
                    inventory["skipped"].append({"path": rel.as_posix(), "reason": "symlink_outside_root", "target": str(target)})
                    return
                path = target
                rel_parts = rel.parts + target.relative_to(root).parts
                excluded = next((excluded_dir(part) for part in rel_parts if excluded_dir(part)), None)
                if excluded:
                    inventory["skipped"].append({"path": rel.as_posix(), "reason": excluded})
                    return
            real = path.resolve(strict=True)
            if not real.is_relative_to(root):
                inventory["skipped"].append({"path": rel.as_posix(), "reason": "resolved_outside_root"})
                return
            if path.is_dir():
                reason = excluded_dir(path.name)
                if reason:
                    inventory["skipped"].append({"path": rel.as_posix(), "reason": reason})
                    return
                if real in seen_real:
                    inventory["skipped"].append({"path": rel.as_posix(), "reason": "duplicate_directory_target"})
                    return
                seen_real.add(real)
                for child in sorted(path.iterdir(), key=lambda x: x.name.casefold()):
                    visit(child, rel / child.name)
                return
            if not path.is_file():
                return
            if real in seen_files:
                inventory["skipped"].append({"path": rel.as_posix(), "reason": "duplicate_file_target"})
                return
            if SECRET_FILE_RE.search(path.name):
                inventory["skipped"].append({"path": rel.as_posix(), "reason": "credential_or_private_key_file"})
                return
            if path.suffix.lower() not in TEXT_SUFFIXES and path.name not in {"offensivectl", "Makefile", "Dockerfile"}:
                return
            st = path.stat()
            if st.st_size > max_file_bytes:
                inventory["skipped"].append({"path": rel.as_posix(), "reason": "oversized_file", "size_bytes": st.st_size})
                return
            if total_bytes + st.st_size > max_total_bytes:
                inventory["skipped"].append({"path": rel.as_posix(), "reason": "max_total_bytes_reached", "size_bytes": st.st_size})
                return
            raw = path.read_bytes()
            if b"\0" in raw[:4096]:
                inventory["skipped"].append({"path": rel.as_posix(), "reason": "binary_file"})
                return
            if path.suffix.lower() == ".py":
                parsed = parse_python(path, root, raw)
            elif path.suffix.lower() in {".sh", ".bash", ".zsh"} or path.name == "offensivectl":
                parsed = parse_shell(raw)
            else:
                parsed = {"language": "text_or_manifest"}
            count += 1
            total_bytes += st.st_size
            seen_files.add(real)
            inventory["files"].append({"path": str(path.resolve()), "relative_path": rel.as_posix(), "size_bytes": st.st_size, "mtime_ns": st.st_mtime_ns, "mode": stat.S_IMODE(st.st_mode), "sha256": sha256(raw), "entrypoint_candidate": bool(os.access(path, os.X_OK) or parsed.get("entrypoint_lines") or path.name == "offensivectl"), "analysis": parsed})
        except PermissionError:
            inventory["skipped"].append({"path": rel.as_posix(), "reason": "permission_denied"})
        except OSError as exc:
            inventory["errors"].append({"path": rel.as_posix(), "error": f"{type(exc).__name__}: {exc}"})

    for item in roots:
        rel = Path(item)
        candidate = root / rel
        if not candidate.exists() and not candidate.is_symlink():
            inventory["skipped"].append({"path": item, "reason": "configured_root_missing"})
            continue
        visit(candidate, rel)
    inventory["files"].sort(key=lambda x: x["relative_path"].casefold())
    inventory["skipped"].sort(key=lambda x: x["path"].casefold())
    return inventory

def write_atomic(destination: Path, data: bytes, root: Path) -> None:
    resolved_root = root.resolve(strict=True)
    destination = destination.resolve()
    if not destination.is_relative_to(resolved_root):
        raise SystemExit("ERROR: output must be inside /opt/offensive")
    relative = destination.relative_to(resolved_root)
    if not relative.parts or relative.parts[0] != ".awareness":
        raise SystemExit("ERROR: inventory output must be under /opt/offensive/.awareness/")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".inventory-", dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, destination)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=Path("/opt/offensive"))
    ap.add_argument("--roots", nargs="+", default=DEFAULT_ROOTS, help="Relative inventory roots; traversal remains confined to --root")
    ap.add_argument("--max-file-kib", type=int, default=512)
    ap.add_argument("--max-files", type=int, default=50000)
    ap.add_argument("--max-total-mib", type=int, default=256)
    ap.add_argument("--output", type=Path, help="Optional JSON report path under /opt/offensive/.awareness/; without it JSON goes to stdout")
    args = ap.parse_args()
    if args.max_file_kib < 1 or args.max_files < 1 or args.max_total_mib < 1:
        ap.error("all size and file-count limits must be positive")
    root = args.root.resolve(strict=True)
    inventory = scan(root, args.roots, args.max_file_kib * 1024, args.max_files, args.max_total_mib * 1024 * 1024)
    data = (json.dumps(inventory, indent=2, ensure_ascii=False) + "\n").encode()
    if args.output:
        write_atomic(args.output, data, root)
        print(f"Inventory saved: {args.output.resolve()}")
        print(f"Files mapped: {len(inventory['files'])}; exclusions/errors: {len(inventory['skipped'])}/{len(inventory['errors'])}")
    else:
        sys.stdout.buffer.write(data)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
