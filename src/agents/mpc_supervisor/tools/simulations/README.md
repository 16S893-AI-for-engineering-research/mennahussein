# Python simulation prototype

Canonical home: `src/agents/mpc_supervisor/tools/simulations/`.

`simple_3dof.py` moved here unchanged from `src/simulations/`. Despite its historic
name, it is a vertical-flight prototype, not a validated spatial 3-DOF or 6-DOF
plant. Its old package initializer contains aspirational TODOs, not proof of
implemented capabilities.

```python
from src.agents.mpc_supervisor.tools.simulations.simple_3dof import Simulator3DOF
```

Historical `src.simulations.simple_3dof` imports alias this same module. The
MATLAB planar baseline lives separately in `../matlab/`. Select and validate an
appropriate model and agree on units/interfaces before agent integration.
