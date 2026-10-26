#!/usr/bin/env python3
import sys
import subprocess

BLACKLIST_TERMS = ["rm -rf /", "mkfs", "dd if=/dev/zero", "> /dev/sd", "chmod -R 777 /"]

def is_safe(command):
    for term in BLACKLIST_TERMS:
        if term in command:
            return False
    return True

def confirm_and_run(command, description="Proposed Action"):
    print(f"\n[EXEC GUARD] {description}:")
    print(f"  $ {command}")
    
    if not is_safe(command):
        print("  [!] BLOCKED: Command contains dangerous or destructive syntax.")
        return False

    choice = input("Execute command? [y/N]: ").strip().lower()
    if choice == 'y':
        print("[*] Executing...")
        try:
            result = subprocess.run(command, shell=True, check=True, text=True, capture_output=True)
            print(result.stdout)
            return True
        except subprocess.CalledProcessError as e:
            print(f"[!] Execution failed: {e.stderr}")
            return False
    else:
        print("[*] Action skipped by user.")
        return False

if __name__ == "__main__":
    if len(sys.argv) > 1:
        confirm_and_run(" ".join(sys.argv[1:]))
