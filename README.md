# PCB Reverse Engineering from Photos

**Reverse engineer a printed circuit board with a phone camera.** Take close-up photos of both sides of a board and get a sharp, to-scale map, lists of its vias, test pads and parts, its copper traces, and a KiCad board file with the photos to draw over.

![The editor on the demo board: a trace followed through vias, with every pin it reaches and how sure that is](docs/pictures/editor.jpg)

For repairing a board with no schematic, documenting old hardware, cloning a simple board, or finding where a programming header goes. The scripts run on your own computer and upload nothing. Use it with [Claude Code](https://claude.com/claude-code), which can run the whole process with you, or as plain Python scripts.

## Try it without a board

You need Python 3.9 or newer.

```
git clone https://github.com/ShadowsKeep/pcb-reverse-engineering
cd pcb-reverse-engineering
pip install -r requirements.txt
python scripts/demo_board.py my-demo
cd my-demo
python ../scripts/run_steps.py
python ../scripts/review_tool.py
```

`demo_board.py` draws a made-up board and takes tilted, unevenly lit photos of it. The steps take a few minutes, then the editor opens in your browser. Press `W` and click a trace.

## Features

**Maps**
- A photo of the whole side is made straight and to scale from its four edges.
- Every close-up finds its own place on the board, turned and tilted as it is.
- The sharpest photo is used for every 10 mm block, so nothing is blurred by mixing.
- Green, blue, red and purple boards: the colour is measured, not assumed. Yellow should work too, but has not been tried.

**What is on the board**
- Finds vias, test pads, solder pads and small parts, with positions in millimetres.
- Checks the vias of one side against the other.
- Cuts every chip out of the sharpest close-ups so its marking can be read, and keeps a list of what each one is.
- Puts datasheet pin names on the pins.

**Traces and measuring**
- Follows a trace through vias to every pin it reaches, and says how sure it is of each.
- Checks itself against nets you know, and says when it fails.
- Records what beeps and plans which pins to try first. Every reading corrects the traces.
- Shows on the photo where to put the red and the black lead for volts, ohms, amps and signals, in a safe order, and keeps what you measured.

**An editor that works like VS Code**
- Tabs for the two sides, side bars, a list of problems, a list of all commands, search, right-click menus, undo and redo.
- Dark or light, as your computer is set.
- [All functions and keys](docs/editor.md)

**KiCad**
- Writes a board with outline, holes, vias, pads, your chips and small parts, and both photos as locked layers.
- Connections you measured show as thin lines to route.
- Keeps a board you changed when it writes a new one.

| Where to measure, step by step | Every net in a colour of its own |
|---|---|
| ![The editor showing where the two leads go on the demo board](docs/pictures/measure.jpg) | ![The copper picture of the demo board](docs/pictures/copper.jpg) |

## Be clear about the limits

- **Used on one real board only:** green, two layers, about the size of a credit card. The net list failed its own check there. That was version 0.3.0; the present way of following copper has only been measured on drawn boards.
- **The net list is experimental.** It is a guess from a picture. [On six drawn boards in ordinary light](docs/how-it-works.md#how-well-it-does-on-drawn-boards) it found 83% of the connections and made no wrong one. A real photo is harder. Name two nets you know and it checks itself.
- **Light matters most.** Copper cannot be told from bare board in the reflection of a lamp. The tools notice poor light and say so.
- **Black, white and grey boards do not work,** and inner layers and anything under a part cannot be seen.
- **Positions are good to about 0.5 mm.**
- **A person has to go over the lists, and a multimeter has the last word.**

## Use it with Claude Code

```
/plugin marketplace add ShadowsKeep/pcb-reverse-engineering
/plugin install pcb-reverse-engineering@shadowskeep
```

Then ask something like "reverse engineer the board in this folder". Claude runs the steps, looks at the maps, reads the chip markings, looks the codes up, and tells you what to correct and what to measure.

You also need the two packages: `pip install "pillow>=10.1" numpy`. KiCad 8 or newer is needed for the KiCad step only.

## Use it on your own board

1. **Photos:** one of each whole side on a background of another colour, named `whole-top.jpg` and `whole-bottom.jpg`, and 50 to 150 sharp close-ups of each side of 20 to 35 mm each. Soft light, no reflections. Put them in `my-board/photos/`.
2. **Size:** measure the board with calipers and write `my-board/board.json`:
   ```json
   { "name": "my board", "width_mm": 60.0, "height_mm": 40.0 }
   ```
3. **Run the steps** in `my-board`: `python ../scripts/run_steps.py --second-round`
4. **Correct and measure** in the editor: `python ../scripts/review_tool.py`
5. **Draw it in KiCad:** `python ../scripts/export_kicad.py`

[The guide](docs/guide.md) explains every step, what to do when one goes wrong, and all files.

## Results you get

| File | What it is |
|---|---|
| `maps/top-grid.jpg`, `bottom-grid.jpg` | To-scale map of each side |
| `maps/top-copper.jpg`, `bottom-copper.jpg` | The same with every net in a colour of its own |
| `data/vias.csv`, `testpads.csv`, `pads.csv`, `components.csv` | What is on the board, in millimetres |
| `data/nets-auto.csv` | What seems to be connected, and how sure |
| `data/measurements.csv` | The volts, ohms and signals you measured, and where |
| `data/markings.csv`, `work/parts/` | The chips: pictures, and what each one is |
| `kicad/<name>.kicad_pcb` | The KiCad board |

## Documentation

- [Guide: from photos to a KiCad board](docs/guide.md)
- [The editor](docs/editor.md)
- [How it works, and how well](docs/how-it-works.md)
- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)

## Tell us how it went

Results from real boards are the most useful thing you can share, good or bad.

- [How it worked on my board](https://github.com/ShadowsKeep/pcb-reverse-engineering/issues/new?template=board_result.yml): a short form
- [Something went wrong](https://github.com/ShadowsKeep/pcb-reverse-engineering/issues/new?template=bug_report.yml): paste the last lines the script printed
- [Ideas](https://github.com/ShadowsKeep/pcb-reverse-engineering/issues/new?template=feature_request.yml) and [questions](https://github.com/ShadowsKeep/pcb-reverse-engineering/discussions)

Only share photos of boards you are allowed to share. If it is useful to you, a star helps others find it.

## Privacy

Your photos and results stay in your project folder. The scripts use no network, and the editor answers your own computer only. **With Claude Code it is different:** the pictures and lists Claude looks at are sent to Claude, as with everything you show it. For a board you may not share, use the scripts by themselves. This repository contains no photo and no data of a real board.

## Licence

MIT. See [LICENSE](LICENSE). The editor uses colours of Visual Studio Code's default themes, also under the MIT licence: see [NOTICE-vscode.txt](scripts/editor/NOTICE-vscode.txt).
