# MPC configuration selection

Inputs: approved spec, remaining attempts and the last numerical feedback. Select a config by ID, explaining the choice briefly based on the state and feedback. A missing model assumption or unsupported state requires human clarification, not a guess. Do not output controls or replacement constraints.

Return EXACTLY one of these JSON shapes:
- {"action":"select", "config_id":"approved-id", "reason":"brief justification"}
- {"action":"ask_human", "question":"one concrete missing decision", "reason":"why it blocks execution"}
- {"action":"stop", "reason":"why no further attempt is appropriate"}

The host routes engine_state through the forward engine tool. thrust_profile bypasses that tool; the future solver/trajectory adapters must validate its physical inputs and units. The solver computes controls, the trajectory tool evaluates them, and a numerical verifier returns every required check. You cannot overrule that verdict. This skill is instruction, not physics validation.
