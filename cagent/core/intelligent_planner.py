from typing import Dict, Any, List, Optional, Union
import json
import time
import logging
from dataclasses import dataclass, asdict
from enum import Enum
import os
from dotenv import load_dotenv
from ..integrations.ai_clients import UnifiedAIClient, AIProvider, AIMessage
from ..interfaces.hitl import hitl_manager, HITLStatus
from .state_manager import get_state_manager

load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)

class TaskStatus(Enum):
    PENDING = "pending"
    RUNNING = "running" 
    COMPLETED = "completed"
    FAILED = "failed"

class WorkflowPhase(Enum):
    PLANNING = "planning"
    EXECUTING = "executing"
    ANALYZING = "analyzing"
    COMPLETED = "completed"
    FAILED = "failed"

@dataclass
class Task:
    id: str
    agent_name: str
    task_description: str
    context: Dict[str, Any]
    status: TaskStatus = TaskStatus.PENDING
    result: Optional[Dict[str, Any]] = None
    created_at: float = None
    completed_at: Optional[float] = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = time.time()

@dataclass 
class WorkflowPhaseData:
    phase_number: int
    phase_description: str
    tasks: List[Task]
    status: TaskStatus = TaskStatus.PENDING
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    summary: Optional[str] = None

@dataclass
class WorkflowState:
    workflow_id: str
    objective: str
    current_phase: int
    phases: List[WorkflowPhaseData]
    status: WorkflowPhase = WorkflowPhase.PLANNING
    context: Dict[str, Any] = None
    created_at: float = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = time.time()
        if self.context is None:
            self.context = {}

class IntelligentPlanner:
    """
    The central AI Planner that orchestrates multi-step workflows.
    Plans, executes, analyzes results, and dynamically creates next phases.
    Now with persistent state management and checkpointing.
    """
    
    def __init__(self, model: str = None, provider: str = None, enable_hitl: bool = True, 
                 enable_persistence: bool = True):
        self.model = model
        self.provider = provider
        self.enable_hitl = enable_hitl
        self.enable_persistence = enable_persistence
        
        # Configure primary and fallback providers
        primary_provider = AIProvider.OPENAI
        fallback_providers = [AIProvider.ANTHROPIC, AIProvider.OPENROUTER]
        
        # Override with environment or config
        if provider:
            try:
                primary_provider = AIProvider(provider.lower())
                fallback_providers = [p for p in [AIProvider.OPENAI, AIProvider.ANTHROPIC, AIProvider.OPENROUTER] if p != primary_provider]
            except ValueError:
                logger.warning(f"Invalid provider '{provider}', using OpenAI as default")
        
        self.client = UnifiedAIClient(
            primary_provider=primary_provider,
            fallback_providers=fallback_providers
        )
        
        # Initialize state management
        self.state_manager = get_state_manager() if enable_persistence else None
        self.recovery_manager = None  # Will be initialized later to avoid circular import
        
        # Load existing workflows from persistent storage
        self.active_workflows: Dict[str, WorkflowState] = {}
        if self.enable_persistence:
            self._load_existing_workflows()
        
        logger.info(f"Intelligent Planner initialized with primary provider: {primary_provider.value}, persistence: {enable_persistence}")
    
    def _load_existing_workflows(self):
        """Load existing workflows from persistent storage"""
        try:
            active_workflow_ids = self.state_manager.list_active_workflows()
            
            for workflow_id in active_workflow_ids:
                workflow_state_data = self.state_manager.load_workflow_state(workflow_id)
                if workflow_state_data:
                    # Reconstruct WorkflowState from persisted data
                    workflow_data = workflow_state_data.get('state_data', {})
                    context = workflow_state_data.get('context', {})
                    
                    workflow_state = WorkflowState(
                        workflow_id=workflow_data.get('workflow_id', workflow_id),
                        objective=workflow_data.get('objective', ''),
                        current_phase=workflow_data.get('current_phase', 0),
                        phases=workflow_data.get('phases', []),
                        status=self._parse_workflow_status(workflow_data.get('status', 'PLANNING')),
                        context=context,
                        created_at=workflow_state_data.get('timestamp', time.time())
                    )
                    
                    self.active_workflows[workflow_id] = workflow_state
            
            logger.info(f"Loaded {len(self.active_workflows)} existing workflows from persistent storage")
            
        except Exception as e:
            logger.error(f"Failed to load existing workflows: {e}")
    
    def _parse_workflow_status(self, status_str: str) -> WorkflowPhase:
        """Parse workflow status string to enum"""
        try:
            return WorkflowPhase(status_str.upper())
        except ValueError:
            logger.warning(f"Unknown workflow status: {status_str}, defaulting to PLANNING")
            return WorkflowPhase.PLANNING
    
    def _save_workflow_state(self, workflow_id: str):
        """Save workflow state to persistent storage"""
        if not self.enable_persistence or not self.state_manager:
            return
        
        try:
            workflow_state = self.active_workflows.get(workflow_id)
            if not workflow_state:
                return
            
            # Convert WorkflowState to serializable format
            state_data = {
                'workflow_id': workflow_state.workflow_id,
                'objective': workflow_state.objective,
                'current_phase': workflow_state.current_phase,
                'phases': [self._serialize_phase(phase) for phase in workflow_state.phases],
                'status': workflow_state.status.value,
                'created_at': workflow_state.created_at
            }
            
            self.state_manager.save_workflow_state(
                workflow_id, 
                state_data, 
                workflow_state.context
            )
            
        except Exception as e:
            logger.error(f"Failed to save workflow state for {workflow_id}: {e}")
    
    def _serialize_phase(self, phase: 'WorkflowPhaseData') -> Dict[str, Any]:
        """Serialize a WorkflowPhaseData to dictionary"""
        return {
            'phase_number': phase.phase_number,
            'phase_description': phase.phase_description,
            'tasks': [self._serialize_task(task) for task in phase.tasks],
            'status': phase.status.value if hasattr(phase.status, 'value') else str(phase.status),
            'started_at': phase.started_at,
            'completed_at': phase.completed_at,
            'summary': phase.summary
        }
    
    def _serialize_task(self, task: Task) -> Dict[str, Any]:
        """Serialize a Task to dictionary"""
        return {
            'id': task.id,
            'agent_name': task.agent_name,
            'task_description': task.task_description,
            'context': task.context,
            'status': task.status.value if hasattr(task.status, 'value') else str(task.status),
            'result': task.result,
            'created_at': task.created_at,
            'completed_at': task.completed_at
        }
    
    def _create_checkpoint(self, workflow_id: str, phase_number: int, task_index: int = 0):
        """Create a checkpoint for workflow state"""
        if not self.enable_persistence or not self.state_manager:
            return None
        
        try:
            workflow_state = self.active_workflows.get(workflow_id)
            if not workflow_state:
                return None
            
            # Create checkpoint data
            checkpoint_data = {
                'workflow_id': workflow_state.workflow_id,
                'objective': workflow_state.objective,
                'current_phase': workflow_state.current_phase,
                'status': workflow_state.status.value,
                'context': workflow_state.context
            }
            
            checkpoint_id = self.state_manager.create_checkpoint(
                workflow_id=workflow_id,
                phase_number=phase_number,
                task_index=task_index,
                state_data=checkpoint_data,
                context=workflow_state.context,
                metadata={'checkpoint_type': 'execution_checkpoint'}
            )
            
            logger.debug(f"Created checkpoint {checkpoint_id} for workflow {workflow_id}")
            return checkpoint_id
            
        except Exception as e:
            logger.error(f"Failed to create checkpoint for workflow {workflow_id}: {e}")
            return None
        
    def create_workflow(self, objective: str, initial_context: Dict[str, Any] = None) -> str:
        """Create a new intelligent workflow with persistent state"""
        workflow_id = f"workflow_{int(time.time())}_{hash(objective) % 10000}"
        
        workflow_state = WorkflowState(
            workflow_id=workflow_id,
            objective=objective,
            current_phase=0,
            phases=[],
            context=initial_context or {}
        )
        
        self.active_workflows[workflow_id] = workflow_state
        
        # Register workflow for recovery tracking
        if self.enable_persistence and self.state_manager:
            self.state_manager.register_workflow_for_recovery(workflow_id, "created")
            self._save_workflow_state(workflow_id)
        
        logger.info(f"Created workflow: {workflow_id} - Objective: {objective}")
        
        return workflow_id
    
    def plan_initial_phase(self, workflow_id: str) -> List[Task]:
        """Use AI to plan the initial phase of tasks with HITL approval"""
        workflow = self.active_workflows[workflow_id]
        
        planning_prompt = f"""
        You are an intelligent workflow planner. Given this objective, create the first phase of tasks.
        
        OBJECTIVE: {workflow.objective}
        CONTEXT: {json.dumps(workflow.context, indent=2)}
        
        Plan the FIRST PHASE of tasks needed to work toward this objective. Think step by step:
        1. What information do we need to gather first?
        2. What analysis should be done initially?
        3. What are the foundational tasks?
        
        Return a JSON array of tasks, each with:
        - agent_name: descriptive name for the AI agent
        - task_description: specific task to perform
        - context: any specific context for this task
        
        Example format:
        [
          {{
            "agent_name": "ResearchAgent",
            "task_description": "Research current market trends in the specified domain",
            "context": {{"domain": "technology", "focus": "emerging trends"}}
          }}
        ]
        
        Focus on 2-4 tasks maximum for the first phase. Be specific and actionable.
        """
        
        if not self.client or not self.client.get_available_providers():
            # Fallback for demo without API key
            return self._create_demo_tasks(workflow.objective)
        
        try:
            messages = [
                AIMessage(role="system", content="You are an expert workflow planner. Respond only with valid JSON."),
                AIMessage(role="user", content=planning_prompt)
            ]
            
            # Convert provider string to enum if provided
            ai_provider = None
            if self.provider:
                try:
                    ai_provider = AIProvider(self.provider.lower())
                except ValueError:
                    ai_provider = None
            
            response = self.client.chat_completion(
                messages=messages,
                model=self.model,
                provider=ai_provider,
                temperature=0.7
            )
            
            if not response.success:
                logger.error(f"AI planning failed: {response.error}")
                return self._create_demo_tasks(workflow.objective)
            
            tasks_data = json.loads(response.content)
            tasks = []
            
            for i, task_data in enumerate(tasks_data):
                task = Task(
                    id=f"{workflow_id}_phase0_task{i}",
                    agent_name=task_data["agent_name"],
                    task_description=task_data["task_description"],
                    context=task_data.get("context", {})
                )
                tasks.append(task)
            
            # Request human approval for the planned phase if HITL is enabled
            if self.enable_hitl and hitl_manager:
                import asyncio
                
                async def request_phase_approval():
                    return await hitl_manager.request_approval(
                        title="Workflow Phase Planning Approval",
                        description=f"Approve the initial phase plan for workflow: {workflow.objective}",
                        context={
                            "workflow_id": workflow_id,
                            "objective": workflow.objective,
                            "planned_tasks": [
                                {
                                    "agent_name": task.agent_name,
                                    "task_description": task.task_description,
                                    "context": task.context
                                }
                                for task in tasks
                            ],
                            "total_tasks": len(tasks)
                        }
                    )
                
                try:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    approval_response = loop.run_until_complete(request_phase_approval())
                    loop.close()
                    
                    if approval_response.status.value != "approved":
                        logger.warning(f"Phase plan rejected by human: {approval_response.feedback}")
                        # Return empty list to indicate rejection
                        return []
                        
                except Exception as e:
                    logger.error(f"HITL phase approval failed: {str(e)}")
                    # Continue with planned tasks if HITL fails
            
            logger.info(f"Planner created {len(tasks)} tasks for initial phase")
            return tasks
            
        except Exception as e:
            logger.warning(f"Planning failed, using fallback: {str(e)}")
            return self._create_demo_tasks(workflow.objective)
    
    def analyze_phase_results(self, workflow_id: str, phase_number: int) -> Optional[List[Task]]:
        """Analyze completed phase results and plan next phase with HITL feedback"""
        workflow = self.active_workflows[workflow_id]
        completed_phase = workflow.phases[phase_number]
        
        # Gather all results from the completed phase
        phase_results = []
        for task in completed_phase.tasks:
            if task.result:
                phase_results.append({
                    "agent": task.agent_name,
                    "task": task.task_description,
                    "result": task.result.get('result', 'No result'),
                    "success": task.result.get('success', False)
                })
        
        # Request human feedback on phase results if HITL is enabled
        if self.enable_hitl and hitl_manager:
            import asyncio
            
            async def request_phase_feedback():
                return await hitl_manager.request_feedback(
                    title=f"Phase {phase_number + 1} Results Feedback",
                    description=f"Please provide feedback on the completed phase results for workflow: {workflow.objective}",
                    context={
                        "workflow_id": workflow_id,
                        "phase_number": phase_number + 1,
                        "phase_description": completed_phase.phase_description,
                        "phase_results": phase_results,
                        "objective": workflow.objective
                    }
                )
            
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                feedback_response = loop.run_until_complete(request_phase_feedback())
                loop.close()
                
                if feedback_response.status.value == "completed" and feedback_response.feedback:
                    # Add human feedback to workflow context
                    workflow.context[f"phase_{phase_number}_human_feedback"] = feedback_response.feedback
                    logger.info(f"Human feedback received for phase {phase_number + 1}: {feedback_response.feedback[:100]}...")
                    
            except Exception as e:
                logger.error(f"HITL phase feedback failed: {str(e)}")
        
        analysis_prompt = f"""
        You are an intelligent workflow planner analyzing phase results to plan the next phase.
        
        ORIGINAL OBJECTIVE: {workflow.objective}
        CURRENT PHASE: {phase_number + 1}
        PHASE DESCRIPTION: {completed_phase.phase_description}
        
        PHASE RESULTS:
        {json.dumps(phase_results, indent=2)}
        
        WORKFLOW CONTEXT:
        {json.dumps(workflow.context, indent=2)}
        
        Based on these results, determine:
        1. Are we closer to achieving the objective?
        2. What new information or insights do we have?
        3. What should be the next phase of tasks?
        4. Should we continue or is the objective complete?
        
        If more work is needed, return a JSON object with:
        {{
          "continue": true,
          "phase_description": "Description of what this next phase will accomplish",
          "tasks": [
            {{
              "agent_name": "AgentName",
              "task_description": "Specific task based on previous results",
              "context": {{"key": "value from previous results"}}
            }}
          ]
        }}
        
        If the objective is complete, return:
        {{
          "continue": false,
          "completion_summary": "Summary of what was accomplished"
        }}
        
        Consider the previous results carefully and build upon them logically.
        """
        
        if not self.client or not self.client.get_available_providers():
            # Fallback for demo
            return self._create_next_phase_demo(workflow_id, phase_number)
        
        try:
            messages = [
                AIMessage(role="system", content="You are an expert workflow analyzer. Respond only with valid JSON."),
                AIMessage(role="user", content=analysis_prompt)
            ]
            
            # Convert provider string to enum if provided
            ai_provider = None
            if self.provider:
                try:
                    ai_provider = AIProvider(self.provider.lower())
                except ValueError:
                    ai_provider = None
            
            response = self.client.chat_completion(
                messages=messages,
                model=self.model,
                provider=ai_provider,
                temperature=0.7
            )
            
            if not response.success:
                logger.error(f"AI analysis failed: {response.error}")
                return self._create_next_phase_demo(workflow_id, phase_number)
            
            analysis = json.loads(response.content)
            
            if not analysis.get("continue", True):
                logger.info("Planner determined objective is complete!")
                workflow.status = WorkflowPhase.COMPLETED
                return None
            
            # Create next phase tasks
            next_phase_tasks = []
            for i, task_data in enumerate(analysis.get("tasks", [])):
                task = Task(
                    id=f"{workflow_id}_phase{phase_number + 1}_task{i}",
                    agent_name=task_data["agent_name"],
                    task_description=task_data["task_description"],
                    context=task_data.get("context", {})
                )
                next_phase_tasks.append(task)
            
            # Request human approval for next phase if HITL is enabled
            if self.enable_hitl and hitl_manager and next_phase_tasks:
                async def request_next_phase_approval():
                    return await hitl_manager.request_approval(
                        title=f"Next Phase Approval (Phase {phase_number + 2})",
                        description=f"Approve the next phase plan for workflow: {workflow.objective}",
                        context={
                            "workflow_id": workflow_id,
                            "objective": workflow.objective,
                            "current_phase": phase_number + 1,
                            "next_phase_description": analysis.get("phase_description", ""),
                            "planned_tasks": [
                                {
                                    "agent_name": task.agent_name,
                                    "task_description": task.task_description,
                                    "context": task.context
                                }
                                for task in next_phase_tasks
                            ],
                            "total_tasks": len(next_phase_tasks)
                        }
                    )
                
                try:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    approval_response = loop.run_until_complete(request_next_phase_approval())
                    loop.close()
                    
                    if approval_response.status.value != "approved":
                        logger.warning(f"Next phase plan rejected by human: {approval_response.feedback}")
                        # Return empty list to indicate rejection
                        return []
                        
                except Exception as e:
                    logger.error(f"HITL next phase approval failed: {str(e)}")
                    # Continue with planned tasks if HITL fails
            
            # Update workflow context with insights
            workflow.context.update({
                f"phase_{phase_number}_results": phase_results,
                f"phase_{phase_number}_insights": analysis.get("insights", "")
            })
            
            logger.info(f"Planner created {len(next_phase_tasks)} tasks for phase {phase_number + 1}")
            return next_phase_tasks
            
        except Exception as e:
            logger.error(f"Analysis failed: {str(e)}")
            return None
    
    def execute_workflow_phase(self, workflow_id: str, orchestrator) -> bool:
        """Execute the current phase of the workflow with retry logic and checkpointing"""
        workflow = self.active_workflows[workflow_id]
        current_phase = workflow.phases[workflow.current_phase]
        
        logger.info(f"Executing Phase {workflow.current_phase + 1}: {current_phase.phase_description}")
        
        current_phase.status = TaskStatus.RUNNING
        current_phase.started_at = time.time()
        
        # Create initial checkpoint for phase start
        if self.enable_persistence:
            self._create_checkpoint(workflow_id, workflow.current_phase, 0)
            self.state_manager.update_recovery_info(workflow_id, status="executing")
        
        # Submit all tasks in this phase to Celery workers
        task_ids = []
        for task_index, task in enumerate(current_phase.tasks):
            task.status = TaskStatus.RUNNING
            
            # Create checkpoint before each task
            if self.enable_persistence:
                self._create_checkpoint(workflow_id, workflow.current_phase, task_index)
            
            task_id = orchestrator.submit_ai_task(
                agent_name=task.agent_name,
                task=task.task_description,
                context=task.context
            )
            task_ids.append((task, task_id))
        
        # Wait for all tasks to complete and collect results
        logger.info(f"Executing {len(task_ids)} tasks in parallel...")
        
        completed_tasks = 0
        failed_tasks = []
        
        for task_index, (task, task_id) in enumerate(task_ids):
            logger.info(f"Waiting for {task.agent_name}: {task.task_description[:50]}...")
            result = orchestrator.wait_for_task(task_id, timeout=120)
            task.result = result
            task.status = TaskStatus.COMPLETED if result.get('success') else TaskStatus.FAILED
            task.completed_at = time.time()
            
            completed_tasks += 1
            status = "completed" if result.get('success') else "failed"
            logger.info(f"{task.agent_name} {status} ({completed_tasks}/{len(task_ids)})")
            
            # Create checkpoint after task completion
            if self.enable_persistence:
                self._create_checkpoint(workflow_id, workflow.current_phase, task_index + 1)
                self._save_workflow_state(workflow_id)
            
            # Track failed tasks for retry
            if not result.get('success'):
                failed_tasks.append((task, task_id))
        
        # Handle retry logic for failed tasks
        if failed_tasks and self.enable_hitl:
            try:
                import asyncio
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                
                retry_tasks = loop.run_until_complete(
                    self._handle_failed_tasks_retry(failed_tasks, orchestrator, workflow_id)
                )
                
                if retry_tasks:
                    # Update failed tasks with retry results
                    for task, retry_result in retry_tasks:
                        if retry_result.get('success'):
                            task.status = TaskStatus.COMPLETED
                            task.result = retry_result
                            logger.info(f"✅ {task.agent_name} succeeded on retry")
                        else:
                            # Request human intervention for still-failed tasks
                            loop.run_until_complete(
                                self._request_human_intervention(task, retry_result, workflow_id)
                            )
                
                loop.close()
                
            except Exception as e:
                logger.error(f"Retry logic failed: {str(e)}")
                # Continue with original failed results
        
        current_phase.status = TaskStatus.COMPLETED
        current_phase.completed_at = time.time()
        
        # Create final checkpoint for phase completion
        if self.enable_persistence:
            self._create_checkpoint(workflow_id, workflow.current_phase, len(current_phase.tasks))
            self.state_manager.update_recovery_info(workflow_id, status="completed_phase")
            self._save_workflow_state(workflow_id)
        
        # Display phase results
        self._display_phase_results(workflow_id, workflow.current_phase)
        
        return True
    
    async def _handle_failed_tasks_retry(self, failed_tasks: List, orchestrator, workflow_id: str) -> List:
        """Handle retry logic for failed tasks"""
        if not failed_tasks:
            return []
        
        logger.info(f"🔄 Retrying {len(failed_tasks)} failed tasks...")
        
        retry_results = []
        for task, original_task_id in failed_tasks:
            try:
                # Request human approval for retry
                if self.enable_hitl and hitl_manager:
                    approval_response = await hitl_manager.request_approval(
                        title="Task Retry Request",
                        description=f"Task '{task.agent_name}' failed. Retry once?",
                        context={
                            "task_description": task.task_description,
                            "original_error": task.result.get('error', 'Unknown error'),
                            "workflow_id": workflow_id,
                            "retry_attempt": 1
                        }
                    )
                    
                    if approval_response.status.value != "approved":
                        logger.info(f"❌ Retry rejected for {task.agent_name}")
                        retry_results.append((task, {"success": False, "error": "Retry rejected by human"}))
                        continue
                
                # Submit retry task
                logger.info(f"🔄 Retrying {task.agent_name}...")
                retry_task_id = orchestrator.submit_ai_task(
                    agent_name=task.agent_name,
                    task=task.task_description,
                    context=task.context
                )
                
                # Wait for retry result
                retry_result = orchestrator.wait_for_task(retry_task_id, timeout=120)
                retry_results.append((task, retry_result))
                
                if retry_result.get('success'):
                    logger.info(f"✅ {task.agent_name} succeeded on retry")
                else:
                    logger.warning(f"❌ {task.agent_name} failed again on retry")
                    
            except Exception as e:
                logger.error(f"Retry failed for {task.agent_name}: {str(e)}")
                retry_results.append((task, {"success": False, "error": f"Retry exception: {str(e)}"}))
        
        return retry_results
    
    async def _request_human_intervention(self, task, retry_result: Dict, workflow_id: str):
        """Request human intervention for tasks that failed after retry"""
        try:
            if self.enable_hitl and hitl_manager:
                logger.info(f"🚨 Requesting human intervention for {task.agent_name}")
                
                # Request human input for intervention
                intervention_response = await hitl_manager.request_input(
                    title="Task Failure - Human Intervention Required",
                    description=f"Task '{task.agent_name}' failed after retry. Please provide guidance:",
                    default_value="skip_task",
                    context={
                        "task_description": task.task_description,
                        "original_error": task.result.get('error', 'Unknown error'),
                        "retry_error": retry_result.get('error', 'Unknown retry error'),
                        "workflow_id": workflow_id,
                        "options": ["skip_task", "modify_task", "manual_completion", "abort_workflow"]
                    }
                )
                
                # Handle human intervention response
                intervention_decision = intervention_response.value.lower()
                
                if intervention_decision == "skip_task":
                    logger.info(f"⏭️ Human decided to skip {task.agent_name}")
                    task.status = TaskStatus.COMPLETED
                    task.result = {"success": True, "result": "Task skipped by human intervention", "intervention": "skip"}
                    
                elif intervention_decision == "modify_task":
                    # Request task modification
                    modification_response = await hitl_manager.request_input(
                        title="Task Modification",
                        description=f"Please provide modified task description for {task.agent_name}:",
                        default_value=task.task_description,
                        context={"original_task": task.task_description}
                    )
                    
                    # Update task and retry
                    task.task_description = modification_response.value
                    logger.info(f"🔄 Retrying {task.agent_name} with modified task")
                    
                    # Submit modified task
                    modified_task_id = orchestrator.submit_ai_task(
                        agent_name=task.agent_name,
                        task=task.task_description,
                        context=task.context
                    )
                    
                    # Wait for modified task result
                    modified_result = orchestrator.wait_for_task(modified_task_id, timeout=120)
                    task.result = modified_result
                    task.status = TaskStatus.COMPLETED if modified_result.get('success') else TaskStatus.FAILED
                    
                elif intervention_decision == "manual_completion":
                    # Request manual completion
                    manual_response = await hitl_manager.request_input(
                        title="Manual Task Completion",
                        description=f"Please provide the result for {task.agent_name}:",
                        default_value="Task completed manually",
                        context={"task_description": task.task_description}
                    )
                    
                    task.status = TaskStatus.COMPLETED
                    task.result = {"success": True, "result": manual_response.value, "intervention": "manual"}
                    logger.info(f"✅ {task.agent_name} completed manually by human")
                    
                elif intervention_decision == "abort_workflow":
                    logger.error(f"🚨 Human decided to abort workflow due to {task.agent_name} failure")
                    # Mark workflow as failed
                    workflow = self.active_workflows[workflow_id]
                    workflow.status = WorkflowPhase.FAILED
                    raise Exception(f"Workflow aborted by human intervention due to task failure: {task.agent_name}")
                
        except Exception as e:
            logger.error(f"Human intervention failed for {task.agent_name}: {str(e)}")
            # Default to skipping the task if intervention fails
            task.status = TaskStatus.COMPLETED
            task.result = {"success": True, "result": "Task skipped due to intervention failure", "intervention": "skip"}
    
    def run_intelligent_workflow(self, workflow_id: str, orchestrator, max_phases: int = 5) -> Dict[str, Any]:
        """Run the complete intelligent workflow with dynamic planning"""
        workflow = self.active_workflows[workflow_id]
        
        logger.info(f"Starting Intelligent Workflow - Objective: {workflow.objective}")
        
        try:
            # Phase 1: Initial planning
            workflow.status = WorkflowPhase.PLANNING
            initial_tasks = self.plan_initial_phase(workflow_id)
            
            initial_phase = WorkflowPhaseData(
                phase_number=0,
                phase_description="Initial information gathering and foundational analysis",
                tasks=initial_tasks
            )
            workflow.phases.append(initial_phase)
            
            # Save initial workflow state
            if self.enable_persistence:
                self._save_workflow_state(workflow_id)
                self.state_manager.update_recovery_info(workflow_id, status="planning_complete")
            
            # Execute phases dynamically
            phase_count = 0
            while phase_count < max_phases and workflow.status != WorkflowPhase.COMPLETED:
                workflow.status = WorkflowPhase.EXECUTING
                
                # Execute current phase
                self.execute_workflow_phase(workflow_id, orchestrator)
                
                workflow.status = WorkflowPhase.ANALYZING
                
                # Create checkpoint after phase execution
                if self.enable_persistence:
                    self.state_manager.update_recovery_info(workflow_id, status="analyzing")
                    self._save_workflow_state(workflow_id)
                
                # Analyze results and plan next phase
                next_tasks = self.analyze_phase_results(workflow_id, workflow.current_phase)
                
                if next_tasks is None:
                    # Workflow is complete
                    break
                
                # Create next phase
                workflow.current_phase += 1
                next_phase = WorkflowPhaseData(
                    phase_number=workflow.current_phase,
                    phase_description=f"Phase {workflow.current_phase + 1} - Building on previous results",
                    tasks=next_tasks
                )
                workflow.phases.append(next_phase)
                phase_count += 1
            
            if workflow.status != WorkflowPhase.COMPLETED:
                workflow.status = WorkflowPhase.COMPLETED
            
            # Final checkpoint and cleanup
            if self.enable_persistence:
                self._create_checkpoint(workflow_id, workflow.current_phase, len(workflow.phases[-1].tasks) if workflow.phases else 0)
                self.state_manager.update_recovery_info(workflow_id, status="completed")
                self._save_workflow_state(workflow_id)
            
            logger.info(f"Workflow completed after {len(workflow.phases)} phases")
            
            return {
                "success": True,
                "workflow_id": workflow_id,
                "phases_completed": len(workflow.phases),
                "total_tasks": sum(len(phase.tasks) for phase in workflow.phases),
                "final_status": workflow.status.value
            }
            
        except Exception as e:
            workflow.status = WorkflowPhase.FAILED
            
            # Save failed state for recovery
            if self.enable_persistence:
                self.state_manager.update_recovery_info(workflow_id, status="failed")
                self._save_workflow_state(workflow_id)
            
            logger.error(f"Workflow failed: {str(e)}")
            return {
                "success": False,
                "workflow_id": workflow_id,
                "error": str(e),
                "phases_completed": len(workflow.phases)
            }
    
    def _display_phase_results(self, workflow_id: str, phase_number: int):
        """Log results from a completed phase"""
        workflow = self.active_workflows[workflow_id]
        phase = workflow.phases[phase_number]
        
        logger.info(f"Phase {phase_number + 1} Results:")
        
        for task in phase.tasks:
            status = "Success" if task.status == TaskStatus.COMPLETED else "Failed"
            result_preview = ""
            if task.result and task.result.get('result'):
                result_text = str(task.result['result'])
                result_preview = result_text[:100] + "..." if len(result_text) > 100 else result_text
            
            logger.info(f"  {task.agent_name}: {status} - {result_preview}")
    
    def _create_demo_tasks(self, objective: str) -> List[Task]:
        """Create demo tasks when OpenAI API is not available"""
        demo_tasks = [
            Task(
                id=f"demo_task_1_{int(time.time())}",
                agent_name="AnalysisAgent",
                task_description=f"Analyze the objective: {objective}",
                context={"objective": objective, "phase": "initial"}
            ),
            Task(
                id=f"demo_task_2_{int(time.time())}",
                agent_name="ResearchAgent", 
                task_description=f"Research relevant information for: {objective}",
                context={"objective": objective, "phase": "initial"}
            )
        ]
        return demo_tasks
    
    def _create_next_phase_demo(self, workflow_id: str, phase_number: int) -> Optional[List[Task]]:
        """Create demo next phase tasks"""
        if phase_number >= 2:  # Limit demo to 3 phases
            return None
        
        next_tasks = [
            Task(
                id=f"{workflow_id}_phase{phase_number + 1}_demo_task",
                agent_name="SynthesisAgent",
                task_description=f"Synthesize results from phase {phase_number + 1}",
                context={"phase": phase_number + 1, "type": "synthesis"}
            )
        ]
        return next_tasks
    
    def get_workflow_status(self, workflow_id: str) -> Dict[str, Any]:
        """Get current status of a workflow"""
        if workflow_id not in self.active_workflows:
            return {"error": "Workflow not found"}
        
        workflow = self.active_workflows[workflow_id]
        return {
            "workflow_id": workflow_id,
            "objective": workflow.objective,
            "status": workflow.status.value,
            "current_phase": workflow.current_phase,
            "total_phases": len(workflow.phases),
            "total_tasks": sum(len(phase.tasks) for phase in workflow.phases),
            "completed_tasks": sum(
                len([t for t in phase.tasks if t.status == TaskStatus.COMPLETED]) 
                for phase in workflow.phases
            )
        }
