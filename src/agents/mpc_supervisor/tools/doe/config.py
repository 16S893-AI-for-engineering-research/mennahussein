"""
Sensitivity & DoE Agent Configuration

Default configuration and presets for various use cases.
"""

import json
from typing import Dict, Any


# Default configuration
DEFAULT_CONFIG = {
    'agent': {
        'version': '1.0',
        'name': 'SensitivityDOEAgent',
        'description': 'Sensitivity Analysis and Design of Experiments Agent'
    },
    
    'evaluation': {
        'parallel_evaluation': False,
        'n_parallel_workers': 4,
        'timeout_per_experiment': 300,
        'cache_results': True,
        'seed': 42,
    },
    
    'sampling': {
        'default_method': 'lhs',
        'default_size': 100,
        'low_discrepancy': True,
    },
    
    'sensitivity': {
        'default_method': 'morris',
        'methods': {
            'oat': {'samples_needed': 'k+1'},
            'morris': {'samples_needed': '10k-20k'},
            'sobol': {'samples_needed': '1000+'},
            'correlation': {'samples_needed': '100+'},
            'regression': {'samples_needed': '100+'}
        }
    },
    
    'doe': {
        'default_design': 'central_composite',
        'designs': {
            'factorial': {'complexity': 'high', 'interactions': 'all'},
            'fractional_factorial': {'complexity': 'medium', 'interactions': 'some'},
            'central_composite': {'complexity': 'medium', 'interactions': 'quadratic'},
            'box_behnken': {'complexity': 'medium', 'interactions': 'quadratic'},
            'plackett_burman': {'complexity': 'low', 'interactions': 'none'},
        }
    },
    
    'reporting': {
        'save_reports': True,
        'export_format': 'json',
        'include_figures': True,
        'detail_level': 'comprehensive',
    }
}


# Presets for different scenarios

PRESET_SCREENING = {
    'description': 'Quick screening of many parameters (8-20)',
    'sampling': {'method': 'plackett_burman', 'size': 20},
    'sensitivity': {'method': 'morris'},
    'doe': {'design': 'plackett_burman'},
    'purpose': 'Identify important 3-5 parameters from many candidates'
}

PRESET_DETAILED = {
    'description': 'Detailed analysis of 3-6 key parameters',
    'sampling': {'method': 'lhs', 'size': 200},
    'sensitivity': {'method': 'sobol'},
    'doe': {'design': 'central_composite', 'center_points': 5},
    'purpose': 'Understand interactions and nonlinearities'
}

PRESET_OPTIMIZATION = {
    'description': 'Response surface methodology for optimization',
    'sampling': {'method': 'lhs', 'size': 300},
    'sensitivity': {'method': 'regression'},
    'doe': {'design': 'central_composite', 'ccd_type': 'face_centered'},
    'purpose': 'Build surrogate model for optimization'
}

PRESET_FAST = {
    'description': 'Quick analysis (1-2 minutes)',
    'sampling': {'method': 'uniform', 'size': 50},
    'sensitivity': {'method': 'correlation'},
    'doe': None,
    'purpose': 'Fast sensitivity check'
}

PRESET_VALIDATION = {
    'description': 'Validate findings from earlier analysis',
    'sampling': {'method': 'lhs', 'size': 100},
    'sensitivity': {'method': 'oat'},
    'doe': {'design': 'custom'},
    'purpose': 'Independent verification'
}


# Parameter templates for common rocket properties

ROCKET_PARAMETER_TEMPLATES = {
    'basic_propulsion': {
        'launch_mass': {
            'min': 10000,
            'max': 50000,
            'units': 'kg',
            'description': 'Total launch mass'
        },
        'fuel_mass_fraction': {
            'min': 0.70,
            'max': 0.95,
            'units': 'fraction',
            'description': 'Fuel as fraction of total mass'
        },
        'specific_impulse': {
            'min': 250,
            'max': 450,
            'units': 's',
            'description': 'Engine specific impulse'
        },
    },
    
    'engine_parameters': {
        'chamber_pressure': {
            'min': 50,
            'max': 300,
            'units': 'bar',
            'log_scale': True,
            'description': 'Combustion chamber pressure'
        },
        'engine_efficiency': {
            'min': 0.85,
            'max': 0.99,
            'units': 'fraction',
            'description': 'Engine thermodynamic efficiency'
        },
        'nozzle_expansion_ratio': {
            'min': 10,
            'max': 100,
            'log_scale': True,
            'description': 'Nozzle expansion area ratio'
        },
    },
    
    'aerodynamics': {
        'drag_coefficient': {
            'min': 0.05,
            'max': 0.30,
            'description': 'Aerodynamic drag coefficient'
        },
        'fineness_ratio': {
            'min': 5,
            'max': 20,
            'description': 'Length to diameter ratio'
        },
        'angle_of_attack': {
            'min': 0,
            'max': 5,
            'units': 'degrees',
            'description': 'Launch angle of attack'
        },
    },
    
    'trajectory': {
        'burn_time': {
            'min': 60,
            'max': 300,
            'units': 's',
            'description': 'Main engine burn duration'
        },
        'thrust_profile': {
            'min': 0.8,
            'max': 1.2,
            'description': 'Thrust profile parameter (1.0 = constant)'
        },
        'pitch_program': {
            'min': 0,
            'max': 90,
            'units': 'degrees',
            'description': 'Launch vehicle pitch angle'
        },
    }
}


def get_preset(preset_name: str) -> Dict[str, Any]:
    """Get preset configuration."""
    presets = {
        'screening': PRESET_SCREENING,
        'detailed': PRESET_DETAILED,
        'optimization': PRESET_OPTIMIZATION,
        'fast': PRESET_FAST,
        'validation': PRESET_VALIDATION,
    }
    
    if preset_name not in presets:
        raise ValueError(f"Unknown preset: {preset_name}. Available: {list(presets.keys())}")
    
    return presets[preset_name]


def get_rocket_parameters(category: str) -> Dict[str, Dict[str, Any]]:
    """Get rocket parameters for a category."""
    if category not in ROCKET_PARAMETER_TEMPLATES:
        raise ValueError(
            f"Unknown category: {category}. "
            f"Available: {list(ROCKET_PARAMETER_TEMPLATES.keys())}"
        )
    
    return ROCKET_PARAMETER_TEMPLATES[category]


def recommend_design(n_parameters: int) -> str:
    """Recommend DoE design based on number of parameters."""
    if n_parameters <= 3:
        return 'central_composite'
    elif n_parameters <= 6:
        return 'central_composite'
    elif n_parameters <= 10:
        return 'fractional_factorial'
    else:
        return 'plackett_burman'


def recommend_sampling(n_parameters: int) -> str:
    """Recommend sampling method based on number of parameters."""
    if n_parameters <= 3:
        return 'uniform'
    elif n_parameters <= 10:
        return 'lhs'
    else:
        return 'sobol'


def recommend_sensitivity_method(n_parameters: int, n_samples: int) -> str:
    """Recommend sensitivity analysis method."""
    if n_samples < 50:
        return 'oat'
    elif n_parameters > 8:
        return 'morris'
    elif n_samples < 200:
        return 'correlation'
    else:
        return 'sobol'


def save_config(config: Dict[str, Any], filepath: str) -> None:
    """Save configuration to file."""
    with open(filepath, 'w') as f:
        json.dump(config, f, indent=2)
    print(f"Configuration saved to {filepath}")


def load_config(filepath: str) -> Dict[str, Any]:
    """Load configuration from file."""
    with open(filepath, 'r') as f:
        config = json.load(f)
    return config


def print_preset_info(preset_name: str) -> None:
    """Print information about a preset."""
    preset = get_preset(preset_name)
    print(f"\nPreset: {preset_name.upper()}")
    print(f"Description: {preset['description']}")
    print(f"Purpose: {preset['purpose']}")
    print(f"Sampling: {preset['sampling']}")
    print(f"Sensitivity: {preset['sensitivity']}")
    print(f"DoE: {preset['doe']}")


def print_all_presets() -> None:
    """Print all available presets."""
    print("\nAvailable Presets:")
    print("-" * 60)
    for preset_name in ['screening', 'fast', 'detailed', 'optimization', 'validation']:
        print_preset_info(preset_name)
        print()


def print_rocket_categories() -> None:
    """Print rocket parameter categories."""
    print("\nRocket Parameter Categories:")
    print("-" * 60)
    for category, params in ROCKET_PARAMETER_TEMPLATES.items():
        print(f"\n{category.upper()}:")
        for param_name, spec in params.items():
            print(f"  - {param_name}: {spec.get('min', 'N/A')} to {spec.get('max', 'N/A')} {spec.get('units', '')}")


if __name__ == '__main__':
    print("Sensitivity & DoE Agent Configuration Reference")
    print("=" * 60)
    
    print_all_presets()
    print_rocket_categories()
    
    # Example recommendations
    print("\nRecommendations:")
    print("-" * 60)
    for n_params in [3, 5, 8, 12]:
        design = recommend_design(n_params)
        sampling = recommend_sampling(n_params)
        method = recommend_sensitivity_method(n_params, 100)
        print(f"\n{n_params} parameters:")
        print(f"  Design: {design}")
        print(f"  Sampling: {sampling}")
        print(f"  Method: {method}")
