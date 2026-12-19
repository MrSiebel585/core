#!/usr/bin/env python3
"""
Omniscient Framework - Ollama AI Service Indexer & Categorizer
Automatically discovers systemd services, analyzes their purpose via local Ollama,
and updates /opt/offensive/offensivectl.py.
"""

import os
import re
import json
import subprocess
import requests

OFFECTL_PATH = "/opt/offensive/offensivectl.py"
OLLAMA_API = "http://127.0.0.1:11434/api/generate"
MODEL_NAME = "qwen2.5"  # Or your active local model

def get_systemd_services():
    """Queries system and user systemd services matching omniscient or offensive."""
    services = []
    
    # Commands to check system and user services
    commands = [
        ["systemctl", "list-units", "--type=service", "--all", "--no-legend"],
        ["systemctl", "--user", "list-units", "--type=service", "--all", "--no-legend"]
    ]
    
    for cmd in commands:
        try:
            is_user = "--user" in cmd
            res = subprocess.run(cmd, capture_output=True, text=True, check=True)
            for line in res.stdout.splitlines():
                parts = line.strip().split(maxsplit=4)
                if not parts:
                    continue
                unit = parts[0]
                if "omniscient" in unit.lower() or "offensive" in unit.lower():
                    # Fetch detailed unit properties (ExecStart, Description)
                    scope = "--user" if is_user else "--system"
                    show_cmd = ["systemctl", scope, "show", unit, "--property=Description,ExecStart,LoadState,ActiveState"]
                    show_res = subprocess.run(show_cmd, capture_output=True, text=True)
                    
                    props = {}
                    for prop_line in show_res.stdout.splitlines():
                        if "=" in prop_line:
                            k, v = prop_line.split("=", 1)
                            props[k] = v
                            
                    services.append({
                        "unit": unit,
                        "scope": "user" if is_user else "system",
                        "description": props.get("Description", "No description"),
                        "exec_start": props.get("ExecStart", "Unknown"),
                        "status": props.get("ActiveState", "unknown")
                    })
        except Exception as e:
            print(f"[!] Error querying systemd ({'user' if is_user else 'system'}): {e}")
            
    return services

def analyze_with_ollama(services):
    """Sends service metadata to local Ollama for intelligent categorization."""
    if not services:
        return []
        
    prompt = f"""
You are an expert Linux systems engineer and security framework architect. 
Analyze the following discovered systemd services related to the Omniscient/Offensive framework on host 'omniscient'.
For each service, provide a clean, concise functional categorization, primary use case, and recommended CLI management hook name.

Services Payload:
{json.dumps(services, indent=2)}

Return ONLY a valid JSON array of objects with keys: "unit", "category", "summary", and "command_key". Do not include markdown code fences or conversational text.
"""
    
    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False,
        "format": "json"
    }
    
    try:
        print(f"[*] Querying local Ollama model ({MODEL_NAME}) to categorize services...")
        response = requests.post(OLLAMA_API, json=payload, timeout=60)
        res_json = response.json()
        return json.loads(res_json.get("response", "[]"))
    except Exception as e:
        print(f"[!] Ollama categorization failed: {e}")
        return []

def update_offensivectl(categorized_services):
    """Updates /opt/offensive/offensivectl.py with the indexed service dictionary."""
    if not os.path.exists(OFFECTL_PATH):
        print(f"[!] Target controller not found at {OFFECTL_PATH}")
        return

    with open(OFFECTL_PATH, "r") as f:
        content = f.read()

    # Generate dictionary string
    registry_block = "\n# --- AUTO-GENERATED OMNISCIENT SERVICE REGISTRY START ---\n"
    registry_block += "REGISTERED_SERVICES = " + json.dumps(categorized_services, indent=4) + "\n"
    registry_block += "# --- AUTO-GENERATED OMNISCIENT SERVICE REGISTRY END ---\n"

    # Replace existing registry block or append
    if "AUTO-GENERATED OMNISCIENT SERVICE REGISTRY START" in content:
        pattern = r"# --- AUTO-GENERATED OMNISCIENT SERVICE REGISTRY START ---.*?# --- AUTO-GENERATED OMNISCIENT SERVICE REGISTRY END ---"
        new_content = re.sub(pattern, registry_block.strip(), content, flags=re.DOTALL)
    else:
        new_content = content + "\n\n" + registry_block

    with open(OFFECTL_PATH, "w") as f:
        f.write(new_content)
        
    print(f"[+] Successfully indexed {len(categorized_services)} services into {OFFECTL_PATH}")

if __name__ == "__main__":
    print("[*] Scanning host 'omniscient' for systemd services...")
    discovered = get_systemd_services()
    print(f"[*] Discovered {len(discovered)} matching services.")
    
    if discovered:
        analyzed = analyze_with_ollama(discovered)
        if analyzed:
            update_offensivectl(analyzed)
        else:
            print("[!] No analysis returned from Ollama.")
    else:
        print("[*] No matching services found.")
