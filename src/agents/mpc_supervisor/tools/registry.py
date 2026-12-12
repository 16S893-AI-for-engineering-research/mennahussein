"""Explicit simple-v1 tool registry for the control-agents workflow.

Imports happen here, at the tool boundary, so importing the agents stays light.
Version labels are caller assertions, not code hashes.
"""
from ...control.tools import Tool
from .vertical_model import VERSION


def build_registry():
    from .engines.simple_engine import engine_model
    from .mpc.receding_horizon import mpc_solve
    from .simulations.vertical_trajectory import trajectory_model
    from .verification.verifier import verify
    return {"engine_model": Tool(VERSION, engine_model), "mpc_solve": Tool(VERSION, mpc_solve),
            "trajectory_model": Tool(VERSION, trajectory_model), "verify": Tool(VERSION, verify)}
