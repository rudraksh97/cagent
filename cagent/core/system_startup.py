"""
System Startup and Recovery Module

This module provides comprehensive system startup functionality including
workflow recovery, health checks, and initialization procedures.
"""

import asyncio
import logging
import time
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from .state_manager import get_state_manager

logger = logging.getLogger(__name__)

@dataclass
class StartupResult:
    """Result of system startup process"""
    success: bool
    initialization_time: float
    recovered_workflows: int
    failed_recoveries: int
    active_workflows: int
    errors: List[str]
    warnings: List[str]

class SystemStartupManager:
    """
    Manages system startup, recovery, and initialization
    """
    
    def __init__(self, enable_persistence: bool = True, enable_recovery: bool = True):
        self.enable_persistence = enable_persistence
        self.enable_recovery = enable_recovery
        self.startup_time = time.time()
        self.errors = []
        self.warnings = []
        
        # Initialize managers
        self.state_manager = get_state_manager() if enable_persistence else None
        self.recovery_manager = None
        self.orchestrator = None
        
        logger.info("SystemStartupManager initialized")
    
    async def startup_system(self, orchestrator_config: Dict[str, Any] = None) -> StartupResult:
        """Perform complete system startup with recovery"""
        startup_begin = time.time()
        
        try:
            logger.info("🚀 Starting Cagent system startup...")
            
            # Step 1: Initialize state management
            await self._initialize_state_management()
            
            # Step 2: Initialize orchestrator
            await self._initialize_orchestrator(orchestrator_config)
            
            # Step 3: Perform workflow recovery
            recovery_results = await self._perform_workflow_recovery()
            
            # Step 4: Health checks
            await self._perform_health_checks()
            
            # Step 5: System readiness check
            await self._check_system_readiness()
            
            startup_time = time.time() - startup_begin
            
            logger.info(f"✅ System startup completed in {startup_time:.2f} seconds")
            
            return StartupResult(
                success=True,
                initialization_time=startup_time,
                recovered_workflows=len([r for r in recovery_results if r.status.value == "success"]),
                failed_recoveries=len([r for r in recovery_results if r.status.value == "failed"]),
                active_workflows=len(self.orchestrator.active_workflows) if self.orchestrator else 0,
                errors=self.errors,
                warnings=self.warnings
            )
            
        except Exception as e:
            startup_time = time.time() - startup_begin
            error_msg = f"System startup failed: {str(e)}"
            logger.error(error_msg)
            self.errors.append(error_msg)
            
            return StartupResult(
                success=False,
                initialization_time=startup_time,
                recovered_workflows=0,
                failed_recoveries=0,
                active_workflows=0,
                errors=self.errors,
                warnings=self.warnings
            )
    
    async def _initialize_state_management(self):
        """Initialize state management components"""
        try:
            if self.enable_persistence and self.state_manager:
                # Test state manager connectivity
                storage_info = self.state_manager.get_storage_info()
                logger.info(f"State management initialized: {storage_info}")
                
                # Initialize recovery manager
                if self.enable_recovery:
                    from .workflow_recovery import get_recovery_manager
                    self.recovery_manager = get_recovery_manager()
                    logger.info("Workflow recovery manager initialized")
            else:
                logger.info("State persistence disabled")
                
        except Exception as e:
            error_msg = f"Failed to initialize state management: {e}"
            logger.error(error_msg)
            self.errors.append(error_msg)
            raise
    
    async def _initialize_orchestrator(self, config: Dict[str, Any] = None):
        """Initialize the orchestrator with persistence support"""
        try:
            config = config or {}
            
            # Import here to avoid circular import
            from .orchestrator import Orchestrator
            
            self.orchestrator = Orchestrator(
                broker_url=config.get('broker_url'),
                result_backend=config.get('result_backend'),
                ai_model=config.get('ai_model'),
                ai_provider=config.get('ai_provider'),
                enable_hitl=config.get('enable_hitl', True),
                enable_persistence=self.enable_persistence
            )
            
            logger.info("Orchestrator initialized with persistent state support")
            
        except Exception as e:
            error_msg = f"Failed to initialize orchestrator: {e}"
            logger.error(error_msg)
            self.errors.append(error_msg)
            raise
    
    async def _perform_workflow_recovery(self):
        """Perform workflow recovery from persistent storage"""
        recovery_results = []
        
        try:
            if self.enable_recovery and self.orchestrator:
                logger.info("🔄 Starting workflow recovery process...")
                
                # Import here to avoid circular import
                from .workflow_recovery import RecoveryResult
                
                if not self.recovery_manager:
                    from .workflow_recovery import get_recovery_manager
                    self.recovery_manager = get_recovery_manager(self.orchestrator.planner)
                
                recovery_results = await self.recovery_manager.recover_all_workflows()
                
                successful_recoveries = len([r for r in recovery_results if r.status.value == "success"])
                failed_recoveries = len([r for r in recovery_results if r.status.value == "failed"])
                
                logger.info(f"Recovery completed: {successful_recoveries} successful, {failed_recoveries} failed")
                
                # Log failed recoveries
                for result in recovery_results:
                    if result.status.value == "failed":
                        warning_msg = f"Failed to recover workflow {result.workflow_id}: {result.error_message}"
                        logger.warning(warning_msg)
                        self.warnings.append(warning_msg)
                
            else:
                logger.info("Workflow recovery disabled")
                
        except Exception as e:
            error_msg = f"Workflow recovery failed: {e}"
            logger.error(error_msg)
            self.errors.append(error_msg)
        
        return recovery_results
    
    async def _perform_health_checks(self):
        """Perform system health checks"""
        try:
            if self.orchestrator:
                health_status = self.orchestrator.get_system_status()
                
                logger.info("🔍 Performing system health checks...")
                
                # Check system health
                if not health_status.get('system_health', {}).get('healthy', False):
                    warning_msg = "System health check failed"
                    logger.warning(warning_msg)
                    self.warnings.append(warning_msg)
                
                # Check persistence status
                if self.enable_persistence:
                    persistence_info = health_status.get('persistence_info', {})
                    if not persistence_info.get('redis_connected', False) and persistence_info.get('storage_type') == 'redis':
                        warning_msg = "Redis connection not available for persistence"
                        logger.warning(warning_msg)
                        self.warnings.append(warning_msg)
                
                # Check active workflows
                active_workflows = health_status.get('active_workflows', 0)
                if active_workflows > 0:
                    logger.info(f"System has {active_workflows} active workflows")
                
                logger.info("✅ Health checks completed")
                
        except Exception as e:
            error_msg = f"Health checks failed: {e}"
            logger.error(error_msg)
            self.errors.append(error_msg)
    
    async def _check_system_readiness(self):
        """Check if system is ready for operation"""
        try:
            if not self.orchestrator:
                raise Exception("Orchestrator not initialized")
            
            if not self.orchestrator.planner:
                raise Exception("Intelligent planner not initialized")
            
            if self.enable_persistence and not self.state_manager:
                raise Exception("State manager not initialized")
            
            logger.info("✅ System readiness check passed")
            
        except Exception as e:
            error_msg = f"System readiness check failed: {e}"
            logger.error(error_msg)
            self.errors.append(error_msg)
            raise
    
    def get_startup_summary(self) -> Dict[str, Any]:
        """Get a summary of the startup process"""
        return {
            "startup_time": time.time() - self.startup_time,
            "persistence_enabled": self.enable_persistence,
            "recovery_enabled": self.enable_recovery,
            "orchestrator_initialized": self.orchestrator is not None,
            "state_manager_initialized": self.state_manager is not None,
            "recovery_manager_initialized": self.recovery_manager is not None,
            "errors": self.errors,
            "warnings": self.warnings
        }
    
    async def shutdown_system(self):
        """Perform graceful system shutdown"""
        try:
            logger.info("🛑 Starting system shutdown...")
            
            # Save any pending state
            if self.enable_persistence and self.orchestrator and self.orchestrator.planner:
                for workflow_id in self.orchestrator.planner.active_workflows:
                    self.orchestrator.planner._save_workflow_state(workflow_id)
            
            # Clean up old states
            if self.state_manager:
                cleanup_count = self.state_manager.cleanup_old_states()
                if cleanup_count > 0:
                    logger.info(f"Cleaned up {cleanup_count} old states during shutdown")
            
            logger.info("✅ System shutdown completed")
            
        except Exception as e:
            logger.error(f"Shutdown error: {e}")

# Global startup manager instance
_startup_manager = None

def get_startup_manager(enable_persistence: bool = True, enable_recovery: bool = True) -> SystemStartupManager:
    """Get the global startup manager instance"""
    global _startup_manager
    if _startup_manager is None:
        _startup_manager = SystemStartupManager(enable_persistence, enable_recovery)
    return _startup_manager

async def startup_cagent_system(config: Dict[str, Any] = None) -> StartupResult:
    """Convenience function to startup the Cagent system"""
    startup_manager = get_startup_manager()
    return await startup_manager.startup_system(config)

async def shutdown_cagent_system():
    """Convenience function to shutdown the Cagent system"""
    startup_manager = get_startup_manager()
    await startup_manager.shutdown_system()
