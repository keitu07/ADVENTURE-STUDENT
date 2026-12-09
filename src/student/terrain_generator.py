"""Generate canonical terrain deterministically from specification and seed."""

import random
from collections import deque

from src.api import (
    GenerationFailure,
    Terrain,
    TerrainGenerationSpec,
    TerrainTopology,
)

WALL = "#"
PATH = "."


class TerrainGenerator:
    """Keep state local; identical inputs must also agree across fresh instances."""

    def __init__(self) -> None:
        pass

    def generate_terrain(
        self, specification: TerrainGenerationSpec, seed: int
    ) -> Terrain:
        if not isinstance(specification, TerrainGenerationSpec):
            raise GenerationFailure(
                "terrain-generator", "Valid TerrainGenerationSpec is required."
            )

        if type(seed) is not int or seed < 0:
            raise GenerationFailure(
                "terrain-generator", "Seed must be a nonnegative integer."
            )

        rng = random.Random(seed)
        rows = specification.rows
        cols = specification.columns

        for _ in range(specification.max_attempts):
            grid = [[WALL] * cols for _ in range(rows)]
            topo = specification.topology

            if topo == TerrainTopology.STRAIGHT_PATH:
                ok = self._carve_straight(grid, specification, rng)
            elif topo == TerrainTopology.BENT_PATH:
                ok = self._carve_bent(grid, specification, rng)
            elif topo == TerrainTopology.BRANCHING_TREE:
                ok = self._carve_tree(grid, specification, rng)
            else:
                ok = self._carve_general(grid, specification, rng)

            if ok and self._is_valid(grid, specification):
                return Terrain(terrain_rows=tuple("".join(row) for row in grid))

        raise GenerationFailure(
            "terrain-generator",
            "Could not generate valid terrain within max_attempts.",
        )

    def _carve_straight(
        self, grid: list[list[str]], spec: TerrainGenerationSpec, rng: random.Random
    ) -> bool:
        rows, cols = spec.rows, spec.columns
        max_len = min(max(rows, cols), spec.max_open_tiles)
        min_len = max(1, spec.min_open_tiles)
        if min_len > max_len:
            return False

        length = rng.randint(min_len, max_len)
        options = []
        if length <= cols:
            options.append("H")
        if length <= rows:
            options.append("V")
        if not options:
            return False

        if rng.choice(options) == "H":
            r = rng.randrange(rows)
            start_c = rng.randint(0, cols - length)
            for c in range(start_c, start_c + length):
                grid[r][c] = PATH
        else:
            c = rng.randrange(cols)
            start_r = rng.randint(0, rows - length)
            for r in range(start_r, start_r + length):
                grid[r][c] = PATH
        return True

    def _carve_bent(
        self, grid: list[list[str]], spec: TerrainGenerationSpec, rng: random.Random
    ) -> bool:
        rows, cols = spec.rows, spec.columns
        if rows < 2 or cols < 2:
            return False

        min_len = max(3, spec.min_open_tiles)
        max_len = spec.max_open_tiles
        if min_len > max_len:
            return False

        target = rng.randint(min_len, max_len)
        starts = [(r, c) for r in range(rows) for c in range(cols)]
        rng.shuffle(starts)
        dirs = [(-1, 0), (1, 0), (0, -1), (0, 1)]
        budget = [2500]

        for start in starts:
            path = [start]
            visited = {start}

            def dfs(prev_dir: tuple[int, int] | None, turned: bool) -> bool:
                if len(path) == target:
                    return turned
                if budget[0] <= 0:
                    return False
                budget[0] -= 1

                r, c = path[-1]
                step_dirs = list(dirs)
                rng.shuffle(step_dirs)

                for dr, dc in step_dirs:
                    nr, nc = r + dr, c + dc
                    nxt = (nr, nc)
                    if not (0 <= nr < rows and 0 <= nc < cols) or nxt in visited:
                        continue

                    touches_body = any(
                        (nr + ar, nc + ac) in visited and (nr + ar, nc + ac) != (r, c)
                        for ar, ac in dirs
                    )
                    if touches_body:
                        continue

                    next_turned = turned or (
                        prev_dir is not None and (dr, dc) != prev_dir
                    )
                    path.append(nxt)
                    visited.add(nxt)
                    if dfs((dr, dc), next_turned):
                        return True
                    path.pop()
                    visited.remove(nxt)

                return False

            if dfs(None, False):
                for r, c in path:
                    grid[r][c] = PATH
                return True

        return False

    def _carve_tree(
        self, grid: list[list[str]], spec: TerrainGenerationSpec, rng: random.Random
    ) -> bool:
        rows, cols = spec.rows, spec.columns
        if spec.max_open_tiles == 0:
            return True

        target = rng.randint(max(1, spec.min_open_tiles), spec.max_open_tiles)
        start = (rng.randrange(rows), rng.randrange(cols))
        open_set = {start}
        dirs = ((-1, 0), (1, 0), (0, -1), (0, 1))

        while len(open_set) < target:
            candidates = []
            branch_candidates = []
            has_branch = any(
                sum(1 for dr, dc in dirs if (r + dr, c + dc) in open_set) >= 3
                for r, c in open_set
            )

            for r in range(rows):
                for c in range(cols):
                    if (r, c) in open_set:
                        continue
                    adj = [
                        (r + dr, c + dc)
                        for dr, dc in dirs
                        if (r + dr, c + dc) in open_set
                    ]
                    if len(adj) == 1:
                        candidates.append((r, c))
                        parent = adj[0]
                        parent_deg = sum(
                            1
                            for dr, dc in dirs
                            if (parent[0] + dr, parent[1] + dc) in open_set
                        )
                        if not has_branch and parent_deg == 2:
                            branch_candidates.append((r, c))

            pool = branch_candidates if branch_candidates else candidates
            if not pool:
                break
            open_set.add(rng.choice(pool))

        if not (spec.min_open_tiles <= len(open_set) <= spec.max_open_tiles):
            return False

        for r, c in open_set:
            grid[r][c] = PATH
        return True

    def _carve_general(
        self, grid: list[list[str]], spec: TerrainGenerationSpec, rng: random.Random
    ) -> bool:
        rows, cols = spec.rows, spec.columns
        if spec.max_open_tiles == 0:
            return True

        target = rng.randint(max(1, spec.min_open_tiles), spec.max_open_tiles)
        start = (rng.randrange(rows), rng.randrange(cols))
        open_set = {start}
        frontier = set()

        for nr, nc in (
            (start[0] - 1, start[1]),
            (start[0] + 1, start[1]),
            (start[0], start[1] - 1),
            (start[0], start[1] + 1),
        ):
            if 0 <= nr < rows and 0 <= nc < cols:
                frontier.add((nr, nc))

        while len(open_set) < target and frontier:
            nxt = rng.choice(sorted(frontier))
            frontier.remove(nxt)
            open_set.add(nxt)
            for nr, nc in (
                (nxt[0] - 1, nxt[1]),
                (nxt[0] + 1, nxt[1]),
                (nxt[0], nxt[1] - 1),
                (nxt[0], nxt[1] + 1),
            ):
                if 0 <= nr < rows and 0 <= nc < cols and (nr, nc) not in open_set:
                    frontier.add((nr, nc))

        for r, c in open_set:
            grid[r][c] = PATH
        return True

    def _is_valid(self, grid: list[list[str]], spec: TerrainGenerationSpec) -> bool:
        open_cells = [
            (r, c)
            for r in range(spec.rows)
            for c in range(spec.columns)
            if grid[r][c] == PATH
        ]
        if not (spec.min_open_tiles <= len(open_cells) <= spec.max_open_tiles):
            return False
        if not open_cells:
            return True

        seen = {open_cells[0]}
        queue = deque([open_cells[0]])
        while queue:
            r, c = queue.popleft()
            for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                if (
                    0 <= nr < spec.rows
                    and 0 <= nc < spec.columns
                    and grid[nr][nc] == PATH
                    and (nr, nc) not in seen
                ):
                    seen.add((nr, nc))
                    queue.append((nr, nc))

        return len(seen) == len(open_cells)