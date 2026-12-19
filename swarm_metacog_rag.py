import os
import json
import uuid
import sqlite3
import asyncio
import chromadb
from datetime import datetime
from llama_index.core import (
    VectorStoreIndex,
    SimpleDirectoryReader,
    StorageContext,
    Settings,
)
from llama_index.llms.ollama import Ollama
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.vector_stores.chroma import ChromaVectorStore

# 1. Configure Local Ollama Models
Settings.llm = Ollama(model="qwen2.5:7b", request_timeout=180.0)
Settings.embed_model = OllamaEmbedding(model_name="nomic-embed-text")

# 2. Initialize ChromaDB Knowledge Base
chroma_client = chromadb.PersistentClient(path="./metacog_db")
kb_collection = chroma_client.get_or_create_collection("knowledge_base")
vector_store = ChromaVectorStore(chroma_collection=kb_collection)
storage_context = StorageContext.from_defaults(vector_store=vector_store)

if kb_collection.count() == 0:
    os.makedirs("./docs", exist_ok=True)
    if not os.listdir("./docs"):
        print("Add .txt, .md, or .pdf files to ./docs and re-run.")
        exit(0)
    docs = SimpleDirectoryReader("./docs").load_data()
    kb_index = VectorStoreIndex.from_documents(docs, storage_context=storage_context)
else:
    kb_index = VectorStoreIndex.from_vector_store(vector_store, storage_context=storage_context)


# 3. Shared SQLite Blackboard for Swarm Coordination & Telemetry
class SwarmBlackboard:
    def __init__(self, db_path="./swarm_blackboard.db"):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS swarm_findings (
                run_id TEXT,
                agent_id TEXT,
                role TEXT,
                sub_query TEXT,
                finding TEXT,
                confidence REAL,
                timestamp TEXT
            )
        """)
        self.conn.commit()

    def post_finding(self, run_id: str, agent_id: str, role: str, sub_query: str, finding: str, confidence: float):
        self.conn.execute(
            "INSERT INTO swarm_findings VALUES (?, ?, ?, ?, ?, ?, ?)",
            (run_id, agent_id, role, sub_query, finding, confidence, datetime.now().isoformat()),
        )
        self.conn.commit()

    def get_run_findings(self, run_id: str) -> list[dict]:
        cursor = self.conn.execute(
            "SELECT agent_id, role, sub_query, finding, confidence FROM swarm_findings WHERE run_id = ?",
            (run_id,),
        )
        return [
            {"agent_id": r[0], "role": r[1], "sub_query": r[2], "finding": r[3], "confidence": r[4]}
            for r in cursor.fetchall()
        ]


async def async_llm_json(prompt: str) -> dict:
    """Async wrapper for deterministic JSON responses from Ollama."""
    res = await Settings.llm.acomplete(
        prompt + "\n\nRespond ONLY with valid JSON. No markdown, no commentary."
    )
    raw = res.text.strip().removeprefix("```json").removesuffix("```").strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


# 4. Ephemeral Swarm Worker Agent
class SwarmWorker:
    def __init__(self, agent_id: str, role: str, sub_query: str, retriever, blackboard: SwarmBlackboard):
        self.agent_id = agent_id
        self.role = role
        self.sub_query = sub_query
        self.retriever = retriever
        self.blackboard = blackboard

    async def execute(self, run_id: str):
        print(f"    -> [Worker {self.agent_id} | {self.role}] Investigating: '{self.sub_query}'")
        # Retrieve chunks from ChromaDB
        nodes = await asyncio.to_thread(self.retriever.retrieve, self.sub_query)
        context = "\n---\n".join([n.text for n in nodes])

        prompt = f"""
        You are a specialized worker agent with the role: {self.role}.
        Analyze the retrieved context to answer your assigned sub-query.

        Sub-Query: "{self.sub_query}"
        Retrieved Context:
        {context[:3000]}

        Return JSON with:
        - "finding": string (concise, fact-grounded summary of findings)
        - "confidence": float (0.0 to 1.0 based on how well the context supported the finding)
        """
        result = await async_llm_json(prompt)
        finding = result.get("finding", "No relevant facts found.")
        confidence = float(result.get("confidence", 0.5))

        self.blackboard.post_finding(run_id, self.agent_id, self.role, self.sub_query, finding, confidence)
        print(f"    <- [Worker {self.agent_id}] Posted finding (Confidence: {confidence:.2f})")


# 5. Metacognitive Swarm Orchestrator
class MetacognitiveSwarmOrchestrator:
    def __init__(self, index: VectorStoreIndex, max_swarm_size: int = 4):
        self.retriever = index.as_retriever(similarity_top_k=4)
        self.blackboard = SwarmBlackboard()
        self.max_swarm_size = max_swarm_size

    async def assess_complexity_and_plan(self, user_query: str) -> dict:
        """Metacognitive Triage: Decide whether to answer solo or deploy a specialized worker swarm."""
        prompt = f"""
        Evaluate the cognitive complexity of this user query against a local document knowledge base.
        User Query: "{user_query}"

        Decide if a single lookup suffices OR if deploying a parallel swarm of specialized agents is needed
        (e.g., for multi-part comparisons, cross-document synthesis, pros/cons, or deep investigations).

        Return JSON with:
        - "deploy_swarm": boolean
        - "reasoning": string (why solo or swarm was chosen)
        - "swarm_tasks": list of objects (max {self.max_swarm_size}), each with:
            - "role": string (e.g., "Technical Analyst", "Risk Auditor", "Timeline Tracer")
            - "sub_query": string (targeted search query for that worker)
        """
        plan = await async_llm_json(prompt)
        return {
            "deploy_swarm": plan.get("deploy_swarm", False),
            "reasoning": plan.get("reasoning", "Default single-agent routing."),
            "swarm_tasks": plan.get("swarm_tasks", [])[: self.max_swarm_size],
        }

    async def synthesize_and_critique(self, user_query: str, findings: list[dict]) -> str:
        """Synthesizes blackboard entries and runs a self-critique pass for contradictions/gaps."""
        board_dump = json.dumps(findings, indent=2)
        prompt = f"""
        You are the Metacognitive Synthesizer. Review the findings posted to the shared blackboard by your worker swarm.
        1. Resolve any contradictions between workers (favoring higher confidence scores).
        2. Flag any remaining knowledge gaps transparently.
        3. Produce a comprehensive, cohesive final answer to the user's original query.

        Original Query: "{user_query}"
        Blackboard Findings:
        {board_dump}
        """
        res = await Settings.llm.acomplete(prompt)
        return res.text

    async def run(self, user_query: str) -> str:
        run_id = str(uuid.uuid4())[:8]
        print(f"\n[Orchestrator | Run {run_id}] Assessing cognitive load for: '{user_query}'")

        plan = await self.assess_complexity_and_plan(user_query)
        print(f"  [Metacognition] Deploy Swarm: {plan['deploy_swarm']} | Reason: {plan['reasoning']}")

        if plan["deploy_swarm"] and plan["swarm_tasks"]:
            print(f"  [Swarm Spawner] Deploying {len(plan['swarm_tasks'])} parallel workers...")
            workers = [
                SwarmWorker(
                    agent_id=f"W{i+1}",
                    role=task.get("role", "Generalist"),
                    sub_query=task.get("sub_query", user_query),
                    retriever=self.retriever,
                    blackboard=self.blackboard,
                )
                for i, task in enumerate(plan["swarm_tasks"])
            ]
            # Execute all swarm workers concurrently
            await asyncio.gather(*(w.execute(run_id) for w in workers))
        else:
            # Fallback to single worker execution
            solo = SwarmWorker("W1", "Solo Researcher", user_query, self.retriever, self.blackboard)
            await solo.execute(run_id)

        # Read shared blackboard & synthesize
        findings = self.blackboard.get_run_findings(run_id)
        print(f"  [Synthesizer] Auditing {len(findings)} blackboard entries and generating response...")
        return await self.synthesize_and_critique(user_query, findings)


async def main():
    orchestrator = MetacognitiveSwarmOrchestrator(kb_index, max_swarm_size=4)
    print("\nMetacognitive Swarm RAG Ready! Type 'exit' to quit.")

    while True:
        q = input("\nAsk a question: ").strip()
        if q.lower() in {"exit", "quit"}:
            break
        answer = await orchestrator.run(q)
        print(f"\nFinal Synthesized Answer:\n{answer}")


if __name__ == "__main__":
    asyncio.run(main())
