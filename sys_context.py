#!/usr/bin/env python3
import os
import sys
import json
import platform
import subprocess
import socket
from datetime import datetime

def get_system_context():
    """Gathers dynamic host environment metadata and runtime context."""
    context = {
        "timestamp": datetime.now().isoformat(),
        "hostname": socket.gethostname(),
        "os": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "architecture": platform.machine(),
        },
        "python_version": platform.python_version(),
        "user": {
            "euid": os.geteuid(),
            "username": os.getenv("USER", "unknown"),
            "home": os.path.expanduser("~"),
            "is_root": os.geteuid() == 0,
        },
        "network": {
            "ip_addresses": [],
        },
        "environment_vars": {
            "shell": os.getenv("SHELL", ""),
            "term": os.getenv("TERM", ""),
            "path": os.getenv("PATH", ""),
        }
    }

    # Gather local non-loopback IP addresses
    try:
        res = subprocess.run(["ip", "-j", "addr"], capture_output=True, text=True)
        if res.returncode == 0:
            interfaces = json.loads(res.stdout)
            for iface in interfaces:
                if iface.get("ifname") != "lo":
                    for addr in iface.get("addr_info", []):
                        if addr.get("family") == "inet":
                            context["network"]["ip_addresses"].append({
                                "interface": iface.get("ifname"),
                                "address": addr.get("local")
                            })
    except Exception:
        pass

    # Gather memory and disk usage if available
    try:
        mem_bytes = os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')
        context["hardware"] = {
            "total_ram_gb": round(mem_bytes / (1024**3), 2),
            "cpu_count": os.cpu_count()
        }
    except Exception:
        pass

    return context

def format_context_prompt():
    """Formats the system context into a concise block for LLM prompts."""
    ctx = get_system_context()
    ips = ", ".join([f"{i['interface']}:{i['address']}" for i in ctx["network"]["ip_addresses"]]) or "None"
    
    prompt_block = f"""
[Host Environment Context]
Hostname: {ctx['hostname']}
OS/Kernel: {ctx['os']['system']} {ctx['os']['release']} ({ctx['os']['architecture']})
User: {ctx['user']['username']} (Root: {ctx['user']['is_root']})
Active IPs: {ips}
Hardware: {ctx.get('hardware', {}).get('cpu_count', 'N/A')} CPUs, {ctx.get('hardware', {}).get('total_ram_gb', 'N/A')} GB RAM
Framework Root: /opt/offensive/
"""
    return prompt_block.strip()

if __name__ == "__main__":
    if "--json" in sys.argv:
        print(json.dumps(get_system_context(), indent=2))
    else:
        print(format_context_prompt())
