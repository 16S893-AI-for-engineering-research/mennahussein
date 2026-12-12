"""
Utility modules for the Mission Planner Agent.
"""

import logging
import sys
from typing import Optional


class Logger:
    """Logging utility for the agent."""
    
    @staticmethod
    def setup(name: str, level: int = logging.INFO) -> logging.Logger:
        """
        Set up a logger with consistent formatting.
        
        Args:
            name: Logger name
            level: Logging level
        
        Returns:
            Configured logger instance
        """
        logger = logging.getLogger(name)
        logger.setLevel(level)
        
        # Clear existing handlers to avoid duplicates
        logger.handlers = []
        
        # Console handler
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            fmt="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        
        return logger


class ValidationError(Exception):
    """Exception for validation errors."""
    pass


class SimulationError(Exception):
    """Exception for simulation errors."""
    pass


class ToolError(Exception):
    """Exception for tool execution errors."""
    pass


__all__ = [
    "Logger",
    "ValidationError",
    "SimulationError",
    "ToolError",
]
