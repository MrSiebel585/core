#!/usr/bin/env python3
"""
Omniscient Framework - Automated /opt/offensive Re-indexer
"""

import sys
import logging
from langchain_community.document_loaders import DirectoryLoader, TextLoader
from langchain_qdrant import QdrantVectorStore
from langchain_community.embeddings import OllamaEmbeddings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("/var/log/offensive_reindexer.log"),
        logging.StreamHandler(sys.stdout)
    ]
)

TARGET_DIR = "/opt/offensive"
QDRANT_URL = "http://127.0.0.1:6333"
COLLECTION_NAME = "offensive_kb"
EMBEDDING_MODEL = "nomic-embed-text"

def reindex():
    logging.info(f"Triggered re-indexing of {TARGET_DIR}...")
    try:
        loader = DirectoryLoader(
            TARGET_DIR,
            glob="**/*.md",
            loader_cls=TextLoader,
            loader_kwargs={"autodetect_encoding": True}
        )
        docs = loader.load()
        logging.info(f"Loaded {len(docs)} documents.")

        if not docs:
            logging.warning("No markdown documents found to index.")
            return

        embeddings = OllamaEmbeddings(model=EMBEDDING_MODEL)
        QdrantVectorStore.from_documents(
            docs,
            embedding=embeddings,
            url=QDRANT_URL,
            collection_name=COLLECTION_NAME,
            force_recreate=True
        )
        logging.info("Successfully updated Qdrant vector database.")
    except Exception as e:
        logging.error(f"Re-indexing error: {str(e)}")

if __name__ == "__main__":
    reindex()
