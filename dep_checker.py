#!/usr/bin/env python3
import shutil
import urllib.request
import json

CORE_BINARIES = ["ss", "lsof", "ip", "host"]
OLLAMA_API = "http://localhost:11434/api/tags"

def check_binaries():
    missing = [bin_name for bin_name in CORE_BINARIES if shutil.which(bin_name) is None]
    return missing

def check_ollama():
    try:
        req = urllib.request.Request(OLLAMA_API)
        with urllib.request.urlopen(req, timeout=2) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                models = [m["name"].split(":")[0] for m in data.get("models", [])]
                return True, models
    except Exception:
        pass
    return False, []

def audit_environment():
    print("[*] Running Framework Core Dependency Audit...")
    
    missing_binaries = check_binaries()
    if missing_binaries:
        print(f"  [!] Missing System Utilities: {', '.join(missing_binaries)}")
    else:
        print("  [+] System Utilities: OK")

    ollama_ok, models = check_ollama()
    if ollama_ok:
        print(f"  [+] Ollama Service: ONLINE (Models: {', '.join(models)})")
    else:
        print("  [!] Ollama Service: OFFLINE or unreachable at localhost:11434")

if __name__ == "__main__":
    audit_environment()
