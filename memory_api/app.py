"""
FastAPI application that exposes the memory endpoints.
"""

from __future__ import annotations

from dataclasses import dataclass
from time import time
from typing import Any, Callable, Dict, List
from uuid import UUID, uuid4

import secrets

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware

from .config import Settings, get_settings
from .db import Database
from .embedder import (
    EmbeddingBackend,
    OpenAIEmbeddingService,
    SentenceTransformerEmbeddingService,
)
from .buddy import BuddyAI
from .schemas import (
    BuddyChatRequest,
    BuddyChatResponse,
    MemoryCreate,
    MemoryRecord,
    MemorySearchResults,
    MemoryUpdate,
    OpenAIChatCompletionChoice,
    OpenAIChatCompletionChoiceMessage,
    OpenAIChatCompletionRequest,
    OpenAIChatCompletionResponse,
    StorageCreateRequest,
    StorageCreateResponse,
)
from .security import hash_storage_key, verify_storage_key
from .service import MemoryService
from .tools import get_tool_registry
from .tools.calendar import CalendarTool
from .tools.math import MathTool
from .tools.search import SearchTool

app = FastAPI(title="Memory API", version="0.1.0")

# Add CORS middleware for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:3001",
        "http://localhost:3003",
        "http://localhost:3090",  # LibreChat frontend
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3001",
        "http://127.0.0.1:3003",
        "http://127.0.0.1:3090"  # LibreChat frontend
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _row_to_schema(row: dict) -> MemoryRecord:
    return MemoryRecord(
        id=row["id"],
        storage_id=row["storage_id"],
        storage_name=row["storage_name"],
        content=row["content"],
        metadata=row.get("metadata") or {},
        created_at=row["created_at"],
        similarity=float(row.get("similarity", 1.0)),
    )


def get_memory_service(settings: Settings = Depends(get_settings)) -> MemoryService:
    service: MemoryService = app.state.memory_service
    return service


def get_database() -> Database:
    return app.state.database


def _build_embedder(settings: Settings) -> EmbeddingBackend:
    provider = settings.embedding_provider.lower()
    if provider == "openai":
        if not settings.openai_api_key:
            raise RuntimeError(
                "OPENAI_API_KEY must be set when EMBEDDING_PROVIDER=openai"
            )
        return OpenAIEmbeddingService(
            api_key=settings.openai_api_key,
            model=settings.openai_embedding_model,
            dimension=settings.openai_embedding_dimension,
        )
    if provider == "sentence_transformers":
        return SentenceTransformerEmbeddingService(settings.embedding_model_name)
    raise RuntimeError(
        f"Unsupported EMBEDDING_PROVIDER '{settings.embedding_provider}'"
    )


@app.on_event("startup")
def on_startup() -> None:
    settings = get_settings()
    embedder = _build_embedder(settings)
    database = Database(
        settings.database_url,
        ivfflat_lists=settings.ivfflat_lists,
        ivfflat_probes=settings.ivfflat_probes,
    )
    embedding_dimension = (
        settings.embedding_dimension_override or embedder.embedding_dimension
    )
    database.init_schema(embedding_dimension)
    app.state.embedder = embedder
    app.state.database = database
    app.state.memory_service = MemoryService(
        database=database,
        embedder=embedder,
        max_top_k=settings.max_top_k,
    )
    
    # Register tools for Buddy AI
    tool_registry = get_tool_registry()
    tool_registry.register(CalendarTool())
    tool_registry.register(MathTool())
    tool_registry.register(SearchTool())
    app.state.tool_registry = tool_registry


@app.on_event("shutdown")
def on_shutdown() -> None:
    if hasattr(app.state, "database"):
        app.state.database.close()


@dataclass
class StorageContext:
    id: str
    name: str


def get_storage_context(
    x_storage_name: str = Header(..., alias="X-Storage-Name"),
    x_storage_key: str = Header(..., alias="X-Storage-Key"),
    database: Database = Depends(get_database),
) -> StorageContext:
    storage_name = x_storage_name.strip()
    storage_record = database.get_storage_secret(storage_name)
    if not storage_record:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid storage credentials",
        )
    salt = bytes(storage_record["key_salt"])
    key_hash = bytes(storage_record["key_hash"])
    if not verify_storage_key(key=x_storage_key, salt=salt, key_hash=key_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid storage credentials",
        )
    storage_id = str(storage_record["id"])
    return StorageContext(id=storage_id, name=storage_record["name"])


@app.post("/memories", response_model=MemoryRecord)
async def create_memory(
    payload: MemoryCreate,
    service: MemoryService = Depends(get_memory_service),
    storage: StorageContext = Depends(get_storage_context),
) -> MemoryRecord:
    row = await service.add_memory(
        storage_id=storage.id,
        storage_name=storage.name,
        content=payload.content,
        metadata=payload.metadata,
    )
    return _row_to_schema(row)


@app.get("/memories/search", response_model=MemorySearchResults)
async def search_memories(
    q: str = Query(..., min_length=1, description="Free-form text to search for"),
    k: int | None = Query(
        default=None, ge=1, description="How many results to return (defaults configured server-side)"
    ),
    service: MemoryService = Depends(get_memory_service),
    settings: Settings = Depends(get_settings),
    storage: StorageContext = Depends(get_storage_context),
) -> MemorySearchResults:
    top_k = k or settings.default_top_k
    rows = await service.search_memories(query=q, top_k=top_k, storage_id=storage.id)
    return MemorySearchResults(query=q, results=[_row_to_schema(row) for row in rows])


@app.get("/memories", response_model=List[MemoryRecord])
async def list_all_memories(
    service: MemoryService = Depends(get_memory_service),
    storage: StorageContext = Depends(get_storage_context),
    limit: int = Query(default=100, ge=1, le=1000, description="Maximum number of memories to return"),
) -> List[MemoryRecord]:
    """
    List all memories for the current storage (for debugging/managing memories).
    Returns memories ordered by creation date (newest first).
    """
    database = get_database()
    rows = database.list_all_memories(storage_id=storage.id, limit=limit)
    return [_row_to_schema(row) for row in rows]


@app.delete("/memories/by-content", status_code=200)
async def delete_memories_by_content(
    search_term: str = Query(..., min_length=1, description="Search term to find and delete memories"),
    service: MemoryService = Depends(get_memory_service),
    storage: StorageContext = Depends(get_storage_context),
) -> Dict[str, Any]:
    """
    Delete all memories that contain the search term in their content.
    Useful for removing duplicate or unwanted memories.
    """
    database = get_database()
    deleted_count = database.delete_memories_by_content_search(
        storage_id=storage.id, search_term=search_term
    )
    return {
        "deleted_count": deleted_count,
        "search_term": search_term,
        "message": f"Deleted {deleted_count} memory/memories containing '{search_term}'"
    }


@app.post("/storages", response_model=StorageCreateResponse, status_code=201)
def create_storage(
    payload: StorageCreateRequest,
    database: Database = Depends(get_database),
) -> StorageCreateResponse:
    storage_name = payload.storage_name.strip()
    storage_key = payload.storage_key or secrets.token_urlsafe(32)
    salt, key_hash = hash_storage_key(storage_key)
    storage_id = database.upsert_storage_key(
        storage_name=storage_name, key_salt=salt, key_hash=key_hash
    )
    return StorageCreateResponse(
        storage_id=storage_id,
        storage_name=storage_name,
        storage_key=storage_key,
    )


@app.put("/memories/{memory_id}", response_model=MemoryRecord)
async def update_memory(
    memory_id: UUID,
    payload: MemoryUpdate,
    service: MemoryService = Depends(get_memory_service),
    storage: StorageContext = Depends(get_storage_context),
) -> MemoryRecord:
    # Ensure at least one field is being updated
    if payload.content is None and payload.metadata is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one field (content or metadata) must be provided",
        )
    
    row = await service.update_memory(
        storage_id=storage.id,
        storage_name=storage.name,
        memory_id=memory_id,
        content=payload.content,
        metadata=payload.metadata,
    )
    
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found",
        )
    
    return _row_to_schema(row)


@app.delete("/memories/{memory_id}", status_code=204)
async def delete_memory(
    memory_id: UUID,
    service: MemoryService = Depends(get_memory_service),
    storage: StorageContext = Depends(get_storage_context),
) -> None:
    deleted = await service.delete_memory(storage_id=storage.id, memory_id=memory_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found",
        )


@app.post("/buddy/chat", response_model=BuddyChatResponse)
async def chat_with_buddy(
    payload: BuddyChatRequest,
    service: MemoryService = Depends(get_memory_service),
    settings: Settings = Depends(get_settings),
    storage: StorageContext = Depends(get_storage_context),
) -> BuddyChatResponse:
    """
    Chat with Buddy AI assistant. Buddy can remember information and recall it later.
    
    Buddy will automatically save personal information you share and recall it when asked.
    """
    if not settings.openai_api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="OpenAI API key is required for Buddy AI. Set OPENAI_API_KEY in environment.",
        )
    
    tool_registry = app.state.tool_registry if hasattr(app.state, "tool_registry") else None
    
    buddy = BuddyAI(
        memory_service=service,
        openai_api_key=settings.openai_api_key,
        chat_model=settings.openai_chat_model,
        storage_id=storage.id,
        storage_name=storage.name,
        tool_registry=tool_registry,
    )
    
    result = await buddy.chat(
        message=payload.message,
        conversation_history=payload.conversation_history,
    )
    
    saved_memory_record = None
    if result["saved_memory"]:
        saved_memory_record = _row_to_schema(result["saved_memory"])
    
    return BuddyChatResponse(
        response=result["response"],
        saved_memory=saved_memory_record,
        relevant_memories_used=result["relevant_memories_used"],
        tools_used=result.get("tools_used"),
        deleted_memories_count=result.get("deleted_memories_count", 0),
    )


@app.post("/v1/chat/completions")
async def openai_compatible_chat(
    payload: OpenAIChatCompletionRequest,
    request: Request,
    service: MemoryService = Depends(get_memory_service),
    settings: Settings = Depends(get_settings),
):
    """
    Minimal OpenAI-compatible chat completions endpoint that routes to Buddy.

    This allows OpenAI-compatible clients (such as LibreChat) to use Buddy as a
    drop-in chat provider by pointing their base URL here.
    """
    # Log the request for debugging
    print(f"Received chat completion request: model={payload.model}, stream={payload.stream}, messages={len(payload.messages)}")
    if not settings.openai_api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="OpenAI API key is required for Buddy AI. Set OPENAI_API_KEY in environment.",
        )

    # Use per-user storage to isolate memories between different users
    # Try to get user ID from custom headers (LibreChat might send X-User-ID or similar)
    database = get_database()
    user_id = None
    
    # Check for user ID in custom headers
    user_id = (
        request.headers.get("X-User-ID") or 
        request.headers.get("X-LibreChat-User-ID") or
        request.headers.get("X-User-Id")
    )
    
    # If no user ID header, create per-conversation storage using message hash
    # This provides isolation but not perfect per-user (same user, different conversations = different storage)
    if not user_id and payload.messages:
        import hashlib
        # Create a stable identifier from conversation messages
        # Use first user message content as identifier
        first_user_msg = next((m.content for m in payload.messages if m.role == "user"), None)
        if first_user_msg:
            # Hash the first message to create a stable user identifier
            # Note: This is not perfect - same user with different first messages = different storage
            user_id = hashlib.sha256(first_user_msg.encode()).hexdigest()[:16]
    
    # Create per-user storage name
    if user_id:
        storage_name = f"librechat-user-{user_id}"
    else:
        # Fallback: use shared storage (not ideal but maintains compatibility)
        storage_name = "librechat-buddy"
    
    storage_record = database.get_storage_secret(storage_name)

    if not storage_record:
        # Create the storage if it doesn't exist yet
        storage_key = secrets.token_urlsafe(32)
        salt, key_hash = hash_storage_key(storage_key)
        storage_id = database.upsert_storage_key(
            storage_name=storage_name,
            key_salt=salt,
            key_hash=key_hash,
        )
    else:
        storage_id = str(storage_record["id"])

    tool_registry = app.state.tool_registry if hasattr(app.state, "tool_registry") else None

    buddy = BuddyAI(
        memory_service=service,
        openai_api_key=settings.openai_api_key,
        chat_model=settings.openai_chat_model,
        storage_id=str(storage_id),
        storage_name=storage_name,
        tool_registry=tool_registry,
    )

    # Convert OpenAI-style messages into Buddy's expected format:
    # - Use all non-system messages except the last user message as history
    # - Use the last user message as the current message
    non_system_messages = [m for m in payload.messages if m.role != "system"]
    user_indexes = [i for i, m in enumerate(non_system_messages) if m.role == "user"]

    if not user_indexes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one 'user' message is required.",
        )

    last_user_index = user_indexes[-1]
    user_message = non_system_messages[last_user_index].content
    history = [
        {"role": m.role, "content": m.content}
        for i, m in enumerate(non_system_messages)
        if i < last_user_index
    ]

    # Handle streaming requests (LibreChat sends stream: true)
    # ALWAYS use streaming for LibreChat compatibility
    # LibreChat expects streaming responses for real-time chat
    # Force streaming mode - always return streaming response
    from fastapi.responses import StreamingResponse
    import json
    
    async def generate_stream():
        completion_id = f"chatcmpl-{uuid4().hex}"
        created_time = int(time())
        model_name = payload.model or settings.openai_chat_model
        
        try:
            # Get response from Buddy
            result = await buddy.chat(
                message=user_message,
                conversation_history=history,
            )
            assistant_message = result.get("response", "")
            
            if not assistant_message:
                # If response is empty, send an error or default message
                assistant_message = "I'm sorry, I couldn't generate a response. Please try again."
            
            # Send data chunks in OpenAI streaming format (word by word for better performance)
            words = assistant_message.split()
            if not words:
                # If no words, send at least one chunk with the message
                words = [assistant_message]
            
            for i, word in enumerate(words):
                # Add space after word (except for last word)
                content = word + (" " if i < len(words) - 1 else "")
                chunk_data = {
                    "id": completion_id,
                    "object": "chat.completion.chunk",
                    "created": created_time,
                    "model": model_name,
                    "choices": [{
                        "index": 0,
                        "delta": {"content": content},
                        "finish_reason": None
                    }]
                }
                yield f"data: {json.dumps(chunk_data)}\n\n"
            
            # Send final chunk
            final_chunk = {
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": created_time,
                "model": model_name,
                "choices": [{
                    "index": 0,
                    "delta": {},
                    "finish_reason": "stop"
                }]
            }
            yield f"data: {json.dumps(final_chunk)}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            # Log the error for debugging
            import traceback
            print(f"ERROR in generate_stream: {str(e)}")
            print(traceback.format_exc())
            
            # Send error in streaming format
            error_chunk = {
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": int(time()),
                "model": model_name,
                "choices": [{
                    "index": 0,
                    "delta": {"content": f"Error: {str(e)}"},
                    "finish_reason": "stop"
                }]
            }
            yield f"data: {json.dumps(error_chunk)}\n\n"
            yield "data: [DONE]\n\n"
    
    # Create streaming response - FastAPI StreamingResponse handles async generators
    response = StreamingResponse(
        generate_stream(),
        media_type="text/event-stream"
    )
    # Add headers for SSE
    response.headers["Cache-Control"] = "no-cache"
    response.headers["Connection"] = "keep-alive"
    response.headers["X-Accel-Buffering"] = "no"  # Disable buffering in nginx
    return response
    
    # This should never be reached since we always stream, but keep as fallback
    # Non-streaming response
    result = await buddy.chat(
        message=user_message,
        conversation_history=history,
    )

    assistant_message = result["response"]

    choice_message = OpenAIChatCompletionChoiceMessage(
        role="assistant",
        content=assistant_message,
    )
    choice = OpenAIChatCompletionChoice(
        index=0,
        message=choice_message,
        finish_reason="stop",
    )

    completion = OpenAIChatCompletionResponse(
        id=f"chatcmpl-{uuid4().hex}",
        created=int(time()),
        model=payload.model or settings.openai_chat_model,
        choices=[choice],
    )

    return completion


@app.get("/test-stream")
async def test_stream():
    """Test endpoint to verify streaming works"""
    from fastapi.responses import StreamingResponse
    import json
    from time import time
    from uuid import uuid4
    
    async def test_generator():
        for i in range(5):
            chunk = {
                "id": f"test-{uuid4().hex}",
                "object": "test.chunk",
                "created": int(time()),
                "data": f"Test chunk {i+1}"
            }
            yield f"data: {json.dumps(chunk)}\n\n"
        yield "data: [DONE]\n\n"
    
    return StreamingResponse(test_generator(), media_type="text/event-stream")

@app.get("/v1/models")
async def list_models(settings: Settings = Depends(get_settings)) -> Dict[str, Any]:
    """
    OpenAI-compatible models endpoint that returns available models.
    LibreChat calls this to fetch the list of available models.
    """
    return {
        "object": "list",
        "data": [
            {
                "id": "buddy-gpt-4o",
                "object": "model",
                "created": 1698942618,
                "owned_by": "buddy-ai"
            },
            {
                "id": "buddy-gpt-4o-mini",
                "object": "model",
                "created": 1698942618,
                "owned_by": "buddy-ai"
            }
        ]
    }
