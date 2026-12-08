# Install notes for an AI assistant

Goal: backgrounds for the Claude desktop app's Code tab from the user's own pictures. Two parts:

- the plugin `xiaoke-plus`, a fork of bananaeat/xiaoke-look with the user's own images added;
- a local editor, Xiaoke Studio.

Windows only so far. After installing, see [AGENT.md](AGENT.md) for how to make backgrounds with one command.

## Requirements
- Claude desktop with a build that draws mod backgrounds (tested with Claude Code engine 2.1.330).
- Python 3.10+ on PATH.

## Install (one step)
Double-click `install.cmd`, or run:

    powershell -NoProfile -ExecutionPolicy Bypass -File tools\install.ps1

Before running it, tell the user that it installs pip packages (numpy, opencv-python-headless, pillow, resvg-py).

It then does four things:

1. Downloads the line model `models\mle\mle_fp16.onnx` (86 MB, MIT, run by OpenCV, no PyTorch) from the public repo
   Jachan3113/xiaoke-plus-model and checks its SHA256.
2. Installs the plugin from the local marketplace.
3. Disables plugins that set the same backdrop.
4. Adds a Start-menu shortcut.

Then fully restart Claude.

Options: `-NoLines` (skip the line model; converting still works without the line layer), `-NoShortcut`,
`-Check` (report what is missing, change nothing).

Tested from a clean Windows 10 machine (Python 3.15, engine 2.1.335, no git, Download ZIP). Notes from that:

- `claude` does not have to be on PATH. The installer also looks in
  `%LOCALAPPDATA%\Claude-Data\*\claude-code\*\*\claude.exe` and `%APPDATA%\Claude\claude-code\*\*\claude.exe`.
  If it still says it cannot find claude, put the folder of `claude.exe` on `$env:Path` and run it again.
- The `.ps1` files must stay UTF-8 **with BOM**: Windows PowerShell 5.1 reads a BOM-less file in the system code page
  and the Chinese text breaks the parser. Keep the BOM if you edit them.
- A failed shortcut or line-model step is reported in yellow and does not fail the install.

## Moving the folder
Move the folder, then run `install.cmd` again in the new place. The installer sees that the plugin is registered at
the old path and registers it again here; the pictures in `code\` and the line model move with the folder and are not
downloaded again. Then fully restart Claude.

To check the install: `python tools\xk.py status` (last line `OK status`).

## Use
- People: `/xiaoke` home screen and picture pane; `/xiaoke help` lists every command; `/xiaoke studio` opens the editor.
- Agents: `python tools\xk.py convert <picture> --apply` (see AGENT.md). The plugin's skill `xiaoke-background` says the same.
- Originals live in `code\`, finished SVGs in `code\done\`. Pictures are not converted automatically.

## Facts worth telling the user
- The backdrop accepts vector only: no raster, no video. An SVG over 131072 characters is refused.
- Only the Code tab is covered.
- Artwork in xiaoke-look is non-commercial; the code is MIT. `tools\lineart_trace.py` is from xiaoke-look (MIT).

## Remove
`claude plugin uninstall xiaoke-plus@xiaoke-plus`, then `claude plugin marketplace remove xiaoke-plus`.
