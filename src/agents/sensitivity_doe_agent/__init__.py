"""Historical import alias; DOE code is now MPC-owned, not a peer LLM agent."""
from src.agents.mpc_supervisor.tools._compat import alias_package

alias_package(__name__, 'src.agents.mpc_supervisor.tools.doe', (
    'agent', 'config', 'doe_designer', 'parameter_explorer',
    'sensitivity_analyzer', 'results_analyzer',
))
