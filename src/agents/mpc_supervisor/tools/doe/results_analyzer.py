"""
Results Analyzer & Visualizer - Analyzes and visualizes sensitivity/DoE results.

Provides:
- Pareto analysis
- Effect plots
- Interaction plots
- Response surface visualization
- Statistical summaries
- Report generation
- Export capabilities
"""

import numpy as np
import json
import logging
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime


@dataclass
class AnalysisReport:
    """Container for analysis results report."""
    analysis_type: str
    timestamp: str
    n_parameters: int
    n_experiments: int
    objectives: Optional[List[str]]
    key_findings: List[str]
    parameter_rankings: List[Tuple[str, float]]
    statistics: Dict[str, Any]
    recommendations: List[str]


class ResultsAnalyzer:
    """
    Analyzes sensitivity and DoE results.
    
    Provides:
    - Statistical analysis of results
    - Parameter importance ranking
    - Interaction identification
    - Response surface fitting
    - Visualization data generation
    - Report generation
    """
    
    def __init__(self, logger: Optional[logging.Logger] = None):
        """Initialize results analyzer."""
        self.logger = logger or self._setup_logger()
        self.analysis_results = {}
    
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
    
    def analyze_sensitivity_results(
        self,
        sensitivity_result: Dict[str, Any],
        samples: np.ndarray,
        outputs: np.ndarray,
        parameter_names: List[str],
        objectives: Optional[List[str]] = None
    ) -> AnalysisReport:
        """
        Analyze sensitivity results and generate report.
        
        Args:
            sensitivity_result: Result from SensitivityAnalyzer
            samples: Parameter samples used
            outputs: Model outputs
            parameter_names: Names of parameters
            objectives: Objective function names
        
        Returns:
            AnalysisReport with comprehensive analysis
        """
        # Get ranking
        if isinstance(sensitivity_result, dict):
            rankings = sensitivity_result.get('sensitivity_indices', {})
        else:
            rankings = sensitivity_result.sensitivity_indices
        
        parameter_rankings = sorted(
            rankings.items(),
            key=lambda x: abs(x[1]),
            reverse=True
        )
        
        # Calculate statistics
        stats = {
            'n_parameters': len(parameter_names),
            'n_experiments': len(samples),
            'output_mean': float(np.mean(outputs)),
            'output_std': float(np.std(outputs)),
            'output_min': float(np.min(outputs)),
            'output_max': float(np.max(outputs)),
            'output_range': float(np.max(outputs) - np.min(outputs)),
            'coefficient_of_variation': float(np.std(outputs) / np.mean(outputs)) if np.mean(outputs) != 0 else 0,
        }
        
        # Key findings
        key_findings = []
        
        # Most influential parameter
        if parameter_rankings:
            top_param, top_value = parameter_rankings[0]
            key_findings.append(
                f"Most influential parameter: {top_param} (sensitivity index: {top_value:.4f})"
            )
        
        # Parameter groups
        high_influence = [p for p, v in parameter_rankings if abs(v) > 0.2]
        medium_influence = [p for p, v in parameter_rankings if 0.05 < abs(v) <= 0.2]
        low_influence = [p for p, v in parameter_rankings if abs(v) <= 0.05]
        
        if high_influence:
            key_findings.append(f"High influence parameters ({len(high_influence)}): {', '.join(high_influence)}")
        if medium_influence:
            key_findings.append(f"Medium influence parameters ({len(medium_influence)}): {', '.join(medium_influence)}")
        if low_influence:
            key_findings.append(f"Low influence parameters ({len(low_influence)}): {', '.join(low_influence)}")
        
        # Output statistics
        cv = stats['coefficient_of_variation']
        key_findings.append(f"Output variability: CV = {cv:.2%}")
        
        # Recommendations
        recommendations = self._generate_recommendations(
            parameter_rankings,
            high_influence,
            medium_influence,
            low_influence
        )
        
        report = AnalysisReport(
            analysis_type=sensitivity_result.get('analysis_type', 'Unknown') if isinstance(sensitivity_result, dict) else sensitivity_result.analysis_type,
            timestamp=datetime.now().isoformat(),
            n_parameters=len(parameter_names),
            n_experiments=len(samples),
            objectives=objectives,
            key_findings=key_findings,
            parameter_rankings=parameter_rankings,
            statistics=stats,
            recommendations=recommendations
        )
        
        self.logger.info("Analysis report generated")
        return report
    
    def analyze_doe_results(
        self,
        samples: np.ndarray,
        outputs: np.ndarray,
        parameter_names: List[str],
        design_type: str,
        objectives: Optional[List[str]] = None
    ) -> AnalysisReport:
        """
        Analyze DoE results.
        
        Args:
            samples: Experimental samples
            outputs: Experimental outcomes
            parameter_names: Parameter names
            design_type: Type of design used
            objectives: Objective names
        
        Returns:
            AnalysisReport
        """
        # Calculate effect estimates
        effects = self._estimate_factor_effects(samples, outputs, parameter_names)
        
        # Get rankings
        parameter_rankings = sorted(
            effects.items(),
            key=lambda x: abs(x[1]),
            reverse=True
        )
        
        # Statistics
        stats = {
            'design_type': design_type,
            'n_experiments': len(samples),
            'n_parameters': len(parameter_names),
            'output_mean': float(np.mean(outputs)),
            'output_std': float(np.std(outputs)),
            'output_min': float(np.min(outputs)),
            'output_max': float(np.max(outputs)),
        }
        
        # Key findings
        key_findings = [
            f"Design type: {design_type}",
            f"Total experiments: {len(samples)}",
        ]
        
        if parameter_rankings:
            top_param, top_effect = parameter_rankings[0]
            key_findings.append(f"Largest effect: {top_param} = {top_effect:.4f}")
        
        # Identify significant effects (> 2 * std of residuals)
        residuals = outputs - np.mean(outputs)
        residual_std = np.std(residuals)
        significant = [
            (p, e) for p, e in parameter_rankings if abs(e) > 2 * residual_std
        ]
        
        if significant:
            key_findings.append(
                f"Significant effects ({len(significant)}): " +
                ", ".join([p for p, _ in significant[:3]])
            )
        
        recommendations = [
            "Focus optimization on parameters with largest effects",
            "Consider two-factor interactions for refined design",
            "Perform follow-up experiments around optimal region",
        ]
        
        report = AnalysisReport(
            analysis_type=design_type,
            timestamp=datetime.now().isoformat(),
            n_parameters=len(parameter_names),
            n_experiments=len(samples),
            objectives=objectives,
            key_findings=key_findings,
            parameter_rankings=parameter_rankings,
            statistics=stats,
            recommendations=recommendations
        )
        
        self.logger.info("DoE analysis complete")
        return report
    
    @staticmethod
    def _estimate_factor_effects(
        samples: np.ndarray,
        outputs: np.ndarray,
        parameter_names: List[str]
    ) -> Dict[str, float]:
        """Estimate factor effects from experimental data."""
        effects = {}
        
        for i, param_name in enumerate(parameter_names):
            # Separate by high and low values
            median = np.median(samples[:, i])
            high_mask = samples[:, i] > median
            low_mask = samples[:, i] <= median
            
            if np.sum(high_mask) > 0 and np.sum(low_mask) > 0:
                effect = np.mean(outputs[high_mask]) - np.mean(outputs[low_mask])
                effects[param_name] = effect
        
        return effects
    
    @staticmethod
    def _generate_recommendations(
        rankings: List[Tuple[str, float]],
        high_influence: List[str],
        medium_influence: List[str],
        low_influence: List[str]
    ) -> List[str]:
        """Generate actionable recommendations from analysis."""
        recommendations = []
        
        if high_influence:
            recommendations.append(
                f"Prioritize optimization and tighter control of high-influence parameters: "
                f"{', '.join(high_influence[:3])}"
            )
            recommendations.append(
                "These parameters have the most impact on output - focus testing here"
            )
        
        if medium_influence:
            recommendations.append(
                f"Monitor medium-influence parameters for interactions: {', '.join(medium_influence[:2])}"
            )
        
        if low_influence:
            recommendations.append(
                f"Low-influence parameters ({len(low_influence)}) may be candidates for "
                "relaxed tolerances or fixed settings to reduce complexity"
            )
        
        recommendations.append("Consider follow-up design of experiments in high-influence regions")
        recommendations.append("Validate results with independent samples")
        
        return recommendations
    
    def create_pareto_data(
        self,
        parameter_rankings: List[Tuple[str, float]]
    ) -> Dict[str, List[Any]]:
        """
        Generate Pareto chart data.
        
        Shows cumulative contribution of parameters.
        
        Returns:
            Dict with data for plotting
        """
        names = [p for p, _ in parameter_rankings]
        values = [abs(v) for _, v in parameter_rankings]
        cumsum = np.cumsum(values) / np.sum(values) * 100
        
        return {
            'parameters': names,
            'individual_effects': values,
            'cumulative_percentage': cumsum.tolist(),
            'data_80': next((i for i, cs in enumerate(cumsum) if cs >= 80), len(names)),
        }
    
    def create_tornado_data(
        self,
        parameter_names: List[str],
        impacts: Dict[str, Tuple[float, float]]
    ) -> Dict[str, List[Any]]:
        """
        Generate tornado diagram data.
        
        Args:
            parameter_names: Names of parameters
            impacts: Dict mapping param name to (low, high) output values
        
        Returns:
            Dict with tornado diagram data
        """
        tornado_data = []
        
        for param in parameter_names:
            if param in impacts:
                low, high = impacts[param]
                tornado_data.append({
                    'parameter': param,
                    'low': float(low),
                    'high': float(high),
                    'range': float(high - low),
                })
        
        # Sort by range
        tornado_data.sort(key=lambda x: x['range'], reverse=True)
        
        return {'tornado_data': tornado_data}
    
    def create_interaction_data(
        self,
        samples: np.ndarray,
        outputs: np.ndarray,
        parameter_names: List[str],
        param_pairs: Optional[List[Tuple[int, int]]] = None
    ) -> Dict[str, Any]:
        """
        Analyze two-factor interactions.
        
        Args:
            samples: Parameter samples
            outputs: Model outputs
            parameter_names: Parameter names
            param_pairs: Specific pairs to analyze (default: all pairs)
        
        Returns:
            Dict with interaction strength data
        """
        if param_pairs is None:
            # Analyze all pairs
            param_pairs = [(i, j) for i in range(len(parameter_names))
                          for j in range(i+1, len(parameter_names))]
        
        interactions = {}
        
        for i, j in param_pairs:
            param_i = parameter_names[i]
            param_j = parameter_names[j]
            
            # Create 2x2 grid
            med_i = np.median(samples[:, i])
            med_j = np.median(samples[:, j])
            
            low_i_low_j = outputs[(samples[:, i] <= med_i) & (samples[:, j] <= med_j)]
            low_i_high_j = outputs[(samples[:, i] <= med_i) & (samples[:, j] > med_j)]
            high_i_low_j = outputs[(samples[:, i] > med_i) & (samples[:, j] <= med_j)]
            high_i_high_j = outputs[(samples[:, i] > med_i) & (samples[:, j] > med_j)]
            
            # Calculate interaction as non-additivity
            if len(low_i_low_j) > 0 and len(high_i_high_j) > 0:
                main_i = np.mean(high_i_low_j) - np.mean(low_i_low_j) if len(high_i_low_j) > 0 else 0
                main_j = np.mean(low_i_high_j) - np.mean(low_i_low_j) if len(low_i_high_j) > 0 else 0
                combined = np.mean(high_i_high_j) - np.mean(low_i_low_j)
                interaction = combined - (main_i + main_j)
                
                interactions[f"{param_i}×{param_j}"] = float(interaction)
        
        # Sort by interaction strength
        interactions = dict(sorted(
            interactions.items(),
            key=lambda x: abs(x[1]),
            reverse=True
        ))
        
        return {'interactions': interactions}
    
    def generate_summary_report(
        self,
        analysis_report: AnalysisReport,
        output_file: Optional[str] = None
    ) -> str:
        """
        Generate formatted summary report.
        
        Args:
            analysis_report: AnalysisReport object
            output_file: Optional file to save report
        
        Returns:
            Formatted report string
        """
        report_lines = [
            "=" * 70,
            "SENSITIVITY ANALYSIS & DESIGN OF EXPERIMENTS REPORT",
            "=" * 70,
            "",
            f"Analysis Type: {analysis_report.analysis_type}",
            f"Timestamp: {analysis_report.timestamp}",
            f"Parameters: {analysis_report.n_parameters}",
            f"Experiments: {analysis_report.n_experiments}",
            "",
            "-" * 70,
            "KEY FINDINGS:",
            "-" * 70,
        ]
        
        for finding in analysis_report.key_findings:
            report_lines.append(f"• {finding}")
        
        report_lines.extend([
            "",
            "-" * 70,
            "PARAMETER RANKINGS:",
            "-" * 70,
        ])
        
        for i, (param, value) in enumerate(analysis_report.parameter_rankings, 1):
            report_lines.append(f"{i:2d}. {param:20s} : {value:10.6f}")
        
        report_lines.extend([
            "",
            "-" * 70,
            "STATISTICS:",
            "-" * 70,
        ])
        
        for key, value in analysis_report.statistics.items():
            if isinstance(value, float):
                report_lines.append(f"{key:25s} : {value:12.6f}")
            else:
                report_lines.append(f"{key:25s} : {value}")
        
        report_lines.extend([
            "",
            "-" * 70,
            "RECOMMENDATIONS:",
            "-" * 70,
        ])
        
        for i, rec in enumerate(analysis_report.recommendations, 1):
            report_lines.append(f"{i}. {rec}")
        
        report_lines.append("=" * 70)
        
        report_text = "\n".join(report_lines)
        
        if output_file:
            with open(output_file, 'w') as f:
                f.write(report_text)
            self.logger.info(f"Report saved to {output_file}")
        
        return report_text
    
    def export_results_to_json(
        self,
        analysis_report: AnalysisReport,
        output_file: str
    ) -> None:
        """Export results to JSON file."""
        data = {
            'analysis_type': analysis_report.analysis_type,
            'timestamp': analysis_report.timestamp,
            'n_parameters': analysis_report.n_parameters,
            'n_experiments': analysis_report.n_experiments,
            'objectives': analysis_report.objectives,
            'key_findings': analysis_report.key_findings,
            'parameter_rankings': [
                {'parameter': p, 'sensitivity_index': float(v)}
                for p, v in analysis_report.parameter_rankings
            ],
            'statistics': analysis_report.statistics,
            'recommendations': analysis_report.recommendations,
        }
        
        with open(output_file, 'w') as f:
            json.dump(data, f, indent=2)
        
        self.logger.info(f"Results exported to {output_file}")
