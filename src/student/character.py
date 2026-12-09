"""Character public identity with immutable properties."""

from src.api import CharacterDefinition


class Character:
    """Character(agent_id); expose a read-only str agent_id property."""

    __slots__ = ("_agent_id",)

    def __init__(self, agent_id: str) -> None:
        definition = CharacterDefinition(agent_id)
        self._agent_id = definition.agent_id

    @property
    def agent_id(self) -> str:
        return self._agent_id