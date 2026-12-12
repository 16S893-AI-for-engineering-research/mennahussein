# Python MPC prototype

Canonical home: `src/agents/mpc_supervisor/tools/mpc/`.

`simple_mpc.py` moved here unchanged from `src/mpc/`. It is an older Python
prototype, not a validated controller or the new MPC agent's solver adapter.

```python
from src.agents.mpc_supervisor.tools.mpc.simple_mpc import SimpleMPCOptimizer
```

Historical `src.mpc.simple_mpc` imports forward to this exact module/class.
Do not put new implementations at the old path.

The standalone MATLAB trajectory baseline is in [`../matlab/`](../matlab/README.md).
Both implementations are MPC-owned but remain separate models with different
interfaces; consolidation does not establish numerical equivalence or integrate
either with the agent's tool registry.
