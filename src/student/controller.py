"""Select one public action from each immutable world observation."""

from collections import deque
import heapq
from src.api import Position, WorldAction, WorldActionType, WorldSnapshot


class AgentController:
    """A new controller is constructed for each run; arrival still needs EXIT."""

    def __init__(self) -> None:
        self.visited_cells: set[tuple[int, int]] = set()
        self.planned_route: list[Position] = []

    def choose_action(self, state: WorldSnapshot, agent_id: str) -> WorldAction:
        current_pos = state.agent_position
        exit_pos = state.exit_position
        self.visited_cells.add((current_pos.row, current_pos.column))

        # 1. COLLECT ARTIFACT IF STANDING ON ONE
        if WorldActionType.COLLECT in state.allowed_actions:
            for artifact in state.level.artifacts:
                if (
                    artifact.position == current_pos
                    and artifact.artifact_id not in state.collected_artifact_ids
                ):
                    return WorldAction(
                        action_type=WorldActionType.COLLECT,
                        target_id=artifact.artifact_id,
                    )

        # 2. PICK BEST TARGET (MOST PROFITABLE ARTIFACT FIRST, OTHERWISE EXIT)
        target_pos = self._choose_best_target(state, current_pos)

        # 3. EXIT ONLY WHEN EXIT IS OUR CHOSEN TARGET AND WE ARE ON IT
        if (
            target_pos == exit_pos
            and current_pos == exit_pos
            and WorldActionType.EXIT in state.allowed_actions
        ):
            return WorldAction(action_type=WorldActionType.EXIT)

        # 4. FIND NEXT STEP TOWARD CHOSEN TARGET
        next_step_pos, _ = self._find_path_and_cost(state, current_pos, target_pos)

        # 5. AVOID PATROL TILES (NEVER ENGAGE A PATROL; WAIT OR DODGE USING DFS)
        static_enemies = self._get_static_enemies(state)
        patrol_current, patrol_next = self._get_patrol_danger_tiles(state)
        unsafe_patrol_tiles = patrol_current | patrol_next

        if next_step_pos in unsafe_patrol_tiles:
            # Safe to stand still if no patrol is stepping onto our current tile
            if (
                current_pos not in patrol_next
                and WorldActionType.WAIT in state.allowed_actions
            ):
                return WorldAction.wait()

            # Use DFS to pick the safe adjacent tile with the most open escape room
            blocked_tiles = unsafe_patrol_tiles | set(static_enemies.keys())
            best_dodge_pos: Position | None = None
            best_escape_room = -1

            for dr, dc in ((-1, 0), (1, 0), (0, 1), (0, -1)):
                dodge_pos = Position(current_pos.row + dr, current_pos.column + dc)
                if state.is_traversable(dodge_pos) and dodge_pos not in blocked_tiles:
                    escape_room = self._dfs_open_space(state, dodge_pos, blocked_tiles)
                    if escape_room > best_escape_room:
                        best_escape_room = escape_room
                        best_dodge_pos = dodge_pos

            if best_dodge_pos is not None:
                next_step_pos = best_dodge_pos
            elif WorldActionType.WAIT in state.allowed_actions:
                return WorldAction.wait()

        # 6. ENGAGE ONLY STATIC (NON-PATROL) ENEMIES
        if (
            WorldActionType.ENGAGE in state.allowed_actions
            and next_step_pos in static_enemies
        ):
            enemy_id, _ = static_enemies[next_step_pos]
            return WorldAction(
                action_type=WorldActionType.ENGAGE,
                target_id=enemy_id,
            )

        # 7. MOVE TOWARD NEXT STEP
        row_diff = next_step_pos.row - current_pos.row
        col_diff = next_step_pos.column - current_pos.column

        if row_diff == -1 and WorldActionType.MOVE_NORTH in state.allowed_actions:
            return WorldAction(action_type=WorldActionType.MOVE_NORTH)
        if row_diff == 1 and WorldActionType.MOVE_SOUTH in state.allowed_actions:
            return WorldAction(action_type=WorldActionType.MOVE_SOUTH)
        if col_diff == 1 and WorldActionType.MOVE_EAST in state.allowed_actions:
            return WorldAction(action_type=WorldActionType.MOVE_EAST)
        if col_diff == -1 and WorldActionType.MOVE_WEST in state.allowed_actions:
            return WorldAction(action_type=WorldActionType.MOVE_WEST)

        return WorldAction.wait()

    def _bfs_reachable(
        self, state: WorldSnapshot, start_pos: Position
    ) -> dict[Position, int]:
        """Uses Breadth-First Search (BFS) with a queue to find all reachable tiles."""
        distances: dict[Position, int] = {start_pos: 0}
        queue: deque[Position] = deque([start_pos])

        while queue:
            node = queue.popleft()
            next_dist = distances[node] + 1

            for dr, dc in ((-1, 0), (1, 0), (0, 1), (0, -1)):
                neighbor = Position(row=node.row + dr, column=node.column + dc)
                if neighbor not in distances and state.is_traversable(neighbor):
                    distances[neighbor] = next_dist
                    queue.append(neighbor)

        return distances

    def _dfs_open_space(
        self,
        state: WorldSnapshot,
        start_pos: Position,
        blocked_tiles: set[Position],
        max_depth: int = 6,
    ) -> int:
        """Uses Depth-First Search (DFS) with a stack to measure open escape space."""
        stack: list[tuple[Position, int]] = [(start_pos, 0)]
        visited: set[Position] = {start_pos}

        while stack:
            node, depth = stack.pop()
            if depth >= max_depth:
                continue

            for dr, dc in ((-1, 0), (1, 0), (0, 1), (0, -1)):
                neighbor = Position(row=node.row + dr, column=node.column + dc)
                if (
                    neighbor not in visited
                    and neighbor not in blocked_tiles
                    and state.is_traversable(neighbor)
                ):
                    visited.add(neighbor)
                    stack.append((neighbor, depth + 1))

        return len(visited)

    def _get_static_enemies(
        self, state: WorldSnapshot
    ) -> dict[Position, tuple[str, int]]:
        """Maps live non-patrol enemy Positions to (enemy_id, encounter_penalty)."""
        patrol_ids = {patrol.enemy_id for patrol in state.level.patrols}
        penalties = {
            enemy.enemy_id: enemy.encounter_penalty for enemy in state.level.enemies
        }
        static: dict[Position, tuple[str, int]] = {}

        if state.enemy_observations:
            for obs in state.enemy_observations:
                if (
                    obs.enemy_id not in patrol_ids
                    and obs.position is not None
                    and obs.enemy_id not in state.defeated_enemy_ids
                ):
                    static[obs.position] = (
                        obs.enemy_id,
                        penalties.get(obs.enemy_id, 5),
                    )
        else:
            for enemy in state.level.enemies:
                if (
                    enemy.enemy_id not in patrol_ids
                    and enemy.enemy_id not in state.defeated_enemy_ids
                ):
                    static[enemy.position] = (enemy.enemy_id, enemy.encounter_penalty)

        return static

    def _get_patrol_danger_tiles(
        self, state: WorldSnapshot
    ) -> tuple[set[Position], set[Position]]:
        """Returns (current_patrol_positions, next_turn_patrol_positions)."""
        patrol_routes = {
            patrol.enemy_id: patrol.positions for patrol in state.level.patrols
        }
        current_tiles: set[Position] = set()
        next_tiles: set[Position] = set()

        for obs in state.enemy_observations:
            if (
                obs.enemy_id not in patrol_routes
                or obs.position is None
                or obs.enemy_id in state.defeated_enemy_ids
            ):
                continue

            current_tiles.add(obs.position)
            route = patrol_routes[obs.enemy_id]
            if route and obs.phase is not None:
                next_phase = (obs.phase + 1) % len(route)
                next_tiles.add(route[next_phase])

        return current_tiles, next_tiles

    def _choose_best_target(
        self, state: WorldSnapshot, current_pos: Position
    ) -> Position:
        """Picks the highest-profit reachable artifact, or the exit if none are worth it."""
        exit_pos = state.exit_position
        reachable_steps = self._bfs_reachable(state, current_pos)
        _, direct_exit_cost = self._find_path_and_cost(state, current_pos, exit_pos)

        best_target = exit_pos
        best_net_gain = 0
        collect_cost = max(1, state.deduction_rate)

        for artifact in state.level.artifacts:
            if artifact.artifact_id in state.collected_artifact_ids:
                continue
            if artifact.position not in reachable_steps:
                continue

            _, cost_to_art = self._find_path_and_cost(
                state, current_pos, artifact.position
            )
            _, cost_art_to_exit = self._find_path_and_cost(
                state, artifact.position, exit_pos
            )

            if cost_to_art is None or cost_art_to_exit is None:
                continue

            baseline = direct_exit_cost if direct_exit_cost is not None else 0
            extra_cost = (cost_to_art + collect_cost + cost_art_to_exit) - baseline
            net_gain = artifact.value - extra_cost

            if net_gain > best_net_gain:
                best_net_gain = net_gain
                best_target = artifact.position

        return best_target

    def _find_path_and_cost(
        self, state: WorldSnapshot, start_pos: Position, goal_pos: Position
    ) -> tuple[Position, int | None]:
        """Returns (next_step_position, total_cost) from start_pos to goal_pos."""
        if start_pos == goal_pos:
            return start_pos, 0

        static_enemies = self._get_static_enemies(state)
        patrol_current, _ = self._get_patrol_danger_tiles(state)
        step_penalty = max(1, state.deduction_rate)

        queue: list[tuple[int, int, Position, list[Position]]] = []
        heapq.heappush(queue, (0, 0, start_pos, [start_pos]))

        lowest_costs: dict[tuple[int, int], int] = {
            (start_pos.row, start_pos.column): 0
        }
        step_counter = 0

        while queue:
            current_cost, _, node, path = heapq.heappop(queue)

            if node == goal_pos:
                next_pos = path[1] if len(path) > 1 else start_pos
                return next_pos, current_cost

            neighbors = [
                Position(row=node.row - 1, column=node.column),
                Position(row=node.row + 1, column=node.column),
                Position(row=node.row, column=node.column + 1),
                Position(row=node.row, column=node.column - 1),
            ]

            for neighbor in neighbors:
                if not state.is_traversable(neighbor):
                    continue

                additional_cost = step_penalty
                if neighbor in static_enemies:
                    _, penalty = static_enemies[neighbor]
                    additional_cost += step_penalty + penalty
                elif neighbor in patrol_current:
                    additional_cost += 2

                new_total_cost = current_cost + additional_cost
                neighbor_coord = (neighbor.row, neighbor.column)

                if (
                    neighbor_coord not in lowest_costs
                    or new_total_cost < lowest_costs[neighbor_coord]
                ):
                    lowest_costs[neighbor_coord] = new_total_cost
                    step_counter += 1
                    heapq.heappush(
                        queue,
                        (new_total_cost, step_counter, neighbor, path + [neighbor]),
                    )

        return start_pos, None