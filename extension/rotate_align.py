import math
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

import inkex

if TYPE_CHECKING:
    from argparse import ArgumentParser
    from collections.abc import Iterable

    from inkex.elements._polygons import PathElement
    from inkex.transforms import Transform, Vector2d
else:
    from inkex import PathElement


@dataclass
class RotatedEdge:
    start: 'Vector2d'
    end: 'Vector2d'
    rotation: float
    '''Rotation to the nearest horizontal or vertical axis.'''

    def transform(self) -> 'Transform':
        '''
        Calculate rotation between the two selected points.
        Returns rotation transform to the nearest horizontal or vertical axis.
        '''
        # Rotate around the midpoint of the segment.
        cx = (self.start.x + self.end.x) / 2
        cy = (self.start.y + self.end.y) / 2
        rotate = inkex.Transform()
        rotate.add_rotate(self.rotation, cx, cy)
        return rotate


def find_rotated_edge(
    paths: 'Iterable[PathElement]',
    *,
    min_length: float = 1e-3,
    angle_tol: float = 1e-2,
) -> 'tuple[bool, RotatedEdge | None]':
    '''
    Iterate over all path segments (H, L, V, Z) and find the longest one
    satisfying the tolerance test.

    Params
    ------
    `min_length`: Ignore line segments with length less than this.
    `angle_tol`: Ignore axis-aligned lines within this upper limit (in degrees).

    Returns
    -------
    A bool indicating whether at least one line segment was found.
    `(True, None)` is a valid return value (but not vice-versa).
    '''
    best = 0.0  # starting with 0, will ignore zero-length lines
    edge: RotatedEdge | None = None
    valid_selection = False
    for path in paths:
        transform: Transform = path.composed_transform()

        for segment in path.path.proxy_iterator():
            if segment.letter not in 'HLVZhlvz':
                continue

            valid_selection = True
            start = transform.apply_to_point(segment.previous_end_point)
            end = transform.apply_to_point(segment.end_point)
            dx, dy = end.x - start.x, end.y - start.y
            length = math.hypot(dx, dy)

            if length < min_length:
                continue  # ignore short lines

            if length <= best:
                continue

            # calculate angle for line
            angle = math.degrees(math.atan2(dy, dx))
            # rotation to the nearest horizontal or vertical axis
            rotation = round(angle / 90) * 90 - angle
            if abs(rotation) < angle_tol:
                continue  # ignore horizontal / vertical lines

            best = length
            edge = RotatedEdge(start, end, rotation)
    return valid_selection, edge


class RotateMode(Enum):
    AsGroup = 'as-group'
    ForEach = 'for-each'


class RotateAlign(inkex.EffectExtension):
    def add_arguments(self, pars: 'ArgumentParser') -> None:  # noqa: PLR6301
        pars.add_argument('--min-length', type=float, default=1e-3)
        pars.add_argument('--angle-tolerance', type=float, default=1e-2)
        pars.add_argument(
            '--mode', type=RotateMode, default=RotateMode.AsGroup, help='''
Whether to process selected objects individually or as a group.''')

    def effect(self) -> None:
        mode: RotateMode = self.options.mode
        queue: list[Iterable[PathElement]]
        if mode == RotateMode.AsGroup:
            queue = [self.svg.selection.get(PathElement)]
        elif mode == RotateMode.ForEach:
            queue = [(x for x in group.iter() if isinstance(x, PathElement))
                     for group in self.svg.selection]

        ml: float = self.options.min_length
        at: float = self.options.angle_tolerance
        valid_selection = False
        result = []
        for obj in queue:
            valid, edge = find_rotated_edge(obj, min_length=ml, angle_tol=at)
            valid_selection |= valid
            result.append(edge)

        if not valid_selection:
            self.msg(
                'Select one object (or group) for rotation alignment. '
                'That object must contain at least one line segment. '
                'All selected paths will be treated as a single object.')
            return

        if mode == RotateMode.AsGroup:
            # there is only one item, repeat it for as many as selection count
            result *= len(self.svg.selection)

        for obj, edge in zip(self.svg.selection, result, strict=True):
            if edge:
                obj.transform = edge.transform() @ obj.transform


if __name__ == '__main__':
    RotateAlign().run()
