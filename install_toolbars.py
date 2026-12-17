#!/usr/bin/env python3
# ruff: noqa: T201  # allow print()
import re
import sys
from argparse import ArgumentParser
from pathlib import Path

AVAILABLE_ICON_SIZES = {
    16: b'GTK_ICON_SIZE_SMALL_TOOLBAR',
    24: b'GTK_ICON_SIZE_LARGE_TOOLBAR',
    32: b'GTK_ICON_SIZE_DND',
    48: b'GTK_ICON_SIZE_DIALOG',
}

parser = ArgumentParser()
parser.add_argument('user_path', type=Path, help='Path to INK_USER')
parser.add_argument('system_path', type=Path, help='Path to INK_SYSTEM')
parser.add_argument('--icon-size', type=int, choices=(0, 16, 24, 32, 48))
args = parser.parse_args()

INK_USER: Path = args.user_path
INK_SYSTEM: Path = args.system_path
ICON_SIZE: int | None = args.icon_size

if (INK_SYSTEM / 'preferences.xml').exists():
    print('ERROR: Maybe you switched argument order? '
          'First user-path, then system-path.', file=sys.stderr)
    sys.exit(1)

if not (INK_USER / 'preferences.xml').exists():
    print('ERROR: User-path is not valid.', file=sys.stderr)
    sys.exit(1)

if not ((INK_SYSTEM / 'ui').is_dir() and (INK_SYSTEM / 'extensions').is_dir()):
    print('ERROR: System-path is not valid.', file=sys.stderr)
    sys.exit(1)

SCRIPT_DIR = Path(__file__).parent


def choose_icon_size() -> int:
    # read user settings to get toolbar icon size
    rx = re.compile(rb'<group[^>]*id="controlbars"[^>]*iconsize="([0-9]+)"')
    value = rx.search((INK_USER / 'preferences.xml').read_bytes())
    if value:
        px = int(value.group(1))
        if px > 40:  # noqa: PLR2004
            return 48
        if px > 28:  # noqa: PLR2004
            return 32
        if px > 20:  # noqa: PLR2004
            return 24
        if px > 12:  # noqa: PLR2004
            return 16

    print('1: Small (16px)')
    print('2: Large (24px)')
    print('3: XL (32px)')
    print('4: XXL (48px)')
    choices = [16, 24, 32, 48]
    ans = 0
    while ans < 1 or len(choices) < ans:
        try:  # noqa: SIM105
            ans = int(input('choose icon size [1-4]: '))
        except ValueError:
            pass
    return choices[ans]


for ui_file in (SCRIPT_DIR / 'ui').glob('*.ui'):
    name = ui_file.name
    snippet = ui_file.read_bytes().strip()
    if not snippet.startswith(b'<!--') or not snippet.endswith(b'-->'):
        print('ERROR: Snippets must start and end with comment.',
              file=sys.stderr)
        sys.exit(1)

    start, end = snippet.find(b'-->') + 3, snippet.rfind(b'<!--')
    if start > end:
        print('ERROR: Snippets must start and end with comment.',
              file=sys.stderr)
        sys.exit(1)

    if (INK_USER / 'ui' / name).exists():
        data = (INK_USER / 'ui' / name).read_bytes()
    else:
        data = (INK_SYSTEM / 'ui' / name).read_bytes()

    # find previous copy
    prefix, suffix = snippet[:start], snippet[end:]
    start, end = data.rfind(prefix), data.rfind(suffix)
    if end != -1:
        end += len(suffix)

    # if not, find position where to insert
    if start == -1 or end == -1:
        idx = data.rfind(b'</object>')
        # ignore whitespace and skip to start of line
        while idx > 0 and data[idx - 1] in {9, 32}:  # space tab
            idx -= 1
        start, end = idx, idx
        snippet += b'\n'

    old_data = data[start:end]
    if b'<!--keep-->' in old_data:
        print(f'ui/{name}: skipped.')
        continue

    # Ask user to specify toolbar icon size
    if AVAILABLE_ICON_SIZES[16] in snippet:
        if not ICON_SIZE:
            ICON_SIZE = choose_icon_size()
        print(f'use toolbar size: {ICON_SIZE}px')
        snippet = snippet.replace(AVAILABLE_ICON_SIZES[16],
                                  AVAILABLE_ICON_SIZES[ICON_SIZE])

    # write data
    if old_data != snippet:
        new_data = data[:start] + snippet + data[end:]
        (INK_USER / 'ui' / name).write_bytes(new_data)
        print(f'ui/{name}: written.')
    else:
        print(f'ui/{name}: up-to-date.')
