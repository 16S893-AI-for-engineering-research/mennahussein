"""Compatibility only; simulation implementations belong to MPC supervisor tools."""
from src.agents.mpc_supervisor.tools._compat import alias_package

alias_package(__name__, 'src.agents.mpc_supervisor.tools.simulations', ('simple_3dof',))
