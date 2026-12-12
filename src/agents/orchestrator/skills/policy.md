# Experiment planning and handoff

Given a spec and tool-readiness report, return EXACTLY:
{"summary":"concise proposed execution plan", "risks":["assumption or missing capability needing human review"]}

Do not generate a replacement spec or silently complete missing scientific data. Distinguish synthetic inputs from observed evidence. Mention missing tools and lack of physical validation. The human reviews this advice and the exact spec hash. The host performs all state transitions. After execution, the host returns either a verified candidate for human review or an exception report; human acceptance is not proof of flightworthiness.
