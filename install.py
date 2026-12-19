#!/usr/bin/env python3
# ruff: noqa: T201  # allow print()
import contextlib
import re
import shutil
import sys
from argparse import ArgumentParser
from pathlib import Path
from subprocess import PIPE, CalledProcessError, run  # noqa: S404

ADDON_NAME = 'relikd-laser-box-tools'
AVAILABLE_ICON_SIZES = {
    16: b'GTK_ICON_SIZE_SMALL_TOOLBAR',
    24: b'GTK_ICON_SIZE_LARGE_TOOLBAR',
    32: b'GTK_ICON_SIZE_DND',
    48: b'GTK_ICON_SIZE_DIALOG',
}


def main() -> None:
    parser = ArgumentParser()
    parser.add_argument(
        '-i', '--icon-size', type=int, choices=AVAILABLE_ICON_SIZES.keys(),
        help='Toolbar icon size. If not provided, guess from preferences.xml')
    parser.add_argument('-m', '--method', choices=['copy', 'sym'],
        help='Whether to copy files (default) or create symlinks. '
        'If not provided, re-use last install method if possible.')
    parser.add_argument('--no-code', action='store_true',
        help='Skip install of program code (.py and .inx files).')
    parser.add_argument('--no-icons', action='store_true',
        help='Skip install of icons.')
    parser.add_argument('--no-ui', action='store_true',
        help='Skip install of ui toolbars.')
    parser.add_argument('-y', '--yes', action='store_true',
        help='Do not ask for user input. Use default answer for all questions.')
    args = parser.parse_args()

    try:
        installer = AddonInstaller(use_binary=True)
    except FileNotFoundError:
        print('ERROR: Inkscape user-data directory not found. '
            'Follow manual installation steps.', file=sys.stderr)
        sys.exit(1)

    print(f'Installing "{ADDON_NAME}" ...')
    if installer.addon_path.exists() and not args.yes:
        ans = input('Addon already exists. Overwrite? [Y/n] ')
        if ans.upper().startswith('N'):
            print('Abort')
            return
    if args.method or not args.yes:
        installer.ask_install_method(args.method)

    print('Install method:', installer.method)
    if not args.no_code:
        installer.install_code()
    if not args.no_icons:
        installer.install_icons()
    if not args.no_ui:
        installer.install_toolbars(args.icon_size, no_ask=args.yes)


class AddonInstaller:
    def __init__(self, *, use_binary: bool) -> None:
        '''
        If `use_binary = True`, use Inkscape to resolve actual user paths.
        On `False` or error, try common system locations.

        Raises
        ------
        FileNotFoundError: If user directory could not be resolved.
        '''
        binary = find_inkscape_binary() if use_binary else None
        ink_user = find_inkscape_user_data_dir(binary)
        if not ink_user:
            raise FileNotFoundError

        self.ink_user = ink_user
        self.ink_system = find_inkscape_system_data_dir(binary)
        self.script_dir = Path(__file__).parent
        self.addon_path = ink_user / 'extensions' / ADDON_NAME
        self.use_symlink = self.addon_path.is_symlink()

    @property
    def method(self) -> str:
        '''Human readable install method.'''
        return 'symlink' if self.use_symlink else 'copy'

    def ask_install_method(self, method: 'str | None') -> None:
        '''Ask user whether to install as symlink or by copying files.'''
        if method:
            ans = method
        else:
            ans = input(f'''
How do you want to install this addon?
 [c]opy:    Assets are copied (standalone install).
            (this install dir can be deleted afterwards)
 [s]ymlink: Assets are linked and automatically updated.
            Usually "git pull" is enough to update the addon.
            (this install dir must stay at exactly this place)

In either case, you can re-run this install script to change it later on.
(default: {self.method}): ''')
        if ans:
            self.use_symlink = ans.upper().startswith(('S', 'L'))

    def read_icon_size(self) -> int:
        '''Read user settings to guess toolbar icon size.'''
        rx = re.compile(rb'<group[^>]*id="controlbars"[^>]*iconsize="([0-9]+)"')
        value = rx.search((self.ink_user / 'preferences.xml').read_bytes())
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
        return 0

    def install_code(self) -> None:
        '''Copy "extension/" to user dir.'''
        src, tgt = self.script_dir / 'extension', self.addon_path
        tgt.parent.mkdir(exist_ok=True)  # ensure "extensions" dir exists
        if tgt.is_symlink():
            tgt.unlink(missing_ok=True)
        else:
            shutil.rmtree(tgt, ignore_errors=True)
        if self.use_symlink:
            print(f' link extensions/{tgt.name}')
            tgt.symlink_to(src, target_is_directory=True)
        else:
            print(f' copy extensions/{tgt.name}')
            shutil.copytree(src, tgt)

    def install_icons(self) -> None:
        '''Copy all files from "icons/" to user dir (if any).'''
        icon_files = list(self.script_dir.glob('icons/*.svg'))
        if not icon_files:
            return
        for src in icon_files:
            tgt = self.ink_user / 'icons' / src.name
            tgt.parent.mkdir(exist_ok=True)
            tgt.unlink(missing_ok=True)
            if self.use_symlink:
                print(f' link icons/{tgt.name}')
                tgt.symlink_to(src)
            else:
                print(f' copy icons/{tgt.name}')
                shutil.copyfile(src, tgt)

    def install_toolbars(self, icon_size: 'int | None' = None, *, no_ask: bool)\
            -> None:
        '''Insert XML snippets in appropriate `.ui` files.'''
        src_ui_files = list(self.script_dir.glob('ui/*.ui'))
        if not src_ui_files:
            return
        if not self.ink_system:
            print('ERROR: Could not install ui toolbars.', file=sys.stderr)
            return
        default_icon_size = AVAILABLE_ICON_SIZES[16]
        for src in src_ui_files:
            name = src.name
            tgt = self.ink_user / 'ui' / name
            if tgt.exists():
                data = tgt.read_bytes()
            else:
                data = (self.ink_system / 'ui' / name).read_bytes()

            snippet = src.read_bytes().strip()
            start, end = find_insert_point(data, snippet)
            if start == end:  # new insert, no previous copy
                snippet += b'\n'

            old_data = data[start:end]
            if b'<!--keep-->' in old_data:
                print(f' skip: ui/{name} (user ignored)')
                continue

            detail = ''
            if default_icon_size in snippet:
                # Ask user to specify (on first use)
                if icon_size not in AVAILABLE_ICON_SIZES:
                    icon_size = self.read_icon_size()
                    if not icon_size:
                        icon_size = 16 if no_ask else ask_icon_size()
                detail = f'(icon size: {icon_size}px)'
                snippet = snippet.replace(
                    default_icon_size, AVAILABLE_ICON_SIZES[icon_size])

            # write data
            if old_data != snippet:
                new_data = data[:start] + snippet + data[end:]
                tgt.write_bytes(new_data)
                print(f' write ui/{name}', detail)
            else:
                print(f' skip ui/{name} (already up-to-date)')


#################################################
# Helper: toolbar ui xml modifications
#################################################

def ask_icon_size() -> int:
    print('''
Available icon sizes:
[1] Small (16px)
[2] Large (24px)
[3] XL (32px)
[4] XXL (48px)''')
    choices = [16, 24, 32, 48]
    ans = 0
    while ans < 1 or len(choices) < ans:
        with contextlib.suppress(ValueError):
            ans = int(input('choose icon size [1-4]: '))
    return choices[ans - 1]


def find_insert_point(data: bytes, snippet: bytes) -> tuple[int, int]:
    '''For an existing ui file, try to find any previous install location.'''
    # verify format of template file (used for pattern matching)
    if not snippet.startswith(b'<!--') or not snippet.endswith(b'-->'):
        print('ERROR: Snippets must start and end with comment.',
              file=sys.stderr)
        sys.exit(1)

    start, end = snippet.find(b'-->') + 3, snippet.rfind(b'<!--')
    if start > end:
        print('ERROR: Snippets must start and end with comment.',
              file=sys.stderr)
        sys.exit(1)

    # find previous copy
    prefix, suffix = snippet[:start], snippet[end:]
    start, end = data.rfind(prefix), data.rfind(suffix)

    # if not, find position where to insert
    if start == -1 or end == -1:
        idx = data.rfind(b'</object>')
        # ignore whitespace and skip to start of line
        while idx > 0 and data[idx - 1] in {9, 32}:  # space tab
            idx -= 1
        start, end = idx, idx
    else:
        end += len(suffix)
    return start, end


#################################################
# Helper: detect user- and system-data paths
#################################################

def shell(args: 'list[Path|str]') -> str:
    try:
        return run(args, stdout=PIPE, text=True, check=True).stdout.strip()  # noqa: S603
    except (FileNotFoundError, CalledProcessError, ValueError) as e:
        print('ERROR:', e, file=sys.stderr)
        return ''


def find_inkscape_binary() -> 'Path | None':
    if sys.platform.startswith('linux'):
        result = shutil.which('inkscape')
        return Path(result) if result else None

    if sys.platform == 'darwin':
        result = shell([
            '/usr/bin/mdfind',
            'kMDItemCFBundleIdentifier==org.inkscape.Inkscape'])
        if not result:
            return None
        rv = Path(result.splitlines()[0]) / 'Contents' / 'MacOS' / 'inkscape'
        return rv if rv.is_file() else None

    print(f'{sys.platform} is not supported (yet)', file=sys.stderr)
    return None


def find_inkscape_user_data_dir(binary: 'Path | None') -> 'Path | None':
    if binary:
        result = shell([binary, '--user-data-directory'])
        if not result:
            return None
        rv = Path(result.splitlines()[-1])
        if rv.is_dir():
            return rv
    if sys.platform == 'darwin':
        fallback = [
            Path.home() / 'Library' / 'Application Support' /
                'org.inkscape.Inkscape' / 'config' / 'inkscape',
        ]
    elif sys.platform.startswith('linux'):
        fallback = [
            Path.home() / '.config' / 'inkscape',
            Path.home() / '.inkscape',
        ]
    else:
        return None
    for pth in fallback:
        if pth.is_dir():
            return pth
    return None


def find_inkscape_system_data_dir(binary: 'Path | None') -> 'Path | None':
    if binary:
        result = shell([binary, '--system-data-directory'])
        if not result:
            return None
        rv = Path(result.splitlines()[-1])
        if rv.is_dir():
            return rv
    if sys.platform == 'darwin':
        fallback = [
            Path('/Applications/Inkscape.app/Contents/Resources/share/inkscape'),
        ]
    elif sys.platform.startswith('linux'):
        fallback = [
            Path('/usr/share/inkscape'),
            Path('/usr/local/share/inkscape'),
        ]
    else:
        return None
    for pth in fallback:
        if pth.is_dir():
            return pth
    return None


main()
