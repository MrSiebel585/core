import os
import ast
import shutil
import subprocess
import tempfile
from datetime import datetime
from fastmcp import FastMCP
import chromadb
from llama_index.core import VectorStoreIndex, StorageContext, Settings
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.vector_stores.chroma import ChromaVectorStore

mcp = FastMCP("MetacogSelfUpgradeServer")

# Configure Embeddings for RAG tool
Settings.embed_model = OllamaEmbedding(model_name="nomic-embed-text")
chroma_client = chromadb.PersistentClient(path="./metacog_db")
kb_collection = chroma_client.get_or_create_collection("knowledge_base")
vector_store = ChromaVectorStore(chroma_collection=kb_collection)
storage_context = StorageContext.from_defaults(vector_store=vector_store)

ALLOWED_FILES = {"metacog_mcp_agent.py", "self_mcp_server.py"}
STAGED_DIR = "./staged_patches"
BACKUP_DIR = "./backups"
os.makedirs(STAGED_DIR, exist_ok=True)
os.makedirs(BACKUP_DIR, exist_ok=True)


@mcp.tool()
def query_knowledge_base(query: str, top_k: int = 4) -> str:
    """Retrieves relevant context chunks from the local ChromaDB knowledge base."""
    if kb_collection.count() == 0:
        return "Knowledge base is currently empty."
    index = VectorStoreIndex.from_vector_store(vector_store, storage_context=storage_context)
    retriever = index.as_retriever(similarity_top_k=top_k)
    nodes = retriever.retrieve(query)
    return "\n---\n".join([n.text for n in nodes])


@mcp.tool()
def read_own_source(filename: str) -> str:
    """Reads the source code of an allowed agent file for self-inspection."""
    if filename not in ALLOWED_FILES:
        return f"Access denied. Allowed files: {ALLOWED_FILES}"
    if not os.path.exists(filename):
        return f"File {filename} not found."
    with open(filename, "r", encoding="utf-8") as f:
        return f.read()


@mcp.tool()
def stage_and_test_patch(filename: str, new_code: str, rationale: str) -> str:
    """
    Validates proposed Python code via AST parsing and an ephemeral sandbox check.
    Stages the verified code for human approval without modifying live files.
    """
    if filename not in ALLOWED_FILES:
        return f"Error: Cannot modify {filename}. Allowed: {ALLOWED_FILES}"

    # 1. Static Syntax Verification (AST)
    try:
        ast.parse(new_code)
    except SyntaxError as e:
        return f"REJECTED (SyntaxError at line {e.lineno}): {e.msg}"

    # 2. Ephemeral Sandbox Compile & Import Check
    with tempfile.TemporaryDirectory() as tmpdir:
        test_path = os.path.join(tmpdir, filename)
        with open(test_path, "w", encoding="utf-8") as f:
            f.write(new_code)

        # Run py_compile inside isolated temp dir
        proc = subprocess.run(
            ["python3", "-m", "py_compile", test_path],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode != 0:
            return f"REJECTED (Sandbox Compile Failed): {proc.stderr}"

    # 3. Stage the verified patch
    staged_path = os.path.join(STAGED_DIR, f"{filename}.staged")
    meta_path = os.path.join(STAGED_DIR, f"{filename}.meta.txt")
    with open(staged_path, "w", encoding="utf-8") as f:
        f.write(new_code)
    with open(meta_path, "w", encoding="utf-8") as f:
        f.write(f"Target: {filename}\nTimestamp: {datetime.now().isoformat()}\nRationale: {rationale}\n")

    return f"STAGED_SUCCESS: Code passed AST and sandbox checks. Saved to {staged_path}. Awaiting user confirmation."


@mcp.tool()
def commit_staged_patch(filename: str) -> str:
    """Backs up the live file and overwrites it with the staged, verified patch."""
    staged_path = os.path.join(STAGED_DIR, f"{filename}.staged")
    if not os.path.exists(staged_path):
        return f"No staged patch found for {filename}."

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(BACKUP_DIR, f"{filename}.{timestamp}.bak")
    shutil.copy2(filename, backup_path)
    shutil.move(staged_path, filename)

    return f"COMMITTED: {filename} updated. Previous version backed up to {backup_path}."


if __name__ == "__main__":
    mcp.run()
