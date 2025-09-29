"""
Exception definitions for the Cagent library.

This module contains custom exception classes for different components
of the Cagent library.
"""

class CagentError(Exception):
    """Base exception class for all Cagent errors"""
    
    def __init__(self, message: str, error_code: str = None, details: dict = None):
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.details = details or {}
    
    def __str__(self):
        if self.error_code:
            return f"[{self.error_code}] {self.message}"
        return self.message

class HITLError(CagentError):
    """Exception raised for Human-in-the-Loop related errors"""
    
    def __init__(self, message: str, request_id: str = None, **kwargs):
        super().__init__(message, **kwargs)
        self.request_id = request_id

class WorkflowError(CagentError):
    """Exception raised for workflow related errors"""
    
    def __init__(self, message: str, workflow_id: str = None, task_id: str = None, **kwargs):
        super().__init__(message, **kwargs)
        self.workflow_id = workflow_id
        self.task_id = task_id

class AgentError(CagentError):
    """Exception raised for agent related errors"""
    
    def __init__(self, message: str, agent_name: str = None, **kwargs):
        super().__init__(message, **kwargs)
        self.agent_name = agent_name

class ConfigError(CagentError):
    """Exception raised for configuration related errors"""
    
    def __init__(self, message: str, config_key: str = None, **kwargs):
        super().__init__(message, **kwargs)
        self.config_key = config_key

class ToolError(CagentError):
    """Exception raised for tool execution errors"""
    
    def __init__(self, message: str, tool_name: str = None, **kwargs):
        super().__init__(message, **kwargs)
        self.tool_name = tool_name

class MCPError(CagentError):
    """Exception raised for MCP (Model Context Protocol) related errors"""
    
    def __init__(self, message: str, server_name: str = None, **kwargs):
        super().__init__(message, **kwargs)
        self.server_name = server_name

class ValidationError(CagentError):
    """Exception raised for validation errors"""
    
    def __init__(self, message: str, field: str = None, value: any = None, **kwargs):
        super().__init__(message, **kwargs)
        self.field = field
        self.value = value

class TimeoutError(CagentError):
    """Exception raised for timeout errors"""
    
    def __init__(self, message: str, timeout_seconds: int = None, **kwargs):
        super().__init__(message, **kwargs)
        self.timeout_seconds = timeout_seconds

class AuthenticationError(CagentError):
    """Exception raised for authentication errors"""
    
    def __init__(self, message: str, auth_type: str = None, **kwargs):
        super().__init__(message, **kwargs)
        self.auth_type = auth_type

class AuthorizationError(CagentError):
    """Exception raised for authorization errors"""
    
    def __init__(self, message: str, resource: str = None, action: str = None, **kwargs):
        super().__init__(message, **kwargs)
        self.resource = resource
        self.action = action

class RateLimitError(CagentError):
    """Exception raised for rate limit errors"""
    
    def __init__(self, message: str, limit: int = None, window: int = None, **kwargs):
        super().__init__(message, **kwargs)
        self.limit = limit
        self.window = window

class ResourceNotFoundError(CagentError):
    """Exception raised when a resource is not found"""
    
    def __init__(self, message: str, resource_type: str = None, resource_id: str = None, **kwargs):
        super().__init__(message, **kwargs)
        self.resource_type = resource_type
        self.resource_id = resource_id

class DependencyError(CagentError):
    """Exception raised for dependency related errors"""
    
    def __init__(self, message: str, dependency: str = None, **kwargs):
        super().__init__(message, **kwargs)
        self.dependency = dependency

class NetworkError(CagentError):
    """Exception raised for network related errors"""
    
    def __init__(self, message: str, url: str = None, status_code: int = None, **kwargs):
        super().__init__(message, **kwargs)
        self.url = url
        self.status_code = status_code

class SerializationError(CagentError):
    """Exception raised for serialization/deserialization errors"""
    
    def __init__(self, message: str, data_type: str = None, **kwargs):
        super().__init__(message, **kwargs)
        self.data_type = data_type

class ConcurrencyError(CagentError):
    """Exception raised for concurrency related errors"""
    
    def __init__(self, message: str, operation: str = None, **kwargs):
        super().__init__(message, **kwargs)
        self.operation = operation

# Error code constants
class ErrorCodes:
    """Standard error codes for the Cagent library"""
    
    # General errors
    UNKNOWN_ERROR = "UNKNOWN_ERROR"
    INVALID_INPUT = "INVALID_INPUT"
    MISSING_REQUIRED_FIELD = "MISSING_REQUIRED_FIELD"
    INVALID_FORMAT = "INVALID_FORMAT"
    
    # HITL errors
    HITL_REQUEST_TIMEOUT = "HITL_REQUEST_TIMEOUT"
    HITL_REQUEST_CANCELLED = "HITL_REQUEST_CANCELLED"
    HITL_INTERFACE_UNAVAILABLE = "HITL_INTERFACE_UNAVAILABLE"
    HITL_INVALID_RESPONSE = "HITL_INVALID_RESPONSE"
    
    # Workflow errors
    WORKFLOW_NOT_FOUND = "WORKFLOW_NOT_FOUND"
    WORKFLOW_ALREADY_RUNNING = "WORKFLOW_ALREADY_RUNNING"
    WORKFLOW_INVALID_CONFIG = "WORKFLOW_INVALID_CONFIG"
    TASK_EXECUTION_FAILED = "TASK_EXECUTION_FAILED"
    TASK_DEPENDENCY_FAILED = "TASK_DEPENDENCY_FAILED"
    
    # Agent errors
    AGENT_NOT_FOUND = "AGENT_NOT_FOUND"
    AGENT_BUSY = "AGENT_BUSY"
    AGENT_CONFIGURATION_ERROR = "AGENT_CONFIGURATION_ERROR"
    AI_CLIENT_ERROR = "AI_CLIENT_ERROR"
    
    # Configuration errors
    CONFIG_NOT_FOUND = "CONFIG_NOT_FOUND"
    CONFIG_INVALID = "CONFIG_INVALID"
    CONFIG_VALIDATION_FAILED = "CONFIG_VALIDATION_FAILED"
    
    # Tool errors
    TOOL_NOT_FOUND = "TOOL_NOT_FOUND"
    TOOL_EXECUTION_FAILED = "TOOL_EXECUTION_FAILED"
    TOOL_INVALID_PARAMETERS = "TOOL_INVALID_PARAMETERS"
    
    # MCP errors
    MCP_SERVER_NOT_FOUND = "MCP_SERVER_NOT_FOUND"
    MCP_CONNECTION_FAILED = "MCP_CONNECTION_FAILED"
    MCP_TOOL_NOT_FOUND = "MCP_TOOL_NOT_FOUND"
    
    # Network errors
    NETWORK_CONNECTION_FAILED = "NETWORK_CONNECTION_FAILED"
    HTTP_ERROR = "HTTP_ERROR"
    TIMEOUT_ERROR = "TIMEOUT_ERROR"
    
    # Authentication/Authorization errors
    AUTHENTICATION_FAILED = "AUTHENTICATION_FAILED"
    AUTHORIZATION_DENIED = "AUTHORIZATION_DENIED"
    INVALID_TOKEN = "INVALID_TOKEN"
    TOKEN_EXPIRED = "TOKEN_EXPIRED"
    
    # Rate limiting
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"
    
    # Resource errors
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
    RESOURCE_ALREADY_EXISTS = "RESOURCE_ALREADY_EXISTS"
    RESOURCE_LOCKED = "RESOURCE_LOCKED"
    
    # Dependency errors
    DEPENDENCY_NOT_FOUND = "DEPENDENCY_NOT_FOUND"
    DEPENDENCY_VERSION_MISMATCH = "DEPENDENCY_VERSION_MISMATCH"
    
    # Serialization errors
    SERIALIZATION_FAILED = "SERIALIZATION_FAILED"
    DESERIALIZATION_FAILED = "DESERIALIZATION_FAILED"
    
    # Concurrency errors
    CONCURRENT_ACCESS_DENIED = "CONCURRENT_ACCESS_DENIED"
    DEADLOCK_DETECTED = "DEADLOCK_DETECTED"

def create_error_response(error: Exception, include_details: bool = True) -> dict:
    """
    Create a standardized error response dictionary.
    
    Args:
        error: Exception instance
        include_details: Whether to include detailed error information
        
    Returns:
        Dictionary with error information
    """
    response = {
        "error": True,
        "message": str(error),
        "type": type(error).__name__
    }
    
    if isinstance(error, CagentError):
        if error.error_code:
            response["error_code"] = error.error_code
        
        if include_details and error.details:
            response["details"] = error.details
        
        # Add specific error attributes
        if hasattr(error, 'request_id') and error.request_id:
            response["request_id"] = error.request_id
        
        if hasattr(error, 'workflow_id') and error.workflow_id:
            response["workflow_id"] = error.workflow_id
        
        if hasattr(error, 'task_id') and error.task_id:
            response["task_id"] = error.task_id
        
        if hasattr(error, 'agent_name') and error.agent_name:
            response["agent_name"] = error.agent_name
        
        if hasattr(error, 'tool_name') and error.tool_name:
            response["tool_name"] = error.tool_name
        
        if hasattr(error, 'server_name') and error.server_name:
            response["server_name"] = error.server_name
    
    return response
