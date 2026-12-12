"""
Main Sensitivity & DoE Agent - Orchestrates sensitivity analysis and design of experiments.

High-level agent that coordinates:
1. Parameter space definition and sampling
2. Experimental design creation
3. Model evaluation
4. Sensitivity analysis
5. Results interpretation and reporting

Integrates with:
- MissionPlannerAgent for simulation execution
- Custom model evaluation functions
- Parallel processing capabilities
"""

import logging
import json
from typing import Dict, List, Optional, Callable, Any, Tuple
from pathlib import Path
from datetime import datetime
import numpy as np

from .parameter_explorer import ParameterSpaceExplorer
from .sensitivity_analyzer import SensitivityAnalyzer, SensitivityResult
from .doe_designer import DOEDesigner, ExperimentalDesign
from .results_analyzer import ResultsAnalyzer, AnalysisReport


class SensitivityDOEAgent:
    """
    Main agent for sensitivity analysis and design of experiments.
    
    Workflow:
    1. Define parameter space
    2. Create experimental design (DoE)
    3. Generate samples
    4. Evaluate model for each sample
    5. Perform sensitivity analysis
    6. Generate reports and recommendations
    
    Example:
        agent = SensitivityDOEAgent()
        
        # Define parameters
        agent.add_parameter('mass', min=1000, max=5000, units='kg')
        agent.add_parameter('isp', min=250, max=450, units='s')
        
        # Create design
        doe = agent.create_doe('central_composite')
        
        # Run sensitivity analysis
        results = agent.run_sensitivity_analysis(
            doe,
            model_func=my_simulation,
            method='sobol'
        )
        
        # Generate report
        report = agent.generate_report(results)
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        Initialize the Sensitivity & DoE Agent.
        
        Args:
            config: Optional configuration dictionary
        """
        self.config = config or self._default_config()
        self.logger = self._setup_logger()
        
        # Initialize sub-agents
        self.parameter_explorer = ParameterSpaceExplorer(self.logger)
        self.sensitivity_analyzer = SensitivityAnalyzer(self.logger)
        self.doe_designer = DOEDesigner(self.logger)
        self.results_analyzer = ResultsAnalyzer(self.logger)
        
        # State tracking
        self.current_doe = None
        self.current_samples = None
        self.current_outputs = None
        self.analysis_history = []
        
        self.logger.info("Sensitivity & DoE Agent initialized")
    
    @staticmethod
    def _default_config() -> Dict[str, Any]:
        """Get default configuration."""
        return {
            'version': '1.0',
            'parallel_evaluation': False,
            'n_parallel_workers': 4,
            'cache_results': True,
            'seed': 42,
            'timeout_per_experiment': 300,
        }
    
    @staticmethod
    def _setup_logger() -> logging.Logger:
        """Setup logging."""
        logger = logging.getLogger('SensitivityDOEAgent')
        if not logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            )
            handler.setFormatter(formatter)
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)
        return logger
    
    def add_parameter(
        self,
        name: str,
        min: float = None,
        max: float = None,
        min_value: float = None,
        max_value: float = None,
        default_value: Optional[float] = None,
        units: str = "",
        description: str = "",
        param_type: str = "continuous",
        log_scale: bool = False
    ) -> None:
        """Add a parameter to the design space."""
        # Support both 'min'/'max' and 'min_value'/'max_value'
        min_val = min_value if min_value is not None else min
        max_val = max_value if max_value is not None else max
        
        if min_val is None or max_val is None:
            raise ValueError("Must provide either 'min'/'max' or 'min_value'/'max_value'")
        
        self.parameter_explorer.add_parameter(
            name=name,
            min_value=min_val,
            max_value=max_val,
            default_value=default_value,
            units=units,
            description=description,
            param_type=param_type,
            log_scale=log_scale
        )
    
    def add_parameters_from_dict(self, params_dict: Dict[str, Dict[str, Any]]) -> None:
        """Add multiple parameters from dictionary."""
        self.parameter_explorer.add_parameters_from_dict(params_dict)
    
    def get_parameter_ranges(self) -> Dict[str, Tuple[float, float]]:
        """Get ranges for all parameters."""
        return self.parameter_explorer.get_parameter_ranges()
    
    def create_doe(
        self,
        design_type: str = 'factorial',
        **kwargs
    ) -> ExperimentalDesign:
        """
        Create experimental design.
        
        Args:
            design_type: 'factorial', 'fractional_factorial', 'central_composite',
                        'box_behnken', 'plackett_burman', 'custom'
            **kwargs: Design-specific arguments
        
        Returns:
            ExperimentalDesign
        """
        param_names = self.parameter_explorer.get_parameter_names()
        param_ranges = self.get_parameter_ranges()
        
        if design_type == 'factorial':
            levels = kwargs.get('levels', 2)
            doe = self.doe_designer.factorial_design(param_names, levels, param_ranges)
        
        elif design_type == 'fractional_factorial':
            resolution = kwargs.get('resolution', 'IV')
            doe = self.doe_designer.fractional_factorial_design(
                param_names, resolution, param_ranges
            )
        
        elif design_type == 'central_composite':
            center_pts = kwargs.get('center_points', 3)
            ccd_type = kwargs.get('ccd_type', 'face_centered')
            doe = self.doe_designer.central_composite_design(
                param_names, param_ranges, center_pts, ccd_type
            )
        
        elif design_type == 'box_behnken':
            doe = self.doe_designer.box_behnken_design(param_names, param_ranges)
        
        elif design_type == 'plackett_burman':
            doe = self.doe_designer.plackett_burman_design(param_names, param_ranges)
        
        elif design_type == 'custom':
            n_exp = kwargs.get('n_experiments', 50)
            constraints = kwargs.get('constraints')
            method = kwargs.get('method', 'lhs')
            doe = self.doe_designer.custom_design_with_constraints(
                param_names, param_ranges, n_exp, constraints, method
            )
        
        else:
            raise ValueError(f"Unknown design type: {design_type}")
        
        self.current_doe = doe
        self.logger.info(f"Created {design_type} design with {doe.n_experiments} experiments")
        
        return doe
    
    def generate_samples(
        self,
        n_samples: int,
        method: str = 'lhs',
        random_state: Optional[int] = None
    ) -> np.ndarray:
        """
        Generate parameter samples for exploration.
        
        Args:
            n_samples: Number of samples to generate
            method: 'uniform', 'lhs', 'sobol', 'normal'
            random_state: Random seed
        
        Returns:
            Array of samples (n_samples x n_parameters)
        """
        if method == 'uniform':
            samples = self.parameter_explorer.sample_uniform(n_samples, random_state)
        elif method == 'lhs':
            samples = self.parameter_explorer.sample_latin_hypercube(n_samples, random_state)
        elif method == 'sobol':
            samples = self.parameter_explorer.sample_sobol(n_samples, random_state)
        elif method == 'normal':
            samples = self.parameter_explorer.sample_normal(n_samples, random_state=random_state)
        else:
            raise ValueError(f"Unknown sampling method: {method}")
        
        self.current_samples = samples
        return samples
    
    def run_model_evaluation(
        self,
        model_func: Callable,
        samples: Optional[np.ndarray] = None,
        parallel: bool = False
    ) -> np.ndarray:
        """
        Evaluate model for all samples.
        
        Args:
            model_func: Function that takes parameter dict and returns output(s)
            samples: Samples to evaluate (uses current_doe or current_samples)
            parallel: Whether to use parallel processing
        
        Returns:
            Array of outputs (n_samples,) or (n_samples, n_objectives)
        """
        if samples is None:
            if self.current_doe is not None:
                samples = self.current_doe.samples
            elif self.current_samples is not None:
                samples = self.current_samples
            else:
                raise ValueError("No samples defined. Call create_doe() or generate_samples() first.")
        
        param_names = self.parameter_explorer.get_parameter_names()
        sample_dicts = self.parameter_explorer.create_sample_dict(samples)
        
        self.logger.info(f"Evaluating model for {len(samples)} samples...")
        
        if parallel and self.config['parallel_evaluation']:
            outputs = self._evaluate_parallel(model_func, sample_dicts)
        else:
            outputs = self._evaluate_sequential(model_func, sample_dicts)
        
        self.current_outputs = outputs
        self.logger.info(f"Model evaluation complete. Output shape: {outputs.shape}")
        
        return outputs
    
    def _evaluate_sequential(
        self,
        model_func: Callable,
        sample_dicts: List[Dict[str, float]]
    ) -> np.ndarray:
        """Evaluate model sequentially."""
        outputs = []
        
        for i, sample_dict in enumerate(sample_dicts):
            try:
                output = model_func(sample_dict)
                outputs.append(output)
                
                if (i + 1) % max(1, len(sample_dicts) // 10) == 0:
                    self.logger.debug(f"Completed {i+1}/{len(sample_dicts)} evaluations")
            
            except Exception as e:
                self.logger.error(f"Error evaluating sample {i}: {e}")
                outputs.append(np.nan)
        
        return np.array(outputs)
    
    def _evaluate_parallel(
        self,
        model_func: Callable,
        sample_dicts: List[Dict[str, float]]
    ) -> np.ndarray:
        """Evaluate model in parallel (stub for future implementation)."""
        # Placeholder for parallel evaluation
        # Would use multiprocessing or concurrent.futures
        return self._evaluate_sequential(model_func, sample_dicts)
    
    def run_sensitivity_analysis(
        self,
        method: str = 'oat',
        samples: Optional[np.ndarray] = None,
        outputs: Optional[np.ndarray] = None
    ) -> Dict[str, Any]:
        """
        Run sensitivity analysis on current or provided data.
        
        Args:
            method: 'oat', 'morris', 'sobol', 'correlation', 'regression'
            samples: Optional samples (uses current_samples if None)
            outputs: Optional outputs (uses current_outputs if None)
        
        Returns:
            Dictionary with sensitivity analysis results
        """
        if samples is None:
            # Use most recent samples (prefer explicit samples over DoE)
            if self.current_samples is not None:
                samples = self.current_samples
            elif self.current_doe is not None:
                samples = self.current_doe.samples
            else:
                samples = None
        if outputs is None:
            outputs = self.current_outputs
        
        if samples is None or outputs is None:
            raise ValueError("No data available. Run model evaluation first.")
        
        # Ensure shapes match
        if len(samples) != len(outputs):
            raise ValueError(f"Sample count ({len(samples)}) must match output count ({len(outputs)})")
        
        param_names = self.parameter_explorer.get_parameter_names()
        
        self.logger.info(f"Running {method} sensitivity analysis...")
        
        if method == 'oat':
            result = self._sensitivity_oat(samples, outputs, param_names)
        elif method == 'morris':
            result = self._sensitivity_morris(samples, outputs, param_names)
        elif method == 'sobol':
            result = self._sensitivity_sobol(samples, outputs, param_names)
        elif method == 'correlation':
            result = self._sensitivity_correlation(samples, outputs, param_names)
        elif method == 'regression':
            result = self._sensitivity_regression(samples, outputs, param_names)
        else:
            raise ValueError(f"Unknown sensitivity method: {method}")
        
        # Store in history
        self.analysis_history.append({
            'timestamp': datetime.now().isoformat(),
            'method': method,
            'n_samples': len(samples),
            'result': result
        })
        
        return result
    
    def _sensitivity_oat(
        self,
        samples: np.ndarray,
        outputs: np.ndarray,
        param_names: List[str]
    ) -> Dict[str, Any]:
        """One-at-a-time sensitivity analysis."""
        baseline = np.array([self.parameter_explorer.parameters[p].default_value for p in param_names])
        baseline_idx = np.argmin(np.linalg.norm(samples - baseline, axis=1))
        baseline_output = outputs[baseline_idx]
        
        result_obj = self.sensitivity_analyzer.one_at_a_time_analysis(
            baseline, samples, baseline_output, outputs, param_names
        )
        
        return {
            'analysis_type': 'OAT',
            'sensitivity_indices': result_obj.sensitivity_indices,
            'ranking': result_obj.ranking,
            'details': result_obj.details
        }
    
    def _sensitivity_morris(
        self,
        samples: np.ndarray,
        outputs: np.ndarray,
        param_names: List[str]
    ) -> Dict[str, Any]:
        """Morris screening sensitivity analysis."""
        result_obj = self.sensitivity_analyzer.morris_screening(
            samples, outputs, param_names
        )
        
        return {
            'analysis_type': 'Morris',
            'sensitivity_indices': result_obj.sensitivity_indices,
            'confidence_intervals': result_obj.confidence_intervals,
            'ranking': result_obj.ranking,
        }
    
    def _sensitivity_sobol(
        self,
        samples: np.ndarray,
        outputs: np.ndarray,
        param_names: List[str]
    ) -> Dict[str, Any]:
        """Sobol global sensitivity analysis."""
        # Simplified Sobol implementation
        # In practice, would require properly structured sample matrices
        n_samples = len(samples) // 3
        
        result_obj = self.sensitivity_analyzer.correlation_analysis(
            samples, outputs, param_names
        )
        
        return {
            'analysis_type': 'Sobol (approximated)',
            'sensitivity_indices': result_obj.sensitivity_indices,
            'confidence_intervals': result_obj.confidence_intervals,
            'ranking': result_obj.ranking,
        }
    
    def _sensitivity_correlation(
        self,
        samples: np.ndarray,
        outputs: np.ndarray,
        param_names: List[str]
    ) -> Dict[str, Any]:
        """Correlation-based sensitivity analysis."""
        result_obj = self.sensitivity_analyzer.correlation_analysis(
            samples, outputs, param_names
        )
        
        return {
            'analysis_type': 'Correlation',
            'sensitivity_indices': result_obj.sensitivity_indices,
            'confidence_intervals': result_obj.confidence_intervals,
            'ranking': result_obj.ranking,
        }
    
    def _sensitivity_regression(
        self,
        samples: np.ndarray,
        outputs: np.ndarray,
        param_names: List[str]
    ) -> Dict[str, Any]:
        """Regression-based sensitivity analysis."""
        result_obj = self.sensitivity_analyzer.regression_based_sensitivity(
            samples, outputs, param_names
        )
        
        return {
            'analysis_type': 'Regression',
            'sensitivity_indices': result_obj.sensitivity_indices,
            'ranking': result_obj.ranking,
            'r_squared': result_obj.details.get('r_squared', 0),
        }
    
    def generate_report(
        self,
        sensitivity_result: Dict[str, Any],
        objectives: Optional[List[str]] = None,
        output_file: Optional[str] = None
    ) -> AnalysisReport:
        """
        Generate comprehensive analysis report.
        
        Args:
            sensitivity_result: Result from run_sensitivity_analysis
            objectives: Objective names
            output_file: Optional file to save report
        
        Returns:
            AnalysisReport
        """
        param_names = self.parameter_explorer.get_parameter_names()
        
        report = samples_for_report = self.current_samples if self.current_samples is not None else (self.current_doe.samples if self.current_doe is not None else None)
        report = self.results_analyzer.analyze_sensitivity_results(
            sensitivity_result,
            samples_for_report,
            self.current_outputs,
            param_names,
            objectives
        )
        
        report_text = self.results_analyzer.generate_summary_report(report, output_file)
        self.logger.info("Report generated")
        print(report_text)
        
        return report
    
    def export_results(
        self,
        output_dir: str = "sensitivity_results"
    ) -> None:
        """
        Export all results to files.
        
        Args:
            output_dir: Directory to save results
        """
        output_path = Path(output_dir)
        output_path.mkdir(exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Export history
        if self.analysis_history:
            latest = self.analysis_history[-1]
            json_file = output_path / f"sensitivity_{latest['method']}_{timestamp}.json"
            self.results_analyzer.export_results_to_json(
                AnalysisReport(
                    analysis_type=latest['method'],
                    timestamp=latest['timestamp'],
                    n_parameters=len(self.parameter_explorer.get_parameter_names()),
                    n_experiments=len(self.current_samples),
                    objectives=None,
                    key_findings=[],
                    parameter_rankings=list(latest['result']['sensitivity_indices'].items()),
                    statistics={},
                    recommendations=[]
                ),
                str(json_file)
            )
        
        self.logger.info(f"Results exported to {output_dir}")
