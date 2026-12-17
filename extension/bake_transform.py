from collections import deque
from typing import TYPE_CHECKING

import inkex

if TYPE_CHECKING:
    from inkex.elements._base import BaseElement
    from inkex.elements._polygons import PathElement


GEOMETRY_ATTRS = {
    'd', 'x', 'y', 'width', 'height', 'rx', 'ry',
    'cx', 'cy', 'r', 'x1', 'y1', 'x2', 'y2', 'points',
}


def convert(node: 'BaseElement', transform: inkex.Transform) -> 'PathElement':
    '''Convert any object type to path (copies all attributes).'''
    rv: PathElement = node.to_path_element()
    rv.path = rv.path.transform(transform)
    rv.transform = None
    # keep styling, etc.
    for attr, value in node.attrib.items():
        if attr not in GEOMETRY_ATTRS and attr != 'transform':
            rv.set(attr, value)
    return rv


def clean_num(value: float) -> str:
    '''Convert float to str but remove unnecessary decimals.'''
    # Use a very low tolerance because we dont know where this value is used.
    if abs(value) < 1e-9:  # noqa: PLR2004
        value = 0.0  # removes sign
    return format(value, '.9g')


def bake_transform(node: 'BaseElement', tolerance: float = 1e-6) -> bool:
    '''
    Try to resolve transform by re-computing all geometry points. If `node`
    does not contain any transform, return `True` without doing anything.
    Returns `False` if a transform exists, but could not be applied.

    Raises
    ------
    ValueError: If node is Group + transform. Call `propagate_transforms` first.
    '''
    value = node.get('transform')
    if not value:
        return True

    tag = node.tag_name
    if tag == 'g':
        msg = 'Use propagate_transforms() before calling this.'
        raise ValueError(msg)

    def read(attr: str) -> float:
        return node.to_dimensionless(node.get(attr, '0'))

    transform = inkex.Transform(value)
    a, b, c, d, e, f = transform.to_hexad()
    is_rotated_or_skewed = abs(b) > tolerance or abs(c) > tolerance

    if tag in {'path', 'polyline', 'polygon'}:
        node.path = node.path.transform(transform)

    elif tag == 'line':
        x1, y1, x2, y2 = read('x1'), read('y1'), read('x2'), read('y2')
        node.set('x1', clean_num(a * x1 + c * y1 + e))
        node.set('y1', clean_num(b * x1 + d * y1 + f))
        node.set('x2', clean_num(a * x2 + c * y2 + e))
        node.set('y2', clean_num(b * x2 + d * y2 + f))

    elif is_rotated_or_skewed:
        if tag in {'rect', 'circle', 'ellipse'}:
            node.replace_with(convert(node, transform))
            return True
        # else: keep transform as-is, by returning early
        # after this, no if-branch needs to care for rotation or skewing
        return False

    elif tag in {'rect', 'image'}:  # ONLY scaled and/or translated
        x, y, w, h = read('x'), read('y'), read('width'), read('height')
        x1 = a * x + e
        x2 = a * (x + w) + e
        y1 = d * y + f
        y2 = d * (y + h) + f
        node.set('x', clean_num(min(x1, x2)))
        node.set('y', clean_num(min(y1, y2)))
        node.set('width', clean_num(abs(a) * w))
        node.set('height', clean_num(abs(d) * h))

        if tag == 'rect':
            # scale may set different corner radii
            has_rx = node.get('rx') is not None
            has_ry = node.get('ry') is not None
            if has_rx or has_ry:
                rx = abs(a) * (read('rx') if has_rx else read('ry'))
                ry = abs(d) * (read('ry') if has_ry else read('rx'))
                if rx == 0 or ry == 0:
                    node.set('rx', clean_num(0))
                    node.set('ry', clean_num(0))
                elif abs(rx - ry) < tolerance:
                    node.set('rx', clean_num(rx))
                    node.attrib.pop('ry', None)
                else:
                    node.set('rx', clean_num(rx))
                    node.set('ry', clean_num(ry))

    elif tag == 'text':  # ONLY scaled and/or translated
        is_scaled = abs(1 - abs(a)) > tolerance or abs(1 - abs(d)) > tolerance
        if is_scaled:
            return False  # cannot scale text. return to keep transform
        node.set('x', clean_num(read('x') + e))
        node.set('y', clean_num(read('y') + f))

    elif tag == 'circle':  # ONLY scaled and/or translated
        node.set('cx', clean_num(a * read('cx') + e))
        node.set('cy', clean_num(d * read('cy') + f))

        r = read('r')
        if abs(abs(a) - abs(d)) < tolerance:
            node.set('r', clean_num(abs(a) * r))
        else:
            node.attrib.pop('r', None)
            node.tag = inkex.addNS('ellipse', 'svg')  # type: ignore[attr-defined]
            node.set('rx', clean_num(abs(a) * r))
            node.set('ry', clean_num(abs(d) * r))

    elif tag == 'ellipse':  # ONLY scaled and/or translated
        node.set('cx', clean_num(a * read('cx') + e))
        node.set('cy', clean_num(d * read('cy') + f))
        node.set('rx', clean_num(abs(a) * read('rx')))
        node.set('ry', clean_num(abs(d) * read('ry')))

    else:
        return False

    node.attrib.pop('transform', None)
    return True


def propagate_transforms(node: 'BaseElement') -> None:
    '''Move all transforms down to their leaf childrens.'''
    has_children = False
    for child in node:
        has_children = True
        if child.tag_name in {'title', 'desc', 'metadata'}:
            continue
        child.transform = node.transform @ child.transform
        propagate_transforms(child)
    if has_children:
        node.transform = None


class BakeTransform(inkex.EffectExtension):
    def effect(self) -> None:
        selected: list[BaseElement] = list(self.svg.selection.values())
        if not selected:
            self.msg('Select one or more objects first.')
            return

        for node in selected:
            propagate_transforms(node)

        ignored: dict[str, int] = {}
        queue = deque(selected)
        while queue:
            node = queue.pop()
            queue.extend(list(node))
            if not bake_transform(node):
                ignored[node.tag_name] = ignored.get(node.tag_name, 0) + 1

        if ignored:
            self.msg('Could not resolve transform for:')
            for tag in sorted(ignored):
                self.msg(f'  <{tag}> ({ignored[tag]}x)')


if __name__ == '__main__':
    BakeTransform().run()
