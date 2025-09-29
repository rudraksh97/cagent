"""
Cagent: AI Agent Workflow Library with Human-in-the-Loop Support

A comprehensive library for building AI agent workflows with tool calling,
MCP integration, and human-in-the-loop capabilities.

Key Features:
- Multi-provider AI support (OpenAI, Anthropic, OpenRouter)
- Tool calling and function execution
- MCP (Model Context Protocol) server integration
- Human-in-the-loop (HITL) workflows
- Intelligent workflow planning
- Web-based interfaces
- Comprehensive configuration management

Example:
    >>> from cagent import Orchestrator, HITLManager
    >>> orchestrator = Orchestrator(enable_hitl=True)
    >>> task_id = orchestrator.submit_tool_enabled_task(
    ...     agent_name="ResearchAgent",
    ...     task_description="Research AI trends",
    ...     tools=["web_search", "calculator"]
    ... )
"""

__version__ = "1.0.0"
__author__ = "Cagent Team"
__email__ = "team@cagent.ai"
__license__ = "MIT"
__description__ = "AI Agent Workflow Library with Human-in-the-Loop Support"

# Core imports
from .core.orchestrator import Orchestrator
from .core.intelligent_planner import IntelligentPlanner

# Agent imports
from .agents.tool_enabled_agent import ToolEnabledAIAgent, ToolEnabledTask

# Integration imports
from .integrations.mcp_integration import MCPServerManager as MCPManager
from .integrations.tool_calling import ToolRegistry, ToolCall, ToolResult

# Interface imports
from .interfaces.hitl import HITLManager, HITLRequest, HITLResponse, HITLRequestType, HITLStatus
from .interfaces.web_hitl import WebHITLInterface, WebHITLManager

# Configuration imports
from .config.hitl_config import HITLConfig, HITLConfigManager, get_hitl_config
from .config.app_config import AppConfig, get_app_config

# Utility imports
from .utils.logging import setup_logging
from .utils.exceptions import CagentError, HITLError, WorkflowError

# CLI imports
from .cli.main import main as cli_main

__all__ = [
    # Core
    "Orchestrator",
    "IntelligentPlanner", 
    
    # Agents
    "ToolEnabledAIAgent",
    "ToolEnabledTask",
    
    # Integrations
    "MCPManager",
    "ToolRegistry",
    "ToolCall",
    "ToolResult",
    
    # Interfaces
    "HITLManager",
    "HITLRequest",
    "HITLResponse", 
    "HITLRequestType",
    "HITLStatus",
    "WebHITLInterface",
    "WebHITLManager",
    
    # Configuration
    "HITLConfig",
    "HITLConfigManager",
    "get_hitl_config",
    "AppConfig",
    "get_app_config",
    
    # Utilities
    "setup_logging",
    "CagentError",
    "HITLError", 
    "WorkflowError",
    
    # CLI
    "cli_main",
    
    # Metadata
    "__version__",
    "__author__",
    "__email__",
    "__license__",
    "__description__",
]

# Package-level configuration
import os
from pathlib import Path

# Set default paths
PACKAGE_DIR = Path(__file__).parent
ROOT_DIR = PACKAGE_DIR.parent
CONFIG_DIR = ROOT_DIR / "config"
LOGS_DIR = ROOT_DIR / "logs"
DATA_DIR = ROOT_DIR / "data"

# Create directories if they don't exist
for directory in [CONFIG_DIR, LOGS_DIR, DATA_DIR]:
    directory.mkdir(exist_ok=True)

# Set environment variables for default paths
os.environ.setdefault("CAGENT_CONFIG_DIR", str(CONFIG_DIR))
os.environ.setdefault("CAGENT_LOGS_DIR", str(LOGS_DIR))
os.environ.setdefault("CAGENT_DATA_DIR", str(DATA_DIR))

# Initialize default logging
from .utils.logging import setup_logging
setup_logging()
