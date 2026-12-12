"""
Simple 3-DOF Rocket Flight Simulator

Vertical flight model with:
- Altitude (z)
- Velocity (v_z)
- Acceleration (a_z)

Physics:
- Thrust from engine
- Gravitational acceleration (9.81 m/s^2)
- Basic drag model
"""

import numpy as np
from dataclasses import dataclass
from typing import List, Dict, Tuple
import logging

logger = logging.getLogger("Simulator3DOF")


@dataclass
class State3DOF:
    """3-DOF state vector: [altitude, velocity, acceleration]"""
    altitude: float  # meters
    velocity: float  # m/s
    time: float      # seconds
    
    def to_array(self) -> np.ndarray:
        """Convert to numpy array"""
        return np.array([self.altitude, self.velocity, self.time])
    
    @classmethod
    def from_array(cls, arr: np.ndarray, t: float) -> "State3DOF":
        """Create from array"""
        return cls(altitude=arr[0], velocity=arr[1], time=t)


class SimpleThrust:
    """Simple thrust model"""
    
    def __init__(self, max_thrust: float = 500e3, isp: float = 250):
        self.max_thrust = max_thrust  # Newtons
        self.isp = isp                # seconds
        self.g0 = 9.81                # m/s^2
        self.thrust_enabled = True
    
    def get_thrust(self, throttle: float) -> float:
        """
        Get thrust from throttle command.
        
        Args:
            throttle: 0.0 to 1.0 (fraction of max thrust)
        
        Returns:
            Thrust in Newtons
        """
        if not self.thrust_enabled:
            return 0.0
        
        return max(0.0, min(1.0, throttle)) * self.max_thrust
    
    def cut_engine(self):
        """Engine cut-out failure"""
        self.thrust_enabled = False
        logger.warning("⚠️  ENGINE CUT OUT - Thrust now zero!")
    
    def restart_engine(self):
        """Restart engine (for recovery)"""
        self.thrust_enabled = True
        logger.info("✓ Engine restarted")


class Simulator3DOF:
    """
    Simple 3-DOF vertical flight simulator.
    
    Equations of motion:
    - z'' = (F/m - g) - drag
    - Where F is thrust, m is mass, g is gravity
    """
    
    def __init__(self, vehicle_mass: float = 10000.0):
        self.mass = vehicle_mass  # kg
        self.g = 9.81            # m/s^2
        self.drag_coeff = 0.01   # Simple drag: F_drag = 0.01 * v^2
        
        # State
        self.time = 0.0
        self.altitude = 0.0
        self.velocity = 0.0
        self.acceleration = 0.0
        
        # Thrust model
        self.thrust = SimpleThrust()
        
        # Telemetry
        self.history = {
            'time': [],
            'altitude': [],
            'velocity': [],
            'acceleration': [],
            'thrust': [],
            'engine_status': [],
        }
    
    def _compute_acceleration(self, throttle: float) -> float:
        """
        Compute acceleration from forces.
        
        a = (F_thrust / m - g - F_drag / m)
        """
        thrust_force = self.thrust.get_thrust(throttle)
        drag_force = self.drag_coeff * (self.velocity ** 2) * np.sign(self.velocity)
        
        a = (thrust_force / self.mass) - self.g - (drag_force / self.mass)
        return a
    
    def step(self, throttle: float, dt: float = 1.0) -> State3DOF:
        """
        Integrate one timestep using Euler method.
        
        Args:
            throttle: 0.0 to 1.0
            dt: timestep in seconds
        
        Returns:
            Updated state
        """
        # Compute acceleration
        self.acceleration = self._compute_acceleration(throttle)
        
        # Integrate velocity and position
        self.velocity += self.acceleration * dt
        self.altitude += self.velocity * dt
        self.time += dt
        
        # Ensure altitude doesn't go negative
        if self.altitude < 0:
            self.altitude = 0.0
            self.velocity = 0.0
        
        # Record telemetry
        self.history['time'].append(self.time)
        self.history['altitude'].append(self.altitude)
        self.history['velocity'].append(self.velocity)
        self.history['acceleration'].append(self.acceleration)
        self.history['thrust'].append(self.thrust.get_thrust(throttle))
        self.history['engine_status'].append(1.0 if self.thrust.thrust_enabled else 0.0)
        
        return State3DOF(
            altitude=self.altitude,
            velocity=self.velocity,
            time=self.time
        )
    
    def get_state(self) -> State3DOF:
        """Get current state"""
        return State3DOF(
            altitude=self.altitude,
            velocity=self.velocity,
            time=self.time
        )
    
    def get_telemetry(self) -> Dict:
        """Get telemetry history"""
        return self.history.copy()


__all__ = ["Simulator3DOF", "State3DOF", "SimpleThrust"]
