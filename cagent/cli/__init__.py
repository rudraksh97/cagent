"""
Command-line interface for the Cagent library.

This module provides a comprehensive CLI for interacting with the Cagent library,
including workflow management, agent operations, and system administration.
"""

from .main import main as cli_main

__all__ = [
    "cli_main",
]
