"""Compatibility only; use the consolidated MPC-owned DOE implementation.

This previously empty package now forwards to the existing DOE code and
therefore requires its scientific dependencies (including SciPy).
"""
from src.agents.mpc_supervisor.tools._compat import alias_package

alias_package(__name__, 'src.agents.mpc_supervisor.tools.doe', (
    'agent', 'config', 'doe_designer', 'parameter_explorer',
    'sensitivity_analyzer', 'results_analyzer',
))
