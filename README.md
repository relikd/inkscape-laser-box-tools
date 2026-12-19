# Laser Box Tools

Inkscape plugin for various tasks regarding laser cutting.

<img width="240" height="352" src="doc/popup.png"/>


Requires Inkscape v1.4+


## Install

On Linux and macOS, you can run `python3 install.py`.
For Windows, or in case of any install errors, read the [INSTALL.md](INSTALL.md).

The install adds a new popup button to your commands toolbar (image above).

### Update

Download the new version (or `git pull`), then re-run `install.py`.
It will apply all updates automatically.


## Features

#### Stitch Path
Combine individual lines into a continuous path (merge identical points).

![](doc/stitch-path.gif)

#### Normalize Direction
Normalize drawing directions, such that outside paths are always counter-clockwise and inner paths are clockwise.

#### Dogbone
On 90° corners, add overshoot loops (inner) or rounded corners (outer).

![](doc/dogbone.gif)

#### Rotate Align
Rotate the selected object(s) such that the longest line is axis-aligned (horizontal or vertical).
Toggle between the two longest non-aligned lines (aligned lines are ignored).

![](doc/rotate-align.gif)

#### Save Optimized
Save a copy of the file (`_optim.svg`) with minified XML (using built-in `Scour`).
Same as "Save As..." > "Optimized SVG" but with pre-configured values.

#### Apply Transform
Resolve "transform" attribute and apply to all geometry points (recursive, per object).

#### Apply Style
Extract "style" attributes and re-write as XML properties (recursive, per object).


## Toolbar customization

When you run `install.py`, it will replace any existing ui configuration.
To keep your customizations you have three options:

a) Modify the original ui file in the user-data directory and
add `<!--keep-->` somewhere between the comments `START` and `END` tags.
The drawback is that you will never learn if there are any updates for this ui file.

b) Modify the ui files in this `ui/` folder.
If you use `git pull` for updates, you'll get a notification (merge conflict) if a newer version exists.
You can then decide if you want to keep or discard the new changes.
(assuming you know how to use git).

c) Run install with the `--no-ui` flag. This skips the install step for all ui files.

Alternatively, delete the `.ui` files in this `ui/` folder (or the `ui` folder itself) –
if there are no files, nothing will be updated.


### Toolbar icon size

The installer tries to read your user config to determine the toolbar icon size.
However, this only happens at install time.
So when you later change your toolbar icon size, the "Laser Box Tools" popup will still use the old size.

Either re-run the installer, or provide a fixed icon size:

```sh
./install.py -i 32
```
(one of: 16, 24, 32, 48)
