"""Layout and compatibility tests for the single MPC-owned scientific tree."""
import importlib
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
AGENTS = ROOT / 'src' / 'agents'
TOOLS = AGENTS / 'mpc_supervisor' / 'tools'


class AgentLayoutTests(unittest.TestCase):
    def test_agent_packages_live_under_src_agents(self):
        for name in ['orchestrator', 'mpc_supervisor', 'lv_failure_database',
                     'control', 'mission_planner']:
            module = importlib.import_module('src.agents.' + name)
            self.assertTrue(Path(module.__file__).resolve().is_relative_to(AGENTS))

    def test_scientific_packages_are_mpc_owned(self):
        for name in ['engines', 'doe', 'mpc', 'simulations']:
            self.assertTrue((TOOLS / name / '__init__.py').is_file())
        self.assertTrue((TOOLS / 'doe/agent.py').is_file())
        self.assertTrue((TOOLS / 'mpc/simple_mpc.py').is_file())
        self.assertTrue((TOOLS / 'simulations/simple_3dof.py').is_file())
        self.assertFalse((ROOT / 'Agentic').exists())

    def test_old_locations_have_only_forwarders(self):
        for relative in ['src/engines', 'src/doe', 'src/mpc', 'src/simulations',
                         'src/agents/sensitivity_doe_agent']:
            old = ROOT / relative
            files = [p.relative_to(old).as_posix() for p in old.rglob('*.py')]
            self.assertEqual(files, ['__init__.py'])
            self.assertIn('alias_package', (old / '__init__.py').read_text())

    def test_engine_alias_is_same_module(self):
        new = importlib.import_module('src.agents.mpc_supervisor.tools.engines')
        old = importlib.import_module('src.engines')
        self.assertIs(old, new)

    @unittest.skipUnless(importlib.util.find_spec('numpy'), 'Legacy Python prototypes require NumPy')
    def test_python_prototype_aliases_preserve_class_identity(self):
        for old_name, new_name, class_name in [
            ('src.mpc.simple_mpc', 'mpc.simple_mpc', 'SimpleMPCOptimizer'),
            ('src.simulations.simple_3dof', 'simulations.simple_3dof', 'Simulator3DOF'),
        ]:
            canonical = importlib.import_module('src.agents.mpc_supervisor.tools.' + new_name)
            legacy = importlib.import_module(old_name)
            self.assertIs(legacy, canonical)
            self.assertIs(getattr(legacy, class_name), getattr(canonical, class_name))

    @unittest.skipUnless(importlib.util.find_spec('scipy'), 'Existing DOE code requires SciPy (not installed)')
    def test_doe_aliases_preserve_module_identity(self):
        canonical = importlib.import_module('src.agents.mpc_supervisor.tools.doe')
        for old_name in ['src.doe', 'src.agents.sensitivity_doe_agent']:
            self.assertIs(importlib.import_module(old_name), canonical)
            for child in ['agent', 'config', 'parameter_explorer', 'doe_designer',
                          'results_analyzer', 'sensitivity_analyzer']:
                self.assertIs(importlib.import_module(old_name + '.' + child),
                              importlib.import_module(canonical.__name__ + '.' + child))

    def test_agents_import_without_scientific_dependencies(self):
        code = f'''
import sys
sys.path.insert(0, {str(ROOT)!r})
from src.agents.orchestrator import Orchestrator
from src.agents.mpc_supervisor import MPCAgent
assert 'scipy' not in sys.modules
assert 'numpy' not in sys.modules
'''
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run([sys.executable, '-c', code], cwd=tmp,
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_matlab_sources_and_tests_are_owned_by_mpc_agent(self):
        matlab = TOOLS / 'matlab'
        expected = {'run_three_dof_sim.m', 'three_dof_traj_model.m',
                    'three_dof_default_params.m', 'three_dof_dynamics.m',
                    'three_dof_propulsion.m'}
        self.assertEqual({p.name for p in matlab.glob('*.m')}, expected)
        self.assertTrue((matlab / 'tests/test_three_dof_traj_model.m').is_file())
        self.assertTrue((matlab / 'README.md').is_file())
        self.assertFalse(list((ROOT / 'src/mpc').rglob('*.m')))

    def test_guidance_loads_from_roles(self):
        from src.agents.control.guidance import system_prompt
        self.assertIn('MPC supervisor role', system_prompt('mpc_supervisor'))
        self.assertIn('Orchestrator role', system_prompt('orchestrator'))


if __name__ == '__main__':
    unittest.main()
