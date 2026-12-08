# xiaoke-plus for AI agents

Written so that a small model can follow it step by step. Installing is in [INSTALL-FOR-AI.md](INSTALL-FOR-AI.md).

## The one command

`tools/xk.py` does everything an agent needs. Run it with the Python in `plugin/xiaoke-plus/python.txt`
(or any Python 3.10+ that has the packages from install.cmd).

```
python tools/xk.py status                       what is installed, pictures, limits
python tools/xk.py effects                      animated effects (names for --fx)
python tools/xk.py convert <picture> [options]  picture -> background SVG in code/done
python tools/xk.py add <file.svg> [--apply]     take a ready-made SVG
python tools/xk.py check <file.svg>             only check an SVG
python tools/xk.py apply <name.svg>             show a finished picture now
python tools/xk.py list                         finished pictures
```

`convert` options: `--fx KIND`, `--fx2 KIND`, `--amount N`, `--side right|left`,
`--slot morning|day|dusk|evening|late`, `--name NAME`, `--no-lines`, `--apply`.

Rules for reading the output:

- The last line starts with `OK` or `ERROR`. Exit code 0 or 1.
- An `ERROR` line ends with `NEXT:` and what to do. Do not repeat the same command unchanged.
- `convert` takes about a minute; allow 10.

Examples:

```
python tools/xk.py convert "C:/Users/me/Pictures/lake.jpg" --fx fog --apply
python tools/xk.py convert lake.jpg --fx snow --fx2 stars --slot evening
python tools/xk.py add "C:/Users/me/Downloads/scene.svg" --apply
```

A picture given by full path is copied into `code/` first. A bare name means a picture already in `code/`.

## Inside a Claude Code session

The mod ships a skill, `xiaoke-background`, that tells the agent the same thing. It finds the project folder in
`folder.txt` and Python in `python.txt`, both in the plugin folder (written by install.cmd).

## Limits (the desktop app's, not ours)

- Only the Code tab has a background.
- Pure vector SVG, at most 131072 characters.
- Not allowed: `<image>`, embedded raster (`data:image/`), `<script>`, `on...=` attributes, `foreignObject`.
- CSS `@keyframes` and SMIL `<animate>` play.

## Fine control

- `tools/studio.py <job.json>` runs one job file. Every key is listed at the top of `tools/studio.py`.
- `xk.py convert` writes a job file next to each result, in `code/done/.jobs/<name>.job.json`. Start from that file.
- `tools/fx.py <kind> [amount] [#colour]` prints only the effect block.
- `tools/trace.py --help` lists the low-level converter options.

## Studio HTTP API

The studio (`python tools/studio_web.py --no-browser`, http://127.0.0.1:8765) is for people. Its endpoints are listed
at the top of `tools/studio_web.py`.

- Requests must come from 127.0.0.1 or localhost; requests from other web pages are refused.
- `xk.py` uses the same code without the server, so agents do not need the studio.

## How the mod picks up changes

- `code/.studio/inbox.json` carries one message: `{"id", "action": "refresh"|"preview"|"all", "key": "my:<name>.svg"}`.
  `xk.py` writes it. The mod checks it every 2 seconds while Claude runs.
- The mod writes `code/.studio/state.json` with what is shown now.
