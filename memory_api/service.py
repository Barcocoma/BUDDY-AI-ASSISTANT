"""
Service layer combining embedding generation with database persistence.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from .db import Database
from .embedder import EmbeddingBackend


class MemoryService:
    def __init__(
        self, database: Database, embedder: EmbeddingBackend, max_top_k: int
    ) -> None:
        self.database = database
        self.embedder = embedder
        self.max_top_k = max_top_k

    async def add_memory(
        self,
        *,
        storage_id: str,
        storage_name: str,
        content: str,
        metadata: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        embedding = await self.embedder.embed_text(content)
        record = self.database.insert_memory(
            storage_id=storage_id,
            content=content,
            metadata=metadata or {},
            embedding=embedding,
        )
        record["similarity"] = 1.0
        record["storage_name"] = storage_name
        return record

    async def search_memories(
        self, *, storage_id: str, query: str, top_k: int
    ) -> List[Dict[str, Any]]:
        embedding = await self.embedder.embed_text(query)
        limit = max(1, min(top_k, self.max_top_k))
        records = self.database.search_memories(
            storage_id=storage_id, embedding=embedding, limit=limit
        )
        return records

    async def update_memory(
        self,
        *,
        storage_id: str,
        storage_name: str,
        memory_id: UUID,
        content: Optional[str],
        metadata: Optional[Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        # If content is being updated, regenerate the embedding
        embedding = None
        if content is not None:
            embedding = await self.embedder.embed_text(content)
        
        record = self.database.update_memory(
            storage_id=storage_id,
            memory_id=memory_id,
            content=content,
            metadata=metadata,
            embedding=embedding,
        )
        
        if record:
            record["similarity"] = 1.0
            record["storage_name"] = storage_name
        
        return record

    async def delete_memory(self, *, storage_id: str, memory_id: UUID) -> bool:
        return self.database.delete_memory(storage_id=storage_id, memory_id=memory_id)
