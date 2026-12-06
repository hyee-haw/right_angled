# Copyright (C) 2026 Hyee Haw
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://gnu.org>.

import math
import time


Constraint = tuple[int, int, float]
Edge = tuple[int, int, tuple[float, float], tuple[float, float], bool]
TOLERANCE = 0.01
SEARCH_LIMIT = 20000
SEARCH_TIMEOUT = 2.0


class AlignmentConflict(ValueError):
    """The requested connections cannot all be aligned."""


class AlignmentSearchLimit(RuntimeError):
    """The orientation search did not finish within its limit."""


class SearchBudget:
    """Share a search limit across related constraint searches."""

    def __init__(self) -> None:
        self.deadline = time.monotonic() + SEARCH_TIMEOUT
        self.examined = 0

    def consume(self) -> None:
        self.examined += 1
        if self.examined > SEARCH_LIMIT or time.monotonic() > self.deadline:
            raise AlignmentSearchLimit("Right-angle search limit reached")


def _solve_axis(
    count: int, constraints: list[Constraint], fixed: set[int]
) -> tuple[list[float], float] | None:
    adjacency: list[list[tuple[int, float]]] = [[] for _ in range(count)]
    for first, second, difference in constraints:
        adjacency[first].append((second, difference))
        adjacency[second].append((first, -difference))

    values = [0.0] * count
    seen = [False] * count
    result = [0.0] * count
    for start in range(count):
        if seen[start]:
            continue
        seen[start] = True
        component = [start]
        stack = [start]
        while stack:
            node = stack.pop()
            value = values[node]
            for other, difference in adjacency[node]:
                expected = value + difference
                if not seen[other]:
                    values[other] = expected
                    seen[other] = True
                    component.append(other)
                    stack.append(other)
                elif abs(values[other] - expected) > TOLERANCE:
                    return None

        anchors = [values[node] for node in component if node in fixed]
        if anchors:
            anchor = anchors[0]
            if any(abs(value - anchor) > TOLERANCE for value in anchors):
                return None
            shift = -anchor
        else:
            shift = -sum(values[node] for node in component) / len(component)
        for node in component:
            value = values[node]
            result[node] = 0.0 if node in fixed else value + shift
    for first, second, difference in constraints:
        if abs(result[second] - result[first] - difference) > TOLERANCE:
            return None
    return result, sum(value * value for value in result)


def solve(
    count: int,
    active: int,
    reroutes: set[int],
    edges: list[Edge],
    *,
    frames: set[int] | None = None,
    budget: SearchBudget | None = None,
) -> list[tuple[float, float]]:
    """Find a minimum squared displacement for all constrained edges."""
    horizontal: list[Constraint] = []
    choices: list[tuple[Constraint, Constraint, bool]] = []
    for first, second, start, end, both_reroutes in edges:
        if not all(math.isfinite(value) for value in (*start, *end)):
            raise ValueError("Socket coordinates are not finite")
        x = (first, second, start[0] - end[0])
        y = (first, second, start[1] - end[1])
        if both_reroutes:
            choices.append((x, y, abs(y[2]) <= abs(x[2])))
        else:
            horizontal.append(y)

    if frames is None:
        frames = set()
    if budget is None:
        budget = SearchBudget()
    fixed_y = {active}
    stack: list[tuple[int, list[Constraint], list[Constraint]]] = [
        (0, [], horizontal)
    ]
    best: list[tuple[float, float]] | None = None
    best_cost = math.inf
    while stack:
        budget.consume()
        index, x_constraints, y_constraints = stack.pop()
        moving_frames = {
            node
            for first, second, _ in x_constraints
            for node in (first, second)
            if node in frames
        }
        fixed_x = set(range(count)) - reroutes - moving_frames
        fixed_x.add(active)
        x_solution = _solve_axis(count, x_constraints, fixed_x)
        y_solution = _solve_axis(count, y_constraints, fixed_y)
        if x_solution is None or y_solution is None:
            continue
        x_values, x_cost = x_solution
        y_values, y_cost = y_solution
        if x_cost + y_cost >= best_cost:
            continue
        if index == len(choices):
            best = list(zip(x_values, y_values, strict=True))
            best_cost = x_cost + y_cost
            continue
        x, y, prefer_horizontal = choices[index]
        vertical = (index + 1, [*x_constraints, x], y_constraints)
        level = (index + 1, x_constraints, [*y_constraints, y])
        if prefer_horizontal:
            stack.extend((vertical, level))
        else:
            stack.extend((level, vertical))
    if best is None:
        raise AlignmentConflict("Cannot align all selected connections")
    return best
