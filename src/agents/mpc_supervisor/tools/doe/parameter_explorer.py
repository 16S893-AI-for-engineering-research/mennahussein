"""
Parameter Space Explorer - Manages parameter ranges and sampling strategies.

Provides utilities for:
- Defining parameter spaces with constraints
- Sampling strategies (uniform, normal, LHS, Sobol sequences)
- Parameter validation and normalization
- Space decomposition for parallel exploration
"""

import numpy as np
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass
from scipy.stats import qmc
import logging


@dataclass
class ParameterDefinition:
    """Definition of a single parameter in the design space."""
    name: str
    min_value: float
    max_value: float
    default_value: Optional[float] = None
    units: str = ""
    description: str = ""
    param_type: str = "continuous"  # continuous, discrete, categorical
    log_scale: bool = False
    
    def validate(self, value: float) -> bool:
        """Check if value is within valid range."""
        return self.min_value <= value <= self.max_value
    
    def normalize(self, value: float) -> float:
        """Normalize value to [0, 1] range."""
        if self.log_scale:
            log_min = np.log(self.min_value)
            log_max = np.log(self.max_value)
            return (np.log(value) - log_min) / (log_max - log_min)
        return (value - self.min_value) / (self.max_value - self.min_value)
    
    def denormalize(self, normalized_value: float) -> float:
        """Convert normalized value [0, 1] back to actual range."""
        if self.log_scale:
            log_min = np.log(self.min_value)
            log_max = np.log(self.max_value)
            return np.exp(log_min + normalized_value * (log_max - log_min))
        return self.min_value + normalized_value * (self.max_value - self.min_value)


class ParameterSpaceExplorer:
    """
    Manages parameter space exploration and sampling.
    
    Supports multiple sampling strategies:
    - Uniform random sampling
    - Latin Hypercube Sampling (LHS)
    - Sobol sequences (quasi-random)
    - Normal distribution sampling
    - Factorial designs
    - Custom sampling functions
    """
    
    def __init__(self, logger: Optional[logging.Logger] = None):
        """Initialize the parameter space explorer."""
        self.parameters: Dict[str, ParameterDefinition] = {}
        self.logger = logger or self._setup_logger()
        self.sampling_history = []
    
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
    
    def add_parameter(
        self,
        name: str,
        min_value: float,
        max_value: float,
        default_value: Optional[float] = None,
        units: str = "",
        description: str = "",
        param_type: str = "continuous",
        log_scale: bool = False
    ) -> None:
        """Add a parameter to the design space."""
        if default_value is None:
            default_value = (min_value + max_value) / 2
        
        param = ParameterDefinition(
            name=name,
            min_value=min_value,
            max_value=max_value,
            default_value=default_value,
            units=units,
            description=description,
            param_type=param_type,
            log_scale=log_scale
        )
        
        self.parameters[name] = param
        self.logger.debug(f"Added parameter: {name} [{min_value}, {max_value}]")
    
    def add_parameters_from_dict(
        self,
        params_dict: Dict[str, Dict[str, Any]]
    ) -> None:
        """
        Add multiple parameters from a dictionary.
        
        Example:
            {
                'mass': {'min': 1000, 'max': 5000, 'units': 'kg'},
                'isp': {'min': 250, 'max': 450, 'units': 's', 'log_scale': True}
            }
        """
        for name, spec in params_dict.items():
            self.add_parameter(
                name=name,
                min_value=spec.get('min', 0),
                max_value=spec.get('max', 1),
                default_value=spec.get('default'),
                units=spec.get('units', ''),
                description=spec.get('description', ''),
                param_type=spec.get('type', 'continuous'),
                log_scale=spec.get('log_scale', False)
            )
    
    def get_parameter_names(self) -> List[str]:
        """Get list of all parameter names."""
        return list(self.parameters.keys())
    
    def get_parameter_ranges(self) -> Dict[str, Tuple[float, float]]:
        """Get min/max for all parameters."""
        return {
            name: (p.min_value, p.max_value)
            for name, p in self.parameters.items()
        }
    
    def sample_uniform(self, n_samples: int, random_state: Optional[int] = None) -> np.ndarray:
        """
        Generate uniform random samples.
        
        Args:
            n_samples: Number of samples to generate
            random_state: Seed for reproducibility
        
        Returns:
            Array of shape (n_samples, n_parameters)
        """
        np.random.seed(random_state)
        n_params = len(self.parameters)
        samples_normalized = np.random.uniform(0, 1, (n_samples, n_params))
        
        samples = self._denormalize_samples(samples_normalized)
        self.sampling_history.append(('uniform', n_samples, random_state))
        return samples
    
    def sample_latin_hypercube(
        self,
        n_samples: int,
        random_state: Optional[int] = None
    ) -> np.ndarray:
        """
        Latin Hypercube Sampling (LHS) - ensures better space coverage.
        
        Args:
            n_samples: Number of samples
            random_state: Seed for reproducibility
        
        Returns:
            Array of shape (n_samples, n_parameters)
        """
        n_params = len(self.parameters)
        
        sampler = qmc.LatinHypercube(d=n_params, seed=random_state)
        samples_normalized = sampler.random(n=n_samples)
        
        samples = self._denormalize_samples(samples_normalized)
        self.sampling_history.append(('lhs', n_samples, random_state))
        self.logger.info(f"Generated {n_samples} LHS samples")
        return samples
    
    def sample_sobol(self, n_samples: int, random_state: Optional[int] = None) -> np.ndarray:
        """
        Sobol quasi-random sequence - deterministic low-discrepancy sampling.
        
        Args:
            n_samples: Number of samples
            random_state: Seed (used for scrambling)
        
        Returns:
            Array of shape (n_samples, n_parameters)
        """
        n_params = len(self.parameters)
        sampler = qmc.Sobol(d=n_params, seed=random_state, scramble=True)
        samples_normalized = sampler.random(n=n_samples)
        
        samples = self._denormalize_samples(samples_normalized)
        self.sampling_history.append(('sobol', n_samples, random_state))
        self.logger.info(f"Generated {n_samples} Sobol samples")
        return samples
    
    def sample_normal(
        self,
        n_samples: int,
        center: Optional[np.ndarray] = None,
        std_dev: float = 0.2,
        random_state: Optional[int] = None
    ) -> np.ndarray:
        """
        Normal distribution sampling around a center point.
        
        Args:
            n_samples: Number of samples
            center: Center of distribution (normalized coordinates [0,1])
            std_dev: Standard deviation in normalized space
            random_state: Seed for reproducibility
        
        Returns:
            Array of shape (n_samples, n_parameters)
        """
        if center is None:
            center = np.array([0.5] * len(self.parameters))
        
        np.random.seed(random_state)
        n_params = len(self.parameters)
        samples_normalized = np.random.normal(center, std_dev, (n_samples, n_params))
        samples_normalized = np.clip(samples_normalized, 0, 1)
        
        samples = self._denormalize_samples(samples_normalized)
        self.sampling_history.append(('normal', n_samples, random_state))
        return samples
    
    def sample_factorial(self, levels_per_param: int = 2) -> np.ndarray:
        """
        Full factorial design.
        
        Args:
            levels_per_param: Number of levels per parameter (default 2 for 2^k)
        
        Returns:
            Array with all factorial combinations
        """
        n_params = len(self.parameters)
        
        # Create levels for each parameter
        levels = np.linspace(0, 1, levels_per_param)
        
        # Create all combinations
        grids = np.meshgrid(*[levels] * n_params, indexing='ij')
        samples_normalized = np.column_stack([grid.ravel() for grid in grids])
        
        samples = self._denormalize_samples(samples_normalized)
        n_samples = levels_per_param ** n_params
        self.sampling_history.append(('factorial', n_samples, levels_per_param))
        self.logger.info(f"Generated {n_samples} factorial samples ({levels_per_param}^{n_params})")
        return samples
    
    def sample_fractional_factorial(
        self,
        resolution: str = 'IV',
        random_state: Optional[int] = None
    ) -> np.ndarray:
        """
        Fractional factorial design to reduce number of runs.
        
        Args:
            resolution: 'III', 'IV', or 'V'
            random_state: Seed for reproducibility
        
        Returns:
            Reduced set of factorial samples
        """
        # Simplified version - uses 2^(k-p) design
        n_params = len(self.parameters)
        
        # Resolution mapping to number of replicates reduction
        resolution_map = {'III': 2, 'IV': 1, 'V': 0}
        reduction = resolution_map.get(resolution, 1)
        
        base_samples = self.sample_factorial(2)
        
        # Keep every reduction-th sample
        if reduction > 0:
            base_samples = base_samples[::reduction]
        
        self.sampling_history.append(('frac_factorial', len(base_samples), resolution))
        self.logger.info(f"Generated {len(base_samples)} fractional factorial samples (resolution {resolution})")
        return base_samples
    
    def sample_one_at_a_time(
        self,
        baseline: Optional[np.ndarray] = None,
        perturbation: float = 0.1
    ) -> np.ndarray:
        """
        One-at-a-time (OAT) sampling for sensitivity analysis.
        
        Args:
            baseline: Baseline point (denormalized) - uses default if None
            perturbation: Fraction of parameter range to perturb
        
        Returns:
            Array with baseline + n*perturbations samples
        """
        if baseline is None:
            baseline = np.array([p.default_value for p in self.parameters.values()])
        
        n_params = len(self.parameters)
        samples = [baseline.copy()]
        
        param_names = list(self.parameters.keys())
        for i, param_name in enumerate(param_names):
            param = self.parameters[param_name]
            param_range = param.max_value - param.min_value
            perturbed = baseline.copy()
            perturbed[i] = baseline[i] + perturbation * param_range
            perturbed[i] = np.clip(perturbed[i], param.min_value, param.max_value)
            samples.append(perturbed)
        
        samples = np.array(samples)
        self.sampling_history.append(('oat', len(samples), perturbation))
        self.logger.info(f"Generated {len(samples)} OAT samples with {perturbation} perturbation")
        return samples
    
    def _denormalize_samples(self, samples_normalized: np.ndarray) -> np.ndarray:
        """Convert normalized samples [0,1] to actual parameter ranges."""
        samples = samples_normalized.copy()
        param_list = list(self.parameters.values())
        
        for i, param in enumerate(param_list):
            samples[:, i] = param.denormalize(samples_normalized[:, i])
        
        return samples
    
    def create_sample_dict(self, samples: np.ndarray) -> List[Dict[str, float]]:
        """Convert samples array to list of dictionaries."""
        param_names = self.get_parameter_names()
        sample_dicts = []
        
        for sample in samples:
            sample_dict = {name: value for name, value in zip(param_names, sample)}
            sample_dicts.append(sample_dict)
        
        return sample_dicts
    
    def get_sampling_statistics(self) -> Dict[str, Any]:
        """Get statistics about sampling history."""
        return {
            'total_samples': sum(count for _, count, _ in self.sampling_history),
            'sampling_methods': [method for method, _, _ in self.sampling_history],
            'history': self.sampling_history
        }
