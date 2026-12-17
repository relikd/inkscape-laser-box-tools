import math
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

import inkex
from inkex import Vector2d
from inkex.paths import Path, curve, move

if TYPE_CHECKING:
    from argparse import ArgumentParser

    from inkex.elements._polygons import PathElement
    from inkex.paths import PathCommand
    from inkex.utils import Boolean
else:
    from inkex import Boolean, PathElement


LENGTH_TOL = 1e-5
DEG2RAD = math.pi / 180.0


class CornerType(Enum):
    Corner = 'corner'  # sharp corner
    Loop = 'loop'
    Rounded = 'rounded'


@dataclass
class DogboneOptions:
    tolerance: float = 5
    '''In degrees (90° +/- tolerance).'''
    reverse: bool = False
    '''`False`: Counter-clockwise outer edge, `True`: Clockwise outer edge.'''
    size: 'float | tuple[float, float]' = 0.1
    '''Corner size. `float` is converted to tuple `(inner, outer)`'''
    inner_corners: CornerType = CornerType.Loop
    '''Set corner type `Corner` for sharp inner edges.'''
    outer_corners: CornerType = CornerType.Rounded
    '''Set corner type `Corner` for sharp outer edges.'''

    def __post_init__(self) -> None:
        if not isinstance(self.size, tuple):
            self.size = (self.size, self.size)
        if self.size[0] < LENGTH_TOL or self.size[1] < LENGTH_TOL:
            msg = 'Corner size must be > 0.0'
            raise ValueError(msg)
        if self.inner_corners == CornerType.Corner \
                and self.outer_corners == CornerType.Corner:
            msg = ('Both, inner and outer corner type is set to "corner". '
                'This is equivalent to "keep as-is".')
            raise ValueError(msg)


def is_perpendicular(a: Vector2d, b: Vector2d, tolerance: float = 5) -> bool:
    '''Tolerance in degrees. We need a rather high tolerance here (> 0.5°).'''
    return abs(a.dot(b)) <= tolerance * DEG2RAD * a.length * b.length


def _trim(cmd: 'PathCommand', offset: Vector2d) -> 'PathCommand':
    '''Only supports M, H, V, L. Else, returns PathCommand unchanged.'''
    args = list(cmd.args)
    letter = cmd.letter
    if letter in 'Hh':
        args[0] += offset.x
    elif letter in 'Vv':
        args[0] += offset.y
    elif letter in 'LMlm':
        args[0] += offset.x
        args[1] += offset.y
    else:
        return cmd
    return type(cmd)(*args)


def _looped_corner(vec_in: Vector2d, vec_out: Vector2d, size: float) -> curve:
    '''
    Create loop curve, perpendicular to `vec_in` and `vec_out`.
    This "overshoots" the corner (away from line segments).
    '''
    cp1 = (vec_in / vec_in.length) * size
    cp2 = -(vec_out / vec_out.length) * size
    return curve(cp1, cp2, Vector2d(0, 0))


def _rounded_corner(vec_in: Vector2d, vec_out: Vector2d, size: float) \
        -> tuple[Vector2d, Vector2d, curve]:
    '''
    Create rounded corner, perpendicular to the two vectors.
    This "removes" the sharp edge of the corner.
    Returns tuple `(trim-amount-ingoing, trim-amount-outgoing, curve)`.
    '''
    radius = min(size, vec_in.length / 2, vec_out.length / 2)
    u = vec_in / vec_in.length
    v = vec_out / vec_out.length
    k = 0.55228475  # 4/3 * math.tan(math.pi / 8)

    trim_in = -u * radius
    trim_out = v * radius
    endpoint = trim_out - trim_in

    cp1 = u * (k * radius)
    cp2 = endpoint - v * (k * radius)
    return trim_in, trim_out, curve(cp1, cp2, endpoint)


def insert_corner(
    at_index: int, path: Path, vec_in: Vector2d, vec_out: Vector2d,
    opt: DogboneOptions,
) -> 'Vector2d | None':
    '''
    Assumes insert point is surrounded by two non-zero line segments (H V L Z).
    Returns `Vector2d` for corner type `Rounded` (inverse vector to line trim).

    - if `vec_in` is the last segment of its subpath AND
    - if the following subpath starts with a *relative* move ("m")

    use this vector as offset to the relative move command.
    '''
    if not is_perpendicular(vec_in, vec_out, opt.tolerance):
        return None  # NOP

    if at_index < 0:
        at_index = len(path) + at_index

    is_inner = vec_in.cross(vec_out) > 0
    size = opt.size[0] if is_inner else opt.size[1]  # type: ignore[index]
    typ = opt.inner_corners if is_inner != opt.reverse else opt.outer_corners

    if typ == CornerType.Loop:
        path.insert(at_index, _looped_corner(vec_in, vec_out, size))
        return None

    if typ == CornerType.Rounded:
        trim_in, trim_out, crnr = _rounded_corner(vec_in, vec_out, size)
        path.insert(at_index - 1, _trim(path.pop(at_index - 1), trim_in))
        path.insert(at_index, crnr)
        if path[at_index + 1].letter.islower():  # no need to trim an absolute
            path.insert(at_index + 1, _trim(path.pop(at_index + 1), -trim_out))
        return -trim_in  # inverse direction

    return None


def add_dogbones(node: PathElement, opt: DogboneOptions) -> None:
    '''Add dogbones at each perpendicular corner of a single path object.'''
    old_path = node.get_path()
    new_path = Path()

    is_subpath_start = True
    is_recording = False
    # these two will hold line segments only (H L V Z)
    first_line: Vector2d | None = None  # first line segment after M
    prev_line: Vector2d | None = None  # previous line segment
    start_i = 0  # only valid if `first_line` is set
    # if a Z ended with a trimmed, rounded corner, next relative m needs fixing
    pending_offset: Vector2d | None = None

    cmd: PathCommand
    for cmd, segment in zip(old_path, old_path.proxy_iterator(), strict=True):
        letter = segment.letter.upper()

        # detect new subpath start

        if is_subpath_start or letter == 'M':
            is_recording = True  # only evaluated in next iteration
            is_subpath_start = True  # if M without preceding Z
            if letter == 'Z':
                continue  # drop repeated Z, next iteration is still "starting"
            # NOT on absolute moves, since the end point is unaffect by trim
            if pending_offset is not None and segment.letter == 'm':
                cmd = _trim(cmd, pending_offset)  # noqa: PLW2901
            # starting subpath without M? absurd! ... ensure M exists.
            elif letter != 'M':  # any H L V C Q A
                new_path.append(move(pending_offset or Vector2d(0, 0)))
                # walk into recording branch immediately
                is_subpath_start = False

        pending_offset = None

        # detect first line after subpath start

        if is_recording and not is_subpath_start:
            first_line = None
            if letter in 'HLV':
                cur_line = segment.end_point - segment.previous_end_point
                if cur_line.length < LENGTH_TOL:
                    continue  # drop zero length line - but keep recording
                first_line = cur_line  # guaranteed non-zero
                start_i = len(new_path)
            is_recording = False  # ALL letters should stop recording

        # prepare for next iteration
        is_subpath_start = letter == 'Z'

        # copy non-lines verbatim

        new_path.append(cmd)

        if letter not in 'HLVZ':  # any M C Q A
            prev_line = None  # prev_line must be a line segment
            continue

        cur_line = segment.end_point - segment.previous_end_point
        if cur_line.length > LENGTH_TOL:
            # if last two segments are lines
            if prev_line is not None:
                insert_corner(-1, new_path, prev_line, cur_line, opt)
            prev_line = cur_line  # guaranteed non-zero

        elif letter == 'Z':  # length is zero (Z ends on M)
            if prev_line is None:
                continue
            new_path.pop(-2)  # previous line segment can be replaced by Z
            # DONT `continue` here!
        else:
            new_path.pop()  # drop all lines with zero length (excl. Z)
            continue

        # post-processing, insert corner at start of subpath (if perpendicular)

        if letter == 'Z' and first_line is not None:
            pending_offset = insert_corner(
                start_i, new_path, prev_line, first_line, opt)

    node.set_path(new_path)


class Dogbone(inkex.EffectExtension):
    def add_arguments(self, pars: 'ArgumentParser') -> None:  # noqa: PLR6301
        pars.add_argument('--tolerance', type=float, default=5,
                          help='In degrees (90° +/- tolerance).')
        pars.add_argument('--reverse-direction', type=Boolean, default=False)
        pars.add_argument('--corner-size', type=float, default=0.1)
        pars.add_argument('--corner-size-inner', type=float, default=0,
                          help='If 0, fallback to --corner-size')
        pars.add_argument('--corner-size-outer', type=float, default=0,
                          help='If 0, fallback to --corner-size')
        pars.add_argument('--inner-corners',
                          type=CornerType, default=CornerType.Loop)
        pars.add_argument('--outer-corners',
                          type=CornerType, default=CornerType.Rounded)

    def effect(self) -> None:
        paths = self.svg.selection.get(PathElement)
        if not paths:
            self.msg('Select one or more path objects first.')
            return

        try:
            options = DogboneOptions(
                tolerance=self.options.tolerance,
                reverse=self.options.reverse_direction,
                size=(
                    self.options.corner_size_inner or self.options.corner_size,
                    self.options.corner_size_outer or self.options.corner_size,
                ),
                inner_corners=self.options.inner_corners,
                outer_corners=self.options.outer_corners,
            )
        except ValueError as e:
            self.msg(f'ERROR: {e}')
            return

        for element in paths:
            add_dogbones(element, options)


if __name__ == '__main__':
    Dogbone().run()
