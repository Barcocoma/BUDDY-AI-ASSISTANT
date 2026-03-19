"""
Tools module for Buddy AI Assistant.

Tools are functions that Buddy can call to perform actions like calculations,
web searches, calendar operations, etc.
"""

from .base import Tool, ToolResult
from .registry import ToolRegistry, get_tool_registry

__all__ = ["Tool", "ToolResult", "ToolRegistry", "get_tool_registry"]

