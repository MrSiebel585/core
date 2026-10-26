#!/usr/bin/env python3
import os
import sys
import json
import urllib.request
from datetime import datetime

if __package__:
    from .llm_router import query_text
else:
    from llm_router import query_text

# Updated import for the current ddgs package
try:
    from ddgs import DDGS
    DDG_AVAILABLE = True
except ImportError:
    try:
        from duckduckgo_search import DDGS
        DDG_AVAILABLE = True
    except ImportError:
        DDG_AVAILABLE = False

OLLAMA_API = "http://localhost:11434/api/generate"
MODEL_NAME = os.environ.get("OLLAMA_MODEL", "llama3")
LOG_FILE = os.path.expanduser("~/.offensivectl.log")

def log_event(level, msg):
    entry = f"[{datetime.now().isoformat()}] [{level}] [WebResearcher] {msg}"
    print(entry)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(entry + "\n")
    except Exception:
        pass

def query_ollama(prompt):
    return query_text(prompt, default_model=MODEL_NAME, timeout=90)


def duckduckgo_search_query(query, max_results=5):
    """Performs a live web search using ddgs."""
    if not DDG_AVAILABLE:
        log_event("ERROR", "ddgs package not installed. Run: pip install ddgs")
        return []

    log_event("INFO", f"Executing DDG Search query: '{query}'")
    results = []
    try:
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=max_results):
                results.append({
                    "title": r.get("title"),
                    "href": r.get("href"),
                    "body": r.get("body")
                })
    except Exception as e:
        log_event("ERROR", f"DDG search error: {e}")
    
    return results

def recursive_research(topic, depth=2):
    """Recursively searches the web, analyzes findings, and generates follow-up queries."""
    if not isinstance(depth, int) or depth < 1:
        raise ValueError("depth must be a positive integer")
    all_findings = []
    current_query = topic
    seen_queries = set()
    
    for i in range(depth):
        key = current_query.strip().casefold()
        if key in seen_queries:
            break
        seen_queries.add(key)
        log_event("INFO", f"Research Iteration {i+1}/{depth} for query: {current_query}")
        snippets = duckduckgo_search_query(current_query, max_results=5)
        if not snippets:
            log_event("WARN", "No search results returned for current query.")
            break
            
        all_findings.extend(snippets)
        
        analysis_prompt = f"""You are an autonomous OSINT and security research agent.
Initial Research Topic: {topic}
Current Search Results:
{json.dumps(snippets, indent=2)}

Task:
1. Extract key intelligence, technical indicators, or threat context from these results.
2. Formulate ONE precise, deeper follow-up search query to uncover more technical details or vulnerabilities.
3. Return ONLY the follow-up search query string on the first line, followed by a brief summary.
"""
        llm_response = query_ollama(analysis_prompt)
        if not llm_response:
            log_event("WARN", "All configured models failed; stopping follow-up research.")
            break
        lines = llm_response.splitlines()
        if lines:
            raw_q = lines[0].strip()
            # Clean markdown bolding, list numbers, and prefix labels
            import re
            cleaned = re.sub(r"^(?:\*\*)?(?:Follow-up Search Query:|Query:|\d+\.)(?:\*\*)?\s*", "", raw_q, flags=re.IGNORECASE)
            cleaned = cleaned.replace("*", "").replace('"', '').strip()
            current_query = cleaned if len(cleaned) > 3 else topic
            log_event("INFO", f"Recursive follow-up query generated: '{current_query}'")

    return all_findings

def generate_research_report(topic, depth=2):
    """Performs recursive research and synthesizes an intelligence report via Ollama."""
    print(f"[*] Starting AI Recursive Research on: '{topic}' (Depth: {depth})...")
    findings = recursive_research(topic, depth=depth)
    
    if not findings:
        return "[!] Research failed: No web data gathered."

    synthesis_prompt = f"""You are the Lead Intelligence Analyst for offensivectl.
Synthesize a comprehensive, structured Markdown research report based on the following web intelligence gathered via DDG.

Research Topic: {topic}
Aggregated Findings:
{json.dumps(findings, indent=2)}

Report Requirements:
1. Executive Summary
2. Technical Findings & Threat Intelligence
3. Key Actors, Vulnerabilities, or Indicators (IoCs)
4. Strategic Recommendations / Mitigations
"""

    print("[*] Synthesizing final intelligence report via local Ollama...")
    report = query_ollama(synthesis_prompt) or "[!] Report synthesis failed: all configured models failed."
    return report

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 web_researcher.py \"<research_topic>\" [depth]")
        sys.exit(1)
    
    topic = sys.argv[1]
    depth = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    
    final_report = generate_research_report(topic, depth=depth)
    print("\n" + "="*50 + "\nAI RESEARCH REPORT\n" + "="*50 + "\n")
    print(final_report)
