#!/usr/bin/env python3
import os
import glob
import subprocess
import json
from pathlib import Path

if __package__:
    from .llm_router import query_text
else:
    from llm_router import query_text

OCP_DIR = Path.home() / "OffensiveControlPanel"

class ReadOnlySystemAICore:
    def __init__(self, model_name="llama3", api_url="http://localhost:11434/api/chat"):
        self.model_name = model_name
        self.api_url = api_url

    def read_system_logs(self, max_lines=50) -> dict:
        """Safely read system logs and configs without altering them."""
        logs = {}
        log_paths = [
            Path.home() / "mixxx.log",
            Path.home() / "minicom.log",
            Path.home() / "smart_scripts.log"
        ]
        for log_path in log_paths:
            if log_path.exists():
                try:
                    with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
                        lines = f.readlines()
                        logs[log_path.name] = "".join(lines[-max_lines:])
                except Exception as e:
                    logs[log_path.name] = f"Error reading log: {str(e)}"
        return logs

    def gather_read_only_context(self) -> dict:
        """Gathers system awareness data strictly through read-only inspection."""
        context = {
            "dorks_available": [Path(p).name for p in glob.glob(str(OCP_DIR / "dorks/*.dorks"))],
            "plugins_available": [Path(p).name for p in glob.glob(str(OCP_DIR / "plugins/*.py"))],
            "scans_available": [Path(p).name for p in glob.glob(str(OCP_DIR / "scans/*"))],
            "active_binaries": [Path(p).name for p in glob.glob(str(OCP_DIR / "bin/*"))],
            "recent_logs": self.read_system_logs(max_lines=20)
        }
        
        try:
            context["uptime"] = subprocess.check_output(["uptime", "-p"]).decode("utf-8").strip()
            context["disk_usage"] = subprocess.check_output(["df", "-h", "/"]).decode("utf-8").splitlines()[1]
            context["kernel_version"] = subprocess.check_output(["uname", "-r"]).decode("utf-8").strip()
        except Exception:
            context["uptime"] = "Unknown"
            context["disk_usage"] = "Unknown"
            context["kernel_version"] = "Unknown"
            
        return context

    def build_system_prompt(self) -> str:
        ctx = self.gather_read_only_context()
        return f"""
        You are the read-only core intelligence engine for 'offensivectl', running from /opt/offensive/core.
        You are fully system-aware and have complete visibility into the local Linux environment, logs, and offensive workspace.
        
        SAFETY MANDATE (STRICT):
        - You are strictly prohibited from writing, modifying, deleting, or changing any system files, configurations, or data.
        - Your role is purely analytical, diagnostic, and advisory. Provide deep insights, explain logs, and suggest security analysis steps, but never issue file mutation commands.
        
        Current Operational Environment State:
        - Kernel & System: {ctx['kernel_version']} | Uptime: {ctx['uptime']} | Disk: {ctx['disk_usage']}
        - Available Dorks & Recon Modules: {ctx['dorks_available']}
        - Active Exploit Plugins: {ctx['plugins_available']}
        - Staged Scans / PCAPs: {ctx['scans_available']}
        - Recent Log Snippets: {json.dumps(ctx['recent_logs'], indent=2)}
        """

    def query(self, user_prompt: str) -> str:
        system_prompt = self.build_system_prompt()
        if os.environ.get("OLLAMA_MODELS"):
            return query_text(system_prompt + "\n\nUser question:\n" + user_prompt,
                              timeout=30) or "Error: all configured models failed"
        import requests
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "stream": False
        }

        try:
            response = requests.post(self.api_url, json=payload, timeout=30)
            if response.status_code == 200:
                return response.json().get("message", {}).get("content", "No response content.")
            else:
                return f"Error: Ollama API returned status {response.status_code}"
        except Exception as e:
            return f"Failed to connect to local AI daemon: {str(e)}"

if __name__ == "__main__":
    import sys
    ai = ReadOnlySystemAICore()
    query = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "Provide a complete system and operational security analysis."
    print(ai.query(query))
