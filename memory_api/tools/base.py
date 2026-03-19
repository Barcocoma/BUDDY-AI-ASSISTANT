"""
Base classes for Buddy AI tools.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict


class ToolResult:
    """Result from executing a tool."""

    def __init__(
        self,
        *,
        success: bool,
        result: Any = None,
        error: str | None = None,
        metadata: Dict[str, Any] | None = None,
    ):
        self.success = success
        self.result = result
        self.error = error
        self.metadata = metadata or {}

    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary."""
        return {
            "success": self.success,
            "result": self.result,
            "error": self.error,
            "metadata": self.metadata,
        }


class Tool(ABC):
    """
    Base class for all Buddy AI tools.
    
    Each tool must implement:
    - name: unique identifier
    - description: what the tool does
    - parameters: JSON schema for function calling
    - execute: the actual tool logic
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique name of the tool."""
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        """Description of what the tool does."""
        pass

    @property
    @abstractmethod
    def parameters(self) -> Dict[str, Any]:
        """
        JSON schema for the tool parameters.
        Should follow OpenAI function calling format.
        """
        pass

    @abstractmethod
    async def execute(self, **kwargs: Any) -> ToolResult:
        """
        Execute the tool with given parameters.
        
        Args:
            **kwargs: Parameters matching the tool's schema
            
        Returns:
            ToolResult with success status and result/error
        """
        pass

    def to_openai_function(self) -> Dict[str, Any]:
        """Convert tool to OpenAI function calling format."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

