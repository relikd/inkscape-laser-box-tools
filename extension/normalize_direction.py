'''
Orient selected, nested SVG path loops for nonzero filling.

Assumptions:
- Each selected <path> contains exactly one closed loop.
- Loops are nested or disjoint; they do not intersect or touch.
'''
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from itertools import chain
from typing import TYPE_CHECKING

import inkex

if TYPE_CHECKING:
    from argparse import ArgumentParser

    from inkex.elements._polygons import PathElement
    from inkex.paths import Path
    from inkex.transforms import Transform, Vector2d
    from inkex.utils import Boolean
    Point = tuple[float, float]
else:
    from inkex import Boolean, Path, PathElement


def detect_path_directions(path: Path) -> 'list[bool | None]':
    '''Dev: currently unused.'''
    rv: list[bool | None] = []
    for subpath in path.subpath_iterator():
        if not subpath or subpath[-1].letter in 'Zz':
            rv.append(None)
            continue
        area: float = inkex.bezier.csparea(subpath.to_superpath())
        rv.append(None if area == 0 else area > 0)
    return rv


# TODO: use dynamic size approximation + config setting
def approx_curve(path: Path, steps: int = 16) -> list['Point']:
    '''
    Approximate one closed path as points for area/containment tests.

    Raises
    ------
    ValueError: if path contains multiple subpaths
    '''
    csp = path.to_superpath()
    if len(csp) != 1:
        msg = 'Each selected path must contain exactly one subpath'
        raise ValueError(msg)

    # [incoming control point, anchor, outgoing control point]
    nodes: list[list[tuple[float, float, float]]] = csp[0]
    points = []

    for node, next_node in zip(nodes, nodes[1:] + nodes[:1], strict=True):
        start, cp1, cp2, end = node[1], node[2], next_node[0], next_node[1]

        for j in range(steps):
            t = j / steps
            u = 1.0 - t
            a, b, c, d = u**3, 3 * u**2 * t, 3 * u * t**2, t**3
            points.append((
                a * start[0] + b * cp1[0] + c * cp2[0] + d * end[0],
                a * start[1] + b * cp1[1] + c * cp2[1] + d * end[1]))

    return points


def get_bounds(points: 'Sequence[Vector2d|Point]') \
        -> tuple[float, float, float, float]:
    '''Return min / max values of all points in path.'''
    if not points:
        return 1, 1, -1, -1
    left = right = points[0][0]
    top = bottom = points[0][1]
    for x, y in points[1:]:
        left = min(left, x)
        top = min(top, y)
        right = max(right, x)
        bottom = max(bottom, y)
    return left, top, right, bottom


def signed_area(points: 'Sequence[Vector2d|Point]') -> float:
    '''Return signed area. Negative means counter-clockwise.'''
    return 0.5 * sum(
        x1 * y2 - x2 * y1
        for (x1, y1), (x2, y2) in zip(points, chain(points[1:], points[:1]),
                                      strict=True)
    )


def in_polygon(point: 'Vector2d|Point', polygon: 'Sequence[Vector2d|Point]')\
        -> bool:
    '''Ray-cast test if point is in polygon.'''
    x, y = point
    inside = False
    for (x1, y1), (x2, y2) in zip(polygon, chain(polygon[1:], polygon[:1]),
                                  strict=True):
        if (y1 > y) != (y2 > y):
            cross_x = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < cross_x:
                inside = not inside
    return inside


def reverse_fixed(path: Path) -> Path:
    '''Built-in `Path.reverse` does not handle S and T commands well.'''
    rv = Path()
    for cmd, proxy in zip(path, path.proxy_iterator(), strict=True):
        rv.append(proxy.to_curve() if cmd.letter in 'STst' else cmd)
    return rv.reverse()


@dataclass
class Loop:
    element: PathElement
    index: int
    path: Path
    points: list['Vector2d']
    area: float
    bbox: tuple[float, float, float, float]

    def __init__(self, elem: PathElement, index: int, path: Path) -> None:
        self.element = elem  # same for multiple Loop objects
        self.index = index
        self.path = path
        transform: Transform = elem.composed_transform()
        self.points = [transform.apply_to_point(x) for x in approx_curve(path)]
        self.area = signed_area(self.points)
        self.bbox = get_bounds(self.points)

    @property
    def key(self) -> tuple[int, int]:
        return id(self.element), self.index

    def is_inside(self, other: 'Loop') -> bool:
        '''If strictly inside. `False` if only edges are touching.'''
        i, o = self.bbox, other.bbox  # inner, outer (left, top, right, bottom)
        if i[0] >= o[2] or i[1] >= o[3] or i[2] <= o[0] or i[3] <= o[1]:
            return False

        for point in self.points:
            # Skip if points are equal. We dont know on which side the shape is
            if point in other.points:
                continue
            return in_polygon(point, other.points)
        return False

    def is_clockwise(self) -> bool:
        return self.area > 0


class LoopAnalyzer:
    @staticmethod
    def find(elements: Iterable[PathElement]) -> Iterator['Loop']:
        '''Break path elements apart such that all loops are separate.'''
        for elem in elements:
            if not isinstance(elem, PathElement):
                continue

            path = Path(elem.get('d', ''))
            for index, subpath in enumerate(path.break_apart()):
                yield Loop(elem, index, subpath)

    @staticmethod
    def normalize(elements: Iterable[PathElement], *, reverse: bool = False) \
            -> None:
        '''Detect which path loops are contained in another loop.'''
        loops = sorted(LoopAnalyzer.find(elements), key=lambda x: abs(x.area))
        parents = {}

        for index, loop in enumerate(loops):
            # Larger loops follow smaller ones.
            # The first containing candidate is the smallest enclosing parent.
            for candidate in loops[index + 1:]:
                if loop.is_inside(candidate):
                    parents[loop.key] = candidate
                    break

        depths: dict[tuple[int, int], int] = {}

        def depth(loop: Loop) -> int:
            key = loop.key
            if key not in depths:
                parent = parents.get(key)
                depths[key] = 0 if parent is None else depth(parent) + 1
            return depths[key]

        groupby: dict[int, list[Loop]] = {}

        for item in loops:
            groupby.setdefault(id(item.element), []).append(item)

        for group in groupby.values():
            combined = Path()
            for subitem in sorted(group, key=lambda x: x.index):
                needs_clockwise = (depth(subitem) & 1) == (0 if reverse else 1)
                if subitem.is_clockwise() != needs_clockwise:
                    combined += reverse_fixed(subitem.path)
                else:
                    combined += subitem.path

            group[0].element.path = combined


class NormalizeDirection(inkex.EffectExtension):
    def add_arguments(self, pars: 'ArgumentParser') -> None:  # noqa: PLR6301
        pars.add_argument('--reverse', type=Boolean, default=False)

    def effect(self) -> None:
        paths = self.svg.selection.get(PathElement)
        if not paths:
            self.msg('Select one or more path objects first.')
            return

        LoopAnalyzer.normalize(paths, reverse=self.options.reverse)


NormalizeDirection().run()
