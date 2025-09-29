"""
Logging utilities for the Cagent library.

This module provides centralized logging configuration and utilities.
"""

import logging
import logging.handlers
import os
import sys
from pathlib import Path
from typing import Optional, Dict, Any

def setup_logging(
    level: str = "INFO",
    format_string: Optional[str] = None,
    log_file: Optional[str] = None,
    max_file_size: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5,
    console_output: bool = True
) -> None:
    """
    Setup logging configuration for the Cagent library.
    
    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        format_string: Custom format string for log messages
        log_file: Path to log file (optional)
        max_file_size: Maximum size of log file before rotation
        backup_count: Number of backup files to keep
        console_output: Whether to output logs to console
    """
    
    # Default format
    if format_string is None:
        format_string = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    
    # Convert string level to logging constant
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    
    # Create formatter
    formatter = logging.Formatter(format_string)
    
    # Get root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)
    
    # Clear existing handlers
    root_logger.handlers.clear()
    
    # Console handler
    if console_output:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(numeric_level)
        console_handler.setFormatter(formatter)
        root_logger.addHandler(console_handler)
    
    # File handler
    if log_file:
        # Create log directory if it doesn't exist
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Use rotating file handler
        file_handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=max_file_size,
            backupCount=backup_count
        )
        file_handler.setLevel(numeric_level)
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
    
    # Set specific logger levels
    _configure_logger_levels()
    
    logging.info(f"Logging configured with level: {level}")

def _configure_logger_levels():
    """Configure specific logger levels"""
    
    # Reduce noise from external libraries
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("requests").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("celery").setLevel(logging.INFO)
    logging.getLogger("redis").setLevel(logging.WARNING)
    logging.getLogger("flask").setLevel(logging.INFO)
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    
    # Set Cagent loggers to appropriate levels
    logging.getLogger("cagent").setLevel(logging.DEBUG)

def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance for the given name.
    
    Args:
        name: Logger name (typically __name__)
        
    Returns:
        Logger instance
    """
    return logging.getLogger(name)

def set_log_level(level: str, logger_name: Optional[str] = None):
    """
    Set logging level for a specific logger or all loggers.
    
    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        logger_name: Specific logger name, or None for root logger
    """
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    
    if logger_name:
        logger = logging.getLogger(logger_name)
        logger.setLevel(numeric_level)
    else:
        logging.getLogger().setLevel(numeric_level)
    
    logging.info(f"Set log level to {level} for {'root logger' if not logger_name else logger_name}")

def add_file_handler(
    log_file: str,
    level: str = "INFO",
    format_string: Optional[str] = None,
    max_file_size: int = 10 * 1024 * 1024,
    backup_count: int = 5
) -> logging.Handler:
    """
    Add a file handler to the root logger.
    
    Args:
        log_file: Path to log file
        level: Logging level
        format_string: Custom format string
        max_file_size: Maximum file size before rotation
        backup_count: Number of backup files
        
    Returns:
        The created file handler
    """
    
    # Create log directory if it doesn't exist
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Create handler
    file_handler = logging.handlers.RotatingFileHandler(
        log_file,
        maxBytes=max_file_size,
        backupCount=backup_count
    )
    
    # Set level
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    file_handler.setLevel(numeric_level)
    
    # Set formatter
    if format_string is None:
        format_string = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    
    formatter = logging.Formatter(format_string)
    file_handler.setFormatter(formatter)
    
    # Add to root logger
    logging.getLogger().addHandler(file_handler)
    
    logging.info(f"Added file handler: {log_file}")
    return file_handler

def remove_handler(handler: logging.Handler):
    """
    Remove a handler from the root logger.
    
    Args:
        handler: Handler to remove
    """
    logging.getLogger().removeHandler(handler)
    handler.close()
    logging.info("Removed handler from root logger")

class LogContext:
    """Context manager for adding context to log messages"""
    
    def __init__(self, **context):
        self.context = context
        self.old_factory = None
    
    def __enter__(self):
        self.old_factory = logging.getLogRecordFactory()
        
        def record_factory(*args, **kwargs):
            record = self.old_factory(*args, **kwargs)
            for key, value in self.context.items():
                setattr(record, key, value)
            return record
        
        logging.setLogRecordFactory(record_factory)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        logging.setLogRecordFactory(self.old_factory)

def log_function_call(func):
    """Decorator to log function calls"""
    import functools
    
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        logger = get_logger(func.__module__)
        logger.debug(f"Calling {func.__name__} with args={args}, kwargs={kwargs}")
        
        try:
            result = func(*args, **kwargs)
            logger.debug(f"{func.__name__} completed successfully")
            return result
        except Exception as e:
            logger.error(f"{func.__name__} failed with error: {str(e)}")
            raise
    
    return wrapper

def log_async_function_call(func):
    """Decorator to log async function calls"""
    import functools
    
    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        logger = get_logger(func.__module__)
        logger.debug(f"Calling async {func.__name__} with args={args}, kwargs={kwargs}")
        
        try:
            result = await func(*args, **kwargs)
            logger.debug(f"Async {func.__name__} completed successfully")
            return result
        except Exception as e:
            logger.error(f"Async {func.__name__} failed with error: {str(e)}")
            raise
    
    return wrapper

def get_logging_config() -> Dict[str, Any]:
    """Get current logging configuration"""
    root_logger = logging.getLogger()
    
    config = {
        "level": logging.getLevelName(root_logger.level),
        "handlers": []
    }
    
    for handler in root_logger.handlers:
        handler_config = {
            "type": type(handler).__name__,
            "level": logging.getLevelName(handler.level),
            "formatter": handler.formatter._fmt if handler.formatter else None
        }
        
        if hasattr(handler, 'baseFilename'):
            handler_config["filename"] = handler.baseFilename
        
        if hasattr(handler, 'maxBytes'):
            handler_config["max_bytes"] = handler.maxBytes
        
        if hasattr(handler, 'backupCount'):
            handler_config["backup_count"] = handler.backupCount
        
        config["handlers"].append(handler_config)
    
    return config
