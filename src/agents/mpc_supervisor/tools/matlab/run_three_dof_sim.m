% RUN_THREE_DOF_SIM Open this script in MATLAB and press Run.
% Runs a vertical-ascent sanity case, not a validated flight trajectory.
% Results and parameters remain in the workspace as results and p.

% Find the model functions regardless of the current working directory.
addpath(fileparts(mfilename('fullpath')));

% Simulation settings (edit these before pressing Run).
p = three_dof_default_params();
p.sim.x0(4) = 90;       % Initial flight-path angle [deg]: vertical ascent
p.sim.t_final = 600;    % Duration [s], including second-stage burnout

% Run the model and display altitude, speed and speed-rate plots.
results = three_dof_traj_model(true, p);

fprintf('Simulation status: %s\n', results.status);
fprintf('Final time: %.2f s\n', results.t(end));
fprintf('Final altitude: %.2f km\n', results.altitude(end) / 1000);
fprintf('Final speed: %.2f m/s\n', results.x(end, 3));
