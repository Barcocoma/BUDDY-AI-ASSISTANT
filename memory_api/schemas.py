"""
Pydantic schemas for request validation and API responses.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class MemoryCreate(BaseModel):
    content: str = Field(..., min_length=1, description="Raw text to store")
    metadata: Optional[Dict[str, Any]] = Field(
        default=None, description="Optional JSON metadata"
    )


class MemoryUpdate(BaseModel):
    content: Optional[str] = Field(None, min_length=1, description="Updated text content")
    metadata: Optional[Dict[str, Any]] = Field(
        default=None, description="Updated JSON metadata"
    )


class MemoryRecord(BaseModel):
    id: UUID
    storage_id: UUID
    storage_name: str
    content: str
    metadata: Dict[str, Any]
    created_at: datetime
    similarity: float = Field(default=1.0, ge=0.0)


class MemorySearchResults(BaseModel):
    query: str
    results: List[MemoryRecord]


class StorageCreateRequest(BaseModel):
    storage_name: str = Field(..., min_length=1, strip_whitespace=True)
    storage_key: Optional[str] = Field(
        default=None,
        description="Optional pre-selected key; if omitted a strong key is generated",
        min_length=8,
    )


class StorageCreateResponse(BaseModel):
    storage_id: UUID
    storage_name: str
    storage_key: str


class BuddyChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="User's message to Buddy")
    conversation_history: Optional[List[Dict[str, str]]] = Field(
        default=None,
        description="Optional conversation history for context (list of {role, content} dicts)",
    )


class BuddyChatResponse(BaseModel):
    response: str = Field(..., description="Buddy's response message")
    saved_memory: Optional[MemoryRecord] = Field(
        default=None, description="Memory that was saved (if any)"
    )
    relevant_memories_used: int = Field(
        default=0, description="Number of relevant memories used in the response"
    )
    tools_used: Optional[List[Dict[str, Any]]] = Field(
        default=None, description="List of tools that were used during the conversation"
    )
    deleted_memories_count: int = Field(
        default=0, description="Number of memories that were deleted (if any)"
    )


class OpenAIChatMessage(BaseModel):
    """
    Minimal OpenAI-compatible chat message format.
    """

    role: str = Field(..., description="Role of the message sender (system, user, assistant)")
    content: str = Field(..., description="Content of the message")


class OpenAIChatCompletionRequest(BaseModel):
    """
    Minimal OpenAI-compatible chat completion request.
    """

    model: str = Field(..., description="Model identifier (ignored by Buddy, but required by clients)")
    messages: List[OpenAIChatMessage] = Field(
        ..., description="Conversation messages in OpenAI chat format"
    )
    stream: Optional[bool] = Field(
        default=False,
        description="Whether to use streaming responses (not supported, must be false)",
    )


class OpenAIChatCompletionChoiceMessage(BaseModel):
    role: str = Field(..., description="Role of the assistant in the response")
    content: str = Field(..., description="Assistant response content")


class OpenAIChatCompletionChoice(BaseModel):
    index: int = Field(..., description="Index of this completion choice")
    message: OpenAIChatCompletionChoiceMessage
    finish_reason: str = Field(
        default="stop", description="Reason the model stopped generating"
    )


class OpenAIChatCompletionResponse(BaseModel):
    """
    Minimal OpenAI-compatible chat completion response shape.
    Enough for most OpenAI client libraries and UIs.
    """

    id: str = Field(..., description="Unique identifier for the completion")
    object: str = Field(default="chat.completion", description="Type of object returned")
    created: int = Field(..., description="Unix timestamp of completion creation")
    model: str = Field(..., description="Model identifier used for the completion")
    choices: List[OpenAIChatCompletionChoice]