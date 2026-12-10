"""Group duplicate files and choose which copy to keep."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar

from .media import MediaFile

M = TypeVar("M", bound=MediaFile)


@dataclass(frozen=True)
class DuplicateGroup(Generic[M]):
    keep: M
    duplicates: tuple[M, ...]

    @property
    def reclaimable_bytes(self) -> int:
        return sum(d.size for d in self.duplicates)


KeepStrategy = Callable[[MediaFile], tuple]

KEEP_STRATEGIES: dict[str, KeepStrategy] = {
    # Lower sort key wins. Ties fall back to the path so results are stable.
    "best": lambda i: (-i.quality, -i.size, i.mtime, len(str(i.path)), str(i.path)),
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


def group_duplicates(
    files: Sequence[M],
    *,
    links: Iterable[tuple[int, int]] = (),
    keep: str = "best",
) -> list[DuplicateGroup[M]]:
    """Group byte-identical files, plus any extra ``links`` between them.

    Files whose ``sha256`` is None are only grouped through ``links``.

    ``links`` are pairs of indexes into ``files`` that should count as
    duplicates (e.g. visually similar images). Grouping is transitive: if
    A~B and B~C, all three land in one group.
    """
    sort_key = KEEP_STRATEGIES[keep]
    uf = _UnionFind(len(files))

    by_sha: dict[str, int] = {}
    for i, f in enumerate(files):
        if f.sha256 is None:
            continue
        first = by_sha.setdefault(f.sha256, i)
        if first != i:
            uf.union(first, i)
    for a, b in links:
        uf.union(a, b)

    clusters: dict[int, list[M]] = defaultdict(list)
    for i, f in enumerate(files):
        clusters[uf.find(i)].append(f)

    groups = []
    for members in clusters.values():
        if len(members) < 2:
            continue
        members.sort(key=sort_key)
        groups.append(DuplicateGroup(keep=members[0], duplicates=tuple(members[1:])))
    groups.sort(key=lambda g: str(g.keep.path))
    return groups
