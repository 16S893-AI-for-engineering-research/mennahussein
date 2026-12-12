"""Compatibility only. Implement engines under MPC supervisor tools, not here."""
from src.agents.mpc_supervisor.tools._compat import alias_package

alias_package(__name__, 'src.agents.mpc_supervisor.tools.engines')
