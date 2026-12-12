"""
Agent configuration module.
Handles loading and managing agent configuration parameters.
"""

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional


@dataclass
class AgentConfig:
    """Configuration for the Mission Planner Agent."""
    
    # Version
    version: str = "0.1.0"
    
    # Logging configuration
    log_level: int = logging.INFO
    log_format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    
    # Agent behavior
    max_retries: int = 3
    timeout_seconds: float = 300.0
    
    # Simulation defaults
    simulation_precision: float = 1e-6
    max_iterations: int = 10000
    
    # Tool settings
    tool_settings: Dict[str, Any] = field(default_factory=dict)
    
    # Mission defaults
    mission_defaults: Dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def load_default(cls) -> "AgentConfig":
        """Load default configuration."""
        config = cls()
        config._setup_defaults()
        return config
    
    @classmethod
    def load_from_file(cls, config_path: str) -> "AgentConfig":
        """
        Load configuration from a JSON file.
        
        Args:
            config_path: Path to configuration JSON file
        
        Returns:
            AgentConfig instance
        """
        config_file = Path(config_path)
        if not config_file.exists():
            raise FileNotFoundError(f"Configuration file not found: {config_path}")
        
        with open(config_file, 'r') as f:
            config_dict = json.load(f)
        
        config = cls(**{k: v for k, v in config_dict.items() if k in cls.__dataclass_fields__})
        config._setup_defaults()
        return config
    
    def _setup_defaults(self) -> None:
        """Set up default values for nested configurations."""
        if not self.tool_settings:
            self.tool_settings = {
                "6dof": {
                    "integration_method": "RK45",
                    "adaptive_step": True,
                },
                "engine": {
                    "use_cea": True,
                    "cea_path": None,
                },
                "doe": {
                    "design_type": "factorial",
                    "sample_fraction": 1.0,
                },
                "mpc": {
                    "solver": "CVXPY",
                    "time_horizon": 100,
                },
            }
        
        if not self.mission_defaults:
            self.mission_defaults = {
                "target_altitude_km": 100,
                "payload_mass_kg": 0,
                "safety_margin": 0.1,
            }
    
    def save_to_file(self, output_path: str) -> None:
        """
        Save configuration to a JSON file.
        
        Args:
            output_path: Path to save configuration file
        """
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        config_dict = {
            "version": self.version,
            "log_level": self.log_level,
            "log_format": self.log_format,
            "max_retries": self.max_retries,
            "timeout_seconds": self.timeout_seconds,
            "simulation_precision": self.simulation_precision,
            "max_iterations": self.max_iterations,
            "tool_settings": self.tool_settings,
            "mission_defaults": self.mission_defaults,
        }
        
        with open(output_file, 'w') as f:
            json.dump(config_dict, f, indent=2)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary."""
        return {
            "version": self.version,
            "log_level": self.log_level,
            "log_format": self.log_format,
            "max_retries": self.max_retries,
            "timeout_seconds": self.timeout_seconds,
            "simulation_precision": self.simulation_precision,
            "max_iterations": self.max_iterations,
            "tool_settings": self.tool_settings,
            "mission_defaults": self.mission_defaults,
        }
