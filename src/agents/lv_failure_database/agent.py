"""Database role: explicitly loaded guidance, script wrappers and the curation loop."""
from .curation import CurationAgent, skill_prompt
from .tools import DatabaseTools


class LVFailureDatabaseAgent:
    """Role facade. Use ``curator(model)`` for the bounded LLM drafting loop.

    Not registered with the experiment orchestrator. No merge/publish method.
    """

    def __init__(self, repository=None, *, timeout=300):
        self.repository = repository
        self.timeout = timeout
        self.tools = DatabaseTools(repository, timeout=timeout)

    def system_prompt(self):
        return skill_prompt()

    def curator(self, model, runs_dir=None):
        return CurationAgent(model, repository=self.repository, runs_dir=runs_dir, timeout=self.timeout)
