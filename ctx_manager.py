#!/usr/bin/env python3
import sys

MAX_CHARS_DEFAULT = 4000

def prepare_context(raw_text, max_chars=MAX_CHARS_DEFAULT):
    if not raw_text:
        return ""
    
    clean_text = raw_text.strip()
    if len(clean_text) <= max_chars:
        return clean_text

    # Take head and tail when logs exceed character limit
    half = max_chars // 2
    head = clean_text[:half]
    tail = clean_text[-half:]
    
    return f"{head}\n\n[... TRUNCATED {len(clean_text) - max_chars} CHARACTERS FOR OLLAMA CONTEXT ...]\n\n{tail}"

if __name__ == "__main__":
    if not sys.stdin.isatty():
        input_data = sys.stdin.read()
        print(prepare_context(input_data))
