from celery import Celery
from typing import Dict, Any, List, Optional, Union
import os
from dotenv import load_dotenv
import time
import json
import logging
from ..core.intelligent_planner import IntelligentPlanner
from ..core.state_manager import get_state_manager
from ..integrations.tool_calling import tool_registry
from ..integrations.mcp_integration import mcp_manager
from ..interfaces.hitl import hitl_manager, HITLRequestType

load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class Orchestrator:
    """Main orchestrator for AI agent workflows using Celery with persistent state management"""
    
    def __init__(self, broker_url: str = None, result_backend: str = None, 
                 ai_model: str = None, ai_provider: str = None, enable_hitl: bool = True,
                 enable_persistence: bool = True):
        self.broker_url = broker_url or os.getenv('CELERY_BROKER_URL', 'redis://localhost:6379/0')
        self.result_backend = result_backend or os.getenv('CELERY_RESULT_BACKEND', 'redis://localhost:6379/0')
        self.ai_model = ai_model
        self.ai_provider = ai_provider or os.getenv('AI_PRIMARY_PROVIDER', 'openai')
        self.enable_hitl = enable_hitl
        self.enable_persistence = enable_persistence
        
        # Initialize Celery client
        self.celery_app = Celery('cagent_client')
        self.celery_app.conf.broker_url = self.broker_url
        self.celery_app.conf.result_backend = self.result_backend
        
        self.active_workflows = {}
        
        # Initialize state management
        self.state_manager = get_state_manager() if enable_persistence else None
        self.recovery_manager = None  # Will be initialized later to avoid circular import
        
        # Initialize Intelligent Planner with persistent state support
        self.planner = IntelligentPlanner(
            model=self.ai_model, 
            provider=self.ai_provider, 
            enable_persistence=enable_persistence
        )
        
        # Initialize HITL manager
        self.hitl_manager = hitl_manager if enable_hitl else None
        
        # Initialize recovery manager and perform workflow recovery on startup
        if self.enable_persistence:
            self._initialize_recovery_manager()
            if self.recovery_manager:
                self._recover_workflows_on_startup()
    
    def _initialize_recovery_manager(self):
        """Initialize recovery manager to avoid circular imports"""
        if not self.recovery_manager and self.enable_persistence:
            try:
                from .workflow_recovery import get_recovery_manager
                self.recovery_manager = get_recovery_manager(self.planner)
            except ImportError:
                logger.warning("Failed to import recovery manager")
    
    def _recover_workflows_on_startup(self):
        """Recover workflows that were running before system restart"""
        try:
            import asyncio
            
            # Create event loop for recovery
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            # Run recovery
            recovery_results = loop.run_until_complete(
                self.recovery_manager.recover_all_workflows()
            )
            
            # Log recovery results
            for result in recovery_results:
                if result.status.value == "success":
                    logger.info(f"Successfully recovered workflow {result.workflow_id}")
                    # Add to active workflows tracking
                    self.active_workflows[result.workflow_id] = "recovered"
                else:
                    logger.warning(f"Failed to recover workflow {result.workflow_id}: {result.error_message}")
            
            loop.close()
            
            logger.info(f"Workflow recovery completed. {len(recovery_results)} workflows processed.")
            
        except Exception as e:
            logger.error(f"Workflow recovery failed: {e}")
    
    def create_agent_config(self, name: str, model: str = None, provider: str = None) -> Dict[str, Any]:
        """Create agent configuration with multi-provider support"""
        return {
            "name": name,
            "model": model or self.ai_model,
            "provider": provider or self.ai_provider
        }
    
    def submit_ai_task(self, agent_name: str, task: str, context: Dict[str, Any] = None, 
                      model: str = None, provider: str = None) -> str:
        """Submit an AI task to the worker queue with multi-provider support"""
        agent_config = self.create_agent_config(agent_name, model, provider)
        
        logger.info(f"Submitting AI task to agent '{agent_name}'")
        
        from workers import ai_task
        result = ai_task.apply_async(args=[agent_config, task, context or {}])
        
        task_id = result.id
        logger.info(f"Task submitted with ID: {task_id}")
        
        return task_id
    
    def submit_tool_enabled_task(self, agent_name: str, task_description: str, 
                                context: Dict[str, Any] = None, tools: List[str] = None,
                                model: str = None, provider: str = None, 
                                max_iterations: int = 5) -> str:
        """Submit a tool-enabled AI task to the worker queue"""
        agent_config = self.create_agent_config(agent_name, model, provider)
        
        logger.info(f"Submitting tool-enabled task to agent '{agent_name}' with tools: {tools}")
        
        from workers import tool_enabled_task
        result = tool_enabled_task.apply_async(
            args=[agent_config, task_description, context or {}, tools, max_iterations]
        )
        
        task_id = result.id
        logger.info(f"Tool-enabled task submitted with ID: {task_id}")
        
        return task_id
    
    def submit_mcp_task(self, server_name: str, tool_name: str, arguments: Dict[str, Any]) -> str:
        """Submit an MCP server task"""
        logger.info(f"Submitting MCP task: {server_name}.{tool_name}")
        
        from workers import mcp_server_task
        result = mcp_server_task.apply_async(args=[server_name, tool_name, arguments])
        
        task_id = result.id
        logger.info(f"MCP task submitted with ID: {task_id}")
        
        return task_id
    
    def create_tool_enabled_workflow(self, objective: str, context: Dict[str, Any] = None,
                                   default_tools: List[str] = None) -> str:
        """Create a tool-enabled intelligent workflow"""
        workflow_id = f"tool_workflow_{int(time.time())}_{hash(objective) % 10000}"
        
        logger.info(f"Creating tool-enabled workflow: {workflow_id}")
        
        # Default tools if none specified
        if default_tools is None:
            default_tools = ["web_search", "file_operations", "calculator", "system_info"]
        
        # Create workflow configuration
        workflow_config = {
            "workflow_id": workflow_id,
            "objective": objective,
            "context": context or {},
            "default_tools": default_tools,
            "ai_provider": self.ai_provider,
            "ai_model": self.ai_model
        }
        
        self.active_workflows[workflow_id] = {
            "config": workflow_config,
            "status": "created",
            "created_at": time.time()
        }
        
        return workflow_id
    
    def submit_tool_workflow(self, workflow_config: Dict[str, Any]) -> str:
        """Submit a complete tool-enabled workflow"""
        logger.info(f"Submitting tool-enabled workflow")
        
        # Request human approval if HITL is enabled
        if self.enable_hitl and self.hitl_manager:
            import asyncio
            
            async def request_approval():
                return await self.hitl_manager.request_approval(
                    title="Tool-Enabled Workflow Approval",
                    description=f"Approve execution of tool-enabled workflow with {len(workflow_config.get('tasks', []))} tasks",
                    context={
                        "workflow_id": workflow_config.get("workflow_id"),
                        "tasks": [task.get("agent_name", "Unknown") for task in workflow_config.get("tasks", [])],
                        "tools": list(set([tool for task in workflow_config.get("tasks", []) for tool in task.get("tools", [])]))
                    }
                )
            
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                approval_response = loop.run_until_complete(request_approval())
                loop.close()
                
                if not approval_response.status.value == "approved":
                    logger.warning(f"Workflow rejected by human: {approval_response.feedback}")
                    return None
                    
            except Exception as e:
                logger.error(f"HITL approval failed: {str(e)}")
                # Continue without approval if HITL fails
        
        from workers import tool_workflow_task
        result = tool_workflow_task.apply_async(args=[workflow_config])
        
        task_id = result.id
        logger.info(f"Tool workflow submitted with ID: {task_id}")
        
        return task_id
    
    def submit_data_task(self, operation: str, data: Any, params: Dict[str, Any] = None) -> str:
        """Submit a data processing task to the worker queue"""
        logger.info(f"Submitting data task: {operation}")
        
        from workers import data_task
        result = data_task.apply_async(args=[operation, data, params or {}])
        
        logger.info(f"Data task submitted with ID: {result.id}")
        return result.id
    
    def submit_workflow(self, workflow_config: Dict[str, Any]) -> str:
        """Submit a complex workflow to the orchestration queue"""
        workflow_id = workflow_config.get('id', f'workflow_{int(time.time())}')
        workflow_config['id'] = workflow_id
        
        logger.info(f"Submitting workflow: {workflow_id}")
        
        # Request human approval if HITL is enabled
        if self.enable_hitl and self.hitl_manager:
            import asyncio
            
            async def request_approval():
                return await self.hitl_manager.request_approval(
                    title="Complex Workflow Approval",
                    description=f"Approve execution of complex workflow with {len(workflow_config.get('steps', []))} steps",
                    context={
                        "workflow_id": workflow_id,
                        "workflow_type": workflow_config.get('type', 'unknown'),
                        "steps": [step.get('name', 'Unnamed step') for step in workflow_config.get('steps', [])],
                        "stop_on_failure": workflow_config.get('stop_on_failure', True)
                    }
                )
            
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                approval_response = loop.run_until_complete(request_approval())
                loop.close()
                
                if not approval_response.status.value == "approved":
                    logger.warning(f"Workflow rejected by human: {approval_response.feedback}")
                    return None
                    
            except Exception as e:
                logger.error(f"HITL approval failed: {str(e)}")
                # Continue without approval if HITL fails
        
        from workers import orchestration_task
        result = orchestration_task.apply_async(args=[workflow_config])
        
        self.active_workflows[workflow_id] = result.id
        logger.info(f"Workflow submitted with task ID: {result.id}")
        return result.id
    
    def get_task_result(self, task_id: str, timeout: int = None) -> Dict[str, Any]:
        """Get the result of a task"""
        try:
            result = self.celery_app.AsyncResult(task_id)
            
            if timeout:
                return result.get(timeout=timeout)
            else:
                return result.result if result.ready() else {"status": "pending"}
                
        except Exception as e:
            return {"error": str(e), "status": "failed"}
    
    def wait_for_task(self, task_id: str, timeout: int = 300) -> Dict[str, Any]:
        """Wait for a task to complete and return the result"""
        logger.info(f"Waiting for task {task_id} to complete...")
        
        result = self.celery_app.AsyncResult(task_id)
        start_time = time.time()
        
        while not result.ready() and (time.time() - start_time) < timeout:
            time.sleep(1)
        
        if result.ready():
            logger.info("Task completed!")
            return result.result
        else:
            logger.warning("Task timed out")
            return {"error": "Task timed out", "status": "timeout"}
    
    def get_worker_status(self) -> Dict[str, Any]:
        """Get the status of all workers"""
        from workers import get_worker_stats
        task_id = get_worker_stats.apply_async().id
        return self.wait_for_task(task_id, timeout=30)
    
    def health_check(self) -> bool:
        """Perform a health check on the worker system"""
        try:
            from workers import health_check
            result = health_check.apply_async()
            response = result.get(timeout=10)
            return response.get('status') == 'healthy'
        except Exception as e:
            logger.error(f"Health check failed: {str(e)}")
            return False
    
    def create_simple_workflow(self, tasks: List[Dict[str, Any]], workflow_id: str = None) -> Dict[str, Any]:
        """Create a simple sequential workflow"""
        workflow_id = workflow_id or f'simple_workflow_{int(time.time())}'
        
        workflow_config = {
            "id": workflow_id,
            "type": "sequential",
            "stop_on_failure": True,
            "steps": tasks
        }
        
        return workflow_config
    
    def create_parallel_workflow(self, tasks: List[Dict[str, Any]], workflow_id: str = None) -> Dict[str, Any]:
        """Create a parallel workflow (tasks run simultaneously)"""
        workflow_id = workflow_id or f'parallel_workflow_{int(time.time())}'
        
        # For now, we'll submit tasks individually for parallel execution
        task_ids = []
        
        for task in tasks:
            if task.get('type') == 'ai':
                task_id = self.submit_ai_task(
                    task.get('agent_config', {}).get('name', 'DefaultAgent'),
                    task.get('task', ''),
                    task.get('context', {}),
                    task.get('agent_config', {}).get('model', 'gpt-4')
                )
                task_ids.append(task_id)
            elif task.get('type') == 'data':
                task_id = self.submit_data_task(
                    task.get('operation', ''),
                    task.get('data', {}),
                    task.get('params', {})
                )
                task_ids.append(task_id)
        
        return {
            "workflow_id": workflow_id,
            "type": "parallel",
            "task_ids": task_ids
        }
    
    def monitor_workflow(self, workflow_id: str) -> Dict[str, Any]:
        """Monitor the progress of a workflow"""
        if workflow_id not in self.active_workflows:
            return {"error": f"Workflow {workflow_id} not found"}
        
        task_id = self.active_workflows[workflow_id]
        return self.get_task_result(task_id)
    
    def get_system_status(self) -> Dict[str, Any]:
        """Get system status information including persistence state"""
        health_status = self.health_check()
        
        status = {
            "system_health": health_status,
            "active_workflows": len(self.active_workflows),
            "workflow_ids": list(self.active_workflows.keys()),
            "broker_url": self.broker_url,
            "result_backend": self.result_backend,
            "planner_initialized": self.planner is not None,
            "persistence_enabled": self.enable_persistence
        }
        
        # Add persistence-specific information
        if self.enable_persistence and self.state_manager:
            status["persistence_info"] = self.state_manager.get_storage_info()
            
            if self.recovery_manager:
                status["recovery_info"] = self.recovery_manager.get_recovery_statistics()
        
        return status
    
    def create_intelligent_workflow(self, objective: str, initial_context: Dict[str, Any] = None) -> str:
        """Create a new intelligent multi-step workflow"""
        return self.planner.create_workflow(objective, initial_context)
    
    def run_intelligent_workflow(self, workflow_id: str, max_phases: int = 5) -> Dict[str, Any]:
        """Run an intelligent workflow with dynamic planning"""
        return self.planner.run_intelligent_workflow(workflow_id, self, max_phases)
    
    def get_intelligent_workflow_status(self, workflow_id: str) -> Dict[str, Any]:
        """Get status of an intelligent workflow"""
        return self.planner.get_workflow_status(workflow_id)
    
    def list_intelligent_workflows(self) -> List[Dict[str, Any]]:
        """List all intelligent workflows"""
        workflows = []
        for workflow_id in self.planner.active_workflows:
            status = self.planner.get_workflow_status(workflow_id)
            workflows.append(status)
        return workflows
    
    def get_persistent_workflows(self) -> List[str]:
        """Get list of all workflows stored in persistent storage"""
        if not self.enable_persistence or not self.state_manager:
            return []
        
        return self.state_manager.list_active_workflows()
    
    def get_workflow_recovery_status(self, workflow_id: str) -> Optional[Dict[str, Any]]:
        """Get recovery status for a specific workflow"""
        if not self.enable_persistence or not self.recovery_manager:
            return None
        
        return self.recovery_manager.get_recovery_status(workflow_id)
    
    def cleanup_failed_workflows(self, max_age_hours: int = 24) -> int:
        """Clean up workflows that have failed recovery multiple times"""
        if not self.enable_persistence or not self.recovery_manager:
            return 0
        
        return self.recovery_manager.cleanup_failed_workflows(max_age_hours)
    
    def cleanup_old_states(self, max_age_hours: int = 24) -> int:
        """Clean up old workflow states and checkpoints"""
        if not self.enable_persistence or not self.state_manager:
            return 0
        
        return self.state_manager.cleanup_old_states(max_age_hours)

    async def request_human_input(self, title: str, description: str, 
                                context: Dict[str, Any] = None, 
                                request_type: HITLRequestType = HITLRequestType.INPUT) -> Any:
        """Request human input through HITL interface"""
        if not self.enable_hitl or not self.hitl_manager:
            logger.warning("HITL not enabled, returning None")
            return None
        
        if request_type == HITLRequestType.APPROVAL:
            response = await self.hitl_manager.request_approval(title, description, context)
        elif request_type == HITLRequestType.INPUT:
            response = await self.hitl_manager.request_input(title, description, context)
        elif request_type == HITLRequestType.CHOICE:
            options = context.get('options', []) if context else []
            response = await self.hitl_manager.request_choice(title, description, options, context)
        elif request_type == HITLRequestType.REVIEW:
            content = context.get('content', '') if context else ''
            response = await self.hitl_manager.request_review(title, content, context)
        elif request_type == HITLRequestType.CONFIRMATION:
            response = await self.hitl_manager.request_confirmation(title, description, context)
        elif request_type == HITLRequestType.FEEDBACK:
            response = await self.hitl_manager.request_feedback(title, description, context)
        else:
            logger.error(f"Unknown HITL request type: {request_type}")
            return None
        
        return response.value if response.status.value in ["approved", "completed"] else None

    def get_hitl_status(self) -> Dict[str, Any]:
        """Get HITL system status"""
        if not self.enable_hitl or not self.hitl_manager:
            return {"enabled": False}
        
        return {
            "enabled": True,
            "pending_requests": len(self.hitl_manager.get_pending_requests()),
            "completed_requests": len(self.hitl_manager.get_completed_requests()),
            "interface_available": self.hitl_manager.interface.is_available()
        }

    def stop(self):
        """Clean shutdown of the orchestrator"""
        logger.info("Shutting down orchestrator...")
        # Add any cleanup logic here
