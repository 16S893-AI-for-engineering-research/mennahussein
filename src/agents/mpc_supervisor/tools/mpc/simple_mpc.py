"""
Simple MPC Trajectory Optimizer

Uses a basic predictive control approach to:
1. Plan optimal throttle sequence
2. Track target altitude
3. Respond to failures
"""

import numpy as np
from typing import Dict, List, Tuple
import logging

logger = logging.getLogger("MPCOptimizer")


class SimpleThrottleProfile:
    """Throttle command profile"""
    
    def __init__(self, duration: int, value: float = 1.0):
        self.duration = duration
        self.values = np.full(duration, value)
    
    def get_value(self, step: int) -> float:
        """Get throttle at step"""
        if step < 0 or step >= self.duration:
            return 0.0
        return self.values[step]
    
    def to_dict(self) -> Dict:
        return {
            "duration": self.duration,
            "values": self.values.tolist(),
            "mean_throttle": float(np.mean(self.values)),
        }


class SimpleMPCOptimizer:
    """
    Simple Model Predictive Control for trajectory planning.
    
    Uses a basic predictive model and cost function:
    - Cost = (altitude_error)^2 + lambda * (control_effort)^2
    
    Strategy:
    1. Predict trajectory forward
    2. Find best throttle sequence
    3. Apply first command
    4. Replan next step
    """
    
    def __init__(self, horizon: int = 50, max_iterations: int = 10):
        """
        Args:
            horizon: Look-ahead time steps
            max_iterations: Optimization iterations per replan
        """
        self.horizon = horizon
        self.max_iterations = max_iterations
        self.dt = 1.0  # seconds per timestep
        
        # Control parameters
        self.mass = 10000.0
        self.g = 9.81
        self.drag_coeff = 0.01
        self.max_thrust = 500e3
        
        # Cost function weights
        self.w_altitude = 1.0      # Altitude tracking weight
        self.w_control = 0.001     # Control effort weight
        
        # Replanning history
        self.replans = []
    
    def _predict_trajectory(
        self,
        state: Dict,
        throttle_sequence: np.ndarray
    ) -> Tuple[List[float], List[float], List[float]]:
        """
        Predict trajectory forward using simple model.
        
        Args:
            state: Current state {altitude, velocity, time}
            throttle_sequence: Array of throttle commands
        
        Returns:
            (altitudes, velocities, times)
        """
        z = state['altitude']
        v = state['velocity']
        t = state['time']
        
        altitudes = [z]
        velocities = [v]
        times = [t]
        
        for throttle in throttle_sequence:
            # Compute acceleration
            thrust = throttle * self.max_thrust
            drag = self.drag_coeff * (v ** 2) * np.sign(v)
            a = (thrust / self.mass) - self.g - (drag / self.mass)
            
            # Integrate
            v += a * self.dt
            z += v * self.dt
            t += self.dt
            
            # Ensure non-negative altitude
            if z < 0:
                z = 0.0
                v = 0.0
            
            altitudes.append(z)
            velocities.append(v)
            times.append(t)
        
        return altitudes, velocities, times
    
    def _compute_cost(
        self,
        altitudes: List[float],
        velocities: List[float],
        throttle_sequence: np.ndarray,
        target_altitude: float
    ) -> float:
        """
        Compute cost function.
        
        Cost = sum of (altitude error)^2 + lambda * (control effort)^2
        """
        # Altitude tracking cost
        altitude_error = np.array(altitudes[1:]) - target_altitude
        altitude_cost = np.sum(altitude_error ** 2)
        
        # Control effort cost
        control_cost = np.sum(throttle_sequence ** 2)
        
        total_cost = self.w_altitude * altitude_cost + self.w_control * control_cost
        return total_cost
    
    def plan(
        self,
        state: Dict,
        target_altitude: float
    ) -> SimpleThrottleProfile:
        """
        Plan optimal throttle sequence.
        
        Args:
            state: Current state {altitude, velocity, time}
            target_altitude: Target altitude in meters
        
        Returns:
            Throttle profile
        """
        logger.info(f"Planning trajectory to {target_altitude}m")
        logger.info(f"Current state: alt={state['altitude']:.1f}m, vel={state['velocity']:.1f}m/s")
        
        best_cost = float('inf')
        best_throttle = None
        
        # Simple optimization: try different constant throttle levels
        for throttle_level in np.linspace(0.0, 1.0, 11):
            throttle_sequence = np.full(self.horizon, throttle_level)
            
            alts, vels, times = self._predict_trajectory(state, throttle_sequence)
            cost = self._compute_cost(alts, vels, throttle_sequence, target_altitude)
            
            if cost < best_cost:
                best_cost = cost
                best_throttle = throttle_sequence.copy()
                best_trajectory = (alts, vels)
        
        # Log planning result
        final_alt = best_trajectory[0][-1]
        logger.info(f"Planned trajectory: final_alt={final_alt:.1f}m, cost={best_cost:.2f}")
        
        return SimpleThrottleProfile(self.horizon, best_throttle[0])
    
    def replan(
        self,
        state: Dict,
        target_altitude: float,
        failure_detected: bool = False,
        failure_type: str = None
    ) -> Tuple[SimpleThrottleProfile, Dict]:
        """
        Replan trajectory (MPC receding horizon).
        
        Args:
            state: Current state
            target_altitude: Target altitude
            failure_detected: Whether a failure was detected
            failure_type: Type of failure (e.g., "engine_cutout")
        
        Returns:
            (throttle_profile, plan_info)
        """
        plan_info = {
            "failure_detected": failure_detected,
            "failure_type": failure_type,
            "previous_altitude": state['altitude'],
            "target_altitude": target_altitude,
        }
        
        if failure_detected:
            logger.warning(f"⚠️  Failure detected: {failure_type}")
            logger.warning("Replanning trajectory...")
            plan_info["replanning_reason"] = failure_type
        
        # Plan new trajectory
        profile = self.plan(state, target_altitude)
        
        self.replans.append(plan_info)
        
        return profile, plan_info
    
    def get_replans(self) -> List[Dict]:
        """Get list of all replanning events"""
        return self.replans.copy()


__all__ = ["SimpleMPCOptimizer", "SimpleThrottleProfile"]
