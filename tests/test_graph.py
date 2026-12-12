from itertools import product

from codeatlas.graph import cyclic_components
from codeatlas.models import Edge


def test_exhaustive_three_vertex_graphs() -> None:
    vertices = ["a", "b", "c"]
    pairs = list(product(vertices, repeat=2))
    for mask in range(1 << len(pairs)):
        edges = [Edge(a, b, []) for i, (a, b) in enumerate(pairs) if mask & (1 << i)]
        # Independent oracle: transitive closure with positive-length paths.
        reach = {(e.source, e.target) for e in edges}
        for k in vertices:
            for a, b in pairs:
                if (a, k) in reach and (k, b) in reach:
                    reach.add((a, b))
        groups = {
            tuple(b for b in vertices if (a, b) in reach and (b, a) in reach) for a in vertices
        }
        assert cyclic_components(vertices, edges) == [list(g) for g in sorted(groups) if g]


def test_long_chain() -> None:
    vertices = [str(i) for i in range(10_000)]
    edges = [Edge(vertices[i - 1], vertices[i], []) for i in range(1, len(vertices))]
    assert cyclic_components(vertices, edges) == []
    edges.append(Edge(vertices[-1], vertices[0], []))
    assert cyclic_components(vertices, edges) == [sorted(vertices)]
