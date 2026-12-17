from collections.abc import Iterable
from typing import TYPE_CHECKING

import inkex

if TYPE_CHECKING:
    from inkex.elements._base import BaseElement


DEFAULT_STYLE_ATTRS = {
    'clip-path',
    'fill',
    'fill-opacity',
    'fill-rule',
    'filter',
    'marker-end',
    'marker-mid',
    'marker-start',
    'mask',
    'stroke',
    'stroke-dasharray',
    'stroke-dashoffset',
    'stroke-linecap',
    'stroke-linejoin',
    'stroke-miterlimit',
    'stroke-opacity',
    'stroke-width',
}


def style_to_attr(
    node: 'BaseElement',
    attrs: Iterable[str] = DEFAULT_STYLE_ATTRS,
    *, recursive: bool = False,
) -> None:
    '''For each attribute in `attrs`, copy to node property and delete style.'''
    style = node.style
    moved = []

    for name in attrs:
        value = style.get(name)
        if value is not None:
            node.set(name, str(value))
            moved.append(name)

    for name in moved:
        del style[name]

    if style:
        node.style = style
    else:
        node.attrib.pop('style', None)

    if recursive:
        for child in list(node):
            style_to_attr(child, recursive=True)


class BakeStyle(inkex.EffectExtension):
    def effect(self) -> None:
        selected = list(self.svg.selection.values())
        if not selected:
            self.msg('Select one or more objects first.')
            return

        for node in selected:
            style_to_attr(node, recursive=True)


if __name__ == '__main__':
    BakeStyle().run()
