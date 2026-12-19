#!/usr/bin/env python3
"""
Global Rsyslog Execution & Reality Verifier (omprog)
Path: /opt/offensive/core/rsyslog_execution_verifier.py
"""

import hashlib
import json
import os
import py_compile
import re
import sys
from datetime import datetime
from pathlib import Path

VERIFIED_LOG = Path("/var/log/offensivectl/verified-executions.log")
PATH_RE = re.compile(r"(/opt/offensive/[^\s\"'`,;)]+|/usr/local/[^\s\"'`,;)]+|/var/log/[^\s\"'`,;)]+)")


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def verify_line(raw_line: str) -> str:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = raw_line.strip()
    if not line:
        return ""

    paths = sorted(set(PATH_RE.findall(line)))
    checks = []

    for p_str in paths:
        p = Path(p_str)
        if p.exists() and p.is_file():
            size = p.stat().st_size
            digest = sha256_of(p)
            syntax = ""
            if p.suffix == ".py":
                try:
                    py_compile.compile(str(p), cfile="/tmp/rsyslog_verify.pyc", doraise=True)
                    syntax = ", valid Python syntax"
                except py_compile.PyCompileError as e:
                    syntax = f", SYNTAX ERROR: {e.msg}"
            checks.append(f"VERIFIED file '{p}' exists ({size} bytes, sha256:{digest}{syntax})")
        elif p.exists() and p.is_dir():
            count = sum(1 for _ in p.iterdir())
            checks.append(f"VERIFIED directory '{p}' exists ({count} items)")
        else:
            checks.append(f"MISSING path '{p}' (claimed in log but not found on disk)")

    if not checks:
        return f"[{ts}] EVENT RECORDED (no file artifacts referenced): {line}\n"

    verdict = " ; ".join(checks)
    return f"[{ts}] {verdict} | Source event: {line}\n"


def main() -> None:
    VERIFIED_LOG.parent.mkdir(parents=True, exist_ok=True)
    for line in sys.stdin:
        report = verify_line(line)
        if report:
            with open(VERIFIED_LOG, "a", encoding="utf-8") as out:
                out.write(report)
                out.flush()


if __name__ == "__main__":
    main()
