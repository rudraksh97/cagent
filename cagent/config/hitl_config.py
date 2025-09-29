"""
Human-in-the-Loop (HITL) Configuration
Centralized configuration management for HITL features
"""

import os
import json
import logging
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, asdict
from enum import Enum
from pathlib import Path

logger = logging.getLogger(__name__)

class HITLInterfaceType(Enum):
    CONSOLE = "console"
    WEB = "web"
    API = "api"

class HITLApprovalLevel(Enum):
    NONE = "none"           # No human approval required
    WORKFLOW = "workflow"   # Only workflow-level approval
    TASK = "task"          # Task-level approval
    TOOL = "tool"          # Tool execution approval
    PHASE = "phase"        # Phase planning approval
    ALL = "all"            # All levels require approval

@dataclass
class HITLWebConfig:
    """Web interface configuration"""
    enabled: bool = True
    host: str = "0.0.0.0"
    port: int = 5000
    debug: bool = False
    auto_start: bool = True
    ssl_enabled: bool = False
    ssl_cert_path: Optional[str] = None
    ssl_key_path: Optional[str] = None

@dataclass
class HITLTimeoutConfig:
    """Timeout configuration for HITL requests"""
    default_timeout: int = 300  # 5 minutes
    approval_timeout: int = 600  # 10 minutes
    input_timeout: int = 300    # 5 minutes
    review_timeout: int = 600   # 10 minutes
    choice_timeout: int = 300   # 5 minutes
    feedback_timeout: int = 300 # 5 minutes

@dataclass
class HITLNotificationConfig:
    """Notification configuration"""
    enabled: bool = False
    email_enabled: bool = False
    slack_enabled: bool = False
    webhook_enabled: bool = False
    email_recipients: List[str] = None
    slack_webhook_url: Optional[str] = None
    webhook_url: Optional[str] = None

@dataclass
class HITLApprovalConfig:
    """Approval configuration for different request types"""
    approval_level: HITLApprovalLevel = HITLApprovalLevel.WORKFLOW
    require_workflow_approval: bool = True
    require_task_approval: bool = False
    require_tool_approval: bool = False
    require_phase_approval: bool = True
    require_result_review: bool = True
    auto_approve_trusted_agents: bool = False
    trusted_agents: List[str] = None

@dataclass
class HITLConfig:
    """Main HITL configuration"""
    enabled: bool = True
    interface_type: HITLInterfaceType = HITLInterfaceType.CONSOLE
    web_config: HITLWebConfig = None
    timeout_config: HITLTimeoutConfig = None
    notification_config: HITLNotificationConfig = None
    approval_config: HITLApprovalConfig = None
    
    def __post_init__(self):
        if self.web_config is None:
            self.web_config = HITLWebConfig()
        if self.timeout_config is None:
            self.timeout_config = HITLTimeoutConfig()
        if self.notification_config is None:
            self.notification_config = HITLNotificationConfig()
        if self.approval_config is None:
            self.approval_config = HITLApprovalConfig()

class HITLConfigManager:
    """Manages HITL configuration"""
    
    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path or os.getenv('HITL_CONFIG_PATH', 'hitl_config.json')
        self.config = self._load_config()
        
    def _load_config(self) -> HITLConfig:
        """Load configuration from file or environment variables"""
        config = HITLConfig()
        
        # Try to load from file first
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, 'r') as f:
                    config_data = json.load(f)
                    config = self._dict_to_config(config_data)
                    logger.info(f"Loaded HITL config from {self.config_path}")
            except Exception as e:
                logger.warning(f"Failed to load config from {self.config_path}: {str(e)}")
        
        # Override with environment variables
        config = self._apply_env_overrides(config)
        
        return config
    
    def _dict_to_config(self, data: Dict[str, Any]) -> HITLConfig:
        """Convert dictionary to HITLConfig object"""
        config = HITLConfig()
        
        # Basic settings
        config.enabled = data.get('enabled', True)
        config.interface_type = HITLInterfaceType(data.get('interface_type', 'console'))
        
        # Web config
        if 'web_config' in data:
            web_data = data['web_config']
            config.web_config = HITLWebConfig(
                enabled=web_data.get('enabled', True),
                host=web_data.get('host', '0.0.0.0'),
                port=web_data.get('port', 5000),
                debug=web_data.get('debug', False),
                auto_start=web_data.get('auto_start', True),
                ssl_enabled=web_data.get('ssl_enabled', False),
                ssl_cert_path=web_data.get('ssl_cert_path'),
                ssl_key_path=web_data.get('ssl_key_path')
            )
        
        # Timeout config
        if 'timeout_config' in data:
            timeout_data = data['timeout_config']
            config.timeout_config = HITLTimeoutConfig(
                default_timeout=timeout_data.get('default_timeout', 300),
                approval_timeout=timeout_data.get('approval_timeout', 600),
                input_timeout=timeout_data.get('input_timeout', 300),
                review_timeout=timeout_data.get('review_timeout', 600),
                choice_timeout=timeout_data.get('choice_timeout', 300),
                feedback_timeout=timeout_data.get('feedback_timeout', 300)
            )
        
        # Notification config
        if 'notification_config' in data:
            notif_data = data['notification_config']
            config.notification_config = HITLNotificationConfig(
                enabled=notif_data.get('enabled', False),
                email_enabled=notif_data.get('email_enabled', False),
                slack_enabled=notif_data.get('slack_enabled', False),
                webhook_enabled=notif_data.get('webhook_enabled', False),
                email_recipients=notif_data.get('email_recipients', []),
                slack_webhook_url=notif_data.get('slack_webhook_url'),
                webhook_url=notif_data.get('webhook_url')
            )
        
        # Approval config
        if 'approval_config' in data:
            approval_data = data['approval_config']
            config.approval_config = HITLApprovalConfig(
                approval_level=HITLApprovalLevel(approval_data.get('approval_level', 'workflow')),
                require_workflow_approval=approval_data.get('require_workflow_approval', True),
                require_task_approval=approval_data.get('require_task_approval', False),
                require_tool_approval=approval_data.get('require_tool_approval', False),
                require_phase_approval=approval_data.get('require_phase_approval', True),
                require_result_review=approval_data.get('require_result_review', True),
                auto_approve_trusted_agents=approval_data.get('auto_approve_trusted_agents', False),
                trusted_agents=approval_data.get('trusted_agents', [])
            )
        
        return config
    
    def _apply_env_overrides(self, config: HITLConfig) -> HITLConfig:
        """Apply environment variable overrides"""
        
        # Basic settings
        if os.getenv('HITL_ENABLED'):
            config.enabled = os.getenv('HITL_ENABLED').lower() in ('true', '1', 'yes')
        
        if os.getenv('HITL_INTERFACE_TYPE'):
            try:
                config.interface_type = HITLInterfaceType(os.getenv('HITL_INTERFACE_TYPE'))
            except ValueError:
                logger.warning(f"Invalid HITL_INTERFACE_TYPE: {os.getenv('HITL_INTERFACE_TYPE')}")
        
        # Web config
        if os.getenv('HITL_WEB_HOST'):
            config.web_config.host = os.getenv('HITL_WEB_HOST')
        
        if os.getenv('HITL_WEB_PORT'):
            try:
                config.web_config.port = int(os.getenv('HITL_WEB_PORT'))
            except ValueError:
                logger.warning(f"Invalid HITL_WEB_PORT: {os.getenv('HITL_WEB_PORT')}")
        
        if os.getenv('HITL_WEB_DEBUG'):
            config.web_config.debug = os.getenv('HITL_WEB_DEBUG').lower() in ('true', '1', 'yes')
        
        # Timeout config
        if os.getenv('HITL_DEFAULT_TIMEOUT'):
            try:
                config.timeout_config.default_timeout = int(os.getenv('HITL_DEFAULT_TIMEOUT'))
            except ValueError:
                logger.warning(f"Invalid HITL_DEFAULT_TIMEOUT: {os.getenv('HITL_DEFAULT_TIMEOUT')}")
        
        # Approval config
        if os.getenv('HITL_APPROVAL_LEVEL'):
            try:
                config.approval_config.approval_level = HITLApprovalLevel(os.getenv('HITL_APPROVAL_LEVEL'))
            except ValueError:
                logger.warning(f"Invalid HITL_APPROVAL_LEVEL: {os.getenv('HITL_APPROVAL_LEVEL')}")
        
        if os.getenv('HITL_REQUIRE_WORKFLOW_APPROVAL'):
            config.approval_config.require_workflow_approval = os.getenv('HITL_REQUIRE_WORKFLOW_APPROVAL').lower() in ('true', '1', 'yes')
        
        if os.getenv('HITL_REQUIRE_TASK_APPROVAL'):
            config.approval_config.require_task_approval = os.getenv('HITL_REQUIRE_TASK_APPROVAL').lower() in ('true', '1', 'yes')
        
        if os.getenv('HITL_REQUIRE_TOOL_APPROVAL'):
            config.approval_config.require_tool_approval = os.getenv('HITL_REQUIRE_TOOL_APPROVAL').lower() in ('true', '1', 'yes')
        
        return config
    
    def save_config(self, config: Optional[HITLConfig] = None) -> bool:
        """Save configuration to file"""
        if config is None:
            config = self.config
        
        try:
            config_dict = asdict(config)
            
            # Convert enums to strings
            config_dict['interface_type'] = config.interface_type.value
            config_dict['approval_config']['approval_level'] = config.approval_config.approval_level.value
            
            with open(self.config_path, 'w') as f:
                json.dump(config_dict, f, indent=2)
            
            logger.info(f"Saved HITL config to {self.config_path}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to save config: {str(e)}")
            return False
    
    def get_config(self) -> HITLConfig:
        """Get current configuration"""
        return self.config
    
    def update_config(self, updates: Dict[str, Any]) -> bool:
        """Update configuration with new values"""
        try:
            # Update basic settings
            if 'enabled' in updates:
                self.config.enabled = updates['enabled']
            
            if 'interface_type' in updates:
                self.config.interface_type = HITLInterfaceType(updates['interface_type'])
            
            # Update web config
            if 'web_config' in updates:
                web_updates = updates['web_config']
                for key, value in web_updates.items():
                    if hasattr(self.config.web_config, key):
                        setattr(self.config.web_config, key, value)
            
            # Update timeout config
            if 'timeout_config' in updates:
                timeout_updates = updates['timeout_config']
                for key, value in timeout_updates.items():
                    if hasattr(self.config.timeout_config, key):
                        setattr(self.config.timeout_config, key, value)
            
            # Update approval config
            if 'approval_config' in updates:
                approval_updates = updates['approval_config']
                for key, value in approval_updates.items():
                    if hasattr(self.config.approval_config, key):
                        if key == 'approval_level':
                            setattr(self.config.approval_config, key, HITLApprovalLevel(value))
                        else:
                            setattr(self.config.approval_config, key, value)
            
            # Save updated config
            return self.save_config()
            
        except Exception as e:
            logger.error(f"Failed to update config: {str(e)}")
            return False
    
    def create_default_config(self) -> bool:
        """Create a default configuration file"""
        default_config = HITLConfig()
        return self.save_config(default_config)
    
    def validate_config(self) -> List[str]:
        """Validate current configuration and return list of issues"""
        issues = []
        
        # Check basic settings
        if not isinstance(self.config.enabled, bool):
            issues.append("enabled must be a boolean")
        
        # Check web config
        if self.config.web_config.enabled:
            if not isinstance(self.config.web_config.port, int) or self.config.web_config.port < 1 or self.config.web_config.port > 65535:
                issues.append("web_config.port must be an integer between 1 and 65535")
            
            if self.config.web_config.ssl_enabled:
                if not self.config.web_config.ssl_cert_path or not os.path.exists(self.config.web_config.ssl_cert_path):
                    issues.append("SSL certificate path is invalid or file does not exist")
                
                if not self.config.web_config.ssl_key_path or not os.path.exists(self.config.web_config.ssl_key_path):
                    issues.append("SSL key path is invalid or file does not exist")
        
        # Check timeout config
        timeout_config = self.config.timeout_config
        for field_name in ['default_timeout', 'approval_timeout', 'input_timeout', 'review_timeout', 'choice_timeout', 'feedback_timeout']:
            value = getattr(timeout_config, field_name)
            if not isinstance(value, int) or value < 1:
                issues.append(f"timeout_config.{field_name} must be a positive integer")
        
        # Check notification config
        if self.config.notification_config.enabled:
            if self.config.notification_config.email_enabled and not self.config.notification_config.email_recipients:
                issues.append("email_recipients must be provided when email notifications are enabled")
            
            if self.config.notification_config.slack_enabled and not self.config.notification_config.slack_webhook_url:
                issues.append("slack_webhook_url must be provided when Slack notifications are enabled")
            
            if self.config.notification_config.webhook_enabled and not self.config.notification_config.webhook_url:
                issues.append("webhook_url must be provided when webhook notifications are enabled")
        
        return issues

# Global config manager instance
config_manager = HITLConfigManager()

def get_hitl_config() -> HITLConfig:
    """Get the global HITL configuration"""
    return config_manager.get_config()

def update_hitl_config(updates: Dict[str, Any]) -> bool:
    """Update the global HITL configuration"""
    return config_manager.update_config(updates)

def create_default_hitl_config() -> bool:
    """Create a default HITL configuration file"""
    return config_manager.create_default_config()

def validate_hitl_config() -> List[str]:
    """Validate the global HITL configuration"""
    return config_manager.validate_config()
