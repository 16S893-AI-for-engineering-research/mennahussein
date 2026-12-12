function results = three_dof_traj_model(plotFlag, p)
%THREE_DOF_TRAJ_MODEL Standalone open-loop planar ascent reference model.
%   R = THREE_DOF_TRAJ_MODEL() runs and plots the original example inputs.
%   R = THREE_DOF_TRAJ_MODEL(false) disables plotting.
%   P = THREE_DOF_DEFAULT_PARAMS(); R = THREE_DOF_TRAJ_MODEL(false, P)
%   runs with a modified full parameter struct. No toolbox is required.
%
%   Based on Traj Model/ThreeDOF_trajProfile.m, with corrected angle rates
%   and staging. This is the source's planar reduction, not full spatial
%   3-DOF dynamics. It is NOT wired into the MPC agent or an MPC solver.
%
%   R.x columns: [radius m, downrange angle deg, speed m/s, gamma deg].
%   R.t is adaptive and includes staging boundaries exactly once. Telemetry
%   at discontinuities is right-continuous. R.acceleration is the interval
%   average diff(speed)./diff(time), at R.acceleration_time (midpoints).
%   R.speed_rate is the instantaneous RHS dv/dt at every returned sample.
%   Check R.status: completed, ground_impact, or low_speed. Completed means
%   requested end time reached, NOT mission success or constraint approval.

    if nargin < 1, plotFlag = true; end
    if nargin < 2, p = three_dof_default_params(); end
    validateattributes(plotFlag, {'logical', 'numeric'}, ...
        {'scalar', 'real', 'finite', 'binary'}, mfilename, 'plotFlag');
    validate_params(p);
    [~, ~, ~, events] = three_dof_propulsion(0, p);
    boundaries = [events.meco, events.stage2_ignition, events.seco];
    boundaries = unique([0, boundaries(boundaries < p.sim.t_final), p.sim.t_final]);
    options = odeset('RelTol', p.sim.rel_tol, 'AbsTol', p.sim.abs_tol(:), ...
        'MaxStep', p.sim.max_step, 'Events', @(t, x) stop_events(t, x, p));

    t = 0;
    x = p.sim.x0(:).';
    status = 'completed';
    for k = 1:numel(boundaries)-1
        startTime = boundaries(k);
        endTime = boundaries(k+1);
        [~, ~, phase] = three_dof_propulsion(startTime, p);
        % Lock the phase so the solver cannot blend derivatives across jumps.
        [tk, xk, te, ~, ie] = ode45(@(ts, xs) ...
            three_dof_dynamics(ts, xs, p, phase), ...
            [startTime, endTime], x(end, :).', options);
        t = [t; tk(2:end)]; %#ok<AGROW>
        x = [x; xk(2:end, :)]; %#ok<AGROW>
        if ~isempty(te)
            reasons = {'ground_impact', 'low_speed'};
            status = reasons{ie(end)};
            break
        end
        if tk(end) < endTime
            error('three_dof:IntegrationFailed', 'ODE solver stopped before the segment endpoint.');
        end
    end
    if any(~isfinite(x(:))) || any(diff(t) <= 0)
        error('three_dof:IntegrationFailed', 'Nonfinite states or nonincreasing sample times.');
    end

    results.t = t;
    results.x = x;
    results.altitude = x(:, 1) - p.earth.radius;
    results.downrange = p.earth.radius * (pi/180) * (x(:, 2) - x(1, 2));
    results.acceleration = diff(x(:, 3)) ./ diff(t);
    results.acceleration_time = (t(1:end-1) + t(2:end)) / 2;
    fields = {'thrust', 'mass', 'phase', 'density', 'dynamic_pressure', 'drag'};
    for j = 1:numel(fields)
        results.(fields{j}) = zeros(size(t));
    end
    results.speed_rate = zeros(size(t));
    for k = 1:numel(t)
        [dx, data] = three_dof_dynamics(t(k), x(k, :).', p);
        results.speed_rate(k) = dx(3);
        for j = 1:numel(fields)
            results.(fields{j})(k) = data.(fields{j});
        end
    end
    [results.max_q.value, index] = max(results.dynamic_pressure);
    results.max_q.time = t(index); % sampled maximum over this run only
    results.events = events;      % scheduled events, even if run ends early
    results.params = p;
    results.status = status;
    if plotFlag, plot_results(results); end
end

function [value, isterminal, direction] = stop_events(~, x, p)
    value = [x(1) - p.earth.radius; x(3) - p.sim.min_speed];
    isterminal = [1; 1];
    direction = [-1; -1];
end

function validate_params(p)
    % Require exactly the documented schema: no ignored misspelled settings.
    defaults = three_dof_default_params();
    validate_schema(p, defaults);
    positive = [p.earth.radius, p.earth.mu, p.earth.g0, p.atmo.scale_h, ...
        p.aero.area, p.stage1.prop_mass, p.stage1.dry_mass, p.stage1.isp, ...
        p.stage1.thrust, p.stage2.prop_mass, p.stage2.dry_mass, ...
        p.stage2.isp, p.stage2.thrust, p.sim.t_final, p.sim.rel_tol, ...
        p.sim.max_step, p.sim.min_speed, p.sim.abs_tol(:).'];
    nonnegative = [p.atmo.rho_sl, p.aero.Cd, p.payload.mass, p.stage_sep_delay];
    x0 = p.sim.x0;
    if any(positive <= 0) || any(nonnegative < 0) || ...
            x0(1) < p.earth.radius || x0(3) <= p.sim.min_speed || ...
            abs(x0(4)) > 90 || (x0(1) == p.earth.radius && x0(4) <= 0)
        error('three_dof:InvalidParameters', ...
            'Invalid physical parameters or initial state; see three_dof_default_params.');
    end
end

function validate_schema(value, template)
    if ~isstruct(value) || ~isscalar(value) || ...
            ~isequal(sort(fieldnames(value)), sort(fieldnames(template)))
        error('three_dof:InvalidParameters', 'Use the full three_dof_default_params schema.');
    end
    names = fieldnames(template);
    for k = 1:numel(names)
        field = names{k};
        v = value.(field);
        expected = template.(field);
        if isstruct(expected)
            validate_schema(v, expected);
        elseif ~isnumeric(v) || ~isreal(v) || any(~isfinite(v(:))) || ...
                ~isvector(v) || numel(v) ~= numel(expected)
            error('three_dof:InvalidParameters', 'Invalid parameter field: %s.', field);
        end
    end
end

function plot_results(r)
    figure('Name', 'Planar 3-DOF open-loop trajectory');
    subplot(2, 1, 1);
    plot(r.t, r.altitude / 1000, 'LineWidth', 1.5);
    ylabel('Altitude [km]'); grid on
    title(['Illustrative two-stage model: ', strrep(r.status, '_', ' ')]);
    subplot(2, 1, 2);
    yyaxis left
    plot(r.t, r.x(:, 3), 'LineWidth', 1.5);
    ylabel('Speed [m/s]');
    yyaxis right
    plot(r.t, r.speed_rate, 'LineWidth', 1.5);
    ylabel('Speed rate [m/s^2]'); xlabel('Time [s]'); grid on
    times = [r.max_q.time, r.events.meco, r.events.stage2_ignition, r.events.seco];
    labels = {'Sampled Max Q', 'MECO / separation', 'Stage 2 ignition', 'SECO'};
    for k = 1:numel(times)
        if times(k) >= r.t(1) && times(k) <= r.t(end)
            xline(times(k), 'k--', labels{k});
        end
    end
end
