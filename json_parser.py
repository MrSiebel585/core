#!/usr/bin/env python3
import json
import re
import sys

def extract_json(raw_text):
    """
    Extracts JSON object or array content from raw text or markdown code blocks.
    """
    if not raw_text:
        return None

    # Look for JSON markdown code blocks first
    json_block = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", raw_text)
    if json_block:
        content = json_block.group(1).strip()
    else:
        # Fall back to matching the outermost brackets or braces
        match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", raw_text)
        content = match.group(1).strip() if match else raw_text.strip()

    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return None

def validate_schema(data, required_keys):
    """
    Validates that extracted dictionary data contains all mandatory keys.
    """
    if not isinstance(data, dict):
        return False, "Parsed data is not a valid JSON object (dict)."

    missing = [key for key in required_keys if key not in data]
    if missing:
        return False, f"Missing required JSON keys: {', '.join(missing)}"

    return True, "Valid"

if __name__ == "__main__":
    if not sys.stdin.isatty():
        raw_input = sys.stdin.read()
        parsed = extract_json(raw_input)
        if parsed is not None:
            print(json.dumps(parsed, indent=2))
        else:
            print("[!] Error: Failed to extract valid JSON structure from input.", file=sys.stderr)
            sys.exit(1)
    else:
        print("Usage: Pass raw LLM text stream via stdin to parse and sanitize JSON.")
