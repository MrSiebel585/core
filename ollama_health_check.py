#!/usr/bin/env python3
import json
import sys
import time
import urllib.request

OLLAMA_BASE_URL = "http://localhost:11434"
REQUIRED_MODELS = ["llama3", "mistral"]

def check_service_status():
    """Verify if the local Ollama daemon is running and responsive."""
    try:
        req = urllib.request.Request(f"{OLLAMA_BASE_URL}/api/tags")
        with urllib.request.urlopen(req, timeout=3) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                available_models = [m["name"].split(":")[0] for m in data.get("models", [])]
                return True, available_models
    except Exception as e:
        return False, []
    return False, []

def test_inference_latency(model_name):
    """Test model responsiveness and execution time using a simple prompt."""
    payload = json.dumps({
        "model": model_name,
        "prompt": "Respond with 'OK' if operational.",
        "stream": False
    }).encode("utf-8")
    
    req = urllib.request.Request(
        f"{OLLAMA_BASE_URL}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"}
    )
    
    start_time = time.time()
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                latency = time.time() - start_time
                return True, latency
    except Exception:
        return False, 0.0
    return False, 0.0

def run_health_check():
    print("[*] Running Local AI Subsystem Health Check...")
    
    is_online, loaded_models = check_service_status()
    if not is_online:
        print(f"[!] Error: Ollama service is offline or unreachable at {OLLAMA_BASE_URL}")
        sys.exit(1)
        
    print(f"[+] Ollama Service: ONLINE")
    print(f"[*] Detected Local Models: {', '.join(loaded_models) if loaded_models else 'None'}")
    
    # Verify required models
    missing_models = [m for m in REQUIRED_MODELS if not any(m in loaded for loaded in loaded_models)]
    if missing_models:
        print(f"[!] Warning: Missing recommended model tags: {', '.join(missing_models)}")
        print(f"    Run 'ollama pull <model>' to install missing requirements.")
    else:
        print("[+] All baseline model tags are available.")
        
    # Benchmark responsiveness
    print("\n[*] Testing Model Responsiveness & Latency:")
    for model in loaded_models:
        success, latency = test_inference_latency(model)
        if success:
            print(f"  - [{model}]: Operational (Latency: {latency:.2f}s)")
        else:
            print(f"  - [{model}]: Failed responsiveness check (Timeout or Out of Memory)")

if __name__ == "__main__":
    run_health_check()
