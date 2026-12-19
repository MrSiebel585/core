# Offensive Core

Core is the Python backend and command-line support layer for the Offensive
workspace at `/opt/offensive`. It provides configuration, discovery, supervised
execution, approval checks, SQLite persistence, conversational forensic tools,
local AI routing, and persistent learning memory.

Use the shared packages when building CLI, API, or GUI integrations. Standalone
utilities are also available, but their paths and side effects differ from the
shared backend. This document describes the current implementation.

## Contents

- [Requirements and quick start](#requirements-and-quick-start)
- [File and package reference](#file-and-package-reference)
- [Configuration](#configuration)
- [Using the shared backend](#using-the-shared-backend)
- [Conversational offensivectl](#conversational-offensivectl)
- [Multi-model AI execution](#multi-model-ai-execution)
- [Recursive learning](#recursive-learning)
- [Standalone utility examples](#standalone-utility-examples)
- [Persistence and generated output](#persistence-and-generated-output)
- [Checks and troubleshooting](#checks-and-troubleshooting)
- [Implementation limits](#implementation-limits)

## Requirements and quick start

The shared packages use Python's standard library. Source syntax requires Python
3.10 or later; execution supervision targets Linux/POSIX process groups. There is
no package installation manifest in this directory. Import `core` from its parent
workspace, or set `PYTHONPATH=/opt/offensive`.

Optional dependencies are feature-specific:

| Dependency | Used by |
| --- | --- |
| Ollama with installed model weights | Conversational answers, multi-model inference, learning, AI analysis and repair |
| A model supporting tool calls | Model-directed evidence inspection in `forensic_console.py` |
| `requests` | The default single-model chat path in `ai_core.py` |
| `llama-cpp-python` and a GGUF file | `llm_router.query_ai()` fallback inference |
| `ddgs`, or legacy `duckduckgo_search` | Web search in `web_researcher.py` |
| `zsh` | The preserved numeric console and legacy dispatch |
| `ss`, `lsof`, `ip`, `host` | Utilities checked by `dep_checker.py` |
| `df`, `find`, `logrotate` | Log management functions; rotation changes system log state |

Start the installed conversational command:

```sh
offensivectl
```

Or use the workspace launcher directly:

```sh
/opt/offensive/core/bin/offensivectl help
/opt/offensive/core/bin/offensivectl "show recent files"
```

Built-in file inspection, hashing, search, and timestamp extraction work without
Ollama. General conversation requires the configured model service. Model names
in examples are illustrative: select models installed on your machine.

## File and package reference

### Shared application packages

| File | Functionality and behavior |
| --- | --- |
| [`__init__.py`](__init__.py) | Marks the shared `core` package. |
| [`config/settings.py`](config/settings.py) | Frozen `OffensiveSettings`, absolute path validation, runtime env parsing, and explicit writable-directory creation. |
| [`config/__init__.py`](config/__init__.py) | Public exports: `OffensiveSettings`, `SettingsError`, `load_settings`. |
| [`models/entities.py`](models/entities.py) | Frozen records for `Engagement`, `Approval`, `Job`, and `Artifact`. |
| [`models/__init__.py`](models/__init__.py) | Exports the shared domain records. |
| [`execution/runner.py`](execution/runner.py) | `JobRequest`, `JobResult`, `JobRunner`, argument redaction, output redaction, cancellation, timeouts, and `ArtifactHasher`. |
| [`execution/__init__.py`](execution/__init__.py) | Public execution exports, including `redact_argv`. |
| [`storage/sqlite.py`](storage/sqlite.py) | `OffensiveDatabase`; creates the schema, persists domain records, records job results and artifacts, and redacts sensitive job parameter keys. |
| [`storage/__init__.py`](storage/__init__.py) | Exports `OffensiveDatabase`. |
| [`policy/approvals.py`](policy/approvals.py) | `ApprovalValidator` checks active engagement/approval status, action coverage, expiration, and exact target membership in both scopes. |
| [`policy/__init__.py`](policy/__init__.py) | Exports `ApprovalValidator` and `ApprovalError`. |
| [`registry/manifests.py`](registry/manifests.py) | Validates module/plugin manifests, constrains entrypoint paths, caches discovery, and provides compatibility scanners and tool readiness checks. |
| [`registry/catalog.py`](registry/catalog.py) | `WorkspaceCatalog` discovers modules, plugins, profiles, and interface launchers and returns a combined snapshot. |
| [`registry/__init__.py`](registry/__init__.py) | Exports registry definitions, scanners, errors, and workspace catalog classes. |
| [`services/jobs.py`](services/jobs.py) | `JobService` persists queued jobs, runs them in daemon threads, updates results, and supports operator cancellation. |
| [`services/__init__.py`](services/__init__.py) | Exports `JobService`. |

### Console and AI files

| File | Functionality and behavior |
| --- | --- |
| [`bin/offensivectl`](bin/offensivectl) | Shell wrapper that launches `core/forensic_console.py` with the caller's arguments. Its source path is fixed to this deployment. |
| [`forensic_console.py`](forensic_console.py) | English request parsing, session context, evidence tools, streaming chat, and bounded model tool calls; preserves explicit plugin and legacy command dispatch. |
| [`install_offensivectl.py`](install_offensivectl.py) | Backs up the installed launcher and atomically replaces it with the conversational wrapper. Requires write access to `/opt/offensive/bin`. |
| [`legacy_offensivectl.zsh`](legacy_offensivectl.zsh) | Preserved numeric menu, workspace status, recent output, searches, executable discovery, doctor, report generation, and plugin dispatch. |
| [`ai_core.py`](ai_core.py) | `ReadOnlySystemAICore` gathers selected host metadata, home-directory logs, and `~/OffensiveControlPanel` inventory for AI analysis. It does not inspect the entire machine despite the broader wording in its prompt. |
| [`llm_router.py`](llm_router.py) | `MultiModelRouter`, structured per-model results, parallel/chain/fallback modes, shared `query_text()`, and optional GGUF fallback through `query_ai()`. |
| [`self_learn.py`](self_learn.py) | Retrieves prior lessons, generates candidate answers, critiques them, stores accepted lessons and run records, and recursively explores follow-up questions within limits. |
| [`vector_db.py`](vector_db.py) | `LocalVectorMemory`: SQLite content storage, literal keyword search, token-overlap lesson retrieval, and exact accepted-lesson lookup. It does not compute embeddings. |
| [`self_introspect.py`](self_introspect.py) | Recursively indexes Python files in `core`, `modules`, and `plugins`, records syntax errors and top-level definitions, reads recent failure signals, and optionally asks AI for a remediation plan. |
| [`self_heal.py`](self_heal.py) | Generates a proposed repair, AST-validates it, saves a `.bak`, writes the target, and checks compilation. Its CLI can execute an initially syntax-valid target to discover runtime failures. |
| [`self_evolve.py`](self_evolve.py) | Generates a replacement script for an optimization goal, writes a `.bak`, applies the replacement, checks compilation, and restores original content if compilation fails. |
| [`web_researcher.py`](web_researcher.py) | Searches with DDG, asks AI for deeper follow-up queries, stops repeated queries, and synthesizes a report. Uses external web requests. |
| [`ollama_health_check.py`](ollama_health_check.py) | Checks the local Ollama model list and makes inference requests to measure responsiveness. Its built-in baseline model names are `llama3` and `mistral`. |
| [`dep_checker.py`](dep_checker.py) | Reports missing system utilities and local Ollama availability/model names. |

### Context, logs, evidence, and compatibility files

| File | Functionality and behavior |
| --- | --- |
| [`sys_context.py`](sys_context.py) | Host, OS, Python, identity, network address, RAM, and CPU metadata; formatted prompt text or JSON output. |
| [`ctx_manager.py`](ctx_manager.py) | `prepare_context()` keeps the head and tail of long input around a truncation notice; default content budget is 4,000 characters plus notice text. |
| [`json_parser.py`](json_parser.py) | Extracts JSON from raw text or Markdown fences and checks required dictionary keys. CLI reads stdin. |
| [`redactor.py`](redactor.py) | Regex-based sensitive-text sanitization and Unicode normalization; currently has a label-generation defect described under implementation limits. |
| [`exec_guard.py`](exec_guard.py) | Interactive command confirmation and a small dangerous-string denylist, followed by `shell=True` execution. This is separate from `JobRunner`. |
| [`state_db.py`](state_db.py) | Legacy SQLite global key/value context store and target telemetry table; running its CLI creates the database and writes sample context. |
| [`audit_logger.py`](audit_logger.py) | `AuditEvidenceLocker` stores execution records and exports hashed JSON reports, mirrored to the control panel with mode `0444`. Construction creates its directories/database. |
| [`log_digest.py`](log_digest.py) | Selects error/warning lines or a recent log tail, then requests an AI remediation report. Currently reads the full log before selecting lines. |
| [`log_manager.py`](log_manager.py) | Audits disk/log sizes, generates rotation suggestions, and exposes forced log rotation. `rotate` runs `logrotate -f`. |
| [`execution/control/offensive_core.py`](execution/control/offensive_core.py) | Separate historical control CLI for status, doctor, tool inventory/run, sessions, AI summaries, and docs; uses `/opt/omniscient/offensive`. It is not the conversational launcher. |
| [`migration/README.md`](migration/README.md) | Documents the external `offensive-migrate` command, TSV migration plans, transaction journal, and explicit apply mode. |
| [`tests/test_ai_learning.py`](tests/test_ai_learning.py) | Syntax, memory, model routing, learning, source collection, and mocked CLI pipeline tests. |
| [`tests/test_forensic_console.py`](tests/test_forensic_console.py) | English requests, selected-file context, evidence tools, streaming, model tool calls, dispatch, and installer tests. |

The directories `api/`, `auth/`, `contracts/`, `exceptions/`, `governance/`,
`logging/`, `runtime/`, `security/`, and `utils/` currently contain no implementation
files. They do not provide additional public APIs. `__pycache__/` is generated
Python cache data; `*.bak` files are historical backups, not active modules.

## Configuration

### Shared backend paths

`load_settings()` merges built-in defaults, an environment file, and process
environment variables, in that order. The environment file defaults to
`<detected source root>/config/runtime.env`, which is
`/opt/offensive/config/runtime.env` in this layout. Deployment layout policy is
in [`../config/immutable-fhs.tsv`](../config/immutable-fhs.tsv).

| Environment variable | Default | Purpose |
| --- | --- | --- |
| `OFFENSIVE_SOURCE_ROOT` | Detected parent of `core`, normally `/opt/offensive` | Source, modules, and plugins |
| `OFFENSIVE_RUNTIME_ROOT` | `/run/offensive` | Runtime files |
| `OFFENSIVE_LOG_ROOT` | `/var/log/offensive` | Application logs |
| `OFFENSIVE_SESSION_ROOT` | `/var/log/offensive/sessions` | Session logs |
| `OFFENSIVE_STATE_ROOT` | `/var/lib/offensive/state` | Durable state; `jobs_root` is its `jobs/` child |
| `OFFENSIVE_RESULTS_ROOT` | `/var/lib/offensive/workspaces` | Result workspaces |
| `OFFENSIVE_ARTIFACT_ROOT` | `/var/lib/offensive/artifacts` | Artifact destination |
| `OFFENSIVE_DATABASE_PATH` | `/var/lib/offensive/state/offensive.sqlite3` | Shared domain database |

Paths must be absolute after `~` expansion. Derived paths are `source_root/modules`,
`source_root/plugins`, and `source_root/plugins/manifests`. Changing a root variable
does not recalculate independently configured log, session, database, or artifact
paths: override each destination you need.

The env parser accepts `KEY=value`, optional `export`, comments, and surrounding
quotes. It is not a shell and does not expand `$VARIABLE` references or execute
commands. Loading settings creates no directories and does not export values into
`os.environ`; the AI utilities and console do not automatically load this file.

Python callers can supply `source_root=`, `env_file=`, or an `environ=` mapping.
An explicit `source_root=` overrides the corresponding environment value and also
determines default env-file discovery. Setting only `OFFENSIVE_SOURCE_ROOT` in the
process environment changes the final source path, not the env-file path selected
before merging.

A development configuration can keep writes in `/tmp`:

```sh
export OFFENSIVE_RUNTIME_ROOT=/tmp/offensive-dev/run
export OFFENSIVE_LOG_ROOT=/tmp/offensive-dev/logs
export OFFENSIVE_SESSION_ROOT=/tmp/offensive-dev/logs/sessions
export OFFENSIVE_STATE_ROOT=/tmp/offensive-dev/state
export OFFENSIVE_RESULTS_ROOT=/tmp/offensive-dev/results
export OFFENSIVE_ARTIFACT_ROOT=/tmp/offensive-dev/artifacts
export OFFENSIVE_DATABASE_PATH=/tmp/offensive-dev/state/offensive.sqlite3
```

### AI and console settings

| Variable or argument | Default | Consumers and scope |
| --- | --- | --- |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Conversational console base URL; `--host` overrides it |
| `OLLAMA_API` | `http://localhost:11434/api/generate` | Shared router's complete generation endpoint |
| `OLLAMA_MODEL` | Varies below | Selected single model; console `--model` overrides it |
| `OLLAMA_MODELS` | Unset | Comma-separated models for shared-router utilities; explicit `--models` overrides selection |
| `OLLAMA_EXECUTION_MODE` | `fallback` | Shared `query_text()` mode; explicit router and learner CLI `--mode` defaults to `parallel` |
| `GGUF_MODEL_PATH` | `~/.offensivectl/models/fallback.gguf` | Optional `query_ai()` fallback model |
| `OFFENSIVE_MEMORY_PATH` | `~/.offensivectl_vector.db` | Learning memory; explicit constructor path or learner `--memory` takes precedence |
| Console `--root` | Parent workspace, normally `/opt/offensive` | Discovery root; explicit evidence paths can be outside it |
| Console `--timeout` | `60` seconds | Model socket operations |
| Router/learner `--timeout` | `60` seconds | Each model request, not a whole-run time budget |
| Router/learner `--workers` | `2` | Maximum parallel generation requests |

The console defaults to `llama3.2`; the router and learner default to
`nemotron-3-super`; most analysis, research, healing, evolution, and log scripts
default to `llama3`. `ai_core.py` defaults to `llama3` through its constructor and
does not use `OLLAMA_MODEL` for that default single-model path. Its constructor
also accepts `model_name` and `api_url`.

`OLLAMA_MODELS` and `OLLAMA_EXECUTION_MODE` do not configure the conversational
console, which uses one selected chat model. `OLLAMA_HOST` does not redirect the
shared router: set `OLLAMA_API` for that endpoint. Dependency and health checks
use their own hardcoded `localhost:11434` endpoints. Router constants are loaded
at import time, so set environment variables before starting Python.

For example, select endpoints and installed models explicitly:

```sh
export OLLAMA_HOST=http://127.0.0.1:11434
export OLLAMA_API=http://127.0.0.1:11434/api/generate
export OLLAMA_MODEL=llama3
export OLLAMA_MODELS=llama3,mistral
export OLLAMA_EXECUTION_MODE=fallback
```

### Discovery configuration

`ManifestRegistry` reads recursive `modules/**/module.yaml` files and
`plugins/manifests/*.yaml` or `*.yml`. It supports a flat YAML subset of scalars
and lists, not arbitrary nested YAML. Definitions include identity/category,
entrypoint, risk level, authorization flags, tool dependencies, inputs, outputs,
and allowed actions. Entry points must remain inside their allowed module or
plugin root, and duplicate keys are rejected. Discovery is cached for 60 seconds
by default; use `force=True` or invalidate the cache to refresh it.

`WorkspaceCatalog` also reads `profiles/*.yaml`, checks known interface launcher
paths, and discovers executable files in `interfaces/launchers/`. Profiles use
`require_authorization`, `require_scope_file`, and `require_case_id`; module
manifests use `requires_authorization`, `requires_scope_file`, and
`requires_case_id`. These spellings are distinct in the current implementation.

## Using the shared backend

Initialize storage explicitly from the parent workspace:

```sh
cd /opt/offensive
python3 - <<'PYTHON'
from core.config import load_settings
from core.storage import OffensiveDatabase

settings = load_settings()
settings.ensure_writable_dirs()
database = OffensiveDatabase(settings.database_path)
database.initialize()
print(database.path)
PYTHON
```

This creates configured writable directories and initializes schema version 1.
The database uses WAL mode, foreign-key enforcement, and a five-second busy
timeout. Existing incompatible schema versions raise an error; there is no
version-upgrade engine in this repository layer.

A synchronous, harmless job example, also run from `/opt/offensive`:

```python
from pathlib import Path
from core.execution import JobRequest, JobRunner
from core.storage import OffensiveDatabase

root = Path("/tmp/offensive-core-demo")
database = OffensiveDatabase(root / "state.sqlite3")
database.initialize()
request = JobRequest(
    argv=("/usr/bin/printf", "Hello from Core\n"),
    action="demo",
    timeout_seconds=5,
)
database.create_job(request.action, job_id=request.job_id)
result = JobRunner(root / "jobs").run(request)
database.record_job_result(result)
print(result.status, result.stdout_path)
```

`JobRequest` also accepts engagement/approval IDs, target, working directory,
environment overrides, artifact paths, stdin text, and explicit sensitive values.
The runner inherits the process environment and applies the request's overrides.
It launches an argument list without implicitly invoking a shell; explicitly
passing a shell executable still runs that shell.

Each run writes `<jobs_root>/<job_id>/stdout.log`, `stderr.log`, and
`metadata.json`. Results include timestamps, exit code, error, paths, duration,
redacted argv, and SHA-256 artifact records. Terminal statuses are `completed`,
`failed`, `cancelled`, or `timed_out`. Secret-option values, supplied sensitive
values, and nonempty stdin text are removed by exact matching from captured
stdout/stderr before those files are hashed. Additional `artifact_paths` are
hashed as supplied; their contents are not automatically redacted or copied into
`artifact_root`.

For asynchronous execution, construct `JobService(database, runner)` and call
`submit(request)`. The service creates the job record itself: do not create it
again before submission. Use `database.get_job(job_id)` to inspect status,
`service.active_job_ids()` for local activity, and `service.cancel(job_id)` to
request cancellation. Threads are process-local daemons; there is no restart
recovery or durable background worker queue.

Approval checks are explicit. Before a governed submission, the integrating
application must call:

```python
from core.policy import ApprovalValidator

ApprovalValidator(database).validate(
    approval_id,
    engagement_id=engagement_id,
    action=action,
    target=target,
)
```

The validator requires active records, a matching engagement, an action match or
`*`, and exact target membership in both approval and engagement scopes.
Expiration is checked when present; an omitted expiration does not expire by
itself. CIDR ranges, DNS relationships, and wildcard targets are not expanded.
Neither `JobRunner` nor `JobService` automatically invokes this validator.

## Conversational offensivectl

The conversational replacement is `/opt/offensive/core/bin/offensivectl`.
It accepts plain-English requests and starts a continuing conversation when run
without arguments. Built-in evidence tools work without an AI service:

```sh
/opt/offensive/core/bin/offensivectl
/opt/offensive/core/bin/offensivectl "show recent files"
/opt/offensive/core/bin/offensivectl 'summarize "/path/to/auth example.log"'
/opt/offensive/core/bin/offensivectl 'search for "failed password" in /path/to/auth.log'
/opt/offensive/core/bin/offensivectl "hash /path/to/evidence.img"
/opt/offensive/core/bin/offensivectl "build a timeline from /path/to/auth.log"
```

After selecting a file, `hash it` and `build a timeline from that` refer to the
last selected file. File paths with spaces must be quoted within a full request.
`help` lists examples, and `quit` or Ctrl-D leaves the conversation. Ctrl-C
interrupts the current interactive request.

Broader questions use Ollama's streaming `/api/chat` endpoint and bounded tool
calling, following the [Ollama tool-calling protocol](https://docs.ollama.com/capabilities/tool-calling).
Set `OLLAMA_MODEL` (default `llama3.2`) to an installed model supporting tools,
and `OLLAMA_HOST` (default `http://127.0.0.1:11434`) for the server URL. The
equivalent flags are `--model` and `--host`. `--timeout` defaults to 60 seconds
per socket operation. Evidence requested through tools is sent to that configured
server, so select an endpoint appropriate for the evidence. The console shows a
plain-English explanation when the service is unavailable, while built-in
inspection, hashing, search, and timestamp extraction remain available.

Inspection reads at most 256 KiB and reports partial samples. Keyword search is
literal and bounded by 2,000 files, 256 KiB per file, approximately 8 MiB of text,
and 40 matching lines. Timestamp extraction recognizes ISO-style dates and retains
source order; it does not normalize unknown time zones or merge evidence sources.
Hashing streams the complete regular file and checks for size/mtime changes.
These reads do not provide write-blocked acquisition or a chain-of-custody system.
Conversation history remains in process memory and is not automatically saved.

The model can invoke only the declared evidence-reading tools. Shell commands,
modules, and generated code are not executed through model output. Existing
explicit plugins, such as `offensivectl ai`, retain their own behavior.
`offensivectl menu` opens the previous numeric console, and `offensivectl legacy
SUBCOMMAND` invokes the preserved launcher. The existing `doctor` and standalone
`analyze` commands also retain legacy behavior.

Activate the replacement in the current terminal without replacing installed files:

```sh
export PATH="/opt/offensive/core/bin:$PATH"
rehash  # zsh; use hash -r in bash
offensivectl
```

To replace `/opt/offensive/bin/offensivectl` permanently, run this from a session
with write access to that directory:

```sh
python3 /opt/offensive/core/install_offensivectl.py
```

The installer saves a timestamped backup of the current launcher, then atomically
installs the conversational wrapper. Re-running it leaves an identical installation
untouched. The original launcher is also preserved as `core/legacy_offensivectl.zsh`.

## Multi-model AI execution

From `/opt/offensive/core`, use installed Ollama model names:

```sh
python3 llm_router.py "Explain this workspace's job lifecycle" \
  --models llama3,mistral --mode parallel --workers 2 --timeout 60
```

Modes are `parallel` (independent answers), `chain` (each model reviews the previous
answer), and `fallback` (stop at the first successful model). JSON output includes
each model's response, error, and duration. A timeout applies per model request;
the CLI exits with status 1 when every model fails. Parallel execution uses at
most `--workers` requests at once. Models must already be available in Ollama.

Set `OLLAMA_MODELS=llama3,mistral` and
`OLLAMA_EXECUTION_MODE=parallel|chain|fallback` to use these modes in the existing
AI core, introspection, research, healing, evolution, and log utilities. Their
shared text interface defaults to `fallback`; parallel answers carry model labels.
Without `OLLAMA_MODELS`, each utility preserves its own single-model default.
`OLLAMA_API` overrides the generate endpoint (default
`http://localhost:11434/api/generate`). `query_ai()` retains the optional
`llama-cpp-python`/`GGUF_MODEL_PATH` fallback; explicit multi-model execution reports
Ollama failures without silently substituting another model.

## Recursive learning

```sh
python3 self_learn.py "Understand Core's execution and approval workflow" \
  --models llama3,mistral --review-model mistral \
  --source /opt/offensive/core \
  --memory /tmp/offensive-learning.sqlite3 \
  --max-depth 2 --max-nodes 8 --max-rounds 2 --max-model-calls 32
```

The learner retrieves relevant accepted memory, asks the selected models for
answers, requests a structured critique and synthesis, saves accepted lessons,
and recursively investigates follow-up questions. Rejected or malformed reviews
feed back into another round, up to the configured limit. Repeated questions and
duplicate lessons stop that branch. Failures, reviews, steps, and run summaries
are persisted in SQLite. Later runs reuse accepted lessons from the same memory
database. A run with no new lessons exits with status 1.

Defaults limit depth to 2, questions to 8, attempts per question to 2, follow-ups
per accepted lesson to 2, and total generation/review calls to 32. The call budget
reserves enough calls for all selected generation models plus a reviewer before
starting a round. The reviewer defaults to the last selected model. Each request
has a 60-second timeout; use `--timeout` to change it.

Repeat `--source` for multiple evidence paths. Directory collection recursively
reads `.py`, `.md`, `.txt`, and `.log` files, skips symlinks and dependency/config
directories, and stops after 50 files or 24,000 characters. Explicit files may
have any extension. Prompts further bound source and memory context. Provenance
includes source paths and SHA-256 hashes of the collected text excerpts. Reports
include model names, review feedback, memory IDs, and resource limits. Stored
answers and lessons can include excerpts copied from supplied files.

This is retrieval-based learning, not weight training or automatic source-code
modification. An accepted lesson passed model review; it is not independent
verification of factual accuracy. The learner does not execute generated code or
commands. Existing `self_heal.py` and `self_evolve.py` remain separate mutation
utilities.

`LocalVectorMemory.search_keyword()` preserves its tuple-based interface and now
queries `memory_chunks`, treats SQL wildcard characters literally, and limits
results. `retrieve()` ranks accepted learning records by token overlap; no vector
embedding engine is required. `OFFENSIVE_MEMORY_PATH` overrides the default
`~/.offensivectl_vector.db`.

## Standalone utility examples

Run these from `/opt/offensive/core`. Each command follows the behavior described
in the file reference; the write-capable utilities are separate from the
read-only conversational evidence tools.

```sh
# Diagnostics and context
python3 dep_checker.py
python3 ollama_health_check.py
python3 sys_context.py --json
python3 self_introspect.py --summary
python3 self_introspect.py --plan

# AI analysis; research also makes external search requests
python3 ai_core.py "Explain the collected system context"
python3 log_digest.py /path/to/auth.log
python3 web_researcher.py "Linux authentication log interpretation" 2
python3 log_manager.py audit

# Text preparation: stdin-based helpers
printf '%s' '{"status":"ready"}' | python3 json_parser.py
printf '%s' 'A long context sample' | python3 ctx_manager.py
```

The following examples intentionally write files or change log state:

```sh
# Repair/evolve a selected script; work on a reviewed copy
python3 self_heal.py /path/to/script-copy.py
python3 self_evolve.py /path/to/script-copy.py "Improve error handling"

# Record an execution and export/mirror its report
python3 audit_logger.py log example "printf hello" 0 "hello"
python3 audit_logger.py lock example_report

# Force the system logrotate configuration to run
python3 log_manager.py rotate
```

Healing and evolution currently establish syntax validity, not functional
correctness. Healing can execute the selected target from its CLI; evolution
compilation failure restores original content, but neither utility establishes
that a model-generated replacement is a correct implementation.

## Persistence and generated output

| Location | Writer and contents |
| --- | --- |
| Configured `database_path` | Shared SQLite `schema_meta`, `engagements`, `approvals`, `jobs`, and `artifacts` tables |
| Configured `state_root/jobs/<job_id>/` | `JobRunner` stdout, stderr, metadata; SHA-256 records identify the hashed files |
| `~/.offensivectl_vector.db` or configured memory path | `memory_chunks`; accepted lessons, learning-step records, and serialized run summaries |
| `~/.offensivectl_state.db` | `state_db.py` tables `global_context` and `target_telemetry`; telemetry collection is not automatically scheduled |
| `~/.offensivectl.log` | Appended activity messages from several standalone AI/log utilities and router fallback paths |
| `/opt/offensive/workspace/evidence.db` | Legacy audit `execution_logs` and `evidence_reports` tables |
| `/opt/offensive/workspace/reports/` | Audit JSON report exports with recorded SHA-256 hashes |
| `~/OffensiveControlPanel/reports/` | Mirrored audit report copies |
| `<target script>.bak` | Backups written by healing/evolution; later runs can replace an existing `.bak` |
| `/opt/offensive/state/analysis-*.txt` | Legacy console aggregate analysis reports |
| `/opt/offensive/bin/offensivectl.before-conversation-*` | Installer backups of the previous command |

The legacy state, audit, and utility log paths are not redirected by
`OFFENSIVE_STATE_ROOT` or `OFFENSIVE_DATABASE_PATH`. They are separate stores;
there is no automatic synchronization between them or between learning memory
and the conversational console. The console keeps its conversation only in RAM.

Audit reports use read-only file permissions and a stored checksum. They are not
cryptographically signed or filesystem-immutable, and those measures alone do
not create a complete chain-of-custody system. The shared runner also does not
perform write-blocked forensic acquisition.

## Checks and troubleshooting

Run focused tests from `/opt/offensive/core`:

```sh
PYTHONPATH=/opt/offensive python3 -B -m unittest discover -s tests -v
```

The tests use temporary storage and mocked model transport. Passing them does
not establish that a particular local Ollama model is installed or responsive.
Help output can be checked without inference:

```sh
python3 forensic_console.py --help
python3 llm_router.py --help
python3 self_learn.py --help
```

| Symptom | What to check |
| --- | --- |
| `import core` fails | Run from `/opt/offensive`, or set `PYTHONPATH=/opt/offensive`. |
| `offensivectl` still opens the old menu | Check `command -v offensivectl`, rerun the installer where the target is writable, and refresh the shell command cache with `rehash` in zsh or `hash -r` in bash. |
| Cannot install the launcher | `/opt/offensive/bin` must be writable; the direct `core/bin/offensivectl` launcher still works. |
| Model request fails | Check the endpoint used by that component, model name, model availability, timeout, and whether the execution environment permits localhost access. |
| Changing `OLLAMA_HOST` has no effect on the learner | The learner uses the generation router; configure `OLLAMA_API` instead. |
| Model cannot call evidence tools | Select a chat model supporting tool calls; built-in English evidence commands remain available without model tool support. |
| Permission error during backend initialization | Override all needed writable paths, then call `ensure_writable_dirs()` and `database.initialize()` explicitly. |
| Learning exits with code 1 | Read the JSON report: no new accepted lessons, duplicates, model failures, rejected reviews, or call limits can explain it. |
| Empty catalog or manifest errors | Check source root, required manifest names, supported flat YAML syntax, entrypoint containment, and duplicate keys. |
| A legacy command uses a different workspace | `execution/control/offensive_core.py` and migration documentation use `/opt/omniscient/offensive`; the main package and conversational console normally use `/opt/offensive`. |

## Implementation limits

- The conversational console's natural-language shortcuts cover common evidence
  tasks. Broader language depends on the selected model; unsupported forensic
  acquisition or parser operations are suggestions, not executed actions.
- Console and learning prompts can contain evidence text. Neither path
  automatically sanitizes every supplied file before sending it to the configured
  endpoint. Select sources and endpoints accordingly.
- `redactor.py` currently constructs replacement labels using
  `pattern.pattern.split()[1]`. Patterns without a second whitespace-delimited
  token can raise `IndexError`. It is not a reliable general sanitization pipeline
  in its current form; the runner's separate exact-value redaction does not use it.
- `exec_guard.py` confirms a shell string and rejects a short list of substrings.
  It is not an authorization engine or a complete command validator.
- `log_digest.py` reads the entire log with `readlines()` before filtering.
  Its current implementation is not bounded-memory processing of large logs.
- Accepted learning records passed model review, not independent verification.
  Retrieval uses words in stored content rather than semantic embeddings, and
  runs do not update model weights or automatically apply source patches.
- `JobService` uses in-process threads, and path settings alone do not add
  approval enforcement, deployment services, artifact copying, or restart recovery.
