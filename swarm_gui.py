#!/usr/bin/env python3
"""Local Web Control Room for Jailed Swarm Orchestrator"""
import html, json, os, shutil, subprocess, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

JAIL = Path("/opt/offensive/swarm/workspace")
PENDING, QUEUE, STAGING = JAIL / "pending_approval", JAIL / "queue", JAIL / "staging"
SWARM_LOG = Path("/var/log/offensivectl/jailed-swarm.log")
VERIFIED_LOG = Path("/var/log/offensivectl/verified-executions.log")
HOST, PORT = "127.0.0.1", int(os.environ.get("SWARM_GUI_PORT", "8799"))

def audit(msg): subprocess.run(["logger", "-t", "omniscient-audit", msg], check=False)
def tail_lines(p, n=25):
    return "\n".join(p.read_text(errors="ignore").splitlines()[-n:]) if p.exists() else "No entries yet."

def render_page(banner=""):
    for d in (PENDING, QUEUE, STAGING): d.mkdir(parents=True, exist_ok=True)
    pcards = []
    for f in sorted(PENDING.glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        fn = html.escape(f.name)
        pcards.append(f"<div class='card pending'><b>{html.escape(d.get('name',''))}</b> ({fn})<div class='meta'>Target: staging/{html.escape(d.get('target_file',''))}</div><pre>{html.escape(d.get('goal',''))}</pre><form method='post' action='/action'><input type='hidden' name='file' value='{fn}'><button name='op' value='approve' class='btn approve'>Approve & Queue</button> <button name='op' value='reject' class='btn reject'>Delete</button></form></div>")
    qitems = [f"<li><code>{html.escape(f.name)}</code></li>" for f in sorted(QUEUE.glob("*.json"))]
    scards = []
    for st in sorted(STAGING.glob("*.status.json")):
        d = json.loads(st.read_text(encoding="utf-8"))
        stem = st.name.replace(".status.json", "")
        py = STAGING / f"{stem}.py"
        code = html.escape(py.read_text(errors="ignore")[:2500]) if py.exists() else ""
        err = html.escape(d.get("last_error", ""))
        scards.append(f"<div class='card staged'><b>{html.escape(stem)}.py</b> [{html.escape(d.get('status',''))}]{'<pre class=err>'+err+'</pre>' if err else ''}<details><summary>Inspect Code</summary><pre>{code}</pre></details><form method='post' action='/action'><input type='hidden' name='file' value='{html.escape(stem)}.py'><input name='dest' value='/opt/offensive/bin/{html.escape(stem)}.py' style='width:65%'> <button name='op' value='promote' class='btn promote'>Promote</button></form></div>")
    bhtml = f"<div class='banner'>{html.escape(banner)}</div>" if banner else ""
    return f"""<!doctype html><html><head><meta charset='utf-8'><title>Swarm Control Room</title><style>body{{font-family:monospace;background:#0d1117;color:#c9d1d9;padding:20px}}h1,h2{{color:#58a6ff}}.grid{{display:grid;grid-template-columns:1fr 1fr;gap:20px}}.panel{{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:16px}}.card{{background:#0d1117;border:1px solid #30363d;border-radius:6px;padding:12px;margin-bottom:12px}}.pending{{border-left:4px solid #d29922}}.staged{{border-left:4px solid #3fb950}}.meta{{font-size:12px;color:#8b949e;margin:4px 0}}pre{{background:#010409;padding:10px;border-radius:4px;white-space:pre-wrap;max-height:260px;overflow-y:auto}}pre.err{{color:#ff7b72}}.btn{{padding:6px 12px;border:none;border-radius:4px;cursor:pointer;font-weight:bold;color:#fff}}.add{{background:#1f6feb}}.approve{{background:#238636}}.reject{{background:#da3633}}.promote{{background:#8957e5}}input,textarea{{width:100%;box-sizing:border-box;background:#0d1117;color:#c9d1d9;border:1px solid #30363d;padding:7px;margin-bottom:8px}}.banner{{background:#1f6feb33;border:1px solid #58a6ff;padding:10px;margin-bottom:15px}}</style></head><body><h1>Omniscient Jailed-Swarm Control Room</h1>{bhtml}<div class='grid'><div class='panel'><h2>1. Stage New Task</h2><form method='post' action='/action'><input type='hidden' name='op' value='add'><input name='name' placeholder='Task name' required><input name='target_file' placeholder='Target filename (e.g. tool.py)' required><textarea name='goal' rows='3' placeholder='Instructions...' required></textarea><button class='btn add'>Stage for Approval</button></form><h2>2. Pending Approval ({len(pcards)})</h2>{''.join(pcards) or '<p>None</p>'}<h2>3. Execution Queue ({len(qitems)})</h2><ul>{''.join(qitems) or '<li>Empty</li>'}</ul></div><div class='panel'><h2>4. Staged Artifacts ({len(scards)})</h2>{''.join(scards) or '<p>None</p>'}<h2>5. Live Swarm Log</h2><pre id='sl'>{html.escape(tail_lines(SWARM_LOG))}</pre><h2>6. Rsyslog Verified Executions</h2><pre id='vl'>{html.escape(tail_lines(VERIFIED_LOG))}</pre></div></div><script>setInterval(async()=>{{let r=await fetch('/logs');if(r.ok){{let d=await r.json();sl.textContent=d.s;vl.textContent=d.v}}}},3000)</script></body></html>"""

class SwarmHandler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/logs":
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(json.dumps({"s": tail_lines(SWARM_LOG), "v": tail_lines(VERIFIED_LOG)}).encode())
            return
        msg = parse_qs(u.query).get("msg", [""])[0]
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
        self.wfile.write(render_page(msg).encode())

    def do_POST(self):
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()).items()}
        op, msg = form.get("op", ""), ""
        if op == "add":
            name = "".join(c if c.isalnum() or c in "_-" else "_" for c in form.get("name", "task"))
            target = Path(form.get("target_file", f"{name}.py")).name
            dest = PENDING / f"{int(time.time())}_{name}.json"
            dest.write_text(json.dumps({"name": name, "goal": form.get("goal", "").strip(), "target_file": target, "status": "PENDING_HUMAN_APPROVAL"}, indent=2))
            audit(f"GUI staged task '{name}' for human approval at {dest}")
            msg = f"Staged {name} for approval"
        elif op == "approve":
            fn = Path(form.get("file", "")).name
            if (PENDING / fn).exists():
                shutil.move(str(PENDING / fn), str(QUEUE / fn))
                audit(f"GUI human APPROVED task '{fn}' -> released to {QUEUE / fn}")
                msg = f"Approved {fn}"
        elif op == "reject":
            fn = Path(form.get("file", "")).name
            if (PENDING / fn).exists():
                (PENDING / fn).unlink()
                audit(f"GUI human REJECTED proposal '{fn}'")
                msg = f"Deleted {fn}"
        elif op == "promote":
            fn, dest_raw = Path(form.get("file", "")).name, form.get("dest", "").strip()
            src = STAGING / fn
            if src.exists() and dest_raw.startswith("/opt/offensive/"):
                dst = Path(dest_raw)
                if dst.exists(): shutil.copy2(dst, f"{dst}.bak.{int(time.time())}")
                shutil.copy2(src, dst); os.chmod(dst, 0o755)
                audit(f"GUI human PROMOTED verified artifact {src} to {dst}")
                msg = f"Promoted {fn} to {dst}"
        self.send_response(303); self.send_header("Location", f"/?msg={msg.replace(' ', '%20')}"); self.end_headers()

if __name__ == "__main__":
    print(f"[swarm-gui] Listening on http://{HOST}:{PORT}")
    ThreadingHTTPServer.allow_reuse_address = True; ThreadingHTTPServer((HOST, PORT), SwarmHandler).serve_forever()
