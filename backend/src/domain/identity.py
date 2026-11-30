"""Physical headset identity and leakage-safe holdout splitting.

晚到的编号更正把同一台讲解器的新旧编号连成一个连通分量（component）。
一台设备出现过的全部班次必须整体进入训练折或留出折，否则同一物理设备会
同时出现在训练集和留出集里，维修预测就会"串样"（数据泄漏）。

本模块不接触数据库，全部规则都是可单测的纯函数。
"""
from collections.abc import Iterable, Sequence


class IdentityMap:
    """Union-find over observation IDs with a stable canonical key."""

    def __init__(self, ids: Iterable[str]):
        self._parent = {str(identifier): str(identifier) for identifier in ids}

    @property
    def ids(self) -> list[str]:
        return sorted(self._parent)

    def add(self, identifier: str) -> None:
        self._parent.setdefault(identifier, identifier)

    def find(self, identifier: str) -> str:
        root = identifier
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[identifier] != identifier:
            parent = self._parent[identifier]
            self._parent[identifier] = root
            identifier = parent
        return root

    def union(self, left: str, right: str) -> None:
        for identifier in (left, right):
            if identifier not in self._parent:
                raise KeyError(identifier)
        if left == right:
            raise ValueError("An alias must connect two different observation IDs.")
        left_root, right_root = self.find(left), self.find(right)
        # 取字典序最小根作为规范键，保证任何进程重算结果一致。
        if left_root != right_root:
            new_root, other = sorted((left_root, right_root))
            self._parent[other] = new_root

    def components(self) -> dict[str, list[str]]:
        grouped: dict[str, list[str]] = {}
        for identifier in self.ids:
            grouped.setdefault(self.find(identifier), []).append(identifier)
        for members in grouped.values():
            members.sort()
        return dict(sorted(grouped.items()))

    def device_of(self) -> dict[str, str]:
        return {identifier: self.find(identifier) for identifier in self.ids}

    @classmethod
    def build(cls, rows: Sequence[dict], alias_edges: Iterable[Sequence[str]] | None = None) -> "IdentityMap":
        identity = cls(row["id"] for row in rows)
        for edge in alias_edges or []:
            if len(edge) != 2:
                raise ValueError("Every alias edge must contain exactly two IDs.")
            identity.union(str(edge[0]), str(edge[1]))
        return identity


def group_split(rows: Sequence[dict], identity: IdentityMap, fold_modulus: int = 5,
                fold_remainder: int = 0) -> list[bool]:
    """Return one holdout flag per row; whole physical devices stay in one fold.

    用规范设备键的稳定排序序号取模，而不是按行号取模，这样换号合并后
    同一台设备的班次不会被拆到训练/留出两侧。
    """
    if fold_modulus < 2:
        raise ValueError("fold_modulus must be at least 2.")
    if not 0 <= fold_remainder < fold_modulus:
        raise ValueError("fold_remainder must be within the fold range.")
    order = sorted(identity.components())
    holdout_devices = {
        device for index, device in enumerate(order)
        if index % fold_modulus == fold_remainder
    }
    device_of = identity.device_of()
    return [device_of[row["id"]] in holdout_devices for row in rows]


def leaked_edges(rows: Sequence[dict], identity: IdentityMap,
                 previous_holdout: Iterable[str] | None) -> list[list[str]]:
    """Devices whose shifts straddled the old train/holdout boundary.

    分组切分保证同一物理设备在新折中整体同侧；所谓"串样"只可能发生在
    更正前的旧折上：某设备既有班次在旧留出集、又有班次在旧训练集。
    ``previous_holdout`` 为 None 时按历史算法（逐行取模）重建旧折。
    """
    if previous_holdout is None:
        previous_holdout = {row["id"] for index, row in enumerate(rows) if index % 5 == 0}
    previous_holdout = set(previous_holdout)
    leaks: list[list[str]] = []
    for members in identity.components().values():
        members = sorted(members)
        old_sides = {identifier in previous_holdout for identifier in members}
        if len(old_sides) > 1:
            # 报告把该设备跨折编号连起来的边，而不是全部成员对。
            leaks.extend([members[0], identifier] for identifier in members[1:])
    return sorted(leaks)


def holdout_ids(rows: Sequence[dict], flags: Sequence[bool]) -> list[str]:
    return [row["id"] for row, held in zip(rows, flags) if held]
