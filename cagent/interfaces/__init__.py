"""
Interface modules for the Cagent library.

This module contains various interface implementations for human-in-the-loop
interactions, including console, web, and API interfaces.
"""

from .hitl import (
    HITLManager, HITLRequest, HITLResponse, HITLRequestType, HITLStatus,
    HITLInterface
)
from .web_hitl import WebHITLInterface, WebHITLManager

__all__ = [
    "HITLManager",
    "HITLRequest",
    "HITLResponse",
    "HITLRequestType", 
    "HITLStatus",
    "HITLInterface",
    "WebHITLInterface",
    "WebHITLManager",
]
