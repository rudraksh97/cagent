"""
Tool-enabled AI Agent that can use function calling and MCP servers
Integrates with the existing workflow system
"""

import json
import logging
import asyncio
from typing import Dict, Any, List, Optional, Union
from dataclasses import dataclass, asdict
from ..integrations.ai_clients import UnifiedAIClient, AIProvider, AIMessage, AIResponse
from ..integrations.tool_calling import tool_registry, ToolCall, ToolResult
from ..integrations.mcp_integration import mcp_manager, MCPTool
from ..interfaces.hitl import hitl_manager, HITLRequestType
import time

logger = logging.getLogger(__name__)

@dataclass
class ToolEnabledTask:
    task_description: str
    context: Dict[str, Any]
    available_tools: List[str]
    max_tool_iterations: int = 5
    require_final_answer: bool = True
    enable_hitl: bool = True

@dataclass
class ToolExecution:
    tool_name: str
    parameters: Dict[str, Any]
    result: ToolResult
    timestamp: float

@dataclass
class ToolEnabledResponse:
    final_answer: str
    tool_executions: List[ToolExecution]
    total_tokens: int
    success: bool
    error: Optional[str] = None

class ToolEnabledAIAgent:
    """AI Agent with tool calling and MCP server capabilities"""
    
    def __init__(self, name: str, provider: str = None, model: str = None, enable_hitl: bool = True):
        self.name = name
        self.provider = provider
        self.model = model
        self.enable_hitl = enable_hitl
        
        # Initialize AI client
        primary_provider = AIProvider.OPENAI
        if provider:
            try:
                primary_provider = AIProvider(provider.lower())
            except ValueError:
                logger.warning(f"Invalid provider '{provider}', using OpenAI")
        
        self.client = UnifiedAIClient(
            primary_provider=primary_provider,
            fallback_providers=[p for p in [AIProvider.OPENAI, AIProvider.ANTHROPIC, AIProvider.OPENROUTER] if p != primary_provider]
        )
        
        logger.info(f"Tool-enabled agent '{name}' initialized with provider: {primary_provider.value}")
    
    async def execute_task(self, task: ToolEnabledTask) -> ToolEnabledResponse:
        """Execute a task with tool calling capabilities"""
        logger.info(f"Agent {self.name} starting tool-enabled task: {task.task_description[:100]}...")
        
        tool_executions = []
        total_tokens = 0
        
        try:
            # Get available tools
            available_tools = self._get_available_tools(task.available_tools)
            
            if not available_tools:
                logger.warning("No tools available for this task")
                # Fall back to regular AI completion
                return await self._execute_without_tools(task)
            
            # Build conversation with system message
            messages = [
                AIMessage(
                    role="system",
                    content=f"""You are {self.name}, an AI agent with access to various tools.
                    
Task: {task.task_description}
Context: {json.dumps(task.context, indent=2)}

You have access to the following tools. Use them as needed to complete the task:
{self._format_tool_descriptions(available_tools)}

Important guidelines:
1. Use tools when you need information or need to perform actions
2. Make multiple tool calls if needed to gather sufficient information
3. Provide a comprehensive final answer based on all the information gathered
4. If a tool call fails, try alternative approaches
5. Always provide reasoning for your tool usage choices
"""
                ),
                AIMessage(role="user", content=task.task_description)
            ]
            
            # Iterative tool calling loop
            for iteration in range(task.max_tool_iterations):
                logger.info(f"Tool iteration {iteration + 1}/{task.max_tool_iterations}")
                
                # Get AI response with tool calling
                response = self.client.chat_completion(
                    messages=messages,
                    model=self.model,
                    tools=available_tools,
                    temperature=0.7
                )
                
                if not response.success:
                    logger.error(f"AI completion failed: {response.error}")
                    return ToolEnabledResponse(
                        final_answer="",
                        tool_executions=tool_executions,
                        total_tokens=total_tokens,
                        success=False,
                        error=f"AI completion failed: {response.error}"
                    )
                
                total_tokens += response.tokens_used or 0
                
                # Add assistant message
                messages.append(AIMessage(role="assistant", content=response.content or ""))
                
                # Check if AI wants to use tools
                if response.tool_calls:
                    logger.info(f"AI requested {len(response.tool_calls)} tool calls")
                    
                    # Request human approval for tool execution if HITL is enabled
                    if task.enable_hitl and self.enable_hitl and hitl_manager:
                        tool_approval_needed = False
                        approved_tool_calls = []
                        
                        for tool_call in response.tool_calls:
                            try:
                                parameters = json.loads(tool_call["function"]["arguments"])
                                tool_name = tool_call["function"]["name"]
                                
                                # Request approval for each tool call
                                approval_response = await hitl_manager.request_approval(
                                    title=f"Tool Execution Approval",
                                    description=f"Approve execution of tool '{tool_name}' by agent '{self.name}'",
                                    context={
                                        "agent_name": self.name,
                                        "tool_name": tool_name,
                                        "parameters": parameters,
                                        "iteration": iteration + 1,
                                        "max_iterations": task.max_tool_iterations,
                                        "task_description": task.task_description
                                    }
                                )
                                
                                if approval_response.status.value == "approved":
                                    approved_tool_calls.append(tool_call)
                                else:
                                    logger.warning(f"Tool execution rejected by human: {tool_name} - {approval_response.feedback}")
                                    tool_approval_needed = True
                                    
                            except Exception as e:
                                logger.error(f"Tool approval failed: {str(e)}")
                                # Continue with original tool calls if approval fails
                                approved_tool_calls.append(tool_call)
                        
                        if tool_approval_needed and not approved_tool_calls:
                            # All tools were rejected, break the loop
                            logger.warning("All tool executions were rejected by human")
                            break
                        
                        # Use only approved tool calls
                        response.tool_calls = approved_tool_calls
                    
                    # Execute tool calls with retry logic
                    tool_results = []
                    for tool_call in response.tool_calls:
                        try:
                            parameters = json.loads(tool_call["function"]["arguments"])
                            tool_name = tool_call["function"]["name"]
                            
                            logger.info(f"Executing tool: {tool_name} with params: {parameters}")
                            
                            # Execute the tool with retry logic
                            tool_result = await self._execute_tool_with_retry(tool_name, parameters, task)
                            
                            # Record execution
                            execution = ToolExecution(
                                tool_name=tool_name,
                                parameters=parameters,
                                result=tool_result,
                                timestamp=time.time()
                            )
                            tool_executions.append(execution)
                            
                            # Prepare result for AI
                            result_content = json.dumps({
                                "tool_call_id": tool_call.get("id"),
                                "tool_name": tool_name,
                                "success": tool_result.success,
                                "result": tool_result.result if tool_result.success else None,
                                "error": tool_result.error if not tool_result.success else None
                            })
                            
                            tool_results.append(result_content)
                            
                        except Exception as e:
                            logger.error(f"Tool execution failed: {str(e)}")
                            error_content = json.dumps({
                                "tool_call_id": tool_call.get("id"),
                                "tool_name": tool_call["function"]["name"],
                                "success": False,
                                "error": str(e)
                            })
                            tool_results.append(error_content)
                    
                    # Add tool results to conversation
                    for result in tool_results:
                        messages.append(AIMessage(role="user", content=f"Tool result: {result}"))
                    
                    # Continue the loop for next iteration
                    continue
                
                else:
                    # No tool calls, we have a final answer
                    logger.info("AI provided final answer without tool calls")
                    break
            
            # Get final response if we've been doing tool calls
            if tool_executions and (not response.content or len(response.content.strip()) < 50):
                logger.info("Getting final comprehensive answer")
                messages.append(AIMessage(
                    role="user",
                    content="Please provide a comprehensive final answer based on all the tool results and information gathered."
                ))
                
                final_response = self.client.chat_completion(
                    messages=messages,
                    model=self.model,
                    temperature=0.7
                )
                
                if final_response.success:
                    total_tokens += final_response.tokens_used or 0
                    final_answer = final_response.content
                else:
                    final_answer = response.content or "Task completed with tool executions."
            else:
                final_answer = response.content or "Task completed."
            
            return ToolEnabledResponse(
                final_answer=final_answer,
                tool_executions=tool_executions,
                total_tokens=total_tokens,
                success=True
            )
            
        except Exception as e:
            logger.error(f"Tool-enabled task execution failed: {str(e)}")
            return ToolEnabledResponse(
                final_answer="",
                tool_executions=tool_executions,
                total_tokens=total_tokens,
                success=False,
                error=str(e)
            )
    
    def _get_available_tools(self, requested_tools: List[str]) -> List[Dict[str, Any]]:
        """Get available tool definitions"""
        available_tools = []
        
        # Get regular tools
        for tool_name in requested_tools:
            if tool_name in tool_registry.tools:
                tool_def = tool_registry.tools[tool_name].definition
                tool_schema = {
                    "type": "function",
                    "function": {
                        "name": tool_def.name,
                        "description": tool_def.description,
                        "parameters": {
                            "type": "object",
                            "properties": {},
                            "required": []
                        }
                    }
                }
                
                for param in tool_def.parameters:
                    tool_schema["function"]["parameters"]["properties"][param.name] = {
                        "type": param.type,
                        "description": param.description
                    }
                    if param.enum:
                        tool_schema["function"]["parameters"]["properties"][param.name]["enum"] = param.enum
                    if param.required:
                        tool_schema["function"]["parameters"]["required"].append(param.name)
                
                available_tools.append(tool_schema)
        
        # Get MCP tools
        mcp_tools = mcp_manager.get_available_tools()
        for mcp_tool in mcp_tools:
            if f"{mcp_tool.server_name}.{mcp_tool.name}" in requested_tools:
                tool_schema = {
                    "type": "function",
                    "function": {
                        "name": f"{mcp_tool.server_name}.{mcp_tool.name}",
                        "description": f"[MCP: {mcp_tool.server_name}] {mcp_tool.description}",
                        "parameters": mcp_tool.inputSchema
                    }
                }
                available_tools.append(tool_schema)
        
        logger.info(f"Found {len(available_tools)} available tools")
        return available_tools
    
    def _format_tool_descriptions(self, tools: List[Dict[str, Any]]) -> str:
        """Format tool descriptions for system prompt"""
        descriptions = []
        for tool in tools:
            func = tool["function"]
            descriptions.append(f"- {func['name']}: {func['description']}")
        return "\n".join(descriptions)
    
    async def _execute_tool_with_retry(self, tool_name: str, parameters: Dict[str, Any], task: ToolEnabledTask) -> ToolResult:
        """Execute a tool call with retry logic"""
        max_retries = 1  # Retry once
        
        for attempt in range(max_retries + 1):
            try:
                result = await self._execute_tool(tool_name, parameters)
                
                if result.success:
                    if attempt > 0:
                        logger.info(f"✅ Tool {tool_name} succeeded on retry attempt {attempt + 1}")
                    return result
                else:
                    if attempt < max_retries:
                        logger.warning(f"⚠️ Tool {tool_name} failed (attempt {attempt + 1}), retrying...")
                        await asyncio.sleep(1)  # Brief delay before retry
                        continue
                    else:
                        logger.error(f"❌ Tool {tool_name} failed after {max_retries + 1} attempts")
                        
                        # Request human intervention if HITL is enabled
                        if task.enable_hitl and hitl_manager:
                            try:
                                intervention_response = await hitl_manager.request_input(
                                    title="Tool Execution Failed",
                                    description=f"Tool '{tool_name}' failed after retry. Please provide guidance:",
                                    default_value="skip_tool",
                                    context={
                                        "tool_name": tool_name,
                                        "parameters": parameters,
                                        "error": result.error,
                                        "agent_name": self.name,
                                        "task_description": task.task_description,
                                        "options": ["skip_tool", "modify_parameters", "manual_result", "abort_task"]
                                    }
                                )
                                
                                intervention_decision = intervention_response.value.lower()
                                
                                if intervention_decision == "skip_tool":
                                    logger.info(f"⏭️ Human decided to skip tool {tool_name}")
                                    return ToolResult(
                                        tool_name=tool_name,
                                        success=True,
                                        result="Tool skipped by human intervention",
                                        error=None
                                    )
                                    
                                elif intervention_decision == "modify_parameters":
                                    # Request parameter modification
                                    param_response = await hitl_manager.request_input(
                                        title="Modify Tool Parameters",
                                        description=f"Please provide modified parameters for {tool_name}:",
                                        default_value=json.dumps(parameters, indent=2),
                                        context={"original_parameters": parameters}
                                    )
                                    
                                    try:
                                        modified_params = json.loads(param_response.value)
                                        logger.info(f"🔄 Retrying {tool_name} with modified parameters")
                                        return await self._execute_tool(tool_name, modified_params)
                                    except json.JSONDecodeError:
                                        logger.error("Invalid JSON in modified parameters")
                                        return result
                                        
                                elif intervention_decision == "manual_result":
                                    # Request manual result
                                    manual_response = await hitl_manager.request_input(
                                        title="Manual Tool Result",
                                        description=f"Please provide the result for {tool_name}:",
                                        default_value="Tool completed manually",
                                        context={"tool_name": tool_name, "parameters": parameters}
                                    )
                                    
                                    return ToolResult(
                                        tool_name=tool_name,
                                        success=True,
                                        result=manual_response.value,
                                        error=None
                                    )
                                    
                                elif intervention_decision == "abort_task":
                                    logger.error(f"🚨 Human decided to abort task due to {tool_name} failure")
                                    return ToolResult(
                                        tool_name=tool_name,
                                        success=False,
                                        result=None,
                                        error="Task aborted by human intervention"
                                    )
                                    
                            except Exception as e:
                                logger.error(f"Human intervention failed for tool {tool_name}: {str(e)}")
                                # Return original failed result
                                return result
                        
                        return result
                        
            except Exception as e:
                if attempt < max_retries:
                    logger.warning(f"⚠️ Tool {tool_name} exception (attempt {attempt + 1}): {str(e)}, retrying...")
                    await asyncio.sleep(1)
                    continue
                else:
                    logger.error(f"❌ Tool {tool_name} exception after {max_retries + 1} attempts: {str(e)}")
                    return ToolResult(
                        tool_name=tool_name,
                        success=False,
                        result=None,
                        error=str(e)
                    )
        
        # This should never be reached, but just in case
        return ToolResult(
            tool_name=tool_name,
            success=False,
            result=None,
            error="Unexpected retry loop exit"
        )
    
    async def _execute_tool(self, tool_name: str, parameters: Dict[str, Any]) -> ToolResult:
        """Execute a tool call"""
        # Check if it's an MCP tool
        if "." in tool_name:
            server_name, mcp_tool_name = tool_name.split(".", 1)
            if server_name in mcp_manager.connections:
                try:
                    result = await mcp_manager.call_tool(server_name, mcp_tool_name, parameters)
                    return ToolResult(
                        tool_name=tool_name,
                        success=True,
                        result=result
                    )
                except Exception as e:
                    return ToolResult(
                        tool_name=tool_name,
                        success=False,
                        error=str(e)
                    )
        
        # Regular tool
        tool_call = ToolCall(tool_name=tool_name, parameters=parameters)
        return await tool_registry.execute_tool(tool_call)
    
    async def _execute_without_tools(self, task: ToolEnabledTask) -> ToolEnabledResponse:
        """Execute task without tools (fallback)"""
        messages = [
            AIMessage(
                role="system",
                content=f"You are {self.name}, an AI agent. Complete the following task using your knowledge."
            ),
            AIMessage(role="user", content=f"{task.task_description}\n\nContext: {json.dumps(task.context)}")
        ]
        
        response = self.client.chat_completion(messages=messages, model=self.model)
        
        return ToolEnabledResponse(
            final_answer=response.content if response.success else "Task failed",
            tool_executions=[],
            total_tokens=response.tokens_used or 0,
            success=response.success,
            error=response.error if not response.success else None
        )

class ToolEnabledWorkflowManager:
    """Manages tool-enabled workflows with enhanced capabilities"""
    
    def __init__(self):
        self.agents: Dict[str, ToolEnabledAIAgent] = {}
        self.default_tools = [
            "web_search", "file_operations", "calculator", "system_info"
        ]
    
    def create_agent(self, name: str, provider: str = None, model: str = None) -> ToolEnabledAIAgent:
        """Create a new tool-enabled agent"""
        agent = ToolEnabledAIAgent(name, provider, model)
        self.agents[name] = agent
        return agent
    
    async def execute_tool_enabled_workflow(self, workflow_config: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a workflow with tool-enabled agents"""
        workflow_id = workflow_config.get("workflow_id", f"workflow_{int(time.time())}")
        tasks = workflow_config.get("tasks", [])
        
        logger.info(f"Starting tool-enabled workflow: {workflow_id}")
        
        results = []
        
        for i, task_config in enumerate(tasks):
            agent_name = task_config.get("agent_name", "default_agent")
            
            # Create agent if it doesn't exist
            if agent_name not in self.agents:
                self.create_agent(
                    agent_name,
                    task_config.get("provider"),
                    task_config.get("model")
                )
            
            agent = self.agents[agent_name]
            
            # Prepare tool-enabled task
            task = ToolEnabledTask(
                task_description=task_config["task_description"],
                context=task_config.get("context", {}),
                available_tools=task_config.get("tools", self.default_tools),
                max_tool_iterations=task_config.get("max_tool_iterations", 5)
            )
            
            # Execute task
            logger.info(f"Executing task {i+1}/{len(tasks)} with agent {agent_name}")
            result = await agent.execute_task(task)
            
            task_result = {
                "task_number": i + 1,
                "agent_name": agent_name,
                "task_description": task.task_description,
                "success": result.success,
                "final_answer": result.final_answer,
                "tool_executions": [asdict(execution) for execution in result.tool_executions],
                "total_tokens": result.total_tokens,
                "error": result.error
            }
            
            results.append(task_result)
            
            # Stop on failure if configured
            if not result.success and workflow_config.get("stop_on_failure", True):
                logger.warning(f"Workflow stopped due to task failure: {result.error}")
                break
        
        return {
            "workflow_id": workflow_id,
            "success": all(r["success"] for r in results),
            "tasks_completed": len(results),
            "total_tokens": sum(r["total_tokens"] for r in results),
            "total_tool_executions": sum(len(r["tool_executions"]) for r in results),
            "results": results
        }

# Global tool-enabled workflow manager
tool_workflow_manager = ToolEnabledWorkflowManager()
