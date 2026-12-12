# Component map: skills, tools, agents for the LV failure MPC proposal

Input → output chain: **engine states → planned trajectory**.

## Database fields available

| Field | Source | Status |
|---|---|---|
| `phase` (Stage 1/2/3, Upper stage) | curated | 115 of 137 filled |
| `subsystem` (Propulsion, GNC, Separation, Electrical) | curated | 107 of 137 filled |
| `gcat_failcode_raw` (e.g. S1P, S2P, S3P, FF, PE, AD) | GCAT | all filled |
| `failure_time_s` | curated | **0 of 137** |
| `failure_mode` | curated | **0 of 137** |
| `propulsion_detail` (Feed, Ignition, Turbopump, ...) | curated | **0 of 137** |

Implication: the DB can set **which cases to run** (phase and subsystem mix). It cannot yet set **how the engine degrades** (onset time, thrust loss). Those stay synthetic until filled.

## Components

| # | Component | Type | Why this type | Input → Output | Fed by DB |
|---|---|---|---|---|---|
| 1 | Textbook RAG (clipped chapters, control problems) | **Tool** (retrieval) | Retrieval is deterministic search over a fixed corpus. The agent cites passages rather than recalling them. | question → cited passage | no |
| 2 | Pre-agent DOE (sampling of failure cases) | **Tool**, run before any agent | Sampling is code. Run once, then review (Gate 1). | DB rows + ranges → case set | yes: phase, subsystem mix |
| 3 | Engine model | **Tool** | Physics, deterministic. Gives thrust, mdot, Isp from engine state. | engine state (Pc, O/F, throttle, failed element) → thrust, mdot, Isp | partly: `propulsion_detail` names the failed element, but it's empty |
| 4 | Thrust-profile → engine state inverter | **Tool** (optional) | Inverting thrust to engine state is a fit problem, not judgment. | thrust profile → engine state estimate | no |
| 5 | Pre-modeled trajectory model (3-DOF, then 6-DOF) | **Tool** | Deterministic integration. Same plant for every method. | config + thrust → trajectory | no |
| 6 | Control problem (MPC solve) | **Tool** | Deterministic optimizer. Agent does not write control commands. | trajectory spec → planned trajectory | no |
| 7 | Verifier (constraints, feasibility) | **Tool** | Pass/fail must not depend on a model's opinion. | planned trajectory → verdict + reasons | no |
| 8 | Grounding skill: "engine state → run engine model; thrust profile → run inverter, then engine model" | **Skill** (markdown) | Routing rule, not computation. Loads on demand, short. | failure record → which tool to call | no |
| 9 | MPC config selector | **Agent** (LLM) | Needs judgment: which config from the approved menu fits this failure. Only place judgment is required. | failure state + verdicts → config choice, replan or stop | no |
| 10 | Heuristic baseline (rule-based scheduler) | **Tool** | Comparison arm. Must not be an LLM, or it's not a baseline. | failure state → config | no |
| 11 | Run reviewer | **Subagent** (optional) | Fresh context to check the trace. Only add if the supervisor's self-check is not enough. | trace → pass/flag | no |

## Rules used

- **Tool**: output is fixed by inputs and physics. Use for anything that can be checked against a number.
- **Skill**: a rule about *which* tool to call and when. Keep it short; it's resent on every call.
- **Agent**: needs judgment over a bounded menu. Keep one.
- **Subagent**: only for a second opinion with fresh context.
- **Human gate**: before the case set is used, and after results (no relaxing limits).

## Open questions

1. Should `propulsion_detail` be filled from GCAT-linked sources before the engine tool is built, or should the engine tool take only synthetic states in v1?
2. The GCAT FailCode letters (P, R, G, I) need their meanings confirmed from the GCAT success page before they're used as a routing key in the skill. I did not check that page.
3. Is the thrust inverter (row 4) in v1 scope, or only the forward engine model?
