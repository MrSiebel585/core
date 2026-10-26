#!/usr/bin/env python3
"""Install the conversational launcher, preserving the current command as backup."""
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import tempfile


def install(target=Path("/opt/offensive/bin/offensivectl")):
    source = Path(__file__).resolve().parent / "bin/offensivectl"
    target = Path(target)
    if target.is_symlink():
        raise ValueError(f"Launcher is a symlink; inspect its destination before replacing it: {target}")
    content = source.read_bytes()
    if target.exists() and target.read_bytes() == content:
        print(f"Conversational offensivectl is already installed at {target}.")
        return
    backup = None
    if target.exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup = target.with_name(target.name + ".before-conversation-" + stamp)
        shutil.copy2(target, backup)
    descriptor, temporary = tempfile.mkstemp(prefix=".offensivectl-", dir=target.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o755)
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)
    print(f"Installed conversational offensivectl at {target}.")
    if backup:
        print(f"Previous launcher preserved at {backup}.")


if __name__ == "__main__":
    try:
        install()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Could not install offensivectl: {exc}")
