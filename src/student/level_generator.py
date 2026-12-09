"""Generate a complete, valid Adventure level."""

import random
from collections import deque

from src.api import (
    ArtifactDefinition,
    CharacterDefinition,
    EnemyDefinition,
    GenerationFailure,
    LevelDefinition,
    LevelSpecification,
    Position,
    TerrainGeneratorContract,
    TerrainTopology,
)


class LevelGenerator:
    """Generate levels using the supplied TerrainGenerator."""

    def __init__(self, terrain_generator: TerrainGeneratorContract) -> None:
        if terrain_generator is None:
            raise TypeError("A TerrainGenerator must be provided.")

        self._terrain_generator = terrain_generator

    def generate_level(
        self,
        specification: LevelSpecification,
        seed: int,
    ) -> LevelDefinition:
        """Generate a level that follows the supplied specification."""
        if type(seed) is not int or seed < 0:
            raise GenerationFailure(
                "level-generator",
                "Seed must be a nonnegative integer.",
            )

        if not isinstance(specification, LevelSpecification):
            raise GenerationFailure(
                "level-generator",
                "Level specification is required.",
            )

        rng = random.Random(seed)
        max_attempts = specification.max_attempts

        for attempt in range(max_attempts):
            terrain_seed = seed + attempt

            try:
                terrain = self._terrain_generator.generate_terrain(
                    specification.terrain_spec,
                    terrain_seed,
                )

                # Find all available floor positions.
                floor_positions = self._get_floor_positions(terrain)

                if len(floor_positions) < 2:
                    continue

                # Generate valid start and exit positions.
                start, exit_position = self._generate_endpoints(
                    terrain,
                    floor_positions,
                    specification,
                    rng,
                )

                if start is None or exit_position is None:
                    continue

                # Generate artifacts and enemies.
                artifacts, enemies = self._generate_entities(
                    floor_positions,
                    start,
                    exit_position,
                    specification,
                    rng,
                )

                if artifacts is None or enemies is None:
                    continue

                # Create the character.
                character = CharacterDefinition(
                    specification.agent_id
                )

                # Build the complete level.
                level = LevelDefinition(
                    level_id=specification.level_id,
                    profile_id=specification.profile_id,
                    seed=seed,
                    terrain=terrain,
                    start=start,
                    exit=exit_position,
                    character=character,
                    artifacts=tuple(artifacts),
                    enemies=tuple(enemies),
                    patrols=(),
                )

                # Return only a level that passes validation.
                if self._is_valid_level(level, specification):
                    return level

            except GenerationFailure:
                continue

            except (TypeError, ValueError, AttributeError):
                continue

        raise GenerationFailure(
            "level-generator",
            "Unable to generate a valid level within the attempt limit.",
        )

    def _get_floor_positions(self, terrain):
        """Return every traversable tile in the terrain."""
        positions = []

        for row in range(terrain.rows):
            for column in range(terrain.columns):
                position = Position(row, column)
                if terrain.is_traversable(position):
                    positions.append(position)

        return positions

    def _tile_degree(self, terrain, position: Position) -> int:
        """Count traversable cardinal neighbors around a floor tile."""
        degree = 0
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            neighbor = Position(position.row + dr, position.column + dc)
            if terrain.is_traversable(neighbor):
                degree += 1
        return degree

    def _generate_endpoints(
        self,
        terrain,
        floor_positions,
        specification: LevelSpecification,
        rng: random.Random,
    ):
        """Choose distinct endpoints with a valid shortest route."""
        best_pairs = []
        minimum = specification.min_route_moves
        maximum = specification.max_route_moves
        is_tree = (
            specification.terrain_spec.topology == TerrainTopology.BRANCHING_TREE
        )

        candidate_starts = (
            [pos for pos in floor_positions if self._tile_degree(terrain, pos) == 1]
            if is_tree
            else floor_positions
        )

        for start in candidate_starts:
            distances = self._bfs(terrain, start)

            for exit_position, distance in distances.items():
                if exit_position == start:
                    continue

                if is_tree and self._tile_degree(terrain, exit_position) != 1:
                    continue

                if minimum <= distance <= maximum:
                    if specification.require_alternate_path:
                        if not self._has_alternate_path(
                            terrain, start, exit_position
                        ):
                            continue

                    best_pairs.append((start, exit_position))

        if not best_pairs:
            return None, None

        return rng.choice(best_pairs)

    def _bfs(self, terrain, start: Position):
        """Calculate shortest distances from a starting tile."""
        distances = {start: 0}
        queue = deque([start])
        directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]

        while queue:
            current = queue.popleft()

            for dr, dc in directions:
                neighbor = Position(
                    current.row + dr,
                    current.column + dc,
                )

                if (
                    terrain.is_traversable(neighbor)
                    and neighbor not in distances
                ):
                    distances[neighbor] = distances[current] + 1
                    queue.append(neighbor)

        return distances

    def _has_alternate_path(self, terrain, start: Position, exit_position: Position):
        """Check whether another route exists between the endpoints."""

        def search(blocked_edge=None):
            visited = {start}
            queue = deque([start])
            directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]

            while queue:
                current = queue.popleft()

                if current == exit_position:
                    return True

                for dr, dc in directions:
                    neighbor = Position(
                        current.row + dr,
                        current.column + dc,
                    )
                    edge = frozenset((current, neighbor))

                    if edge == blocked_edge:
                        continue

                    if (
                        terrain.is_traversable(neighbor)
                        and neighbor not in visited
                    ):
                        visited.add(neighbor)
                        queue.append(neighbor)

            return False

        distances = self._bfs(terrain, start)
        if exit_position not in distances:
            return False

        parents: dict[Position, Position | None] = {start: None}
        queue = deque([start])
        directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]

        while queue:
            current = queue.popleft()

            if current == exit_position:
                break

            for dr, dc in directions:
                neighbor = Position(
                    current.row + dr,
                    current.column + dc,
                )

                if (
                    terrain.is_traversable(neighbor)
                    and neighbor not in parents
                ):
                    parents[neighbor] = current
                    queue.append(neighbor)

        route_edges = []
        current = exit_position

        while current != start:
            previous = parents[current]
            if previous is None:
                return False
            route_edges.append(frozenset((previous, current)))
            current = previous

        for edge in route_edges:
            if search(edge):
                return True

        return False

    def _generate_entities(
        self,
        floor_positions,
        start: Position,
        exit_position: Position,
        specification: LevelSpecification,
        rng: random.Random,
    ):
        """Place artifacts and enemies according to the specification."""
        available = list(floor_positions)

        if start in available:
            available.remove(start)

        if not specification.allow_entities_on_endpoints:
            if exit_position in available:
                available.remove(exit_position)

        total_entities = (
            specification.artifact_count + specification.enemy_count
        )

        if not specification.allow_entity_overlap:
            if len(available) < total_entities:
                return None, None
        elif total_entities > 0 and not available:
            return None, None

        artifacts = []
        enemies = []

        for index in range(specification.artifact_count):
            if specification.allow_entity_overlap:
                position = rng.choice(available)
            else:
                position = available.pop(rng.randrange(len(available)))

            value = rng.randint(
                specification.artifact_value_min,
                specification.artifact_value_max,
            )

            artifacts.append(
                ArtifactDefinition(
                    artifact_id=f"artifact-{index}",
                    position=position,
                    value=value,
                )
            )

        for index in range(specification.enemy_count):
            if specification.allow_entity_overlap:
                position = rng.choice(available)
            else:
                position = available.pop(rng.randrange(len(available)))

            penalty = rng.randint(
                specification.enemy_penalty_min,
                specification.enemy_penalty_max,
            )

            enemies.append(
                EnemyDefinition(
                    enemy_id=f"enemy-{index}",
                    position=position,
                    encounter_penalty=penalty,
                )
            )

        return artifacts, enemies

    def _is_valid_level(
        self, level: LevelDefinition, specification: LevelSpecification
    ) -> bool:
        """Check level identity, route, terrain and entity restrictions."""
        terrain = level.terrain

        if not terrain.is_traversable(level.start):
            return False

        if not terrain.is_traversable(level.exit):
            return False

        if level.start == level.exit:
            return False

        floor_positions = self._get_floor_positions(terrain)
        branch_tiles = sum(
            1 for pos in floor_positions if self._tile_degree(terrain, pos) >= 3
        )
        dead_end_tiles = sum(
            1 for pos in floor_positions if self._tile_degree(terrain, pos) == 1
        )
        if branch_tiles < specification.min_branch_tiles:
            return False
        if dead_end_tiles > specification.max_dead_end_tiles:
            return False

        if specification.terrain_spec.topology == TerrainTopology.BRANCHING_TREE:
            if (
                self._tile_degree(terrain, level.start) != 1
                or self._tile_degree(terrain, level.exit) != 1
            ):
                return False

        distances = self._bfs(terrain, level.start)
        if level.exit not in distances:
            return False

        route_distance = distances[level.exit]
        if not (
            specification.min_route_moves
            <= route_distance
            <= specification.max_route_moves
        ):
            return False

        if len(level.artifacts) != specification.artifact_count:
            return False

        if len(level.enemies) != specification.enemy_count:
            return False

        occupied = set()

        for artifact in level.artifacts:
            if not terrain.is_traversable(artifact.position):
                return False

            if not (
                specification.artifact_value_min
                <= artifact.value
                <= specification.artifact_value_max
            ):
                return False

            if (
                not specification.allow_entities_on_endpoints
                and artifact.position in (level.start, level.exit)
            ):
                return False

            if (
                not specification.allow_entity_overlap
                and artifact.position in occupied
            ):
                return False

            occupied.add(artifact.position)

        for enemy in level.enemies:
            if not terrain.is_traversable(enemy.position):
                return False

            if not (
                specification.enemy_penalty_min
                <= enemy.encounter_penalty
                <= specification.enemy_penalty_max
            ):
                return False

            if enemy.position == level.start:
                return False

            if (
                not specification.allow_entities_on_endpoints
                and enemy.position in (level.start, level.exit)
            ):
                return False

            if (
                not specification.allow_entity_overlap
                and enemy.position in occupied
            ):
                return False

            occupied.add(enemy.position)

        if level.character.agent_id != specification.agent_id:
            return False

        return True