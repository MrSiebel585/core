from __future__ import annotations

import json
import os
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


def default_log_path() -> Path:
    env_path = os.environ.get("OFFENSIVECTL_LOG")
    if env_path:
        return Path(env_path)
    primary = Path("/var/log/offensive/offensivectl.log")
    if primary.exists() or os.access(primary.parent, os.W_OK):
        return primary
    return Path.home() / ".local/state/offensivectl/offensivectl.log"


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


@dataclass
class WorkflowSummary:
    run_id: str
    workflow: str
    start_ts: datetime | None = None
    end_ts: datetime | None = None
    rc: int | None = None
    steps: list[dict[str, Any]] = field(default_factory=list)

    @property
    def duration_sec(self) -> float | None:
        if self.start_ts and self.end_ts:
            return max(0.0, (self.end_ts - self.start_ts).total_seconds())
        if self.start_ts and self.steps:
            last_step_ts = _parse_ts(self.steps[-1].get("ts"))
            if last_step_ts:
                return max(0.0, (last_step_ts - self.start_ts).total_seconds())
        return None

    @property
    def failed(self) -> bool:
        if self.rc is not None and self.rc != 0:
            return True
        return any((s.get("rc") or 0) != 0 for s in self.steps)


def analyze_log(
    log_path: Path,
    workflow_filter: str | None = None,
    last_n: int | None = None,
    failures_only: bool = False,
) -> dict[str, Any]:
    runs: dict[str, WorkflowSummary] = {}
    standalone_calls: list[dict[str, Any]] = []
    exit_codes: Counter[str] = Counter()
    failures: list[dict[str, Any]] = []
    malformed_lines = 0

    if not log_path.exists():
        return {
            "log_path": str(log_path),
            "exists": False,
            "workflows": [],
            "standalone_count": 0,
            "exit_codes": {},
            "failures": [],
            "malformed_lines": 0,
        }

    with log_path.open("r", encoding="utf-8", errors="replace") as fh:
        for line_no, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                malformed_lines += 1
                continue

            event = rec.get("event")
            wf_name = rec.get("workflow") or "standalone"
            run_id = rec.get("run_id") or "none"

            if workflow_filter and wf_name != workflow_filter:
                continue

            if event == "workflow_start":
                summary = runs.setdefault(
                    run_id, WorkflowSummary(run_id=run_id, workflow=wf_name)
                )
                summary.workflow = wf_name
                summary.start_ts = _parse_ts(rec.get("ts"))

            elif event == "workflow_step":
                summary = runs.setdefault(
                    run_id, WorkflowSummary(run_id=run_id, workflow=wf_name)
                )
                step_rc = int(rec.get("rc", 0))
                exit_codes[str(step_rc)] += 1
                summary.steps.append(rec)
                if step_rc != 0:
                    failures.append(
                        {
                            "ts": rec.get("ts"),
                            "source": f"workflow:{wf_name}",
                            "run_id": run_id,
                            "rc": step_rc,
                            "cmd": rec.get("cmd"),
                        }
                    )

            elif event == "workflow_end":
                summary = runs.setdefault(
                    run_id, WorkflowSummary(run_id=run_id, workflow=wf_name)
                )
                summary.end_ts = _parse_ts(rec.get("ts"))
                if rec.get("rc") is not None:
                    summary.rc = int(rec.get("rc"))

            elif "alias" in rec and wf_name == "standalone":
                rc = int(rec.get("rc", 0))
                exit_codes[str(rc)] += 1
                standalone_calls.append(rec)
                if rc != 0:
                    failures.append(
                        {
                            "ts": rec.get("ts"),
                            "source": f"alias:{rec.get('alias')}",
                            "run_id": run_id,
                            "rc": rc,
                            "cmd": rec.get("cmd"),
                        }
                    )

    ordered_runs = list(runs.values())
    if failures_only:
        ordered_runs = [r for r in ordered_runs if r.failed]
    if last_n is not None and last_n > 0:
        ordered_runs = ordered_runs[-last_n:]

    # Average duration per workflow name
    durations_by_wf: dict[str, list[float]] = defaultdict(list)
    for r in runs.values():
        if r.duration_sec is not None:
            durations_by_wf[r.workflow].append(r.duration_sec)

    avg_durations = {
        wf: round(sum(vals) / len(vals), 3) for wf, vals in durations_by_wf.items()
    }

    return {
        "log_path": str(log_path),
        "exists": True,
        "workflows": [
            {
                "run_id": r.run_id,
                "workflow": r.workflow,
                "start_ts": r.start_ts.isoformat() if r.start_ts else None,
                "end_ts": r.end_ts.isoformat() if r.end_ts else None,
                "duration_sec": round(r.duration_sec, 3)
                if r.duration_sec is not None
                else None,
                "steps_total": len(r.steps),
                "steps_failed": sum(1 for s in r.steps if (s.get("rc") or 0) != 0),
                "rc": r.rc,
                "status": "FAIL" if r.failed else "OK",
            }
            for r in ordered_runs
        ],
        "avg_durations_sec": avg_durations,
        "standalone_count": len(standalone_calls),
        "exit_codes": dict(sorted(exit_codes.items(), key=lambda item: int(item[0]))),
        "failures": failures[-last_n:] if (last_n and last_n > 0) else failures,
        "malformed_lines": malformed_lines,
    }


def format_report(report: dict[str, Any]) -> str:
    if not report["exists"]:
        return f"No log file found at: {report['log_path']}"

    lines: list[str] = []
    lines.append(f"Log File: {report['log_path']}")
    lines.append(
        f"Workflow Runs: {len(report['workflows'])} | "
        f"Standalone Alias Calls: {report['standalone_count']} | "
        f"Failures: {len(report['failures'])}"
    )

    if report["exit_codes"]:
        rc_summary = ", ".join(f"rc={k}:{v}" for k, v in report["exit_codes"].items())
        lines.append(f"Exit Codes: {rc_summary}")

    if report["avg_durations_sec"]:
        avg_str = ", ".join(
            f"{wf}={sec}s" for wf, sec in report["avg_durations_sec"].items()
        )
        lines.append(f"Avg Workflow Duration: {avg_str}")

    lines.append("\n--- Workflow Runs ---")
    if not report["workflows"]:
        lines.append("  (none)")
    else:
        for w in report["workflows"]:
            dur = f"{w['duration_sec']}s" if w["duration_sec"] is not None else "n/a"
            rc_str = str(w["rc"]) if w["rc"] is not None else "open"
            lines.append(
                f"  [{w['status']}] run={w['run_id']} wf={w['workflow']} "
                f"dur={dur} steps={w['steps_total'] - w['steps_failed']}/{w['steps_total']} ok rc={rc_str}"
            )

    lines.append("\n--- Failures ---")
    if not report["failures"]:
        lines.append("  (none)")
    else:
        for f in report["failures"]:
            cmd_str = (
                " ".join(f["cmd"])
                if isinstance(f["cmd"], list)
                else str(f.get("cmd") or "")
            )
            lines.append(
                f"  {f.get('ts') or '-'} | {f['source']} (run={f['run_id']}) "
                f"rc={f['rc']} | {cmd_str}"
            )

    if report["malformed_lines"]:
        lines.append(f"\nSkipped malformed JSON lines: {report['malformed_lines']}")

    return "\n".join(lines)
