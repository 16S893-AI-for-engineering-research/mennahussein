function p = three_dof_default_params()
%THREE_DOF_DEFAULT_PARAMS Original two-stage example inputs in SI units.
%   Modify this full struct and pass it to three_dof_traj_model(false, p).
%   Angles in the public state are degrees. These are illustrative vehicle
%   values, not a validated Falcon 9 flight model. No launch guidance exists.

    p.earth.radius = 6371008.8;       % m
    p.earth.mu = 3.986004418e14;      % m^3/s^2
    p.earth.g0 = 9.80665;             % m/s^2 (Isp conversion only)
    p.atmo.rho_sl = 1.225;            % kg/m^3
    p.atmo.scale_h = 10400;          % m
    p.aero.area = pi * (3.66 / 2)^2; % m^2
    p.aero.Cd = 0.237;
    p.payload.mass = 22800;          % kg
    p.stage1.prop_mass = 409000;     % kg
    p.stage1.dry_mass = 22200;       % kg
    p.stage1.isp = 283;              % s
    p.stage1.thrust = 7686e3;        % N
    p.stage2.prop_mass = 107500;     % kg
    p.stage2.dry_mass = 4000;        % kg
    p.stage2.isp = 348;              % s
    p.stage2.thrust = 981e3;         % N
    p.stage_sep_delay = 12;          % s, separation at MECO; ignition later
    p.sim.t_final = 510;             % s
    p.sim.x0 = [p.earth.radius; 0.1; 0.001; 89]; % [m; deg; m/s; deg]
    p.sim.rel_tol = 1e-8;
    p.sim.abs_tol = [1e-4; 1e-9; 1e-7; 1e-8];
    p.sim.max_step = 1;              % s
    p.sim.min_speed = 1e-6;          % m/s, stop before polar singularity
end
