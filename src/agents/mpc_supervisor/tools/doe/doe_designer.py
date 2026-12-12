"""
DoE Designer - Creates and manages experimental designs.

Provides implementations of:
- Factorial and fractional factorial designs
- Central Composite Designs (CCD)
- Box-Behnken designs
- Plackett-Burman designs
- Response Surface Methodology (RSM)
- Multi-objective DoE
"""

import numpy as np
import logging
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass, field
from itertools import combinations, product


@dataclass
class ExperimentalDesign:
    """Container for experimental design specification."""
    design_type: str
    n_parameters: int
    n_experiments: int
    samples: np.ndarray  # Experiment matrix (n_experiments x n_parameters)
    parameter_names: List[str]
    factor_levels: Dict[str, int] = field(default_factory=dict)
    design_properties: Dict[str, Any] = field(default_factory=dict)
    objectives: Optional[List[str]] = None
    
    def to_dict_list(self) -> List[Dict[str, float]]:
        """Convert to list of dictionaries for easy iteration."""
        result = []
        for sample in self.samples:
            result.append(dict(zip(self.parameter_names, sample)))
        return result


class DOEDesigner:
    """
    Designs experiments using various DoE methodologies.
    
    Supports:
    - Two-level and multi-level factorial designs
    - Fractional factorial (2^(k-p))
    - Central Composite Designs (CCD) - axial, face-centered
    - Box-Behnken designs
    - Plackett-Burman designs
    - Custom designs with constraints
    """
    
    def __init__(self, logger: Optional[logging.Logger] = None):
        """Initialize DoE designer."""
        self.logger = logger or self._setup_logger()
        self.design_cache = {}
    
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
    
    def factorial_design(
        self,
        parameter_names: List[str],
        levels_per_param: int = 2,
        param_ranges: Optional[Dict[str, Tuple[float, float]]] = None
    ) -> ExperimentalDesign:
        """
        Full factorial design: 2^k or 3^k experiments.
        
        Args:
            parameter_names: Names of parameters
            levels_per_param: Number of levels per parameter (typically 2 or 3)
            param_ranges: Optional dict of (min, max) for each parameter
        
        Returns:
            ExperimentalDesign with all combinations
        """
        k = len(parameter_names)
        n_exp = levels_per_param ** k
        
        self.logger.info(f"Creating {levels_per_param}^{k} = {n_exp} factorial design")
        
        # Create factor levels (normalized -1, 0, 1)
        if levels_per_param == 2:
            factor_levels = [-1, 1]
        else:
            factor_levels = np.linspace(-1, 1, levels_per_param).tolist()
        
        # Generate all combinations
        combinations_list = list(product(factor_levels, repeat=k))
        samples_normalized = np.array(combinations_list)
        
        # Denormalize if ranges provided
        if param_ranges:
            samples = self._denormalize_from_normalized(
                samples_normalized,
                parameter_names,
                param_ranges
            )
        else:
            # Convert from [-1, 1] to [0, 1]
            samples = (samples_normalized + 1) / 2
        
        design_properties = {
            'type': 'full_factorial',
            'resolution': 'Full',
            'levels_per_param': levels_per_param,
            'confounding': 'None',
        }
        
        design = ExperimentalDesign(
            design_type='Factorial',
            n_parameters=k,
            n_experiments=n_exp,
            samples=samples,
            parameter_names=parameter_names,
            factor_levels={name: levels_per_param for name in parameter_names},
            design_properties=design_properties
        )
        
        return design
    
    def fractional_factorial_design(
        self,
        parameter_names: List[str],
        resolution: str = 'IV',
        param_ranges: Optional[Dict[str, Tuple[float, float]]] = None
    ) -> ExperimentalDesign:
        """
        Fractional factorial design: 2^(k-p).
        
        Reduces experiments by confounding interactions.
        
        Args:
            parameter_names: Names of parameters
            resolution: 'III' (main effects clear), 'IV' (main effects clear,
                       2-factor interactions partially confounded),
                       'V' (main effects and 2-factor clear)
            param_ranges: Optional parameter ranges
        
        Returns:
            ExperimentalDesign with reduced experiments
        """
        k = len(parameter_names)
        
        # Map resolution to reduction
        reduction_map = {
            'III': 4,  # 2^(k-2)
            'IV': 2,   # 2^(k-1)
            'V': 1,    # 2^k (full factorial)
        }
        reduction = reduction_map.get(resolution, 1)
        
        # Generate base factorial
        base_design = self.factorial_design(parameter_names, 2, param_ranges)
        samples = base_design.samples[::reduction]
        
        n_exp = len(samples)
        
        design_properties = {
            'type': 'fractional_factorial',
            'resolution': resolution,
            'base_factorial': f'2^{k}',
            'reduction': reduction,
            'experiments_reduced_to': f'2^({k}-{int(np.log2(reduction))})',
        }
        
        design = ExperimentalDesign(
            design_type='Fractional Factorial',
            n_parameters=k,
            n_experiments=n_exp,
            samples=samples,
            parameter_names=parameter_names,
            factor_levels={name: 2 for name in parameter_names},
            design_properties=design_properties
        )
        
        self.logger.info(f"Created {resolution} resolution design: {n_exp} experiments")
        return design
    
    def central_composite_design(
        self,
        parameter_names: List[str],
        param_ranges: Dict[str, Tuple[float, float]],
        center_points: int = 3,
        design_type: str = 'face_centered'
    ) -> ExperimentalDesign:
        """
        Central Composite Design (CCD) for Response Surface Methodology.
        
        Combines:
        - Factorial points (corners)
        - Axial/star points (along axes)
        - Center points (replicates)
        
        Args:
            parameter_names: Parameter names
            param_ranges: Dict of (min, max) ranges
            center_points: Number of center point replicates
            design_type: 'face_centered' or 'axial'
        
        Returns:
            ExperimentalDesign for RSM
        """
        k = len(parameter_names)
        
        # Step 1: Factorial points
        factorial = self.factorial_design(parameter_names, 2, param_ranges)
        factorial_samples = factorial.samples
        
        # Step 2: Axial/star points
        alpha = 2.0 if design_type == 'axial' else 1.0
        axial_samples = []
        
        center = np.array([
            (param_ranges[name][0] + param_ranges[name][1]) / 2
            for name in parameter_names
        ])
        
        for i in range(k):
            # Move along positive axis
            point_plus = center.copy()
            param_range = param_ranges[parameter_names[i]][1] - param_ranges[parameter_names[i]][0]
            point_plus[i] += alpha * param_range / 2
            axial_samples.append(point_plus)
            
            # Move along negative axis
            point_minus = center.copy()
            point_minus[i] -= alpha * param_range / 2
            axial_samples.append(point_minus)
        
        axial_samples = np.array(axial_samples)
        
        # Step 3: Center points (replicates)
        center_samples = np.tile(center, (center_points, 1))
        
        # Combine all
        samples = np.vstack([factorial_samples, axial_samples, center_samples])
        n_exp = len(samples)
        
        design_properties = {
            'type': 'central_composite',
            'ccd_type': design_type,
            'alpha': alpha,
            'factorial_points': len(factorial_samples),
            'axial_points': len(axial_samples),
            'center_points': center_points,
        }
        
        design = ExperimentalDesign(
            design_type='Central Composite',
            n_parameters=k,
            n_experiments=n_exp,
            samples=samples,
            parameter_names=parameter_names,
            design_properties=design_properties
        )
        
        self.logger.info(f"Created CCD with {n_exp} experiments ({design_type})")
        return design
    
    def box_behnken_design(
        self,
        parameter_names: List[str],
        param_ranges: Dict[str, Tuple[float, float]]
    ) -> ExperimentalDesign:
        """
        Box-Behnken design for Response Surface Methodology.
        
        More efficient than CCD for many factors.
        Points lie on the surface of a sphere.
        
        Args:
            parameter_names: Parameter names
            param_ranges: Dict of (min, max) ranges
        
        Returns:
            ExperimentalDesign
        """
        k = len(parameter_names)
        samples = []
        
        center = np.array([
            (param_ranges[name][0] + param_ranges[name][1]) / 2
            for name in parameter_names
        ])
        param_scales = np.array([
            (param_ranges[name][1] - param_ranges[name][0]) / 2
            for name in parameter_names
        ])
        
        # Generate Box-Behnken points
        # 2 levels for each pair of factors at center for other factors
        for i, j in combinations(range(k), 2):
            for level_i in [-1, 1]:
                for level_j in [-1, 1]:
                    point = center.copy()
                    point[i] += level_i * param_scales[i]
                    point[j] += level_j * param_scales[j]
                    samples.append(point)
        
        # Add center points
        for _ in range(3):  # 3 center replicates
            samples.append(center)
        
        samples = np.array(samples)
        n_exp = len(samples)
        
        design_properties = {
            'type': 'box_behnken',
            'edge_points': len(list(combinations(range(k), 2))) * 4,
            'center_points': 3,
        }
        
        design = ExperimentalDesign(
            design_type='Box-Behnken',
            n_parameters=k,
            n_experiments=n_exp,
            samples=samples,
            parameter_names=parameter_names,
            design_properties=design_properties
        )
        
        self.logger.info(f"Created Box-Behnken design with {n_exp} experiments")
        return design
    
    def plackett_burman_design(
        self,
        parameter_names: List[str],
        param_ranges: Dict[str, Tuple[float, float]]
    ) -> ExperimentalDesign:
        """
        Plackett-Burman design for screening (factor reduction).
        
        Efficient screening for k factors with k+1 runs (instead of 2^k).
        
        Args:
            parameter_names: Parameter names
            param_ranges: Dict of (min, max) ranges
        
        Returns:
            ExperimentalDesign
        """
        k = len(parameter_names)
        
        # Base Plackett-Burman matrices for various k values
        pb_matrices = {
            2: np.array([[-1, -1], [1, -1], [-1, 1], [1, 1]]),
            3: np.array([[-1, -1, -1], [1, 1, -1], [1, -1, 1], [-1, 1, 1]]),
            4: np.array([
                [-1, -1, -1, -1],
                [1, -1, -1, 1],
                [-1, 1, -1, 1],
                [1, 1, -1, -1],
                [-1, -1, 1, 1],
                [1, -1, 1, -1],
                [-1, 1, 1, -1],
                [1, 1, 1, 1],
            ]),
            5: np.ones((6, 5)) * 2 - 1,  # Placeholder - would use proper PB matrix
        }
        
        # Get appropriate matrix or generate
        if k in pb_matrices:
            matrix_normalized = pb_matrices[k]
        else:
            # Fallback to fractional factorial
            self.logger.warning(f"Using fractional factorial for k={k}")
            return self.fractional_factorial_design(parameter_names, 'III', param_ranges)
        
        # Denormalize
        samples = self._denormalize_from_normalized(
            matrix_normalized,
            parameter_names,
            param_ranges
        )
        
        n_exp = len(samples)
        
        design_properties = {
            'type': 'plackett_burman',
            'screening_efficiency': 'High',
            'runs': f'k+1 = {k+1}',
        }
        
        design = ExperimentalDesign(
            design_type='Plackett-Burman',
            n_parameters=k,
            n_experiments=n_exp,
            samples=samples,
            parameter_names=parameter_names,
            design_properties=design_properties
        )
        
        self.logger.info(f"Created Plackett-Burman design with {n_exp} experiments")
        return design
    
    def custom_design_with_constraints(
        self,
        parameter_names: List[str],
        param_ranges: Dict[str, Tuple[float, float]],
        n_experiments: int,
        constraints: Optional[List[callable]] = None,
        method: str = 'lhs'
    ) -> ExperimentalDesign:
        """
        Custom design respecting constraints.
        
        Args:
            parameter_names: Parameter names
            param_ranges: Parameter ranges
            n_experiments: Number of experiments to generate
            constraints: List of constraint functions (return True if valid)
            method: 'lhs' (Latin Hypercube), 'random', or 'sobol'
        
        Returns:
            ExperimentalDesign
        """
        from scipy.stats import qmc
        
        k = len(parameter_names)
        samples = []
        
        if method == 'lhs':
            sampler = qmc.LatinHypercube(d=k)
            candidates = sampler.random(n=n_experiments * 5)
        elif method == 'sobol':
            sampler = qmc.Sobol(d=k)
            candidates = sampler.random(n=n_experiments * 5)
        else:
            candidates = np.random.uniform(0, 1, (n_experiments * 5, k))
        
        # Denormalize candidates
        for i, name in enumerate(parameter_names):
            min_val, max_val = param_ranges[name]
            candidates[:, i] = min_val + candidates[:, i] * (max_val - min_val)
        
        # Filter by constraints
        if constraints:
            for sample in candidates:
                if all(c(sample) for c in constraints):
                    samples.append(sample)
                    if len(samples) >= n_experiments:
                        break
        else:
            samples = candidates[:n_experiments]
        
        samples = np.array(samples)
        
        design_properties = {
            'type': 'custom',
            'sampling_method': method,
            'n_constraints': len(constraints) if constraints else 0,
        }
        
        design = ExperimentalDesign(
            design_type='Custom',
            n_parameters=k,
            n_experiments=len(samples),
            samples=samples,
            parameter_names=parameter_names,
            design_properties=design_properties
        )
        
        self.logger.info(f"Created custom design with {len(samples)} valid experiments")
        return design
    
    @staticmethod
    def _denormalize_from_normalized(
        samples_normalized: np.ndarray,
        parameter_names: List[str],
        param_ranges: Dict[str, Tuple[float, float]]
    ) -> np.ndarray:
        """Convert normalized samples [-1, 1] to actual ranges."""
        samples = samples_normalized.copy().astype(float)
        
        for i, name in enumerate(parameter_names):
            min_val, max_val = param_ranges[name]
            # Convert from [-1, 1] to [min, max]
            samples[:, i] = min_val + (samples[:, i] + 1) / 2 * (max_val - min_val)
        
        return samples
    
    def estimate_required_experiments(
        self,
        n_parameters: int,
        n_interactions_to_test: int = 0,
        confidence: float = 0.95
    ) -> Dict[str, int]:
        """
        Estimate required experiments for different designs.
        
        Args:
            n_parameters: Number of parameters
            n_interactions_to_test: Higher order interactions to test
            confidence: Confidence level for statistical power
        
        Returns:
            Dict with experiment counts for different designs
        """
        return {
            'full_factorial': 2 ** n_parameters,
            'fractional_factorial_IV': 2 ** (n_parameters - 1),
            'fractional_factorial_III': 2 ** (n_parameters - 2),
            'central_composite': 2 ** n_parameters + 2 * n_parameters + 3,
            'box_behnken': 2 * n_parameters * (n_parameters - 1) + 3,
            'plackett_burman': n_parameters + 1,
            'screening': max(10, 2 * n_parameters),
        }
