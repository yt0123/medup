"""Find visually similar images by perceptual-hash distance."""

from __future__ import annotations

from collections.abc import Iterator, Sequence

from ..perceptual import hamming


class BKTree:
    """Metric tree for fast "all hashes within distance d" queries."""

    def __init__(self) -> None:
        self.root: tuple[int, int, dict] | None = None  # (hash, index, children)

    def add(self, value: int, index: int) -> None:
        if self.root is None:
            self.root = (value, index, {})
            return
        node = self.root
        while True:
            dist = hamming(value, node[0])
            child = node[2].get(dist)
            if child is None:
                node[2][dist] = (value, index, {})
                return
            node = child

    def query(self, value: int, max_dist: int) -> list[int]:
        if self.root is None:
            return []
        found: list[int] = []
        stack = [self.root]
        while stack:
            node_value, node_index, children = stack.pop()
            dist = hamming(value, node_value)
            if dist <= max_dist:
                found.append(node_index)
            for d, child in children.items():
                if dist - max_dist <= d <= dist + max_dist:
                    stack.append(child)
        return found


def similar_pairs(hashes: Sequence[int], threshold: int) -> Iterator[tuple[int, int]]:
    """Yield index pairs whose hashes differ in at most ``threshold`` bits."""
    tree = BKTree()
    for i, h in enumerate(hashes):
        for j in tree.query(h, threshold):
            yield j, i
        tree.add(h, i)
