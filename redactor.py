#!/usr/bin/env python3
import re
import sys
import unicodedata

# Regex patterns for sensitive token extraction
REDACTION_PATTERNS = {
    "IPv4 Private": re.compile(r"\b(10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3})\b", re.IGNORECASE),
    "Private SSH Key": re.compile(r"-----BEGIN (RSA|EC|OPENSSH|DSA) PRIVATE KEY-----[\s\S]*?-----END \1 PRIVATE KEY-----", re.DOTALL | re.IGNORECASE),
    "AWS Key": re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b", re.IGNORECASE),
    "Generic API Token/Secret": re.compile(r"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*['\"]?([a-zA-Z0-9_\-]{16,})['\"]?", re.IGNORECASE | re.DOTALL),
    "Shadow Password Hash": re.compile(r"\$6\$[a-zA-Z0-9./]{8,16}\$[a-zA-Z0-9./]{86}", re.IGNORECASE),
}

def sanitize(text: str) -> str:
    """Replaces sensitive tokens in raw text with redaction placeholders."""
    sanitized_text = text
    for pattern in REDACTION_PATTERNS.values():
        sanitized_text = pattern.sub(f"[REDACTED_{pattern.pattern.split()[1].upper().replace(' ', '_')}]", sanitized_text)
    return unicodedata.normalize("NFKD", sanitized_text)

def main() -> None:
    if not sys.stdin.isatty():
        raw_input = sys.stdin.read()
        print(sanitize(raw_input))
    elif len(sys.argv) > 1:
        print(sanitize(" ".join(sys.argv[1:])))
    else:
        sample = "Server IP: 192.168.1.50, API_KEY='ak_live_8f93a104bc8d21ef9a', Hash: $6$rounds=5000$saltsalt$hashhashhash..."
        print("[*] Running sample redaction:")
        print(sanitize(sample))

if __name__ == "__main__":
    main()