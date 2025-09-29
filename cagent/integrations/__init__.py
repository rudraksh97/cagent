"""
Integration modules for the Cagent library.

This module contains integrations with external services and protocols including
AI providers, MCP servers, and tool calling systems.
"""

from .ai_clients import UnifiedAIClient, AIProvider, AIMessage, AIResponse
from .mcp_integration import MCPServerManager, mcp_manager
from .tool_calling import ToolRegistry, ToolCall, ToolResult, ToolDefinition

__all__ = [
    "UnifiedAIClient",
    "AIProvider",
    "AIMessage", 
    "AIResponse",
    "MCPServerManager",
    "mcp_manager",
    "ToolRegistry",
    "ToolCall",
    "ToolResult",
    "ToolDefinition",
]
