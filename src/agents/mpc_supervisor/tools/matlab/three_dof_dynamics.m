function [dxdt, telemetry] = three_dof_dynamics(t, x, p, phase)
%THREE_DOF_DYNAMICS Planar, nonrotating spherical-Earth point-mass model.
%   X = [radius (m); downrange angle (deg); speed (m/s); gamma (deg)].
%   Gamma is measured from local horizontal; thrust is velocity-aligned.
%   No lift, steering, Earth rotation, attitude or engine-failure model.
%   P is a full validated parameter struct. Optional PHASE is for segmented
%   integration only. This is an open-loop RHS, not an MPC control-input API.

    if nargin < 4
        [thrust, mass, phase] = three_dof_propulsion(t, p);
    else
        [thrust, mass] = three_dof_propulsion(t, p, phase);
    end
    r = x(1);
    v = x(3);
    gamma = x(4);
    rho = p.atmo.rho_sl * exp(-max(0, r - p.earth.radius) / p.atmo.scale_h);
    q = 0.5 * rho * v^2;
    drag = p.aero.Cd * p.aero.area * q;
    gravity = p.earth.mu / r^2;

    % Guard only intermediate ODE trial evaluations. The simulator stops at
    % min_speed; it does not integrate through zero speed using this floor.
    speedForRate = max(v, p.sim.min_speed);
    dxdt = [v * sind(gamma);
            (180/pi) * v * cosd(gamma) / r;
            (thrust - drag) / mass - gravity * sind(gamma);
            (180/pi) * (v/r - gravity/speedForRate) * cosd(gamma)];

    if nargout > 1
        telemetry.thrust = thrust;       % N
        telemetry.mass = mass;           % kg
        telemetry.phase = phase;
        telemetry.density = rho;         % kg/m^3
        telemetry.dynamic_pressure = q;  % Pa
        telemetry.drag = drag;           % N
    end
end
