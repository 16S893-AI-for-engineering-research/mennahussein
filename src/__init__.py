"""
Rocket Simulation Platform - Core package
Main entry point for the rocket simulation and mission planning system.
"""

__version__ = "0.1.0"
__author__ = "Mission Planning Team"

from .agents.mission_planner.agent import MissionPlannerAgent

__all__ = [
    "MissionPlannerAgent",
]
