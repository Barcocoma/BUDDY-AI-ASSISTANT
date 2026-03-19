import asyncio
from datetime import datetime
from uuid import uuid4

import pytest

from memory_api.service import MemoryService


class DummyEmbedder:
    def __init__(self) -> None:
        self.embedding_dimension = 3

    async def embed_text(self, text: str) -> list[float]:
        return [float(len(text))] * self.embedding_dimension


class DummyDatabase:
    def __init__(self) -> None:
        self.insert_calls = []
        self.search_calls = []
        self.delete_calls = []

    def insert_memory(self, *, storage_id, content, metadata, embedding):
        self.insert_calls.append((storage_id, content, metadata, embedding))
        return {
            "id": uuid4(),
            "storage_id": storage_id,
            "content": content,
            "metadata": metadata,
            "created_at": datetime.utcnow(),
            "similarity": 1.0,
        }

    def search_memories(self, *, storage_id, embedding, limit):
        self.search_calls.append((storage_id, embedding, limit))
        return [
            {
                "id": uuid4(),
                "storage_name": f"name-{storage_id}",
                "storage_id": storage_id,
                "content": "stored",
                "metadata": {"source": "test"},
                "created_at": datetime.utcnow(),
                "similarity": 0.75,
            }
        ]

    def delete_memory(self, *, storage_id, memory_id):
        self.delete_calls.append((storage_id, memory_id))
        return True


@pytest.mark.asyncio
async def test_add_memory_calls_embedder_and_database():
    db = DummyDatabase()
    embedder = DummyEmbedder()
    service = MemoryService(database=db, embedder=embedder, max_top_k=10)

    record = await service.add_memory(
        storage_id="storage-1",
        storage_name="tenant-a",
        content="hello",
        metadata={"foo": "bar"},
    )

    assert db.insert_calls, "Database insert not invoked"
    assert db.insert_calls[0][0] == "storage-1"
    assert record["storage_name"] == "tenant-a"
    assert record["similarity"] == pytest.approx(1.0)


@pytest.mark.asyncio
async def test_search_memories_limits_results():
    db = DummyDatabase()
    embedder = DummyEmbedder()
    service = MemoryService(database=db, embedder=embedder, max_top_k=2)

    results = await service.search_memories(
        storage_id="storage-2", query="what's up", top_k=5
    )

    assert len(results) == 1
    assert db.search_calls[0][0] == "storage-2"
    assert db.search_calls[0][2] == 2


@pytest.mark.asyncio
async def test_delete_memory_calls_database():
    db = DummyDatabase()
    embedder = DummyEmbedder()
    service = MemoryService(database=db, embedder=embedder, max_top_k=5)

    result = await service.delete_memory(
        storage_id="storage-3", memory_id=uuid4()
    )

    assert result is True
    assert db.delete_calls
