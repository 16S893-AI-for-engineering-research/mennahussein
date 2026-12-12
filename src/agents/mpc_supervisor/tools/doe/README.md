# DOE and sensitivity tools

Canonical home: `src/agents/mpc_supervisor/tools/doe/`.

This is the existing implementation formerly in
`src/agents/sensitivity_doe_agent/`. Its historical `SensitivityDOEAgent` class
name is retained for compatibility; the implementation is Python numerical
workflow code, not a separately configured LLM subagent. No algorithms were
changed in this consolidation.

```python
from src.agents.mpc_supervisor.tools.doe import SensitivityDOEAgent
from src.agents.mpc_supervisor.tools.doe.config import get_rocket_parameters
```

Modules: parameter exploration, DOE design, sensitivity analysis, results
analysis and configuration. NumPy and SciPy are dependencies; SciPy is installed
(see requirements.txt). `failure_cases.py` is the new simple-v1 failure-case sampler. Relocation does not establish the scientific
validity of the existing algorithms or register an agent-callable DOE tool.

## Consolidated older placeholder scope

The former `src/doe/__init__.py` was a placeholder listing factorial design,
Latin-hypercube sampling, parameter sensitivity, failure injection and response
surface work. The actual DOE implementation is now colocated here rather than
leaving two competing implementation roots. Verify each capability against its
code and tests before claiming it is implemented; especially do not infer a
validated failure-injection model from that old TODO list.

Historical `src.doe.*` and `src.agents.sensitivity_doe_agent.*` imports are
compatibility aliases to these same modules, not copied implementations.
