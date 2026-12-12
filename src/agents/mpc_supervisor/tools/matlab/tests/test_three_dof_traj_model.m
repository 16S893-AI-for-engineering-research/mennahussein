function tests = test_three_dof_traj_model
% From project root: runtests('src/agents/mpc_supervisor/tools/matlab/tests')
    tests = functiontests(localfunctions);
end

function setupOnce(testCase)
    testCase.TestData.oldPath = path;
    addpath(fileparts(fileparts(mfilename('fullpath'))));
end

function teardownOnce(testCase)
    path(testCase.TestData.oldPath);
end

function testAngleRatesAndForces(testCase)
    p = three_dof_default_params();
    x = [p.earth.radius + 10000; 0; 500; 45];
    [dx, data] = three_dof_dynamics(20, x, p);
    g = p.earth.mu / x(1)^2;
    verifyEqual(testCase, dx(1), 500*sind(45), 'RelTol', 1e-12);
    verifyEqual(testCase, dx(2), rad2deg(500*cosd(45)/x(1)), 'RelTol', 1e-12);
    verifyEqual(testCase, dx(4), rad2deg((500/x(1)-g/500)*cosd(45)), 'RelTol', 1e-12);
    verifyEqual(testCase, dx(3), (data.thrust-data.drag)/data.mass-g*sind(45), 'RelTol', 1e-12);
    verifyEqual(testCase, data.dynamic_pressure, ...
        0.5*p.atmo.rho_sl*exp(-10000/p.atmo.scale_h)*500^2, 'RelTol', 1e-12);
end

function testStagingBoundaries(testCase)
    p = three_dof_default_params();
    [~, m0, ~, e] = three_dof_propulsion(0, p);
    wet2 = p.payload.mass + p.stage2.dry_mass + p.stage2.prop_mass;
    verifyEqual(testCase, m0, wet2+p.stage1.dry_mass+p.stage1.prop_mass);
    [thrust, mass, phase] = three_dof_propulsion(e.meco, p);
    verifyEqual(testCase, [thrust, mass, phase], [0, wet2, 2]);
    [~, before] = three_dof_propulsion(e.meco-1e-7, p);
    verifyEqual(testCase, before-mass, p.stage1.dry_mass, 'AbsTol', 1e-3);
    [thrust, mass, phase] = three_dof_propulsion(e.stage2_ignition, p);
    verifyEqual(testCase, [thrust, mass, phase], [p.stage2.thrust, wet2, 3]);
    [thrust, mass, phase] = three_dof_propulsion(e.seco, p);
    verifyEqual(testCase, [thrust, mass, phase], [0, p.payload.mass+p.stage2.dry_mass, 4]);
    [~, lateMass] = three_dof_propulsion(e.seco+1000, p);
    verifyEqual(testCase, lateMass, mass);
    [thrust, mass] = three_dof_propulsion(e.meco, p, 1);
    verifyEqual(testCase, [thrust, mass], [p.stage1.thrust, wet2+p.stage1.dry_mass]);
end

function testMassFlow(testCase)
    p = three_dof_default_params();
    [~, m1, ~, e] = three_dof_propulsion(10, p);
    [~, m2] = three_dof_propulsion(11, p);
    verifyEqual(testCase, m1-m2, p.stage1.thrust/(p.earth.g0*p.stage1.isp), 'RelTol', 1e-12);
    [~, m1] = three_dof_propulsion(e.stage2_ignition+10, p);
    [~, m2] = three_dof_propulsion(e.stage2_ignition+11, p);
    verifyEqual(testCase, m1-m2, p.stage2.thrust/(p.earth.g0*p.stage2.isp), 'RelTol', 1e-12);
end

function testVerticalFullRun(testCase)
    p = three_dof_default_params();
    p.sim.x0(4) = 90;
    p.sim.t_final = 600; % Include SECO, which is later than the default 510 s.
    r = three_dof_traj_model(false, p);
    verifyEqual(testCase, r.status, 'completed');
    verifyEqual(testCase, r.t(end), p.sim.t_final);
    verifyTrue(testCase, all(isfinite(r.x(:))) && all(diff(r.t)>0));
    verifyEqual(testCase, r.x(:, 4), 90*ones(size(r.t)), 'AbsTol', 1e-10);
    verifyEqual(testCase, r.downrange, zeros(size(r.t)), 'AbsTol', 1e-8);
    verifyGreaterThanOrEqual(testCase, min(r.mass), p.payload.mass+p.stage2.dry_mass);
    verifyGreaterThanOrEqual(testCase, min(r.altitude), -1e-5);
    verifyEqual(testCase, r.acceleration, diff(r.x(:, 3))./diff(r.t));
    verifyEqual(testCase, numel(r.acceleration_time), numel(r.t)-1);
    verifyEqual(testCase, r.max_q.value, max(r.dynamic_pressure));
    times = [r.events.meco, r.events.stage2_ignition, r.events.seco];
    expected = [2, 3, 4];
    for k = 1:numel(times)
        i = find(r.t == times(k));
        verifyEqual(testCase, numel(i), 1);
        verifyEqual(testCase, r.phase(i), expected(k));
    end
end

function testOriginalInitialStateReportsImpact(testCase)
    r = three_dof_traj_model(false);
    verifyEqual(testCase, r.status, 'ground_impact');
    verifyLessThan(testCase, r.t(end), 1);
    verifyEqual(testCase, r.altitude(end), 0, 'AbsTol', 1e-5);
    verifyTrue(testCase, all(isfinite(r.x(:))));
end

function testLowSpeedStopsBeforeSingularity(testCase)
    p = three_dof_default_params();
    p.stage1.thrust = 1;
    p.sim.x0 = [p.earth.radius+1000; 0; 10; 90];
    p.sim.min_speed = 1;
    r = three_dof_traj_model(false, p);
    verifyEqual(testCase, r.status, 'low_speed');
    verifyEqual(testCase, r.x(end, 3), 1, 'AbsTol', 1e-8);
    verifyTrue(testCase, all(isfinite(r.x(:))));
end

function testZeroInterstageDelay(testCase)
    p = three_dof_default_params();
    p.stage_sep_delay = 0;
    p.sim.x0(4) = 90;
    r = three_dof_traj_model(false, p);
    verifyEqual(testCase, r.status, 'completed');
    verifyEqual(testCase, sum(r.t == r.events.meco), 1);
    verifyEqual(testCase, r.phase(r.t == r.events.meco), 3);
end

function testEndAtBoundaryUsesNewPhase(testCase)
    p = three_dof_default_params();
    [~, ~, ~, e] = three_dof_propulsion(0, p);
    p.sim.x0(4) = 90;
    p.sim.t_final = e.meco;
    r = three_dof_traj_model(false, p);
    verifyEqual(testCase, r.status, 'completed');
    verifyEqual(testCase, r.phase(end), 2);
    verifyEqual(testCase, r.thrust(end), 0);
end

function testVacuumCoastInvariants(testCase)
    p = three_dof_default_params();
    p.atmo.rho_sl = 0;
    x0 = [p.earth.radius+100000; 0; 7600; 5];
    [~, x] = ode45(@(t,x) three_dof_dynamics(t,x,p,4), [0,100], x0, ...
        odeset('RelTol',1e-10,'AbsTol',1e-10,'MaxStep',1));
    energy = x(:,3).^2/2 - p.earth.mu./x(:,1);
    momentum = x(:,1).*x(:,3).*cosd(x(:,4));
    verifyEqual(testCase, energy, repmat(energy(1),size(energy)), 'RelTol', 1e-8);
    verifyEqual(testCase, momentum, repmat(momentum(1),size(momentum)), 'RelTol', 1e-8);
end

function testStepRefinement(testCase)
    p = three_dof_default_params();
    p.sim.x0(4) = 90;
    a = three_dof_traj_model(false, p);
    p.sim.max_step = 0.5;
    p.sim.rel_tol = 1e-9;
    b = three_dof_traj_model(false, p);
    verifyEqual(testCase, a.x(end,:), b.x(end,:), 'AbsTol', 1e-3);
end

function testInvalidParameters(testCase)
    p = three_dof_default_params();
    p.stage1.isp = 0;
    verifyError(testCase, @() three_dof_traj_model(false,p), 'three_dof:InvalidParameters');
    p = three_dof_default_params(); p.sim.x0(3) = 0;
    verifyError(testCase, @() three_dof_traj_model(false,p), 'three_dof:InvalidParameters');
    p = three_dof_default_params(); p.aero.Cd = NaN;
    verifyError(testCase, @() three_dof_traj_model(false,p), 'three_dof:InvalidParameters');
    p = three_dof_default_params(); p.sim.typo = 5;
    verifyError(testCase, @() three_dof_traj_model(false,p), 'three_dof:InvalidParameters');
    p = three_dof_default_params(); p.sim.x0(1) = p.earth.radius-1;
    verifyError(testCase, @() three_dof_traj_model(false,p), 'three_dof:InvalidParameters');
    p = three_dof_default_params(); p.stage_sep_delay = -1;
    verifyError(testCase, @() three_dof_traj_model(false,p), 'three_dof:InvalidParameters');
end

function testPlotSmoke(testCase)
    oldVisible = get(groot, 'DefaultFigureVisible');
    cleanup = onCleanup(@() set(groot, 'DefaultFigureVisible', oldVisible)); %#ok<NASGU>
    set(groot, 'DefaultFigureVisible', 'off');
    before = findall(groot, 'Type', 'figure');
    cleanupFigures = onCleanup(@() close(setdiff(findall(groot,'Type','figure'),before))); %#ok<NASGU>
    p = three_dof_default_params(); p.sim.x0(4) = 90; p.sim.t_final = 10;
    r = three_dof_traj_model(true, p);
    verifyEqual(testCase, r.status, 'completed');
    verifyEqual(testCase, numel(findall(groot,'Type','figure')), numel(before)+1);
end
