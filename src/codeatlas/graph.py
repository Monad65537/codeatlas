"""Iterative Kosaraju traversal over project-relative vertex IDs."""

from collections.abc import Iterable, Iterator

from .models import Edge


def _finish_order(adjacency: dict[str, list[str]]) -> list[str]:
    order = []
    seen = set()
    for root in adjacency:
        if root in seen:
            continue
        seen.add(root)
        stack: list[tuple[str, Iterator[str]]] = [(root, iter(adjacency[root]))]
        while stack:
            vertex, neighbors = stack[-1]
            child = next(neighbors, None)
            if child is None:
                stack.pop()
                order.append(vertex)
            elif child not in seen:
                seen.add(child)
                stack.append((child, iter(adjacency[child])))
    return order


def cyclic_components(vertices: Iterable[str], edges: Iterable[Edge]) -> list[list[str]]:
    forward: dict[str, list[str]] = {vertex: [] for vertex in vertices}
    reverse: dict[str, list[str]] = {vertex: [] for vertex in forward}
    for edge in edges:
        forward[edge.source].append(edge.target)
        reverse[edge.target].append(edge.source)

    seen = set()
    cycles = []
    for root in reversed(_finish_order(forward)):
        if root in seen:
            continue
        seen.add(root)
        pending = [root]
        group = []
        while pending:
            vertex = pending.pop()
            group.append(vertex)
            for neighbor in reverse[vertex]:
                if neighbor not in seen:
                    seen.add(neighbor)
                    pending.append(neighbor)
        if len(group) > 1 or root in forward[root]:
            cycles.append(sorted(group))
    return sorted(cycles)
