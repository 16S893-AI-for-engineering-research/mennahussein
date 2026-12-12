"""
Sensitivity Analysis & Design of Experiments (DoE) Agent

A specialized agent for performing sensitivity analysis and design of experiments
on rocket mission parameters. Integrates with the main simulation infrastructure
to explore parameter spaces, identify critical drivers, and optimize designs.

Architecture:
    - ParameterSpaceExplorer: Manages parameter ranges and sampling strategies
    - SensitivityAnalyzer: Performs various sensitivity analysis techniques
    - DOEDesigner: Creates and manages experimental designs
    - ResultsAnalyzer: Analyzes and visualizes results
    - SensitivityDOEAgent: Main orchestrator

Key Capabilities:
    1. One-at-a-time (OAT) sensitivity analysis
    2. Global sensitivity analysis (Sobol, Morris screening)
    3. Factorial and fractional factorial designs
    4. Latin Hypercube Sampling (LHS)
    5. Response Surface Methodology (RSM)
    6. Multi-objective optimization support
    7. Interactive result visualization
    8. Parallel execution support

Usage Example:
    from src.agents.sensitivity_doe_agent import SensitivityDOEAgent
    
    agent = SensitivityDOEAgent()
    
    # Define parameter space
    params = {
        'launch_mass': {'min': 10000, 'max': 20000, 'units': 'kg'},
        'specific_impulse': {'min': 250, 'max': 450, 'units': 's'},
        'burn_time': {'min': 60, 'max': 300, 'units': 's'},
        'nozzle_area': {'min': 0.1, 'max': 2.0, 'units': 'm2'},
    }
    
    # Create experimental design
    design = agent.create_doe_design(
        parameters=params,
        design_type='central_composite',
        objectives=['max_altitude', 'min_fuel_use', 'landing_accuracy']
    )
    
    # Run sensitivity analysis
    results = agent.run_sensitivity_analysis(
        design=design,
        analysis_type='global_sobol',
        num_samples=1000
    )
    
    # Analyze results
    report = agent.analyze_results(results, visualize=True)
"""

from .agent import SensitivityDOEAgent
from .parameter_explorer import ParameterSpaceExplorer
from .sensitivity_analyzer import SensitivityAnalyzer
from .doe_designer import DOEDesigner
from .results_analyzer import ResultsAnalyzer

__all__ = [
    'SensitivityDOEAgent',
    'ParameterSpaceExplorer',
    'SensitivityAnalyzer',
    'DOEDesigner',
    'ResultsAnalyzer',
]
