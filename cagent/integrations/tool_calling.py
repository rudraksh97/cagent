"""
Tool calling framework for AI agents with MCP server integration
Supports function calling, external tools, and Model Context Protocol servers
"""

import json
import logging
import asyncio
import aiohttp
import subprocess
import os
import requests
from typing import Dict, Any, List, Optional, Union, Callable
from dataclasses import dataclass, asdict
from enum import Enum
from abc import ABC, abstractmethod
import jsonschema
from datetime import datetime
import websockets

logger = logging.getLogger(__name__)

class ToolType(Enum):
    FUNCTION = "function"
    HTTP_API = "http_api"
    SHELL_COMMAND = "shell_command"
    MCP_SERVER = "mcp_server"
    PYTHON_SCRIPT = "python_script"

@dataclass
class ToolParameter:
    name: str
    type: str
    description: str
    required: bool = True
    enum: Optional[List[str]] = None
    default: Optional[Any] = None

@dataclass
class ToolDefinition:
    name: str
    description: str
    parameters: List[ToolParameter]
    tool_type: ToolType
    implementation: Optional[Union[Callable, str, Dict[str, Any]]] = None
    schema: Optional[Dict[str, Any]] = None

@dataclass
class ToolCall:
    tool_name: str
    parameters: Dict[str, Any]
    call_id: Optional[str] = None

@dataclass
class ToolResult:
    tool_name: str
    success: bool
    result: Any
    error: Optional[str] = None
    call_id: Optional[str] = None
    execution_time: Optional[float] = None

class BaseTool(ABC):
    """Base class for all tools"""
    
    def __init__(self, definition: ToolDefinition):
        self.definition = definition
        self.name = definition.name
        
    @abstractmethod
    async def execute(self, parameters: Dict[str, Any]) -> ToolResult:
        """Execute the tool with given parameters"""
        pass
    
    def validate_parameters(self, parameters: Dict[str, Any]) -> bool:
        """Validate parameters against tool definition"""
        try:
            if self.definition.schema:
                jsonschema.validate(parameters, self.definition.schema)
            
            # Check required parameters
            for param in self.definition.parameters:
                if param.required and param.name not in parameters:
                    raise ValueError(f"Missing required parameter: {param.name}")
                    
            return True
        except Exception as e:
            logger.error(f"Parameter validation failed for {self.name}: {str(e)}")
            return False

class FunctionTool(BaseTool):
    """Tool that executes a Python function"""
    
    async def execute(self, parameters: Dict[str, Any]) -> ToolResult:
        start_time = datetime.now()
        
        if not self.validate_parameters(parameters):
            return ToolResult(
                tool_name=self.name,
                success=False,
                error="Parameter validation failed",
                execution_time=0
            )
        
        try:
            if callable(self.definition.implementation):
                if asyncio.iscoroutinefunction(self.definition.implementation):
                    result = await self.definition.implementation(**parameters)
                else:
                    result = self.definition.implementation(**parameters)
                
                execution_time = (datetime.now() - start_time).total_seconds()
                
                return ToolResult(
                    tool_name=self.name,
                    success=True,
                    result=result,
                    execution_time=execution_time
                )
            else:
                raise ValueError("Implementation is not callable")
                
        except Exception as e:
            execution_time = (datetime.now() - start_time).total_seconds()
            logger.error(f"Function tool {self.name} failed: {str(e)}")
            return ToolResult(
                tool_name=self.name,
                success=False,
                error=str(e),
                execution_time=execution_time
            )

class HTTPTool(BaseTool):
    """Tool that makes HTTP API calls"""
    
    async def execute(self, parameters: Dict[str, Any]) -> ToolResult:
        start_time = datetime.now()
        
        if not self.validate_parameters(parameters):
            return ToolResult(
                tool_name=self.name,
                success=False,
                error="Parameter validation failed",
                execution_time=0
            )
        
        try:
            config = self.definition.implementation
            if not isinstance(config, dict):
                raise ValueError("HTTP tool requires dict configuration")
            
            url = config.get('url', '').format(**parameters)
            method = config.get('method', 'GET').upper()
            headers = config.get('headers', {})
            
            async with aiohttp.ClientSession() as session:
                if method == 'GET':
                    async with session.get(url, headers=headers, timeout=30) as response:
                        result = await response.json() if response.content_type == 'application/json' else await response.text()
                elif method == 'POST':
                    data = config.get('data_template', {})
                    for key, value in data.items():
                        if isinstance(value, str) and '{' in value:
                            data[key] = value.format(**parameters)
                    
                    async with session.post(url, json=data, headers=headers, timeout=30) as response:
                        result = await response.json() if response.content_type == 'application/json' else await response.text()
                else:
                    raise ValueError(f"Unsupported HTTP method: {method}")
                
                execution_time = (datetime.now() - start_time).total_seconds()
                
                return ToolResult(
                    tool_name=self.name,
                    success=True,
                    result=result,
                    execution_time=execution_time
                )
                
        except Exception as e:
            execution_time = (datetime.now() - start_time).total_seconds()
            logger.error(f"HTTP tool {self.name} failed: {str(e)}")
            return ToolResult(
                tool_name=self.name,
                success=False,
                error=str(e),
                execution_time=execution_time
            )

class ShellTool(BaseTool):
    """Tool that executes shell commands"""
    
    async def execute(self, parameters: Dict[str, Any]) -> ToolResult:
        start_time = datetime.now()
        
        if not self.validate_parameters(parameters):
            return ToolResult(
                tool_name=self.name,
                success=False,
                error="Parameter validation failed",
                execution_time=0
            )
        
        try:
            command_template = self.definition.implementation
            if not isinstance(command_template, str):
                raise ValueError("Shell tool requires string command template")
            
            # Format command with parameters
            command = command_template.format(**parameters)
            
            # Execute command
            process = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            stdout, stderr = await process.communicate()
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            if process.returncode == 0:
                return ToolResult(
                    tool_name=self.name,
                    success=True,
                    result={
                        "stdout": stdout.decode(),
                        "stderr": stderr.decode(),
                        "return_code": process.returncode
                    },
                    execution_time=execution_time
                )
            else:
                return ToolResult(
                    tool_name=self.name,
                    success=False,
                    error=f"Command failed with code {process.returncode}: {stderr.decode()}",
                    execution_time=execution_time
                )
                
        except Exception as e:
            execution_time = (datetime.now() - start_time).total_seconds()
            logger.error(f"Shell tool {self.name} failed: {str(e)}")
            return ToolResult(
                tool_name=self.name,
                success=False,
                error=str(e),
                execution_time=execution_time
            )

class MCPServerTool(BaseTool):
    """Tool that communicates with MCP servers"""
    
    def __init__(self, definition: ToolDefinition, server_config: Dict[str, Any]):
        super().__init__(definition)
        self.server_config = server_config
        self.server_url = server_config.get('url')
        self.server_type = server_config.get('type', 'http')  # http or websocket
        
    async def execute(self, parameters: Dict[str, Any]) -> ToolResult:
        start_time = datetime.now()
        
        if not self.validate_parameters(parameters):
            return ToolResult(
                tool_name=self.name,
                success=False,
                error="Parameter validation failed",
                execution_time=0
            )
        
        try:
            if self.server_type == 'http':
                result = await self._execute_http_mcp(parameters)
            elif self.server_type == 'websocket':
                result = await self._execute_websocket_mcp(parameters)
            else:
                raise ValueError(f"Unsupported MCP server type: {self.server_type}")
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            return ToolResult(
                tool_name=self.name,
                success=True,
                result=result,
                execution_time=execution_time
            )
            
        except Exception as e:
            execution_time = (datetime.now() - start_time).total_seconds()
            logger.error(f"MCP tool {self.name} failed: {str(e)}")
            return ToolResult(
                tool_name=self.name,
                success=False,
                error=str(e),
                execution_time=execution_time
            )
    
    async def _execute_http_mcp(self, parameters: Dict[str, Any]) -> Any:
        """Execute MCP call via HTTP"""
        mcp_request = {
            "jsonrpc": "2.0",
            "id": f"tool_call_{datetime.now().timestamp()}",
            "method": "tools/call",
            "params": {
                "name": self.name,
                "arguments": parameters
            }
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.post(
                self.server_url,
                json=mcp_request,
                headers={"Content-Type": "application/json"},
                timeout=30
            ) as response:
                result = await response.json()
                
                if "error" in result:
                    raise Exception(f"MCP server error: {result['error']}")
                
                return result.get("result", {})
    
    async def _execute_websocket_mcp(self, parameters: Dict[str, Any]) -> Any:
        """Execute MCP call via WebSocket"""
        mcp_request = {
            "jsonrpc": "2.0",
            "id": f"tool_call_{datetime.now().timestamp()}",
            "method": "tools/call",
            "params": {
                "name": self.name,
                "arguments": parameters
            }
        }
        
        async with websockets.connect(self.server_url) as websocket:
            await websocket.send(json.dumps(mcp_request))
            response = await websocket.recv()
            result = json.loads(response)
            
            if "error" in result:
                raise Exception(f"MCP server error: {result['error']}")
            
            return result.get("result", {})

class ToolRegistry:
    """Registry for managing all available tools"""
    
    def __init__(self):
        self.tools: Dict[str, BaseTool] = {}
        self.mcp_servers: Dict[str, Dict[str, Any]] = {}
        self._register_builtin_tools()
    
    def register_tool(self, tool: BaseTool):
        """Register a tool"""
        self.tools[tool.name] = tool
        logger.info(f"Registered tool: {tool.name}")
    
    def register_mcp_server(self, name: str, config: Dict[str, Any]):
        """Register an MCP server"""
        self.mcp_servers[name] = config
        logger.info(f"Registered MCP server: {name}")
    
    def get_tool(self, name: str) -> Optional[BaseTool]:
        """Get a tool by name"""
        return self.tools.get(name)
    
    def list_tools(self) -> List[str]:
        """List all available tools"""
        return list(self.tools.keys())
    
    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Get tool definitions for AI providers"""
        definitions = []
        for tool in self.tools.values():
            definition = {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.definition.description,
                    "parameters": {
                        "type": "object",
                        "properties": {},
                        "required": []
                    }
                }
            }
            
            for param in tool.definition.parameters:
                definition["function"]["parameters"]["properties"][param.name] = {
                    "type": param.type,
                    "description": param.description
                }
                if param.enum:
                    definition["function"]["parameters"]["properties"][param.name]["enum"] = param.enum
                if param.required:
                    definition["function"]["parameters"]["required"].append(param.name)
            
            definitions.append(definition)
        
        return definitions
    
    async def execute_tool(self, tool_call: ToolCall) -> ToolResult:
        """Execute a tool call"""
        tool = self.get_tool(tool_call.tool_name)
        if not tool:
            return ToolResult(
                tool_name=tool_call.tool_name,
                success=False,
                error=f"Tool '{tool_call.tool_name}' not found",
                call_id=tool_call.call_id
            )
        
        result = await tool.execute(tool_call.parameters)
        result.call_id = tool_call.call_id
        return result
    
    def _register_builtin_tools(self):
        """Register built-in tools"""
        
        # Web search tool
        web_search_def = ToolDefinition(
            name="web_search",
            description="Search the web for information",
            parameters=[
                ToolParameter("query", "string", "Search query", required=True),
                ToolParameter("num_results", "integer", "Number of results", required=False, default=5)
            ],
            tool_type=ToolType.FUNCTION,
            implementation=self._web_search_impl
        )
        self.register_tool(FunctionTool(web_search_def))
        
        # File operations tool
        file_ops_def = ToolDefinition(
            name="file_operations",
            description="Perform file operations (read, write, list)",
            parameters=[
                ToolParameter("operation", "string", "Operation type", required=True, enum=["read", "write", "list", "exists"]),
                ToolParameter("path", "string", "File or directory path", required=True),
                ToolParameter("content", "string", "Content to write (for write operation)", required=False)
            ],
            tool_type=ToolType.FUNCTION,
            implementation=self._file_operations_impl
        )
        self.register_tool(FunctionTool(file_ops_def))
        
        # Calculator tool
        calc_def = ToolDefinition(
            name="calculator",
            description="Perform mathematical calculations",
            parameters=[
                ToolParameter("expression", "string", "Mathematical expression to evaluate", required=True)
            ],
            tool_type=ToolType.FUNCTION,
            implementation=self._calculator_impl
        )
        self.register_tool(FunctionTool(calc_def))
        
        # System info tool
        system_def = ToolDefinition(
            name="system_info",
            description="Get system information",
            parameters=[
                ToolParameter("info_type", "string", "Type of system info", required=True, 
                            enum=["cpu", "memory", "disk", "network", "processes"])
            ],
            tool_type=ToolType.FUNCTION,
            implementation=self._system_info_impl
        )
        self.register_tool(FunctionTool(system_def))
    
    async def _web_search_impl(self, query: str, num_results: int = 5) -> Dict[str, Any]:
        """Implementation for web search (mock implementation)"""
        # In a real implementation, you would use a search API like Google, Bing, or DuckDuckGo
        logger.info(f"Performing web search for: {query}")
        return {
            "query": query,
            "results": [
                {
                    "title": f"Search result {i+1} for '{query}'",
                    "url": f"https://example.com/result{i+1}",
                    "snippet": f"This is a mock search result {i+1} for the query '{query}'"
                }
                for i in range(min(num_results, 5))
            ],
            "num_results": min(num_results, 5)
        }
    
    async def _file_operations_impl(self, operation: str, path: str, content: str = None) -> Dict[str, Any]:
        """Implementation for file operations"""
        try:
            if operation == "read":
                with open(path, 'r', encoding='utf-8') as f:
                    return {"operation": "read", "path": path, "content": f.read()}
            
            elif operation == "write":
                if content is None:
                    raise ValueError("Content required for write operation")
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(content)
                return {"operation": "write", "path": path, "success": True}
            
            elif operation == "list":
                if os.path.isdir(path):
                    items = os.listdir(path)
                    return {"operation": "list", "path": path, "items": items}
                else:
                    raise ValueError(f"Path is not a directory: {path}")
            
            elif operation == "exists":
                exists = os.path.exists(path)
                return {"operation": "exists", "path": path, "exists": exists}
            
            else:
                raise ValueError(f"Unsupported operation: {operation}")
                
        except Exception as e:
            return {"operation": operation, "path": path, "error": str(e)}
    
    async def _calculator_impl(self, expression: str) -> Dict[str, Any]:
        """Implementation for calculator"""
        try:
            # Basic safety check - only allow certain characters
            allowed_chars = set('0123456789+-*/.() ')
            if not all(c in allowed_chars for c in expression):
                raise ValueError("Expression contains invalid characters")
            
            result = eval(expression)
            return {"expression": expression, "result": result}
        except Exception as e:
            return {"expression": expression, "error": str(e)}
    
    async def _system_info_impl(self, info_type: str) -> Dict[str, Any]:
        """Implementation for system info"""
        try:
            if info_type == "cpu":
                # Mock CPU info
                return {"type": "cpu", "cores": 8, "usage": "45%"}
            elif info_type == "memory":
                # Mock memory info
                return {"type": "memory", "total": "16GB", "used": "8GB", "free": "8GB"}
            elif info_type == "disk":
                # Mock disk info
                return {"type": "disk", "total": "500GB", "used": "200GB", "free": "300GB"}
            elif info_type == "network":
                # Mock network info
                return {"type": "network", "interfaces": ["eth0", "lo"], "status": "connected"}
            elif info_type == "processes":
                # Mock process info
                return {"type": "processes", "count": 156, "top_processes": ["python", "chrome", "code"]}
            else:
                raise ValueError(f"Unsupported info type: {info_type}")
        except Exception as e:
            return {"type": info_type, "error": str(e)}

# Global tool registry instance
tool_registry = ToolRegistry()
