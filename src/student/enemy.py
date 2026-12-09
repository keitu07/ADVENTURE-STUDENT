"""Initial enemy data with immutable public properties."""

from src.api import EnemyDefinition, Position


class Enemy:
    """Expose read-only identity, position, and nonnegative encounter penalty."""

    __slots__ = ("_enemy_id", "_position", "_encounter_penalty")

    def __init__(self, enemy_id: str, position: Position, encounter_penalty: int) -> None:
        # EnemyDefinition performs the project's canonical type and value checks.
        # It also copies Position so this object keeps its own canonical value.
        definition = EnemyDefinition(enemy_id, position, encounter_penalty)

        self._enemy_id = definition.enemy_id
        self._position = definition.position
        self._encounter_penalty = definition.encounter_penalty

    @property
    def enemy_id(self) -> str:
        return self._enemy_id

    @property
    def position(self) -> Position:
        return self._position

    @property
    def encounter_penalty(self) -> int:
        return self._encounter_penalty
