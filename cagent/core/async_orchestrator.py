"""
Async-based task orchestrator as an alternative to Celery for simple tasks.
This provides lightweight async task execution without the complexity of Celery.
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional, Union, Callable, Awaitable
from dataclasses import dataclass
from enum import Enum
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
import json

from ..agents.tool_enabled_agent import ToolEnabledAIAgent, ToolEnabledTask, ToolEnabledResponse
from ..integrations.ai_clients import get_ai_client
from ..integrations.tool_calling import tool_registry
from ..integrations.mcp_integration import mcp_manager
from ..interfaces.hitl import hitl_manager

logger = logging.getLogger(__name__)

class TaskStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

@dataclass
class AsyncTask:
    """Represents an async task"""
    id: str
    task_type: str
    status: TaskStatus
    created_at: float
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    result: Any = None
    error: Optional[str] = None
    context: Dict[str, Any] = None

class AsyncTaskExecutor:
    """Lightweight async task executor"""
    
    def __init__(self, max_concurrent_tasks: int = 10):
        self.max_concurrent_tasks = max_concurrent_tasks
        self.active_tasks: Dict[str, AsyncTask] = {}
        self.completed_tasks: Dict[str, AsyncTask] = {}
        self.semaphore = asyncio.Semaphore(max_concurrent_tasks)
        self.executor = ThreadPoolExecutor(max_workers=4)
        
    async def submit_ai_task(self, agent_name: str, task: str, context: Dict[str, Any] = None,
                           model: str = None, provider: str = None) -> str:
        """Submit an AI task for async execution"""
        task_id = str(uuid.uuid4())
        async_task = AsyncTask(
            id=task_id,
            task_type="ai_task",
            status=TaskStatus.PENDING,
            created_at=time.time(),
            context={
                "agent_name": agent_name,
                "task": task,
                "context": context or {},
                "model": model,
                "provider": provider
            }
        )
        
        self.active_tasks[task_id] = async_task
        
        # Schedule the task for execution
        asyncio.create_task(self._execute_ai_task(async_task))
        
        logger.info(f"Submitted async AI task {task_id} for agent '{agent_name}'")
        return task_id
    
    async def submit_tool_enabled_task(self, agent_name: str, task_description: str,
                                     context: Dict[str, Any] = None, tools: List[str] = None,
                                     model: str = None, provider: str = None,
                                     max_iterations: int = 5) -> str:
        """Submit a tool-enabled task for async execution"""
        task_id = str(uuid.uuid4())
        async_task = AsyncTask(
            id=task_id,
            task_type="tool_enabled_task",
            status=TaskStatus.PENDING,
            created_at=time.time(),
            context={
                "agent_name": agent_name,
                "task_description": task_description,
                "context": context or {},
                "tools": tools,
                "model": model,
                "provider": provider,
                "max_iterations": max_iterations
            }
        )
        
        self.active_tasks[task_id] = async_task
        
        # Schedule the task for execution
        asyncio.create_task(self._execute_tool_enabled_task(async_task))
        
        logger.info(f"Submitted async tool-enabled task {task_id} for agent '{agent_name}'")
        return task_id
    
    async def submit_mcp_task(self, server_name: str, tool_name: str, arguments: Dict[str, Any]) -> str:
        """Submit an MCP task for async execution"""
        task_id = str(uuid.uuid4())
        async_task = AsyncTask(
            id=task_id,
            task_type="mcp_task",
            status=TaskStatus.PENDING,
            created_at=time.time(),
            context={
                "server_name": server_name,
                "tool_name": tool_name,
                "arguments": arguments
            }
        )
        
        self.active_tasks[task_id] = async_task
        
        # Schedule the task for execution
        asyncio.create_task(self._execute_mcp_task(async_task))
        
        logger.info(f"Submitted async MCP task {task_id} for server '{server_name}'")
        return task_id
    
    async def get_task_result(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Get the result of a completed task"""
        if task_id in self.completed_tasks:
            task = self.completed_tasks[task_id]
            return {
                "id": task.id,
                "status": task.status.value,
                "result": task.result,
                "error": task.error,
                "created_at": task.created_at,
                "completed_at": task.completed_at,
                "duration": task.completed_at - task.created_at if task.completed_at else None
            }
        elif task_id in self.active_tasks:
            task = self.active_tasks[task_id]
            return {
                "id": task.id,
                "status": task.status.value,
                "result": None,
                "error": None,
                "created_at": task.created_at,
                "completed_at": None,
                "duration": None
            }
        return None
    
    async def wait_for_task(self, task_id: str, timeout: float = 300.0) -> Dict[str, Any]:
        """Wait for a task to complete with timeout"""
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            if task_id in self.completed_tasks:
                return await self.get_task_result(task_id)
            elif task_id not in self.active_tasks:
                return {"error": f"Task {task_id} not found"}
            
            await asyncio.sleep(0.1)
        
        return {"error": f"Task {task_id} timed out after {timeout} seconds"}
    
    async def _execute_ai_task(self, task: AsyncTask):
        """Execute an AI task"""
        async with self.semaphore:
            try:
                task.status = TaskStatus.RUNNING
                task.started_at = time.time()
                
                context = task.context
                agent_name = context["agent_name"]
                task_description = context["task"]
                task_context = context["context"]
                model = context.get("model")
                provider = context.get("provider")
                
                # Get AI client
                ai_client = get_ai_client(provider or "openai")
                
                # Execute the task
                messages = [
                    {"role": "system", "content": f"You are {agent_name}, an AI assistant."},
                    {"role": "user", "content": task_description}
                ]
                
                if task_context:
                    messages[0]["content"] += f"\n\nContext: {json.dumps(task_context, indent=2)}"
                
                response = await ai_client.create_completion(
                    messages=messages,
                    model=model,
                    max_tokens=2000
                )
                
                task.result = response.choices[0].message.content
                task.status = TaskStatus.COMPLETED
                task.completed_at = time.time()
                
                # Move to completed tasks
                self.completed_tasks[task.id] = task
                del self.active_tasks[task.id]
                
                logger.info(f"AI task {task.id} completed successfully")
                
            except Exception as e:
                task.error = str(e)
                task.status = TaskStatus.FAILED
                task.completed_at = time.time()
                
                # Move to completed tasks
                self.completed_tasks[task.id] = task
                del self.active_tasks[task.id]
                
                logger.error(f"AI task {task.id} failed: {str(e)}")
    
    async def _execute_tool_enabled_task(self, task: AsyncTask):
        """Execute a tool-enabled task"""
        async with self.semaphore:
            try:
                task.status = TaskStatus.RUNNING
                task.started_at = time.time()
                
                context = task.context
                agent_name = context["agent_name"]
                task_description = context["task_description"]
                task_context = context["context"]
                tools = context.get("tools", [])
                model = context.get("model")
                provider = context.get("provider")
                max_iterations = context.get("max_iterations", 5)
                
                # Create tool-enabled agent
                agent = ToolEnabledAIAgent(
                    name=agent_name,
                    provider=provider,
                    model=model
                )
                
                # Create tool-enabled task
                tool_task = ToolEnabledTask(
                    task_description=task_description,
                    context=task_context,
                    available_tools=tools,
                    max_tool_iterations=max_iterations
                )
                
                # Execute the task
                result = await agent.execute_task(tool_task)
                
                task.result = {
                    "success": result.success,
                    "final_answer": result.final_answer,
                    "tool_executions": [execution.__dict__ for execution in result.tool_executions],
                    "total_tokens": result.total_tokens,
                    "error": result.error
                }
                task.status = TaskStatus.COMPLETED
                task.completed_at = time.time()
                
                # Move to completed tasks
                self.completed_tasks[task.id] = task
                del self.active_tasks[task.id]
                
                logger.info(f"Tool-enabled task {task.id} completed successfully")
                
            except Exception as e:
                task.error = str(e)
                task.status = TaskStatus.FAILED
                task.completed_at = time.time()
                
                # Move to completed tasks
                self.completed_tasks[task.id] = task
                del self.active_tasks[task.id]
                
                logger.error(f"Tool-enabled task {task.id} failed: {str(e)}")
    
    async def _execute_mcp_task(self, task: AsyncTask):
        """Execute an MCP task"""
        async with self.semaphore:
            try:
                task.status = TaskStatus.RUNNING
                task.started_at = time.time()
                
                context = task.context
                server_name = context["server_name"]
                tool_name = context["tool_name"]
                arguments = context["arguments"]
                
                # Execute MCP tool call
                result = await mcp_manager.call_tool(server_name, tool_name, arguments)
                
                task.result = result
                task.status = TaskStatus.COMPLETED
                task.completed_at = time.time()
                
                # Move to completed tasks
                self.completed_tasks[task.id] = task
                del self.active_tasks[task.id]
                
                logger.info(f"MCP task {task.id} completed successfully")
                
            except Exception as e:
                task.error = str(e)
                task.status = TaskStatus.FAILED
                task.completed_at = time.time()
                
                # Move to completed tasks
                self.completed_tasks[task.id] = task
                del self.active_tasks[task.id]
                
                logger.error(f"MCP task {task.id} failed: {str(e)}")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get executor statistics"""
        return {
            "active_tasks": len(self.active_tasks),
            "completed_tasks": len(self.completed_tasks),
            "max_concurrent_tasks": self.max_concurrent_tasks,
            "available_slots": self.semaphore._value
        }

# Global async executor instance
_async_executor: Optional[AsyncTaskExecutor] = None

def get_async_executor() -> AsyncTaskExecutor:
    """Get the global async executor instance"""
    global _async_executor
    if _async_executor is None:
        _async_executor = AsyncTaskExecutor()
    return _async_executor

