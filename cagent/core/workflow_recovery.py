"""
Workflow Recovery and Resumption System

This module provides comprehensive workflow recovery capabilities, allowing
workflows to resume from checkpoints after system failures or restarts.
"""

import asyncio
import logging
import time
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass
from enum import Enum

from .state_manager import get_state_manager, WorkflowRecoveryInfo, WorkflowCheckpoint

logger = logging.getLogger(__name__)

class RecoveryStatus(Enum):
    """Recovery attempt status"""
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    IN_PROGRESS = "in_progress"

@dataclass
class RecoveryResult:
    """Result of a workflow recovery attempt"""
    workflow_id: str
    status: RecoveryStatus
    resumed_from_checkpoint: Optional[str]
    error_message: Optional[str] = None
    recovery_time: float = 0.0
    tasks_resumed: int = 0
    tasks_completed: int = 0

class WorkflowRecoveryManager:
    """
    Manages workflow recovery and resumption after system failures
    """
    
    def __init__(self, planner = None):
        self.state_manager = get_state_manager()
        self.planner = planner
        self.recovery_callbacks: List[Callable] = []
        self.max_recovery_attempts = 3
        self.recovery_timeout = 300  # 5 minutes
        
        logger.info("WorkflowRecoveryManager initialized")
    
    def register_recovery_callback(self, callback: Callable[[RecoveryResult], None]):
        """Register a callback to be called after recovery attempts"""
        self.recovery_callbacks.append(callback)
    
    async def recover_all_workflows(self) -> List[RecoveryResult]:
        """Recover all workflows that were running before system restart"""
        logger.info("Starting workflow recovery process")
        
        recovery_workflows = self.state_manager.get_workflows_for_recovery()
        recovery_results = []
        
        for recovery_info in recovery_workflows:
            if recovery_info.status in ["running", "executing", "analyzing"]:
                result = await self.recover_workflow(recovery_info.workflow_id)
                recovery_results.append(result)
            else:
                logger.info(f"Skipping workflow {recovery_info.workflow_id} with status {recovery_info.status}")
        
        # Notify callbacks
        for callback in self.recovery_callbacks:
            for result in recovery_results:
                try:
                    callback(result)
                except Exception as e:
                    logger.error(f"Recovery callback failed: {e}")
        
        logger.info(f"Recovery process completed. {len(recovery_results)} workflows processed")
        return recovery_results
    
    async def recover_workflow(self, workflow_id: str) -> RecoveryResult:
        """Recover a specific workflow"""
        start_time = time.time()
        
        try:
            logger.info(f"Attempting to recover workflow {workflow_id}")
            
            # Load workflow state
            workflow_state_data = self.state_manager.load_workflow_state(workflow_id)
            if not workflow_state_data:
                return RecoveryResult(
                    workflow_id=workflow_id,
                    status=RecoveryStatus.FAILED,
                    resumed_from_checkpoint=None,
                    error_message="Workflow state not found",
                    recovery_time=time.time() - start_time
                )
            
            # Get latest checkpoint
            latest_checkpoint = self.state_manager.get_latest_checkpoint(workflow_id)
            if not latest_checkpoint:
                return RecoveryResult(
                    workflow_id=workflow_id,
                    status=RecoveryStatus.FAILED,
                    resumed_from_checkpoint=None,
                    error_message="No checkpoint found for workflow",
                    recovery_time=time.time() - start_time
                )
            
            # Reconstruct workflow state
            workflow_state = self._reconstruct_workflow_state(workflow_state_data, latest_checkpoint)
            
            # Add to planner's active workflows
            if self.planner:
                self.planner.active_workflows[workflow_id] = workflow_state
            
            # Resume workflow execution
            resumed_tasks = await self._resume_workflow_execution(workflow_state, latest_checkpoint)
            
            # Update recovery info
            self.state_manager.update_recovery_info(
                workflow_id, 
                latest_checkpoint.checkpoint_id, 
                "recovered"
            )
            
            recovery_time = time.time() - start_time
            
            logger.info(f"Successfully recovered workflow {workflow_id} from checkpoint {latest_checkpoint.checkpoint_id}")
            
            return RecoveryResult(
                workflow_id=workflow_id,
                status=RecoveryStatus.SUCCESS,
                resumed_from_checkpoint=latest_checkpoint.checkpoint_id,
                recovery_time=recovery_time,
                tasks_resumed=len(resumed_tasks),
                tasks_completed=0  # Will be updated as tasks complete
            )
            
        except Exception as e:
            logger.error(f"Failed to recover workflow {workflow_id}: {e}")
            
            # Increment recovery attempts
            recovery_info = self.state_manager.recovery_info.get(workflow_id)
            if recovery_info:
                recovery_info.recovery_attempts += 1
                if recovery_info.recovery_attempts >= self.max_recovery_attempts:
                    self.state_manager.update_recovery_info(workflow_id, status="failed")
            
            return RecoveryResult(
                workflow_id=workflow_id,
                status=RecoveryStatus.FAILED,
                resumed_from_checkpoint=None,
                error_message=str(e),
                recovery_time=time.time() - start_time
            )
    
    def _reconstruct_workflow_state(self, state_data: Dict[str, Any], 
                                  checkpoint: WorkflowCheckpoint):
        """Reconstruct WorkflowState from persisted data and checkpoint"""
        try:
            # Extract workflow state from saved data
            workflow_data = state_data.get('state_data', {})
            context = state_data.get('context', {})
            
            # Create WorkflowState object
            workflow_state = WorkflowState(
                workflow_id=workflow_data.get('workflow_id', ''),
                objective=workflow_data.get('objective', ''),
                current_phase=checkpoint.phase_number,
                phases=workflow_data.get('phases', []),
                status=self._parse_workflow_status(workflow_data.get('status', 'PLANNING')),
                context=context,
                created_at=state_data.get('timestamp', time.time())
            )
            
            # Update phase statuses based on checkpoint
            self._update_phase_statuses(workflow_state, checkpoint)
            
            return workflow_state
            
        except Exception as e:
            logger.error(f"Failed to reconstruct workflow state: {e}")
            raise
    
    def _parse_workflow_status(self, status_str: str):
        """Parse workflow status string to enum"""
        try:
            # Import here to avoid circular import
            from .intelligent_planner import WorkflowPhase
            return WorkflowPhase(status_str.upper())
        except ValueError:
            logger.warning(f"Unknown workflow status: {status_str}, defaulting to PLANNING")
            from .intelligent_planner import WorkflowPhase
            return WorkflowPhase.PLANNING
    
    def _update_phase_statuses(self, workflow_state, checkpoint: WorkflowCheckpoint):
        """Update phase statuses based on checkpoint information"""
        # Mark phases before checkpoint as completed
        for i, phase in enumerate(workflow_state.phases):
            if i < checkpoint.phase_number:
                phase.status = "completed"
                phase.completed_at = checkpoint.timestamp
            elif i == checkpoint.phase_number:
                phase.status = "in_progress"
            else:
                phase.status = "pending"
    
    async def _resume_workflow_execution(self, workflow_state, 
                                       checkpoint: WorkflowCheckpoint):
        """Resume workflow execution from checkpoint"""
        try:
            # Get the current phase
            current_phase = workflow_state.phases[checkpoint.phase_number]
            
            # Find tasks to resume
            tasks_to_resume = []
            for i, task in enumerate(current_phase.tasks):
                if i >= checkpoint.task_index:
                    # Reset task state for resumption
                    task.status = "pending"
                    task.result = None
                    task.error = None
                    task.retry_count = 0
                    tasks_to_resume.append(task)
            
            logger.info(f"Resuming {len(tasks_to_resume)} tasks from phase {checkpoint.phase_number}")
            
            # Update workflow status
            from .intelligent_planner import WorkflowPhase
            workflow_state.status = WorkflowPhase.EXECUTING
            
            return tasks_to_resume
            
        except Exception as e:
            logger.error(f"Failed to resume workflow execution: {e}")
            raise
    
    def can_recover_workflow(self, workflow_id: str) -> bool:
        """Check if a workflow can be recovered"""
        try:
            # Check if workflow state exists
            workflow_state = self.state_manager.load_workflow_state(workflow_id)
            if not workflow_state:
                return False
            
            # Check if checkpoint exists
            latest_checkpoint = self.state_manager.get_latest_checkpoint(workflow_id)
            if not latest_checkpoint:
                return False
            
            # Check recovery attempts
            recovery_info = self.state_manager.recovery_info.get(workflow_id)
            if recovery_info and recovery_info.recovery_attempts >= self.max_recovery_attempts:
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Error checking recoverability for workflow {workflow_id}: {e}")
            return False
    
    def get_recovery_status(self, workflow_id: str) -> Optional[Dict[str, Any]]:
        """Get recovery status for a workflow"""
        try:
            recovery_info = self.state_manager.recovery_info.get(workflow_id)
            if not recovery_info:
                return None
            
            latest_checkpoint = self.state_manager.get_latest_checkpoint(workflow_id)
            
            return {
                "workflow_id": workflow_id,
                "status": recovery_info.status,
                "recovery_attempts": recovery_info.recovery_attempts,
                "max_recovery_attempts": recovery_info.max_recovery_attempts,
                "last_checkpoint": recovery_info.last_checkpoint,
                "latest_checkpoint_available": latest_checkpoint.checkpoint_id if latest_checkpoint else None,
                "created_at": recovery_info.created_at,
                "last_updated": recovery_info.last_updated,
                "can_recover": self.can_recover_workflow(workflow_id)
            }
            
        except Exception as e:
            logger.error(f"Failed to get recovery status for workflow {workflow_id}: {e}")
            return None
    
    def cleanup_failed_workflows(self, max_age_hours: int = 24) -> int:
        """Clean up workflows that have failed recovery multiple times"""
        try:
            cleanup_count = 0
            cutoff_time = time.time() - (max_age_hours * 3600)
            
            for workflow_id, recovery_info in self.state_manager.recovery_info.items():
                if (recovery_info.recovery_attempts >= self.max_recovery_attempts and
                    recovery_info.last_updated < cutoff_time):
                    
                    logger.info(f"Cleaning up failed workflow {workflow_id}")
                    
                    # Delete workflow state and checkpoints
                    self.state_manager.delete_workflow_state(workflow_id)
                    
                    # Remove from recovery tracking
                    del self.state_manager.recovery_info[workflow_id]
                    
                    cleanup_count += 1
            
            logger.info(f"Cleaned up {cleanup_count} failed workflows")
            return cleanup_count
            
        except Exception as e:
            logger.error(f"Failed to cleanup failed workflows: {e}")
            return 0
    
    def get_recovery_statistics(self) -> Dict[str, Any]:
        """Get recovery statistics"""
        try:
            total_workflows = len(self.state_manager.recovery_info)
            recoverable_workflows = sum(
                1 for workflow_id in self.state_manager.recovery_info.keys()
                if self.can_recover_workflow(workflow_id)
            )
            failed_workflows = sum(
                1 for recovery_info in self.state_manager.recovery_info.values()
                if recovery_info.recovery_attempts >= self.max_recovery_attempts
            )
            
            return {
                "total_workflows_tracked": total_workflows,
                "recoverable_workflows": recoverable_workflows,
                "failed_workflows": failed_workflows,
                "max_recovery_attempts": self.max_recovery_attempts,
                "recovery_timeout": self.recovery_timeout
            }
            
        except Exception as e:
            logger.error(f"Failed to get recovery statistics: {e}")
            return {}

# Global recovery manager instance
_recovery_manager = None

def get_recovery_manager(planner = None) -> WorkflowRecoveryManager:
    """Get the global recovery manager instance"""
    global _recovery_manager
    if _recovery_manager is None:
        _recovery_manager = WorkflowRecoveryManager(planner)
    return _recovery_manager
