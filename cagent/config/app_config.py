"""
Application configuration for the Cagent library.

This module provides centralized configuration management for the entire application.
"""

import os
import json
import logging
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict
from pathlib import Path
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

@dataclass
class DatabaseConfig:
    """Database configuration"""
    enabled: bool = False
    type: str = "sqlite"  # sqlite, postgresql, mysql
    host: str = "localhost"
    port: int = 5432
    database: str = "cagent"
    username: str = ""
    password: str = ""
    url: Optional[str] = None

@dataclass
class LoggingConfig:
    """Logging configuration"""
    level: str = "INFO"
    format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    file_enabled: bool = True
    file_path: str = "logs/cagent.log"
    max_file_size: int = 10 * 1024 * 1024  # 10MB
    backup_count: int = 5
    console_enabled: bool = True

@dataclass
class SecurityConfig:
    """Security configuration"""
    secret_key: str = "change-me-in-production"
    jwt_secret: str = "change-me-in-production"
    jwt_expiry: int = 3600  # 1 hour
    cors_origins: List[str] = None
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 100
    rate_limit_window: int = 3600  # 1 hour
    
    def __post_init__(self):
        if self.cors_origins is None:
            self.cors_origins = ["*"]

@dataclass
class CacheConfig:
    """Cache configuration"""
    enabled: bool = True
    type: str = "redis"  # redis, memory
    host: str = "localhost"
    port: int = 6379
    database: int = 0
    password: str = ""
    ttl: int = 3600  # 1 hour
    max_size: int = 1000

@dataclass
class MonitoringConfig:
    """Monitoring configuration"""
    enabled: bool = False
    metrics_enabled: bool = True
    health_check_enabled: bool = True
    prometheus_enabled: bool = False
    prometheus_port: int = 8000
    sentry_dsn: Optional[str] = None

@dataclass
class AppConfig:
    """Main application configuration"""
    app_name: str = "Cagent"
    app_version: str = "1.0.0"
    debug: bool = False
    environment: str = "development"  # development, staging, production
    
    # Sub-configurations
    database: DatabaseConfig = None
    logging: LoggingConfig = None
    security: SecurityConfig = None
    cache: CacheConfig = None
    monitoring: MonitoringConfig = None
    
    # Paths
    config_dir: str = "config"
    data_dir: str = "data"
    logs_dir: str = "logs"
    temp_dir: str = "temp"
    
    # API Configuration
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_workers: int = 1
    
    # Worker Configuration
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/0"
    worker_concurrency: int = 4
    
    def __post_init__(self):
        if self.database is None:
            self.database = DatabaseConfig()
        if self.logging is None:
            self.logging = LoggingConfig()
        if self.security is None:
            self.security = SecurityConfig()
        if self.cache is None:
            self.cache = CacheConfig()
        if self.monitoring is None:
            self.monitoring = MonitoringConfig()

class AppConfigManager:
    """Manages application configuration"""
    
    def __init__(self, config_path: Optional[str] = None):
        self.config_path = Path(config_path) if config_path else Path("config/app_config.json")
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Load environment variables
        load_dotenv()
        
        # Load configuration
        self.config = self._load_config()
        
        # Create directories
        self._create_directories()
        
        logger.info(f"AppConfigManager initialized with config: {self.config_path}")
    
    def _load_config(self) -> AppConfig:
        """Load configuration from file and environment variables"""
        config = AppConfig()
        
        # Load from file if exists
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r') as f:
                    data = json.load(f)
                    config = self._dict_to_config(data)
                    logger.info(f"Loaded config from {self.config_path}")
            except Exception as e:
                logger.warning(f"Failed to load config from {self.config_path}: {str(e)}")
        
        # Override with environment variables
        config = self._apply_env_overrides(config)
        
        return config
    
    def _dict_to_config(self, data: Dict[str, Any]) -> AppConfig:
        """Convert dictionary to AppConfig object"""
        config = AppConfig()
        
        # Basic settings
        for key, value in data.items():
            if hasattr(config, key) and key not in ['database', 'logging', 'security', 'cache', 'monitoring']:
                setattr(config, key, value)
        
        # Sub-configurations
        if 'database' in data:
            config.database = DatabaseConfig(**data['database'])
        
        if 'logging' in data:
            config.logging = LoggingConfig(**data['logging'])
        
        if 'security' in data:
            config.security = SecurityConfig(**data['security'])
        
        if 'cache' in data:
            config.cache = CacheConfig(**data['cache'])
        
        if 'monitoring' in data:
            config.monitoring = MonitoringConfig(**data['monitoring'])
        
        return config
    
    def _apply_env_overrides(self, config: AppConfig) -> AppConfig:
        """Apply environment variable overrides"""
        
        # Basic settings
        if os.getenv('CAGENT_DEBUG'):
            config.debug = os.getenv('CAGENT_DEBUG').lower() in ('true', '1', 'yes')
        
        if os.getenv('CAGENT_ENVIRONMENT'):
            config.environment = os.getenv('CAGENT_ENVIRONMENT')
        
        if os.getenv('CAGENT_API_HOST'):
            config.api_host = os.getenv('CAGENT_API_HOST')
        
        if os.getenv('CAGENT_API_PORT'):
            try:
                config.api_port = int(os.getenv('CAGENT_API_PORT'))
            except ValueError:
                logger.warning(f"Invalid CAGENT_API_PORT: {os.getenv('CAGENT_API_PORT')}")
        
        # Database settings
        if os.getenv('CAGENT_DB_URL'):
            config.database.url = os.getenv('CAGENT_DB_URL')
            config.database.enabled = True
        
        if os.getenv('CAGENT_DB_HOST'):
            config.database.host = os.getenv('CAGENT_DB_HOST')
        
        if os.getenv('CAGENT_DB_PORT'):
            try:
                config.database.port = int(os.getenv('CAGENT_DB_PORT'))
            except ValueError:
                logger.warning(f"Invalid CAGENT_DB_PORT: {os.getenv('CAGENT_DB_PORT')}")
        
        if os.getenv('CAGENT_DB_NAME'):
            config.database.database = os.getenv('CAGENT_DB_NAME')
        
        if os.getenv('CAGENT_DB_USER'):
            config.database.username = os.getenv('CAGENT_DB_USER')
        
        if os.getenv('CAGENT_DB_PASSWORD'):
            config.database.password = os.getenv('CAGENT_DB_PASSWORD')
        
        # Security settings
        if os.getenv('CAGENT_SECRET_KEY'):
            config.security.secret_key = os.getenv('CAGENT_SECRET_KEY')
        
        if os.getenv('CAGENT_JWT_SECRET'):
            config.security.jwt_secret = os.getenv('CAGENT_JWT_SECRET')
        
        # Cache settings
        if os.getenv('CAGENT_CACHE_URL'):
            config.cache.enabled = True
            # Parse cache URL (e.g., redis://localhost:6379/0)
            cache_url = os.getenv('CAGENT_CACHE_URL')
            if cache_url.startswith('redis://'):
                parts = cache_url[8:].split('/')
                if len(parts) >= 2:
                    host_port = parts[0].split(':')
                    config.cache.host = host_port[0]
                    if len(host_port) > 1:
                        config.cache.port = int(host_port[1])
                    config.cache.database = int(parts[1])
        
        # Celery settings
        if os.getenv('CELERY_BROKER_URL'):
            config.celery_broker_url = os.getenv('CELERY_BROKER_URL')
        
        if os.getenv('CELERY_RESULT_BACKEND'):
            config.celery_result_backend = os.getenv('CELERY_RESULT_BACKEND')
        
        return config
    
    def _create_directories(self):
        """Create necessary directories"""
        directories = [
            self.config.config_dir,
            self.config.data_dir,
            self.config.logs_dir,
            self.config.temp_dir
        ]
        
        for directory in directories:
            Path(directory).mkdir(parents=True, exist_ok=True)
    
    def save_config(self, config: Optional[AppConfig] = None) -> bool:
        """Save configuration to file"""
        if config is None:
            config = self.config
        
        try:
            config_dict = asdict(config)
            
            with open(self.config_path, 'w') as f:
                json.dump(config_dict, f, indent=2)
            
            logger.info(f"Saved config to {self.config_path}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to save config: {str(e)}")
            return False
    
    def get_config(self) -> AppConfig:
        """Get current configuration"""
        return self.config
    
    def update_config(self, updates: Dict[str, Any]) -> bool:
        """Update configuration with new values"""
        try:
            for key, value in updates.items():
                if hasattr(self.config, key):
                    setattr(self.config, key, value)
                    logger.info(f"Updated {key} to {value}")
                else:
                    logger.warning(f"Unknown config parameter: {key}")
            
            return self.save_config()
            
        except Exception as e:
            logger.error(f"Failed to update config: {str(e)}")
            return False
    
    def create_default_config(self) -> bool:
        """Create a default configuration file"""
        default_config = AppConfig()
        return self.save_config(default_config)
    
    def validate_config(self) -> List[str]:
        """Validate current configuration"""
        errors = []
        
        # Validate basic settings
        if not self.config.app_name:
            errors.append("app_name cannot be empty")
        
        if self.config.api_port < 1 or self.config.api_port > 65535:
            errors.append("api_port must be between 1 and 65535")
        
        if self.config.worker_concurrency < 1:
            errors.append("worker_concurrency must be at least 1")
        
        # Validate database config
        if self.config.database.enabled:
            if not self.config.database.url and not self.config.database.host:
                errors.append("Database host or URL must be specified when database is enabled")
        
        # Validate security config
        if self.config.security.secret_key == "change-me-in-production":
            if self.config.environment == "production":
                errors.append("Security secret_key must be changed in production")
        
        return errors
    
    def get_database_url(self) -> str:
        """Get database URL"""
        if self.config.database.url:
            return self.config.database.url
        
        if self.config.database.type == "sqlite":
            return f"sqlite:///{self.config.data_dir}/cagent.db"
        else:
            return f"{self.config.database.type}://{self.config.database.username}:{self.config.database.password}@{self.config.database.host}:{self.config.database.port}/{self.config.database.database}"
    
    def get_cache_url(self) -> str:
        """Get cache URL"""
        if self.config.cache.type == "redis":
            return f"redis://{self.config.cache.host}:{self.config.cache.port}/{self.config.cache.database}"
        else:
            return "memory://"
    
    def is_production(self) -> bool:
        """Check if running in production"""
        return self.config.environment == "production"
    
    def is_development(self) -> bool:
        """Check if running in development"""
        return self.config.environment == "development"

# Global config manager instance
_config_manager = None

def get_app_config() -> AppConfig:
    """Get the global application configuration"""
    global _config_manager
    if _config_manager is None:
        _config_manager = AppConfigManager()
    return _config_manager.get_config()

def get_config_manager() -> AppConfigManager:
    """Get the global configuration manager"""
    global _config_manager
    if _config_manager is None:
        _config_manager = AppConfigManager()
    return _config_manager
