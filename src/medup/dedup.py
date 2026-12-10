"""Group duplicate images and choose which copy to keep."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .hashing import ImageInfo, hamming


@dataclass(frozen=True)
class DuplicateGroup:
    keep: ImageInfo
    duplicates: tuple[ImageInfo, ...]

    @property
    def reclaimable_bytes(self) -> int:
        return sum(d.size for d in self.duplicates)


KeepStrategy = Callable[[ImageInfo], tuple]

KEEP_STRATEGIES: dict[str, KeepStrategy] = {
    # Lower sort key wins. Ties fall back to the path so results are stable.
    "best": lambda i: (-i.pixels, -i.size, i.mtime, len(str(i.path)), str(i.path)),
    "oldest": lambda i: (i.mtime, str(i.path)),
    "newest": lambda i: (-i.mtime, str(i.path)),
    "shortest-path": lambda i: (len(str(i.path)), str(i.path)),
}


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


class _BKTree:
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


def find_duplicates(
    images: Sequence[ImageInfo],
    *,
    threshold: int = 0,
    keep: str = "best",
) -> list[DuplicateGroup]:
    """Group images that are duplicates of each other.

    ``threshold`` is the maximum Hamming distance between perceptual hashes.
    0 matches only byte-identical files. Grouping is transitive: if A~B and
    B~C, all three land in one group.
    """
    if threshold < 0:
        raise ValueError("threshold must be >= 0")
    sort_key = KEEP_STRATEGIES[keep]
    uf = _UnionFind(len(images))

    # Byte-identical files are always duplicates.
    by_sha: dict[str, int] = {}
    for i, info in enumerate(images):
        first = by_sha.setdefault(info.sha256, i)
        if first != i:
            uf.union(first, i)

    if threshold > 0:
        tree = _BKTree()
        for i, info in enumerate(images):
            for j in tree.query(info.dhash, threshold):
                uf.union(j, i)
            tree.add(info.dhash, i)

    clusters: dict[int, list[ImageInfo]] = defaultdict(list)
    for i, info in enumerate(images):
        clusters[uf.find(i)].append(info)

    groups = []
    for members in clusters.values():
        if len(members) < 2:
            continue
        members.sort(key=sort_key)
        groups.append(DuplicateGroup(keep=members[0], duplicates=tuple(members[1:])))
    groups.sort(key=lambda g: str(g.keep.path))
    return groups
