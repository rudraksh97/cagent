"""
Workflow State Management and Persistence Layer

This module provides comprehensive state management for workflows, including
persistence, recovery, and checkpointing capabilities.
"""

import json
import logging
import time
import pickle
from typing import Dict, Any, List, Optional, Union
from dataclasses import dataclass, asdict
from enum import Enum
from pathlib import Path
import redis
from datetime import datetime, timedelta

from ..config.app_config import get_app_config

logger = logging.getLogger(__name__)

class StateStorageType(Enum):
    """Storage backend types for workflow state"""
    REDIS = "redis"
    DATABASE = "database"
    FILE = "file"
    MEMORY = "memory"

@dataclass
class WorkflowCheckpoint:
    """Represents a checkpoint in workflow execution"""
    checkpoint_id: str
    workflow_id: str
    phase_number: int
    task_index: int
    timestamp: float
    state_data: Dict[str, Any]
    context: Dict[str, Any]
    metadata: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}

@dataclass
class WorkflowRecoveryInfo:
    """Information for workflow recovery after system restart"""
    workflow_id: str
    last_checkpoint: Optional[str]
    status: str
    created_at: float
    last_updated: float
    recovery_attempts: int = 0
    max_recovery_attempts: int = 3

class StateManager:
    """
    Centralized state management for workflows with persistence and recovery
    """
    
    def __init__(self, storage_type: StateStorageType = None, config: Dict[str, Any] = None):
        self.config = get_app_config()
        self.storage_type = storage_type or self._determine_storage_type()
        self.redis_client = None
        self.workflow_states: Dict[str, Any] = {}
        self.checkpoints: Dict[str, WorkflowCheckpoint] = {}
        self.recovery_info: Dict[str, WorkflowRecoveryInfo] = {}
        
        # Initialize storage backend
        self._initialize_storage()
        
        # State management settings
        self.checkpoint_interval = 30  # seconds
        self.state_ttl = 7 * 24 * 3600  # 7 days in seconds
        self.max_checkpoints_per_workflow = 50
        
        logger.info(f"StateManager initialized with storage type: {self.storage_type.value}")
    
    def _determine_storage_type(self) -> StateStorageType:
        """Determine the best available storage type"""
        if self.config.cache.enabled and self.config.cache.type == "redis":
            return StateStorageType.REDIS
        elif self.config.database.enabled:
            return StateStorageType.DATABASE
        else:
            return StateStorageType.FILE
    
    def _initialize_storage(self):
        """Initialize the storage backend"""
        if self.storage_type == StateStorageType.REDIS:
            try:
                self.redis_client = redis.Redis(
                    host=self.config.cache.host,
                    port=self.config.cache.port,
                    db=self.config.cache.database,
                    password=self.config.cache.password if self.config.cache.password else None,
                    decode_responses=True
                )
                # Test connection
                self.redis_client.ping()
                logger.info("Redis connection established for state management")
            except Exception as e:
                logger.warning(f"Redis connection failed, falling back to file storage: {e}")
                self.storage_type = StateStorageType.FILE
        
        if self.storage_type == StateStorageType.FILE:
            # Ensure data directory exists
            Path(self.config.data_dir).mkdir(parents=True, exist_ok=True)
            self.state_file = Path(self.config.data_dir) / "workflow_states.json"
            self.checkpoint_dir = Path(self.config.data_dir) / "checkpoints"
            self.checkpoint_dir.mkdir(exist_ok=True)
    
    def save_workflow_state(self, workflow_id: str, state_data: Dict[str, Any], 
                          context: Dict[str, Any] = None) -> bool:
        """Save workflow state to persistent storage"""
        try:
            state_entry = {
                "workflow_id": workflow_id,
                "state_data": state_data,
                "context": context or {},
                "timestamp": time.time(),
                "version": "1.0"
            }
            
            if self.storage_type == StateStorageType.REDIS:
                key = f"workflow_state:{workflow_id}"
                self.redis_client.setex(key, self.state_ttl, json.dumps(state_entry))
                
                # Also store in local cache for quick access
                self.workflow_states[workflow_id] = state_entry
                
            elif self.storage_type == StateStorageType.FILE:
                # Load existing states
                states = self._load_all_states()
                states[workflow_id] = state_entry
                
                # Save back to file
                with open(self.state_file, 'w') as f:
                    json.dump(states, f, indent=2)
                
                self.workflow_states[workflow_id] = state_entry
            
            logger.debug(f"Saved workflow state for {workflow_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to save workflow state for {workflow_id}: {e}")
            return False
    
    def load_workflow_state(self, workflow_id: str) -> Optional[Dict[str, Any]]:
        """Load workflow state from persistent storage"""
        try:
            # Check local cache first
            if workflow_id in self.workflow_states:
                return self.workflow_states[workflow_id]
            
            if self.storage_type == StateStorageType.REDIS:
                key = f"workflow_state:{workflow_id}"
                data = self.redis_client.get(key)
                if data:
                    state_entry = json.loads(data)
                    self.workflow_states[workflow_id] = state_entry
                    return state_entry
                    
            elif self.storage_type == StateStorageType.FILE:
                states = self._load_all_states()
                if workflow_id in states:
                    state_entry = states[workflow_id]
                    self.workflow_states[workflow_id] = state_entry
                    return state_entry
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to load workflow state for {workflow_id}: {e}")
            return None
    
    def delete_workflow_state(self, workflow_id: str) -> bool:
        """Delete workflow state from storage"""
        try:
            if self.storage_type == StateStorageType.REDIS:
                key = f"workflow_state:{workflow_id}"
                self.redis_client.delete(key)
                
            elif self.storage_type == StateStorageType.FILE:
                states = self._load_all_states()
                if workflow_id in states:
                    del states[workflow_id]
                    with open(self.state_file, 'w') as f:
                        json.dump(states, f, indent=2)
            
            # Remove from local cache
            self.workflow_states.pop(workflow_id, None)
            
            logger.info(f"Deleted workflow state for {workflow_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete workflow state for {workflow_id}: {e}")
            return False
    
    def create_checkpoint(self, workflow_id: str, phase_number: int, task_index: int,
                         state_data: Dict[str, Any], context: Dict[str, Any] = None,
                         metadata: Dict[str, Any] = None) -> str:
        """Create a workflow checkpoint"""
        checkpoint_id = f"{workflow_id}_phase_{phase_number}_task_{task_index}_{int(time.time())}"
        
        checkpoint = WorkflowCheckpoint(
            checkpoint_id=checkpoint_id,
            workflow_id=workflow_id,
            phase_number=phase_number,
            task_index=task_index,
            timestamp=time.time(),
            state_data=state_data,
            context=context or {},
            metadata=metadata or {}
        )
        
        try:
            if self.storage_type == StateStorageType.REDIS:
                key = f"checkpoint:{checkpoint_id}"
                self.redis_client.setex(key, self.state_ttl, json.dumps(asdict(checkpoint)))
                
                # Update checkpoint index
                index_key = f"checkpoints:{workflow_id}"
                self.redis_client.lpush(index_key, checkpoint_id)
                self.redis_client.ltrim(index_key, 0, self.max_checkpoints_per_workflow - 1)
                
            elif self.storage_type == StateStorageType.FILE:
                checkpoint_file = self.checkpoint_dir / f"{checkpoint_id}.json"
                with open(checkpoint_file, 'w') as f:
                    json.dump(asdict(checkpoint), f, indent=2)
                
                # Update checkpoint index
                index_file = self.checkpoint_dir / f"{workflow_id}_index.json"
                if index_file.exists():
                    with open(index_file, 'r') as f:
                        index_data = json.load(f)
                else:
                    index_data = []
                
                index_data.insert(0, checkpoint_id)
                index_data = index_data[:self.max_checkpoints_per_workflow]
                
                with open(index_file, 'w') as f:
                    json.dump(index_data, f, indent=2)
            
            self.checkpoints[checkpoint_id] = checkpoint
            logger.debug(f"Created checkpoint {checkpoint_id} for workflow {workflow_id}")
            return checkpoint_id
            
        except Exception as e:
            logger.error(f"Failed to create checkpoint for workflow {workflow_id}: {e}")
            return None
    
    def get_latest_checkpoint(self, workflow_id: str) -> Optional[WorkflowCheckpoint]:
        """Get the latest checkpoint for a workflow"""
        try:
            if self.storage_type == StateStorageType.REDIS:
                index_key = f"checkpoints:{workflow_id}"
                checkpoint_ids = self.redis_client.lrange(index_key, 0, 0)
                
                if checkpoint_ids:
                    checkpoint_id = checkpoint_ids[0]
                    key = f"checkpoint:{checkpoint_id}"
                    data = self.redis_client.get(key)
                    if data:
                        checkpoint_dict = json.loads(data)
                        return WorkflowCheckpoint(**checkpoint_dict)
                        
            elif self.storage_type == StateStorageType.FILE:
                index_file = self.checkpoint_dir / f"{workflow_id}_index.json"
                if index_file.exists():
                    with open(index_file, 'r') as f:
                        index_data = json.load(f)
                    
                    if index_data:
                        checkpoint_id = index_data[0]
                        checkpoint_file = self.checkpoint_dir / f"{checkpoint_id}.json"
                        if checkpoint_file.exists():
                            with open(checkpoint_file, 'r') as f:
                                checkpoint_dict = json.load(f)
                            return WorkflowCheckpoint(**checkpoint_dict)
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to get latest checkpoint for workflow {workflow_id}: {e}")
            return None
    
    def list_active_workflows(self) -> List[str]:
        """List all active workflow IDs"""
        try:
            if self.storage_type == StateStorageType.REDIS:
                pattern = "workflow_state:*"
                keys = self.redis_client.keys(pattern)
                return [key.split(":")[1] for key in keys]
                
            elif self.storage_type == StateStorageType.FILE:
                states = self._load_all_states()
                return list(states.keys())
            
            return []
            
        except Exception as e:
            logger.error(f"Failed to list active workflows: {e}")
            return []
    
    def register_workflow_for_recovery(self, workflow_id: str, status: str = "running") -> bool:
        """Register a workflow for recovery monitoring"""
        try:
            recovery_info = WorkflowRecoveryInfo(
                workflow_id=workflow_id,
                last_checkpoint=None,
                status=status,
                created_at=time.time(),
                last_updated=time.time()
            )
            
            if self.storage_type == StateStorageType.REDIS:
                key = f"recovery:{workflow_id}"
                self.redis_client.setex(key, self.state_ttl, json.dumps(asdict(recovery_info)))
                
            elif self.storage_type == StateStorageType.FILE:
                recovery_file = Path(self.config.data_dir) / "recovery_info.json"
                
                if recovery_file.exists():
                    with open(recovery_file, 'r') as f:
                        recovery_data = json.load(f)
                else:
                    recovery_data = {}
                
                recovery_data[workflow_id] = asdict(recovery_info)
                
                with open(recovery_file, 'w') as f:
                    json.dump(recovery_data, f, indent=2)
            
            self.recovery_info[workflow_id] = recovery_info
            logger.debug(f"Registered workflow {workflow_id} for recovery")
            return True
            
        except Exception as e:
            logger.error(f"Failed to register workflow {workflow_id} for recovery: {e}")
            return False
    
    def update_recovery_info(self, workflow_id: str, checkpoint_id: str = None, 
                           status: str = None) -> bool:
        """Update workflow recovery information"""
        try:
            if workflow_id not in self.recovery_info:
                self.register_workflow_for_recovery(workflow_id, status or "unknown")
            
            recovery_info = self.recovery_info[workflow_id]
            recovery_info.last_updated = time.time()
            
            if checkpoint_id:
                recovery_info.last_checkpoint = checkpoint_id
            if status:
                recovery_info.status = status
            
            if self.storage_type == StateStorageType.REDIS:
                key = f"recovery:{workflow_id}"
                self.redis_client.setex(key, self.state_ttl, json.dumps(asdict(recovery_info)))
                
            elif self.storage_type == StateStorageType.FILE:
                recovery_file = Path(self.config.data_dir) / "recovery_info.json"
                
                if recovery_file.exists():
                    with open(recovery_file, 'r') as f:
                        recovery_data = json.load(f)
                else:
                    recovery_data = {}
                
                recovery_data[workflow_id] = asdict(recovery_info)
                
                with open(recovery_file, 'w') as f:
                    json.dump(recovery_data, f, indent=2)
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to update recovery info for workflow {workflow_id}: {e}")
            return False
    
    def get_workflows_for_recovery(self) -> List[WorkflowRecoveryInfo]:
        """Get all workflows that need recovery"""
        try:
            recovery_workflows = []
            
            if self.storage_type == StateStorageType.REDIS:
                pattern = "recovery:*"
                keys = self.redis_client.keys(pattern)
                
                for key in keys:
                    data = self.redis_client.get(key)
                    if data:
                        recovery_dict = json.loads(data)
                        recovery_workflows.append(WorkflowRecoveryInfo(**recovery_dict))
                        
            elif self.storage_type == StateStorageType.FILE:
                recovery_file = Path(self.config.data_dir) / "recovery_info.json"
                if recovery_file.exists():
                    with open(recovery_file, 'r') as f:
                        recovery_data = json.load(f)
                    
                    for workflow_id, info_dict in recovery_data.items():
                        recovery_workflows.append(WorkflowRecoveryInfo(**info_dict))
            
            return recovery_workflows
            
        except Exception as e:
            logger.error(f"Failed to get workflows for recovery: {e}")
            return []
    
    def cleanup_old_states(self, max_age_hours: int = 24) -> int:
        """Clean up old workflow states and checkpoints"""
        try:
            cleanup_count = 0
            cutoff_time = time.time() - (max_age_hours * 3600)
            
            if self.storage_type == StateStorageType.REDIS:
                # Clean up old workflow states
                pattern = "workflow_state:*"
                keys = self.redis_client.keys(pattern)
                
                for key in keys:
                    data = self.redis_client.get(key)
                    if data:
                        state_entry = json.loads(data)
                        if state_entry.get('timestamp', 0) < cutoff_time:
                            self.redis_client.delete(key)
                            cleanup_count += 1
                
                # Clean up old checkpoints
                pattern = "checkpoint:*"
                keys = self.redis_client.keys(pattern)
                
                for key in keys:
                    data = self.redis_client.get(key)
                    if data:
                        checkpoint_dict = json.loads(data)
                        if checkpoint_dict.get('timestamp', 0) < cutoff_time:
                            self.redis_client.delete(key)
                            cleanup_count += 1
                            
            elif self.storage_type == StateStorageType.FILE:
                # Clean up old workflow states
                states = self._load_all_states()
                old_workflows = []
                
                for workflow_id, state_entry in states.items():
                    if state_entry.get('timestamp', 0) < cutoff_time:
                        old_workflows.append(workflow_id)
                
                for workflow_id in old_workflows:
                    del states[workflow_id]
                    cleanup_count += 1
                
                if old_workflows:
                    with open(self.state_file, 'w') as f:
                        json.dump(states, f, indent=2)
                
                # Clean up old checkpoint files
                for checkpoint_file in self.checkpoint_dir.glob("*.json"):
                    if checkpoint_file.name.endswith("_index.json"):
                        continue
                    
                    try:
                        with open(checkpoint_file, 'r') as f:
                            checkpoint_dict = json.load(f)
                        
                        if checkpoint_dict.get('timestamp', 0) < cutoff_time:
                            checkpoint_file.unlink()
                            cleanup_count += 1
                    except Exception as e:
                        logger.warning(f"Failed to check checkpoint file {checkpoint_file}: {e}")
            
            logger.info(f"Cleaned up {cleanup_count} old states and checkpoints")
            return cleanup_count
            
        except Exception as e:
            logger.error(f"Failed to cleanup old states: {e}")
            return 0
    
    def _load_all_states(self) -> Dict[str, Any]:
        """Load all workflow states from file"""
        try:
            if self.state_file.exists():
                with open(self.state_file, 'r') as f:
                    return json.load(f)
            return {}
        except Exception as e:
            logger.error(f"Failed to load workflow states: {e}")
            return {}
    
    def get_storage_info(self) -> Dict[str, Any]:
        """Get information about the current storage setup"""
        return {
            "storage_type": self.storage_type.value,
            "active_workflows": len(self.workflow_states),
            "total_checkpoints": len(self.checkpoints),
            "recovery_workflows": len(self.recovery_info),
            "redis_connected": self.redis_client is not None,
            "data_directory": self.config.data_dir
        }

# Global state manager instance
_state_manager = None

def get_state_manager() -> StateManager:
    """Get the global state manager instance"""
    global _state_manager
    if _state_manager is None:
        _state_manager = StateManager()
    return _state_manager
