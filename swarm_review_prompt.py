#!/usr/bin/env python3
import json
import sys

data = json.load(open(sys.argv[1], encoding="utf-8"))
print(f"Task Name   : {data.get('name')}")
print(f"Target File : /opt/offensive/swarm/workspace/staging/{data.get('target_file')}")
print("Jail Scope  : /opt/offensive/swarm/workspace (Read-Only Host)")
print("Instructions:")
print(f"  {data.get('goal')}\n")
