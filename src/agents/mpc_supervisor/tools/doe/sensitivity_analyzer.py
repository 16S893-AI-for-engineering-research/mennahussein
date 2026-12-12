"""
Sensitivity Analyzer - Performs various sensitivity analysis techniques.

Provides implementations of:
- One-at-a-Time (OAT) Analysis
- Morris screening
- Sobol Global Sensitivity Indices
- Tornado diagrams
- Correlation analysis
- Effect estimation
"""

import numpy as np
import logging
from typing import Dict, List, Tuple, Optional, Callable, Any
from dataclasses import dataclass
from scipy import stats
from collections import defaultdict


@dataclass
class SensitivityResult:
    """Container for sensitivity analysis results."""
    analysis_type: str
    parameter_names: List[str]
    sensitivity_indices: Dict[str, float]
    interactions: Optional[Dict[Tuple[str, str], float]] = None
    confidence_intervals: Optional[Dict[str, Tuple[float, float]]] = None
    ranking: Optional[List[str]] = None
    details: Dict[str, Any] = None
    
    def get_ranked_parameters(self) -> List[Tuple[str, float]]:
        """Get parameters ranked by sensitivity index."""
        return sorted(
            self.sensitivity_indices.items(),
            key=lambda x: abs(x[1]),
            reverse=True
        )


class SensitivityAnalyzer:
    """
    Performs sensitivity analysis on model outputs.
    
    Requires:
    - Parameter samples (from ParameterSpaceExplorer)
    - Model evaluation function (outputs for each sample)
    - Optional: baseline values for comparison
    """
    
    def __init__(self, logger: Optional[logging.Logger] = None):
        """Initialize the sensitivity analyzer."""
        self.logger = logger or self._setup_logger()
        self.analysis_cache = {}
    
    @staticmethod
    def _setup_logger() -> logging.Logger:
        logger = logging.getLogger(__name__)
        if not logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            )
            handler.setFormatter(formatter)
            logger.addHandler(handler)
        return logger
    
    def one_at_a_time_analysis(
        self,
        baseline_sample: np.ndarray,
        perturbation_samples: np.ndarray,
        baseline_output: float,
        perturbed_outputs: np.ndarray,
        parameter_names: List[str]
    ) -> SensitivityResult:
        """
        Perform One-at-a-Time (OAT) sensitivity analysis.
        
        Simple but effective method:
        - Vary one parameter at a time
        - Measure effect on output
        - Compare to baseline
        
        Args:
            baseline_sample: Baseline parameter vector
            perturbation_samples: Samples with single parameter varied
            baseline_output: Model output at baseline
            perturbed_outputs: Model outputs for each perturbation
            parameter_names: Names of parameters
        
        Returns:
            SensitivityResult with OAT indices
        """
        sensitivity_indices = {}
        effects = {}
        
        for i, param_name in enumerate(parameter_names):
            # Calculate absolute effect
            effect = perturbed_outputs[i] - baseline_output
            effects[param_name] = effect
            
            # Normalize by output magnitude
            if baseline_output != 0:
                relative_effect = effect / abs(baseline_output)
            else:
                relative_effect = effect
            
            sensitivity_indices[param_name] = relative_effect
        
        # Rank by absolute effect
        ranking = sorted(
            parameter_names,
            key=lambda x: abs(effects[x]),
            reverse=True
        )
        
        result = SensitivityResult(
            analysis_type='OAT',
            parameter_names=parameter_names,
            sensitivity_indices=sensitivity_indices,
            ranking=ranking,
            details={'effects': effects, 'baseline_output': baseline_output}
        )
        
        self.logger.info(f"OAT analysis complete. Top parameter: {ranking[0]}")
        return result
    
    def morris_screening(
        self,
        samples: np.ndarray,
        outputs: np.ndarray,
        parameter_names: List[str],
        num_trajectories: int = 10
    ) -> SensitivityResult:
        """
        Morris screening method for global sensitivity analysis.
        
        Efficient method for factor screening:
        - Tests effect of each parameter across parameter space
        - Calculates μ (mean effect) and σ (interaction/nonlinearity)
        - Identifies important parameters with few simulations
        
        Args:
            samples: Parameter samples (output from Morris design)
            outputs: Model outputs for each sample
            parameter_names: Names of parameters
            num_trajectories: Number of Morris trajectories
        
        Returns:
            SensitivityResult with Morris indices (μ, σ)
        """
        n_params = len(parameter_names)
        samples_per_traj = n_params + 1
        n_samples = len(samples)
        
        mu_values = defaultdict(list)
        sigma_values = defaultdict(list)
        
        # Process each trajectory
        for traj_idx in range(min(num_trajectories, n_samples // samples_per_traj)):
            start_idx = traj_idx * samples_per_traj
            end_idx = start_idx + samples_per_traj
            
            if end_idx > n_samples:
                break
            
            traj_samples = samples[start_idx:end_idx]
            traj_outputs = outputs[start_idx:end_idx]
            
            # Calculate elementary effects for each parameter
            for param_idx in range(n_params):
                # Find samples that differ only in parameter param_idx
                diffs = np.abs(np.diff(traj_samples[:, param_idx]))
                effect_indices = np.where(diffs > 0)[0]
                
                if len(effect_indices) > 0:
                    for idx in effect_indices:
                        output_change = traj_outputs[idx + 1] - traj_outputs[idx]
                        param_change = traj_samples[idx + 1, param_idx] - traj_samples[idx, param_idx]
                        
                        if param_change != 0:
                            elementary_effect = output_change / param_change
                            mu_values[parameter_names[param_idx]].append(elementary_effect)
        
        # Calculate μ and σ for each parameter
        sensitivity_indices = {}
        confidence_intervals = {}
        
        for param_name in parameter_names:
            effects = mu_values.get(param_name, [0])
            mu = np.mean(np.abs(effects))
            sigma = np.std(effects)
            sensitivity_indices[param_name] = mu
            confidence_intervals[param_name] = (mu - sigma, mu + sigma)
        
        # Rank by μ value
        ranking = sorted(
            parameter_names,
            key=lambda x: sensitivity_indices[x],
            reverse=True
        )
        
        result = SensitivityResult(
            analysis_type='Morris',
            parameter_names=parameter_names,
            sensitivity_indices=sensitivity_indices,
            confidence_intervals=confidence_intervals,
            ranking=ranking,
            details={'mu_values': dict(mu_values), 'sigma_values': dict(sigma_values)}
        )
        
        self.logger.info(f"Morris screening complete. Top parameter: {ranking[0]}")
        return result
    
    def sobol_indices(
        self,
        samples_a: np.ndarray,
        samples_b: np.ndarray,
        outputs_a: np.ndarray,
        outputs_b: np.ndarray,
        outputs_ab: np.ndarray,
        parameter_names: List[str]
    ) -> SensitivityResult:
        """
        Calculate Sobol global sensitivity indices.
        
        Measures:
        - S1: First-order effects (direct influence)
        - ST: Total effects (includes interactions)
        
        Requires three sets of samples:
        - A: Initial sample matrix
        - B: Second sample matrix
        - AB: Matrix with B replaced by A column-by-column
        
        Args:
            samples_a, samples_b, samples_ab: Parameter samples
            outputs_a, outputs_b, outputs_ab: Model outputs
            parameter_names: Names of parameters
        
        Returns:
            SensitivityResult with first-order and total indices
        """
        n_params = len(parameter_names)
        n_samples = len(samples_a)
        
        # Calculate mean outputs
        f0_squared = np.mean(outputs_a) * np.mean(outputs_b)
        var_y = np.var(np.concatenate([outputs_a, outputs_b]))
        
        sensitivity_indices = {}
        total_indices = {}
        
        for i in range(n_params):
            # First-order index: S1_i = Var(E[Y|X_i]) / Var(Y)
            # Approximated as: mean((f_b - f_ab_i) * f_a) / var(Y)
            s1_numerator = np.mean((outputs_b - outputs_ab[:, i]) * outputs_a)
            s1 = s1_numerator / var_y if var_y > 0 else 0
            sensitivity_indices[parameter_names[i]] = max(0, s1)
            
            # Total index: ST_i = E[Var(Y|X_i)] / Var(Y)
            # Approximated as: 1 - mean((f_a - f_ab_i)^2) / (2 * var(Y))
            st_numerator = np.mean((outputs_a - outputs_ab[:, i]) ** 2)
            st = 1 - (st_numerator / (2 * var_y)) if var_y > 0 else 0
            total_indices[parameter_names[i]] = max(0, st)
        
        # Rank by first-order index
        ranking = sorted(
            parameter_names,
            key=lambda x: sensitivity_indices[x],
            reverse=True
        )
        
        result = SensitivityResult(
            analysis_type='Sobol',
            parameter_names=parameter_names,
            sensitivity_indices=sensitivity_indices,
            ranking=ranking,
            details={'total_indices': total_indices, 'variance': var_y}
        )
        
        self.logger.info(f"Sobol analysis complete. Top parameter: {ranking[0]}")
        return result
    
    def correlation_analysis(
        self,
        samples: np.ndarray,
        outputs: np.ndarray,
        parameter_names: List[str]
    ) -> SensitivityResult:
        """
        Correlation-based sensitivity analysis.
        
        Calculates:
        - Pearson correlation coefficients
        - Spearman rank correlations
        - Partial correlation coefficients
        
        Args:
            samples: Parameter samples (n_samples x n_params)
            outputs: Model outputs (n_samples,)
            parameter_names: Names of parameters
        
        Returns:
            SensitivityResult with correlation coefficients
        """
        sensitivity_indices = {}
        confidence_intervals = {}
        
        n_samples = len(samples)
        
        for i, param_name in enumerate(parameter_names):
            # Pearson correlation
            correlation, p_value = stats.pearsonr(samples[:, i], outputs)
            sensitivity_indices[param_name] = correlation
            
            # Approximate 95% confidence interval
            fisher_z = 0.5 * np.log((1 + correlation) / (1 - correlation + 1e-10))
            se = 1.0 / np.sqrt(n_samples - 3)
            ci_lower = np.tanh(fisher_z - 1.96 * se)
            ci_upper = np.tanh(fisher_z + 1.96 * se)
            confidence_intervals[param_name] = (ci_lower, ci_upper)
        
        # Rank by absolute correlation
        ranking = sorted(
            parameter_names,
            key=lambda x: abs(sensitivity_indices[x]),
            reverse=True
        )
        
        result = SensitivityResult(
            analysis_type='Correlation',
            parameter_names=parameter_names,
            sensitivity_indices=sensitivity_indices,
            confidence_intervals=confidence_intervals,
            ranking=ranking
        )
        
        self.logger.info(f"Correlation analysis complete. Top parameter: {ranking[0]}")
        return result
    
    def regression_based_sensitivity(
        self,
        samples: np.ndarray,
        outputs: np.ndarray,
        parameter_names: List[str]
    ) -> SensitivityResult:
        """
        Regression-based sensitivity using standardized coefficients.
        
        Fits linear model: y = β0 + Σ(βi * xi)
        Returns standardized coefficients as sensitivity indices.
        
        Args:
            samples: Parameter samples (n_samples x n_params)
            outputs: Model outputs (n_samples,)
            parameter_names: Names of parameters
        
        Returns:
            SensitivityResult with regression coefficients
        """
        # Normalize samples and outputs
        samples_norm = (samples - np.mean(samples, axis=0)) / np.std(samples, axis=0)
        outputs_norm = (outputs - np.mean(outputs)) / np.std(outputs)
        
        # Add intercept column
        X = np.column_stack([np.ones(len(samples)), samples_norm])
        
        # Solve least squares
        coeffs, _, _, _ = np.linalg.lstsq(X, outputs_norm, rcond=None)
        
        sensitivity_indices = {}
        for i, param_name in enumerate(parameter_names):
            sensitivity_indices[param_name] = coeffs[i + 1]  # Skip intercept
        
        # Rank by absolute coefficient
        ranking = sorted(
            parameter_names,
            key=lambda x: abs(sensitivity_indices[x]),
            reverse=True
        )
        
        result = SensitivityResult(
            analysis_type='Regression',
            parameter_names=parameter_names,
            sensitivity_indices=sensitivity_indices,
            ranking=ranking,
            details={'r_squared': self._calculate_r_squared(X, outputs_norm, coeffs)}
        )
        
        self.logger.info(f"Regression analysis complete. Top parameter: {ranking[0]}")
        return result
    
    @staticmethod
    def _calculate_r_squared(X, y, coeffs):
        """Calculate R-squared for regression model."""
        y_pred = X @ coeffs
        ss_res = np.sum((y - y_pred) ** 2)
        ss_tot = np.sum((y - np.mean(y)) ** 2)
        return 1 - (ss_res / ss_tot) if ss_tot > 0 else 0
    
    def tornado_diagram_data(
        self,
        samples: np.ndarray,
        outputs: np.ndarray,
        parameter_names: List[str]
    ) -> Dict[str, Tuple[float, float]]:
        """
        Generate data for tornado diagram.
        
        Shows range of output variation for each parameter.
        
        Args:
            samples: Parameter samples
            outputs: Model outputs
            parameter_names: Parameter names
        
        Returns:
            Dict mapping parameter names to (min_impact, max_impact)
        """
        impacts = {}
        
        for i, param_name in enumerate(parameter_names):
            # Get outputs for low and high values of this parameter
            param_values = samples[:, i]
            low_threshold = np.percentile(param_values, 25)
            high_threshold = np.percentile(param_values, 75)
            
            low_outputs = outputs[param_values <= low_threshold]
            high_outputs = outputs[param_values >= high_threshold]
            
            if len(low_outputs) > 0 and len(high_outputs) > 0:
                min_impact = np.mean(low_outputs)
                max_impact = np.mean(high_outputs)
                impacts[param_name] = (min_impact, max_impact)
        
        return impacts
