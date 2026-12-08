---
name: xiaoke-background
description: Make or change the Claude Code tab background with xiaoke-plus. Use when the user wants a picture (png/jpg/webp) or an SVG as the background, wants falling snow, petals, stars or another animated effect on it, or asks what backgrounds they have. Converts pictures to SVG with one command.
---

# xiaoke-plus background

Everything goes through ONE command: `tools/xk.py` in the xiaoke-plus project folder. Do not edit SVG files by hand,
do not write job files, do not start the web studio unless the user asks for it.

## Step 1: find the two paths (do this first, every time)

This skill's base directory is shown when it loads; it ends in `.../xiaoke-plus/skills/xiaoke-background`.
Go to the `xiaoke-plus` folder that contains `skills` (remove `/skills/xiaoke-background` from the end).
In that folder are two text files:

- `folder.txt`: the project folder (its name can be anything, for example `C:/Users/name/claude-skins`)
- `python.txt`: the Python to use

Read both. If `folder.txt` is missing, stop and tell the user: "xiaoke-plus is not installed; double-click
install.cmd in its folder, then fully restart Claude."

Below, `PY` means the path in python.txt and `XK` means `<folder>/tools/xk.py`. Always put both in double quotes.

## Step 2: run what the user asked

| The user wants | Run |
|---|---|
| to see what is there | `"PY" "XK" status` |
| a picture as the background | `"PY" "XK" convert "<full path of the picture>" --apply` |
| the same, with snow | `"PY" "XK" convert "<picture>" --fx snow --apply` |
| two effects | `"PY" "XK" convert "<picture>" --fx snow --fx2 stars --apply` |
| the list of effects | `"PY" "XK" effects` |
| an SVG they already have | `"PY" "XK" add "<full path of the .svg>" --apply` |
| only to check an SVG | `"PY" "XK" check "<file.svg>"` |
| a finished picture shown again | `"PY" "XK" apply "<name.svg>"` (names from `list`) |

More `convert` options: `--side left` (picture on the left; default right), `--slot evening` (time-of-day tag:
morning, day, dusk, evening, late), `--name <file name>`, `--no-lines` (faster, no line layer), `--amount 40`.

Effect names: petals, leaves, maple, snow, rain, bubbles, lanterns, motes, fireflies, bokeh, fog, butterflies,
stars, meteors.

## Step 3: read the last line

- It starts with `OK`: answer the user in one or two sentences from the output (for `convert` and `add`: the file name
  and character count are in the OK line; for `status`: use the lines above it).
- It starts with `ERROR`: tell the user the reason and what `NEXT:` suggests. Run the suggested command yourself only
  if it is `status`, `list`, `effects` or `check`; anything that makes or changes a background (`convert`, `add`,
  `apply`) needs the user's yes first. Do not retry the same command unchanged.

`convert` takes about one minute (up to a few for detailed pictures). Give it a timeout of at least 10 minutes.

## Facts to tell the user when they come up

- Only the Code tab can have a background. Other pages of the app (chats, projects) cannot.
- The background must be pure vector SVG, at most 131072 characters. A photo is converted into flat colour areas,
  so it looks like a poster, not like the photo. Flat illustrations and posters convert best.
- If nothing changes after `--apply`, the mod is not running: the user should fully restart Claude, or type `/xiaoke`.
- If the user wants to generate a picture with an image AI first, point them to `<folder>/docs/IMAGE-PROMPTS.md`
  (prompt templates and a spec that suits the converter). Image AIs like GPT output PNG, not SVG: convert the PNG.
- For finer control (crop, face detail, colours) the user can open the studio with `/xiaoke studio`.
- The user's pictures stay on this computer; nothing is uploaded.
