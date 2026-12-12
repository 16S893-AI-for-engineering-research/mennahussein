function [thrust, mass, phase, events] = three_dof_propulsion(t, p, phase)
%THREE_DOF_PROPULSION Nominal full-thrust schedule; scalar time in seconds.
%   Phases: 1 = first burn, 2 = interstage coast, 3 = second burn,
%   4 = final coast. Exact boundary samples use the new phase.
%   Stage 1 dry mass is discarded at MECO (original model assumption).
%   Optional PHASE locks the branch during one continuous ODE segment,
%   including its endpoint. Do not use it to override flight scheduling.
%   P must be a validated full parameter struct (see three_dof_traj_model).

    mdot1 = p.stage1.thrust / (p.earth.g0 * p.stage1.isp);
    mdot2 = p.stage2.thrust / (p.earth.g0 * p.stage2.isp);
    events.meco = p.stage1.prop_mass / mdot1;
    events.separation = events.meco;
    events.stage2_ignition = events.meco + p.stage_sep_delay;
    events.seco = events.stage2_ignition + p.stage2.prop_mass / mdot2;
    upperDry = p.stage2.dry_mass + p.payload.mass;
    upperWet = upperDry + p.stage2.prop_mass;

    if nargin < 3
        if t < events.meco
            phase = 1;
        elseif t < events.stage2_ignition
            phase = 2;
        elseif t < events.seco
            phase = 3;
        else
            phase = 4;
        end
    end
    switch phase
        case 1
            thrust = p.stage1.thrust;
            mass = upperWet + p.stage1.dry_mass ...
                + max(0, p.stage1.prop_mass - mdot1 * t);
        case 2
            thrust = 0;
            mass = upperWet;
        case 3
            thrust = p.stage2.thrust;
            mass = upperDry + max(0, p.stage2.prop_mass ...
                - mdot2 * (t - events.stage2_ignition));
        case 4
            thrust = 0;
            mass = upperDry;
        otherwise
            error('three_dof:InvalidPhase', 'Phase must be 1, 2, 3 or 4.');
    end
end
