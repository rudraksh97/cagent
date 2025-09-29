"""
Hybrid orchestrator that can use both async execution and Celery based on task requirements.
This allows you to gradually migrate from Celery to async while keeping complex workflows in Celery.
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional, Union
import os
from dotenv import load_dotenv
import time
import json

from .orchestrator import Orchestrator
from .async_orchestrator import get_async_executor
from ..core.intelligent_planner import IntelligentPlanner
from ..core.state_manager import get_state_manager
from ..interfaces.hitl import hitl_manager, HITLRequestType

load_dotenv()

logger = logging.getLogger(__name__)

class TaskExecutionMode:
    """Defines when to use async vs Celery"""
    ASYNC = "async"
    CELERY = "celery"
    AUTO = "auto"  # Automatically choose based on task complexity

class HybridOrchestrator:
    """
    Hybrid orchestrator that intelligently chooses between async and Celery execution
    based on task requirements and complexity.
    """
    
    def __init__(self, broker_url: str = None, result_backend: str = None, 
                 ai_model: str = None, ai_provider: str = None, enable_hitl: bool = True,
                 enable_persistence: bool = True, default_mode: str = TaskExecutionMode.AUTO):
        self.default_mode = default_mode
        self.enable_hitl = enable_hitl
        self.enable_persistence = enable_persistence
        
        # Initialize async executor
        self.async_executor = get_async_executor()
        
        # Initialize Celery orchestrator (lazy loading)
        self._celery_orchestrator = None
        
        # Initialize other components
        self.state_manager = get_state_manager() if enable_persistence else None
        self.planner = IntelligentPlanner(
            model=ai_model, 
            provider=ai_provider, 
            enable_persistence=enable_persistence
        )
        
        # Task complexity thresholds
        self.async_thresholds = {
            "max_tool_iterations": 3,
            "max_context_size": 10000,
            "max_expected_duration": 300,  # 5 minutes
            "requires_persistence": False,
            "requires_distributed": False
        }
    
    @property
    def celery_orchestrator(self) -> Orchestrator:
        """Lazy load Celery orchestrator"""
        if self._celery_orchestrator is None:
            self._celery_orchestrator = Orchestrator(
                enable_hitl=self.enable_hitl,
                enable_persistence=self.enable_persistence
            )
        return self._celery_orchestrator
    
    def _should_use_async(self, task_type: str, context: Dict[str, Any] = None) -> bool:
        """Determine if a task should use async execution"""
        if self.default_mode == TaskExecutionMode.CELERY:
            return False
        elif self.default_mode == TaskExecutionMode.ASYNC:
            return True
        
        # Auto mode - analyze task complexity
        context = context or {}
        
        # Always use Celery for complex workflows
        if task_type in ["orchestration_task", "workflow_task"]:
            return False
        
        # Use async for simple tasks
        if task_type == "mcp_task":
            return True
        
        # For AI tasks, check complexity
        if task_type == "ai_task":
            # Check if task is simple enough for async
            task_description = context.get("task", "")
            if len(task_description) < 1000:  # Short tasks
                return True
        
        # For tool-enabled tasks, check tool complexity
        if task_type == "tool_enabled_task":
            tools = context.get("tools", [])
            max_iterations = context.get("max_iterations", 5)
            
            # Use async for simple tool tasks
            if len(tools) <= 3 and max_iterations <= self.async_thresholds["max_tool_iterations"]:
                return True
        
        # Default to Celery for complex tasks
        return False
    
    async def submit_ai_task(self, agent_name: str, task: str, context: Dict[str, Any] = None, 
                           model: str = None, provider: str = None, 
                           execution_mode: str = None) -> str:
        """Submit an AI task with automatic mode selection"""
        execution_mode = execution_mode or self.default_mode
        
        task_context = {
            "agent_name": agent_name,
            "task": task,
            "context": context,
            "model": model,
            "provider": provider
        }
        
        if execution_mode == TaskExecutionMode.ASYNC or \
           (execution_mode == TaskExecutionMode.AUTO and self._should_use_async("ai_task", task_context)):
            
            logger.info(f"Using async execution for AI task: {agent_name}")
            return await self.async_executor.submit_ai_task(
                agent_name=agent_name,
                task=task,
                context=context,
                model=model,
                provider=provider
            )
        else:
            logger.info(f"Using Celery execution for AI task: {agent_name}")
            return self.celery_orchestrator.submit_ai_task(
                agent_name=agent_name,
                task=task,
                context=context,
                model=model,
                provider=provider
            )
    
    async def submit_tool_enabled_task(self, agent_name: str, task_description: str, 
                                     context: Dict[str, Any] = None, tools: List[str] = None,
                                     model: str = None, provider: str = None, 
                                     max_iterations: int = 5, execution_mode: str = None) -> str:
        """Submit a tool-enabled task with automatic mode selection"""
        execution_mode = execution_mode or self.default_mode
        
        task_context = {
            "agent_name": agent_name,
            "task_description": task_description,
            "context": context,
            "tools": tools,
            "model": model,
            "provider": provider,
            "max_iterations": max_iterations
        }
        
        if execution_mode == TaskExecutionMode.ASYNC or \
           (execution_mode == TaskExecutionMode.AUTO and self._should_use_async("tool_enabled_task", task_context)):
            
            logger.info(f"Using async execution for tool-enabled task: {agent_name}")
            return await self.async_executor.submit_tool_enabled_task(
                agent_name=agent_name,
                task_description=task_description,
                context=context,
                tools=tools,
                model=model,
                provider=provider,
                max_iterations=max_iterations
            )
        else:
            logger.info(f"Using Celery execution for tool-enabled task: {agent_name}")
            return self.celery_orchestrator.submit_tool_enabled_task(
                agent_name=agent_name,
                task_description=task_description,
                context=context,
                tools=tools,
                model=model,
                provider=provider,
                max_iterations=max_iterations
            )
    
    async def submit_mcp_task(self, server_name: str, tool_name: str, arguments: Dict[str, Any],
                            execution_mode: str = None) -> str:
        """Submit an MCP task (prefer async for simple MCP calls)"""
        execution_mode = execution_mode or TaskExecutionMode.ASYNC
        
        if execution_mode in [TaskExecutionMode.ASYNC, TaskExecutionMode.AUTO]:
            logger.info(f"Using async execution for MCP task: {server_name}.{tool_name}")
            return await self.async_executor.submit_mcp_task(
                server_name=server_name,
                tool_name=tool_name,
                arguments=arguments
            )
        else:
            logger.info(f"Using Celery execution for MCP task: {server_name}.{tool_name}")
            return self.celery_orchestrator.submit_mcp_task(
                server_name=server_name,
                tool_name=tool_name,
                arguments=arguments
            )
    
    def submit_orchestration_task(self, workflow_config: Dict[str, Any]) -> str:
        """Submit orchestration task (always use Celery for complex workflows)"""
        logger.info("Using Celery execution for orchestration task")
        return self.celery_orchestrator.submit_orchestration_task(workflow_config)
    
    def submit_workflow_task(self, workflow_config: Dict[str, Any]) -> str:
        """Submit workflow task (always use Celery for complex workflows)"""
        logger.info("Using Celery execution for workflow task")
        return self.celery_orchestrator.submit_workflow_task(workflow_config)
    
    async def get_task_result(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Get task result from either async executor or Celery"""
        # Try async executor first
        result = await self.async_executor.get_task_result(task_id)
        if result is not None:
            return result
        
        # Fall back to Celery
        return self.celery_orchestrator.get_task_result(task_id)
    
    async def wait_for_task(self, task_id: str, timeout: float = 300.0) -> Dict[str, Any]:
        """Wait for task completion from either async executor or Celery"""
        # Try async executor first
        result = await self.async_executor.wait_for_task(task_id, timeout)
        if "error" not in result or "not found" not in result.get("error", ""):
            return result
        
        # Fall back to Celery
        return self.celery_orchestrator.wait_for_task(task_id, timeout)
    
    def get_system_stats(self) -> Dict[str, Any]:
        """Get combined statistics from both executors"""
        async_stats = self.async_executor.get_stats()
        
        return {
            "async_executor": async_stats,
            "celery_orchestrator": {
                "active_workflows": len(self.celery_orchestrator.active_workflows),
                "broker_url": self.celery_orchestrator.broker_url,
                "result_backend": self.celery_orchestrator.result_backend
            },
            "total_active_tasks": async_stats["active_tasks"],
            "execution_mode": self.default_mode
        }
    
    def set_execution_mode(self, mode: str):
        """Change the default execution mode"""
        if mode in [TaskExecutionMode.ASYNC, TaskExecutionMode.CELERY, TaskExecutionMode.AUTO]:
            self.default_mode = mode
            logger.info(f"Changed execution mode to: {mode}")
        else:
            raise ValueError(f"Invalid execution mode: {mode}")
    
    def configure_async_thresholds(self, **thresholds):
        """Configure thresholds for automatic mode selection"""
        for key, value in thresholds.items():
            if key in self.async_thresholds:
                self.async_thresholds[key] = value
                logger.info(f"Updated {key} threshold to: {value}")

# Global hybrid orchestrator instance
_hybrid_orchestrator: Optional[HybridOrchestrator] = None

def get_hybrid_orchestrator(**kwargs) -> HybridOrchestrator:
    """Get the global hybrid orchestrator instance"""
    global _hybrid_orchestrator
    if _hybrid_orchestrator is None:
        _hybrid_orchestrator = HybridOrchestrator(**kwargs)
    return _hybrid_orchestrator

