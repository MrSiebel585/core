#!/usr/bin/env python3
"""
Omniscient AI Alias Explorer & Analyzer (Cached + Auto-Model Fallback)
Path: /opt/offensive/core/alias_explorer.py
"""

import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

OLLAMA_BASE = "http://" + "127.0.0.1" + ":" + str(11434)
CACHE_DIR = Path("/tmp/omniscient_alias_cache")
PREFERRED_MODELS = ("qwen2.5:7b", "qwen2.5-coder:latest", "qwen2.5-coder", "qwen2.5:1.5b")


def pick_model() -> str:
    env_m = os.environ.get("OLLAMA_ALIAS_MODEL", "").strip()
    if env_m:
        return env_m
    try:
        with urllib.request.urlopen(f"{OLLAMA_BASE}/api/tags", timeout=3) as resp:
            tags = json.loads(resp.read().decode("utf-8")).get("models", [])
            installed = [m.get("name", "") for m in tags if m.get("name")]
            for pref in PREFERRED_MODELS:
                if pref in installed:
                    return pref
            if installed:
                return installed
    except Exception:
        pass
    return "qwen2.5:1.5b"


def query_ollama(model: str, raw_aliases: str) -> str:
    system_prompt = (
        "You are a senior Linux security architect. Group these shell aliases under concise "
        "category headers (e.g., OffensiveCTL, OmniLog, Auto-Recover, Network/Recon, System). "
        "For each alias output: `- <name>: <short plain-English explanation>`. Be punchy and direct."
    )
    payload = json.dumps({
        "model": model,
        "system": system_prompt,
        "prompt": f"Analyze and group these shell aliases:\n{raw_aliases[:12000]}",
        "stream": False,
        "options": {"temperature": 0.1},
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{OLLAMA_BASE}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            text = (data.get("response") or "").strip()
            return text if text and text.lower() != "null" else ""
    except Exception as e:
        print(f"\033[33m[!] Ollama unreachable ({e}); showing structured fallback.\033[0m\n", file=sys.stderr)
        return ""


def main() -> None:
    args = sys.argv[1:]
    refresh = "--refresh" in args
    raw_only = "--raw" in args
    filters = [a.lower() for a in args if not a.startswith("--")]

    raw_text = sys.stdin.read().strip()
    if not raw_text:
        print("No aliases registered in this session.")
        return

    lines = sorted(l.strip() for l in raw_text.splitlines() if l.strip())
    if filters:
        lines = [l for l in lines if any(f in l.lower() for f in filters)]
        if not lines:
            print(f"No aliases matched filter: {' '.join(filters)}")
            return

    filtered_blob = "\n".join(lines)
    print("\033[35;1m====================================================================\033[0m")
    print(f"\033[1mOMNISCIENT AI ALIAS EXPLORER ({len(lines)} aliases)\033[0m")
    print("\033[35;1m====================================================================\033[0m\n")

    if raw_only:
        print(filtered_blob)
        print("\n\033[35;1m====================================================================\033[0m\033[0m")
        return

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(filtered_blob.encode("utf-8")).hexdigest()[:16]
    cache_file = CACHE_DIR / f"aliases_{digest}.txt"

    if cache_file.exists() and not refresh:
        print(cache_file.read_text(encoding="utf-8"))
    else:
        model = pick_model()
        print(f"\033[90mSynthesizing via local Ollama ({model})...\033[0m\n")
        result = query_ollama(model, filtered_blob)
        if result:
            cache_file.write_text(result, encoding="utf-8")
            print(result)
        else:
            print(filtered_blob)

    print("\n\033[35;1m====================================================================\033[0m\033[0m")


if __name__ == "__main__":
    main()
