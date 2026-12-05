# Install notes for an AI assistant

Goal: folder-based background skins for the Claude desktop app's Code tab (plugin `xiaoke-plus`,
a fork of bananaeat/xiaoke-look with the user's own images added) plus a local editor, Xiaoke Studio.
Windows only so far.

## Requirements
- Claude desktop with a build that draws mod backgrounds (6.28899.6 or newer worked).
- Python 3.10+ on PATH.

## Install (one step)
Double-click `install.cmd`, or run:

    powershell -NoProfile -ExecutionPolicy Bypass -File tools\install.ps1

Tell the user before running it: it installs pip packages (numpy, opencv-python-headless, pillow, resvg-py). The line
layer needs `models\mle\mle_fp16.onnx` (86 MB, MIT, run by OpenCV, no PyTorch); if the file is missing it is downloaded
from `$ModelUrl` in `tools\install-lines.ps1`, which is empty until the model is published. It then installs the plugin
from the local marketplace, disables
plugins that set the same backdrop, and adds a Start-menu shortcut. Fully restart Claude afterwards.

Options: `-NoLines` (skip the line layer), `-NoShortcut`, `-Check` (report what is missing, change nothing).
Not yet tested from a clean machine.

## Use
- `/xiaoke` home screen and picture pane; `/xiaoke help` lists every command; `/xiaoke studio` opens the editor.
- The studio has its own usage guide (top-right button). Originals live in `code\`, finished SVGs in `code\done\`.
- Pictures are converted from the studio or with `/xiaoke convert`, not automatically.

## Facts worth telling the user
- The backdrop accepts vector only: no raster, no video. An SVG over 131072 characters is refused.
- Only the Code tab is covered.
- Artwork in xiaoke-look is non-commercial; the code is MIT. `tools\lineart_trace.py` is from xiaoke-look (MIT).

## Remove
`claude plugin uninstall xiaoke-plus@claude-skins`, then `claude plugin marketplace remove claude-skins`.
