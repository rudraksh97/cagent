"""
MCP (Model Context Protocol) Server Integration
Manages connections to MCP servers and provides tool discovery
"""

import json
import logging
import asyncio
import aiohttp
import websockets
from typing import Dict, Any, List, Optional, Union
from dataclasses import dataclass, asdict
from enum import Enum
import os
from datetime import datetime

logger = logging.getLogger(__name__)

class MCPServerType(Enum):
    HTTP = "http"
    WEBSOCKET = "websocket"
    STDIO = "stdio"

@dataclass
class MCPServerConfig:
    name: str
    type: MCPServerType
    url: Optional[str] = None
    command: Optional[str] = None
    args: Optional[List[str]] = None
    env: Optional[Dict[str, str]] = None
    timeout: int = 30
    auto_connect: bool = True
    description: Optional[str] = None

@dataclass
class MCPTool:
    name: str
    description: str
    inputSchema: Dict[str, Any]
    server_name: str

@dataclass
class MCPResource:
    uri: str
    name: str
    description: Optional[str] = None
    mimeType: Optional[str] = None
    server_name: Optional[str] = None

class MCPServerManager:
    """Manages connections to MCP servers and provides unified access"""
    
    def __init__(self):
        self.servers: Dict[str, MCPServerConfig] = {}
        self.connections: Dict[str, Any] = {}
        self.available_tools: Dict[str, MCPTool] = {}
        self.available_resources: Dict[str, MCPResource] = {}
        self.server_processes: Dict[str, asyncio.subprocess.Process] = {}
        
    def register_server(self, config: MCPServerConfig):
        """Register an MCP server"""
        self.servers[config.name] = config
        logger.info(f"Registered MCP server: {config.name} ({config.type.value})")
        
        if config.auto_connect:
            asyncio.create_task(self.connect_server(config.name))
    
    async def connect_server(self, server_name: str) -> bool:
        """Connect to an MCP server"""
        if server_name not in self.servers:
            logger.error(f"Server {server_name} not registered")
            return False
        
        config = self.servers[server_name]
        
        try:
            if config.type == MCPServerType.HTTP:
                return await self._connect_http_server(config)
            elif config.type == MCPServerType.WEBSOCKET:
                return await self._connect_websocket_server(config)
            elif config.type == MCPServerType.STDIO:
                return await self._connect_stdio_server(config)
            else:
                logger.error(f"Unsupported server type: {config.type}")
                return False
                
        except Exception as e:
            logger.error(f"Failed to connect to MCP server {server_name}: {str(e)}")
            return False
    
    async def _connect_http_server(self, config: MCPServerConfig) -> bool:
        """Connect to HTTP-based MCP server"""
        try:
            # Test connection with initialize request
            init_request = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {
                        "tools": {}
                    },
                    "clientInfo": {
                        "name": "AI-Workflow-Library",
                        "version": "1.0.0"
                    }
                }
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    config.url,
                    json=init_request,
                    timeout=config.timeout
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        if "result" in result:
                            self.connections[config.name] = {"type": "http", "url": config.url}
                            await self._discover_server_capabilities(config.name)
                            logger.info(f"Connected to HTTP MCP server: {config.name}")
                            return True
            
            return False
            
        except Exception as e:
            logger.error(f"HTTP MCP server connection failed: {str(e)}")
            return False
    
    async def _connect_websocket_server(self, config: MCPServerConfig) -> bool:
        """Connect to WebSocket-based MCP server"""
        try:
            websocket = await websockets.connect(config.url)
            
            # Send initialize request
            init_request = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {
                        "tools": {}
                    },
                    "clientInfo": {
                        "name": "AI-Workflow-Library",
                        "version": "1.0.0"
                    }
                }
            }
            
            await websocket.send(json.dumps(init_request))
            response = await websocket.recv()
            result = json.loads(response)
            
            if "result" in result:
                self.connections[config.name] = {"type": "websocket", "websocket": websocket}
                await self._discover_server_capabilities(config.name)
                logger.info(f"Connected to WebSocket MCP server: {config.name}")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"WebSocket MCP server connection failed: {str(e)}")
            return False
    
    async def _connect_stdio_server(self, config: MCPServerConfig) -> bool:
        """Connect to STDIO-based MCP server"""
        try:
            if not config.command:
                raise ValueError("STDIO server requires command")
            
            # Start the MCP server process
            process = await asyncio.create_subprocess_exec(
                config.command,
                *(config.args or []),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**os.environ, **(config.env or {})}
            )
            
            self.server_processes[config.name] = process
            
            # Send initialize request
            init_request = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {
                        "tools": {}
                    },
                    "clientInfo": {
                        "name": "AI-Workflow-Library",
                        "version": "1.0.0"
                    }
                }
            }
            
            process.stdin.write((json.dumps(init_request) + "\n").encode())
            await process.stdin.drain()
            
            # Read response
            response_line = await process.stdout.readline()
            result = json.loads(response_line.decode().strip())
            
            if "result" in result:
                self.connections[config.name] = {"type": "stdio", "process": process}
                await self._discover_server_capabilities(config.name)
                logger.info(f"Connected to STDIO MCP server: {config.name}")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"STDIO MCP server connection failed: {str(e)}")
            return False
    
    async def _discover_server_capabilities(self, server_name: str):
        """Discover tools and resources from an MCP server"""
        try:
            # Discover tools
            tools_request = {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/list"
            }
            
            tools_response = await self._send_request(server_name, tools_request)
            if tools_response and "result" in tools_response:
                tools = tools_response["result"].get("tools", [])
                for tool in tools:
                    mcp_tool = MCPTool(
                        name=tool["name"],
                        description=tool["description"],
                        inputSchema=tool["inputSchema"],
                        server_name=server_name
                    )
                    self.available_tools[f"{server_name}.{tool['name']}"] = mcp_tool
                
                logger.info(f"Discovered {len(tools)} tools from {server_name}")
            
            # Discover resources
            resources_request = {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "resources/list"
            }
            
            resources_response = await self._send_request(server_name, resources_request)
            if resources_response and "result" in resources_response:
                resources = resources_response["result"].get("resources", [])
                for resource in resources:
                    mcp_resource = MCPResource(
                        uri=resource["uri"],
                        name=resource["name"],
                        description=resource.get("description"),
                        mimeType=resource.get("mimeType"),
                        server_name=server_name
                    )
                    self.available_resources[resource["uri"]] = mcp_resource
                
                logger.info(f"Discovered {len(resources)} resources from {server_name}")
                
        except Exception as e:
            logger.error(f"Failed to discover capabilities from {server_name}: {str(e)}")
    
    async def _send_request(self, server_name: str, request: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Send a request to an MCP server"""
        if server_name not in self.connections:
            logger.error(f"Not connected to server: {server_name}")
            return None
        
        connection = self.connections[server_name]
        
        try:
            if connection["type"] == "http":
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        connection["url"],
                        json=request,
                        timeout=30
                    ) as response:
                        return await response.json()
            
            elif connection["type"] == "websocket":
                websocket = connection["websocket"]
                await websocket.send(json.dumps(request))
                response = await websocket.recv()
                return json.loads(response)
            
            elif connection["type"] == "stdio":
                process = connection["process"]
                process.stdin.write((json.dumps(request) + "\n").encode())
                await process.stdin.drain()
                
                response_line = await process.stdout.readline()
                return json.loads(response_line.decode().strip())
            
        except Exception as e:
            logger.error(f"Failed to send request to {server_name}: {str(e)}")
            return None
    
    async def call_tool(self, server_name: str, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Call a tool on an MCP server"""
        request = {
            "jsonrpc": "2.0",
            "id": f"tool_call_{datetime.now().timestamp()}",
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": arguments
            }
        }
        
        response = await self._send_request(server_name, request)
        
        if response and "result" in response:
            return response["result"]
        elif response and "error" in response:
            raise Exception(f"MCP tool call failed: {response['error']}")
        else:
            raise Exception("Invalid response from MCP server")
    
    async def read_resource(self, server_name: str, uri: str) -> Dict[str, Any]:
        """Read a resource from an MCP server"""
        request = {
            "jsonrpc": "2.0",
            "id": f"resource_read_{datetime.now().timestamp()}",
            "method": "resources/read",
            "params": {
                "uri": uri
            }
        }
        
        response = await self._send_request(server_name, request)
        
        if response and "result" in response:
            return response["result"]
        elif response and "error" in response:
            raise Exception(f"MCP resource read failed: {response['error']}")
        else:
            raise Exception("Invalid response from MCP server")
    
    def get_available_tools(self) -> List[MCPTool]:
        """Get all available tools from connected MCP servers"""
        return list(self.available_tools.values())
    
    def get_available_resources(self) -> List[MCPResource]:
        """Get all available resources from connected MCP servers"""
        return list(self.available_resources.values())
    
    def get_server_status(self) -> Dict[str, Dict[str, Any]]:
        """Get status of all registered servers"""
        status = {}
        for name, config in self.servers.items():
            status[name] = {
                "config": asdict(config),
                "connected": name in self.connections,
                "tools_count": len([t for t in self.available_tools.values() if t.server_name == name]),
                "resources_count": len([r for r in self.available_resources.values() if r.server_name == name])
            }
        return status
    
    async def disconnect_server(self, server_name: str):
        """Disconnect from an MCP server"""
        if server_name in self.connections:
            connection = self.connections[server_name]
            
            try:
                if connection["type"] == "websocket":
                    await connection["websocket"].close()
                elif connection["type"] == "stdio":
                    process = connection["process"]
                    process.terminate()
                    await process.wait()
            except Exception as e:
                logger.error(f"Error disconnecting from {server_name}: {str(e)}")
            
            del self.connections[server_name]
            
            # Remove tools and resources from this server
            self.available_tools = {k: v for k, v in self.available_tools.items() if v.server_name != server_name}
            self.available_resources = {k: v for k, v in self.available_resources.items() if v.server_name != server_name}
            
            logger.info(f"Disconnected from MCP server: {server_name}")
    
    async def shutdown(self):
        """Shutdown all MCP server connections"""
        for server_name in list(self.connections.keys()):
            await self.disconnect_server(server_name)
        
        for process in self.server_processes.values():
            try:
                process.terminate()
                await process.wait()
            except:
                pass
        
        self.server_processes.clear()

# Global MCP server manager instance
mcp_manager = MCPServerManager()

# Example MCP server configurations
def register_example_servers():
    """Register example MCP server configurations"""
    
    # File system MCP server (hypothetical)
    filesystem_server = MCPServerConfig(
        name="filesystem",
        type=MCPServerType.STDIO,
        command="mcp-server-filesystem",
        args=["--root", "/tmp"],
        description="File system operations server"
    )
    mcp_manager.register_server(filesystem_server)
    
    # Web search MCP server (hypothetical)
    websearch_server = MCPServerConfig(
        name="websearch",
        type=MCPServerType.HTTP,
        url="http://localhost:8001/mcp",
        description="Web search and scraping server"
    )
    mcp_manager.register_server(websearch_server)
    
    # Database MCP server (hypothetical)
    database_server = MCPServerConfig(
        name="database",
        type=MCPServerType.WEBSOCKET,
        url="ws://localhost:8002/mcp",
        description="Database query and management server"
    )
    mcp_manager.register_server(database_server)
