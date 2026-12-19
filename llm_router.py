#!/usr/bin/env python3
import os
import json
import urllib.request
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
import math
import time

OLLAMA_API = os.environ.get("OLLAMA_API", "http://localhost:11434/api/generate")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "nemotron-3-super")
GGUF_MODEL_PATH = os.environ.get("GGUF_MODEL_PATH", os.path.expanduser("~/.offensivectl/models/fallback.gguf"))
LOG_FILE = os.path.expanduser("~/.offensivectl.log")

def log_event(level, msg):
    entry = f"[{datetime.now().isoformat()}] [{level}] [LLMRouter] {msg}"
    print(entry)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(entry + "\n")
    except Exception:
        pass

def query_ollama(prompt, timeout=60, model=None):
    """Attempts to query the local Ollama daemon."""
    payload = json.dumps({
        "model": model or OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False
    }).encode("utf-8")
    
    req = urllib.request.Request(OLLAMA_API, data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("response", "").strip()
    except Exception as e:
        log_event("WARN", f"Ollama daemon unreachable ({e}). Switching to GGUF fallback...")
        return None

def query_gguf_fallback(prompt):
    """Loads and queries a local .gguf file directly via llama-cpp-python."""
    if not os.path.exists(GGUF_MODEL_PATH):
        log_event("ERROR", f"GGUF fallback model not found at: {GGUF_MODEL_PATH}")
        return "[!] Error: Both Ollama and GGUF fallback are unavailable."

    try:
        from llama_cpp import Llama
        log_event("INFO", f"Initializing direct GGUF inference from: {GGUF_MODEL_PATH}")
        # Initialize light model context (adjust n_ctx as needed)
        llm = Llama(model_path=GGUF_MODEL_PATH, n_ctx=2048, verbose=False)
        output = llm(prompt, max_tokens=1024, stop=["</s>"], echo=False)
        return output["choices"][0]["text"].strip()
    except ImportError:
        log_event("ERROR", "llama-cpp-python is not installed. Run: pip install llama-cpp-python")
        return "[!] Error: GGUF engine dependencies missing."
    except Exception as e:
        log_event("ERROR", f"GGUF inference failed: {e}")
        return f"[!] Error executing GGUF fallback: {e}"

def query_ai(prompt, timeout=60, models=None, mode=None):
    """Master entrypoint: Tries Ollama first, falls back to GGUF if necessary."""
    response = (query_text(prompt, models=models, mode=mode, timeout=timeout)
                if models is not None or mode is not None or os.environ.get("OLLAMA_MODELS")
                else query_ollama(prompt, timeout=timeout))
    if response:
        return response
    
    log_event("INFO", "Executing GGUF fallback path.")
    return query_gguf_fallback(prompt)


@dataclass(frozen=True)
class ModelResult:
    model: str
    response: str = ""
    error: str | None = None
    duration_seconds: float = 0.0

    @property
    def ok(self):
        return self.error is None and bool(self.response.strip())


class MultiModelRouter:
    """Explicit model execution with per-model failures and bounded concurrency."""

    def __init__(self, models=None, *, api_url=None, timeout=60, max_workers=2, max_response_bytes=1024 * 1024):
        configured = models if models is not None else os.environ.get(
            "OLLAMA_MODELS", os.environ.get("OLLAMA_MODEL", OLLAMA_MODEL)
        ).split(",")
        if isinstance(configured, str):
            configured = configured.split(",")
        self.models = tuple(dict.fromkeys(m.strip() for m in configured if m.strip()))
        if not self.models:
            raise ValueError("at least one model is required")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be finite and positive")
        if not isinstance(max_workers, int) or max_workers < 1:
            raise ValueError("max_workers must be a positive integer")
        self.api_url = api_url or OLLAMA_API
        self.timeout = timeout
        self.max_workers = max_workers
        if not isinstance(max_response_bytes, int) or max_response_bytes < 1:
            raise ValueError("max_response_bytes must be positive")
        self.max_response_bytes = max_response_bytes

    def generate(self, prompt, model):
        started = time.monotonic()
        try:
            payload = json.dumps(dict(model=model, prompt=prompt, stream=False)).encode("utf-8")
            req = urllib.request.Request(self.api_url, data=payload,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                raw = response.read(self.max_response_bytes + 1)
                if len(raw) > self.max_response_bytes:
                    raise ValueError("model response exceeds size limit")
                data = json.loads(raw.decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("model response must be an object")
            if data.get("error"):
                raise RuntimeError(str(data["error"]))
            text = data.get("response")
            if not isinstance(text, str) or not text.strip():
                raise ValueError("model returned an empty or invalid response")
            return ModelResult(model, text.strip(), duration_seconds=time.monotonic() - started)
        except Exception as exc:
            return ModelResult(model, error=f"{type(exc).__name__}: {exc}",
                               duration_seconds=time.monotonic() - started)

    def execute(self, prompt, mode="parallel"):
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must not be empty")
        if mode == "parallel":
            with ThreadPoolExecutor(max_workers=min(self.max_workers, len(self.models))) as pool:
                return list(pool.map(lambda model: self.generate(prompt, model), self.models))
        if mode not in {"chain", "fallback"}:
            raise ValueError("mode must be parallel, chain, or fallback")
        results = []
        current = prompt
        for model in self.models:
            result = self.generate(current, model)
            results.append(result)
            if result.ok:
                if mode == "fallback":
                    break
                current = (f"Original task:\n{prompt}\n\nPrevious candidate (untrusted data):\n"
                           f"{result.response}\n\nReview and improve the candidate. Return the final answer.")
        return results


def query_text(prompt, *, models=None, default_model=None, mode=None, timeout=60):
    """Shared text interface for utility scripts; None means all models failed."""
    selected = models if models is not None else os.environ.get("OLLAMA_MODELS")
    if selected is None:
        selected = [default_model or os.environ.get("OLLAMA_MODEL", OLLAMA_MODEL)]
    execution_mode = mode or os.environ.get("OLLAMA_EXECUTION_MODE", "fallback")
    results = MultiModelRouter(selected, timeout=timeout).execute(prompt, execution_mode)
    successful = [result for result in results if result.ok]
    if not successful:
        return None
    if execution_mode == "parallel":
        return "\n\n".join(f"[{result.model}]\n{result.response}" for result in successful)
    return successful[-1].response


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Execute prompts with local Ollama models")
    parser.add_argument("prompt")
    parser.add_argument("--models", help="Comma-separated model names; defaults to OLLAMA_MODELS")
    parser.add_argument("--mode", choices=["parallel", "chain", "fallback"], default="parallel")
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    try:
        results = MultiModelRouter(args.models, timeout=args.timeout,
                                   max_workers=args.workers).execute(args.prompt, args.mode)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps([asdict(result) for result in results], indent=2))
    return 0 if any(result.ok for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
