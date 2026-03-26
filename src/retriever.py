#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dynamic retrieval of Golden Examples using ChromaDB."""

import os
from pathlib import Path

try:
    import chromadb
    HAS_CHROMA = True
except ImportError:
    HAS_CHROMA = False

from golden_examples import TRAIN_EXAMPLES, DEV_EXAMPLES


class GoldenRetriever:
    """RAG-based Prompt Engineering: Fetches best reference prompts."""
    
    def __init__(self, persist_dir: str = ".chroma_db", k: int = 5):
        self.k = k
        self.has_chroma = HAS_CHROMA
        
        if not self.has_chroma:
            print("⚠️ chromadb가 설치되어 있지 않아 Random 샘플링으로 대체됩니다.")
            return
            
        self.client = chromadb.PersistentClient(path=str(Path(persist_dir).absolute()))
        self.collection = self.client.get_or_create_collection(name="meta_prompts")
        
        # Initialize if empty
        if self.collection.count() == 0:
            self._ingest_examples(TRAIN_EXAMPLES + DEV_EXAMPLES)
            
    def _ingest_examples(self, examples):
        """Seed the database with golden examples."""
        docs, ids, metadatas = [], [], []
        for i, ex in enumerate(examples):
            # The text to embed for semantic search
            doc_text = f"Domain: {getattr(ex, 'domain', '')}\nTask: {getattr(ex, 'task_description', '')}"
            docs.append(doc_text)
            ids.append(f"golden_{i}")
            
            # Metadata to filter/reconstruct
            meta = {
                "domain": getattr(ex, "domain", ""),
                "task_description": getattr(ex, "task_description", ""),
                "prompt": getattr(ex, "optimized_system_prompt", ""),
            }
            metadatas.append(meta)
            
        self.collection.add(documents=docs, metadatas=metadatas, ids=ids)
        print(f"📦 ChromaDB 진입 완료: {len(examples)}개의 Golden Examples 인덱싱됨.")

    def retrieve(self, task_description: str, domain: str):
        """Find the top-K most similar tasks and return their prompts as strings."""
        if not self.has_chroma:
            import random
            return random.sample([ex.optimized_system_prompt for ex in TRAIN_EXAMPLES], min(len(TRAIN_EXAMPLES), self.k))
            
        query_text = f"Domain: {domain}\nTask: {task_description}"
        results = self.collection.query(
            query_texts=[query_text],
            n_results=self.k
        )
        
        # Return list of optimized prompts
        retrieved_prompts = []
        for meta in results['metadatas'][0]:
            retrieved_prompts.append(meta['prompt'])
            
        return retrieved_prompts
