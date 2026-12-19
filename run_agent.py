#!/usr/bin/env python3
import argparse
import json
import os
import requests

# Configuration
OLLAMA_API_URL = "http://localhost:11434/api/generate"
DEFAULT_MODEL = "osint-analyst:latest"
PROMPTS_DIR = "/opt/offensive/prompts"
KNOWLEDGEBASE_DIR = "/opt/offensive/knowledgebase"

# Define a strict JSON schema for knowledgebase ingestion
OSINT_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "target": {"type": "string"},
        "executive_summary": {"type": "string"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "vector": {"type": "string"},
                    "relationship": {"type": "string"},
                    "lookup_strategy": {"type": "string"},
                    "confidence": {"type": "string", "enum": ["High", "Medium", "Low"]}
                },
                "required": ["vector", "relationship", "lookup_strategy", "confidence"]
            }
        }
    },
    "required": ["target", "executive_summary", "findings"]
}

def load_system_prompt(prompt_name):
    """Loads a specific system prompt file from the offensive framework directory."""
    prompt_path = os.path.join(PROMPTS_DIR, f"{prompt_name}.txt")
    if not os.path.exists(prompt_path):
        raise FileNotFoundError(f"Prompt template '{prompt_name}' not found at {prompt_path}")
    
    with open(prompt_path, "r", encoding="utf-8") as f:
        return f.read().strip()

def query_ollama_structured(model, system_prompt, target_query):
    """Sends a structured payload enforcing a JSON schema response to the local Ollama API."""
    payload = {
        "model": model,
        "prompt": f"Target Scope / Input Data:\n{target_query}",
        "system": system_prompt,
        "format": OSINT_JSON_SCHEMA,
        "options": {
            "temperature": 0.0
        },
        "stream": False
    }
    
    try:
        response = requests.post(OLLAMA_API_URL, json=payload, timeout=120)
        response.raise_for_status()
        raw_response = response.json().get("response", "{}")
        return json.loads(raw_response)
    except requests.exceptions.RequestException as e:
        print(f"[!] Error connecting to Ollama service: {e}")
        return None
    except json.JSONDecodeError as e:
        print(f"[!] Failed to parse model response as JSON: {e}")
        return None

def save_to_knowledgebase(target_name, agent_type, structured_data):
    """Saves guaranteed structured JSON findings into knowledgebase files."""
    os.makedirs(KNOWLEDGEBASE_DIR, exist_ok=True)
    kb_file = os.path.join(KNOWLEDGEBASE_DIR, f"{target_name}_kb.json")
    
    if os.path.exists(kb_file):
        with open(kb_file, "r", encoding="utf-8") as f:
            kb_data = json.load(f)
    else:
        kb_data = {"target": target_name, "entries": []}
        
    kb_data["entries"].append({
        "agent": agent_type,
        "data": structured_data
    })
    
    with open(kb_file, "w", encoding="utf-8") as f:
        json.dump(kb_data, f, indent=4)
    print(f"[+] Structured findings successfully appended to knowledgebase: {kb_file}")

def main():
    parser = argparse.ArgumentParser(description="Omniscient Offensive OSINT Structured Automation Script")
    parser.add_argument("--target", required=True, help="Target organization or domain name")
    parser.add_argument("--prompt", required=True, help="Name of the prompt file in /opt/offensive/prompts/ (without extension)")
    parser.add_argument("--input-data", required=True, help="Raw data, domain list, or description to feed into the agent")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Ollama model to use (default: {DEFAULT_MODEL})")
    
    args = parser.parse_args()
    
    print(f"[*] Initializing Omniscient Offensive structured agent [{args.prompt}] using model [{args.model}]...")
    
    try:
        system_prompt = load_system_prompt(args.prompt)
        print(f"[+] Loaded system prompt successfully.")
        
        structured_result = query_ollama_structured(args.model, system_prompt, args.input_data)
        if structured_result:
            print("\n--- Structured JSON Agent Response ---")
            print(json.dumps(structured_result, indent=4))
            print("--------------------------------------\n")
            
            save_to_knowledgebase(args.target, args.prompt, structured_result)
        else:
            print("[!] No valid structured response received from the agent.")
            
    except Exception as e:
        print(f"[!] Execution failed: {e}")

if __name__ == "__main__":
    main()
