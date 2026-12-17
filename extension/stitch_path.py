from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import inkex
from inkex.paths import Move, Path, PathCommand

if TYPE_CHECKING:
    from argparse import ArgumentParser

    from inkex.elements._groups import Group
    from inkex.elements._polygons import PathElement
else:
    from inkex import Group, PathElement


@dataclass
class ChainLink:
    node: PathElement
    path: Path
    start: complex
    end: complex

    def __init__(self, elem: PathElement) -> None:
        self.node = elem
        self.path = elem.path.transform(elem.transform).to_non_shorthand()
        self.start, *_, self.end = self.path.cend_points

    def reversed(self) -> 'ChainLink':
        self.path = self.path.reverse()
        self.start, self.end = [self.end, self.start]
        return self

    def trimmed(self) -> list[PathCommand]:
        '''Remove M and Z (if there are any).'''
        rv = list(self.path)
        if rv and rv[0].letter in 'Mm':
            rv = rv[1:]
        if rv and rv[-1].letter in 'Zz':
            rv = rv[:-1]
        return rv


def path_from_chain(chain: list[ChainLink], tolerance: float) -> Path:
    start, end = chain[0], chain[-1]
    rv = Path()
    rv.append(Move(start.start.real, start.start.imag))
    rv.extend(y for x in chain for y in x.trimmed())
    if abs(end.end - start.start) < tolerance:
        last: PathCommand = rv[-1]
        if last.letter in 'LHVlhv':
            rv.pop()
        rv.close()
    return rv


# For whatever reason but this tolerance must be rather high for arc points.
def stitch_paths(paths: Iterable[PathElement], tolerance: float = 1e-2) -> None:
    '''Iterate all segments and concatenate those with the same end points.'''
    candidates = list(map(ChainLink, paths))
    while candidates:
        chain = [candidates.pop(0)]
        while candidates and abs(chain[-1].end - chain[0].start) > tolerance:
            for i, link in enumerate(candidates):
                if abs(link.start - chain[-1].end) <= tolerance:
                    chain.append(link)
                elif abs(link.end - chain[0].start) <= tolerance:
                    chain.insert(0, link)
                elif abs(link.end - chain[-1].end) <= tolerance:
                    chain.append(link.reversed())
                elif abs(link.start - chain[0].start) <= tolerance:
                    chain.insert(0, link.reversed())
                else:
                    continue
                candidates.pop(i)
                break  # break `for`, but continue `while`.
            else:
                break  # break `while`. `for` finished iterating. No matches.

        if len(chain) == 1:
            continue

        chain[0].node.path = path_from_chain(chain, tolerance)
        chain[0].node.transform = None  # transform is already computed in path
        # cleanup
        for redundant in chain[1:]:
            redundant.node.delete()


class StitchPath(inkex.EffectExtension):
    def add_arguments(self, pars: 'ArgumentParser') -> None:  # noqa: PLR6301
        pars.add_argument('--tolerance', type=float, default=1e-2)

    def effect(self) -> None:
        paths = self.svg.selection.get(PathElement)
        if not paths:
            self.msg('Select one or more path objects first.')
            return

        for x in self.svg.selection:
            if isinstance(x, Group):
                x.bake_transforms_recursively(apply_to_paths=False)

        stitch_paths(paths, self.options.tolerance)


if __name__ == '__main__':
    StitchPath().run()
