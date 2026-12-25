# Guide: from photos to a KiCad board

Every step, in order, for your own board. To see how it goes first, use the [demo board](../README.md#try-it-without-a-board).

- [1. Take the photos](#1-take-the-photos)
- [2. Make the project](#2-make-the-project)
- [3. Build the maps and find what is on them](#3-build-the-maps-and-find-what-is-on-them)
- [4. Correct the lists](#4-correct-the-lists)
- [5. Name the chips](#5-name-the-chips)
- [6. Follow the copper and measure](#6-follow-the-copper-and-measure)
- [7. Measure volts, ohms and signals](#7-measure-volts-ohms-and-signals)
- [8. Draw it in KiCad](#8-draw-it-in-kicad)
- [When something goes wrong](#when-something-goes-wrong)
- [Files in a project](#files-in-a-project)

In the commands below, `scripts/` stands for the folder with the scripts. Run every command from your project folder, the one with `board.json` in it.

## 1. Take the photos

The photos decide how good everything after them is.

1. **One photo of each whole side.** Straight on, all four edges in the picture, on a plain background of another colour than the board.
2. **50 to 150 close-ups of each side** of a board the size of a credit card. Each covers 20 to 35 mm and overlaps its neighbours. Hold the phone level with the board.
3. **Soft, even light from more than one side.** Daylight from a window, or a lamp shining at a white wall. No bright reflection of a lamp in the board: copper cannot be told from bare board there. A polarising filter helps with shiny boards.
4. **Measure the board** with calipers: width (left to right) and height, in millimetres, as the top side lies in your photo.

Blurred close-ups are skipped by themselves. JPG and PNG are read. iPhone photos (HEIC) are not: set the camera to "Most Compatible", or save them as JPG first. The scripts name every photo they cannot read.

A flatbed scanner does not work: the parts keep the board off the glass.

## 2. Make the project

```
my-board/
  board.json
  photos/
    whole-top.jpg       the whole top side
    whole-bottom.jpg    the whole bottom side
    ...                 all close-ups, with any names
```

`board.json`:

```json
{ "name": "my board", "width_mm": 60.0, "height_mm": 40.0 }
```

## 3. Build the maps and find what is on them

```
python scripts/run_steps.py --second-round
```

It runs every step that is not done yet and says which one it is on. If it stops, solve what it says and run it again: it goes on from there. Leave `--second-round` out for a quick first look; with it, more close-ups fit and the map gets sharper.

If your photos of the whole sides have other names: `--top photos/IMG_1.jpg --bottom photos/IMG_2.jpg`.

**The same, step by step:**

| Step | Command | What it does |
|---|---|---|
| Flatten | `rectify_photo.py photos/whole-top.jpg --side top`, then the bottom | Straightens the photo of a whole side. `--turn 90` if the board lies on its side in it |
| Outline | `trace_outline.py` | Board outline and holes. Never overwrites `outline.csv`, so you can tidy it by hand |
| Match | `match_photos.py` | Finds where every close-up belongs. The longest step: about 4 seconds per photo per CPU core |
| Map | `build_grid_map.py` | One map per side, from the sharpest photo in every 10 mm block |
| Second round | `match_photos.py --base grid --retry-unmatched --no-stitch`, then `build_grid_map.py --base grid` | Optional: places the photos again on the sharper map |
| Check | `check_blocks.py` | Names blocks that fit better somewhere else |
| Find | `find_features.py --detect` | Vias, test pads, solder pads and parts. Run it once per map |
| Traces | `map_traces.py` | The copper picture and the net list |

**Look at `maps/top-grid.jpg` and `maps/bottom-grid.jpg` before you go on.** They should be sharp enough to see every trace.

A block on a repeating pattern, such as a row of connector holes, can land one hole too far. `check_blocks.py` names it. Put a block that is clearly off (more than 1 mm) back with `build_grid_map.py --base flat --only-blocks bottom:2:0` (side, column, row).

**Run `--detect` once.** It gives everything a number, and your corrections use those numbers.

## 4. Correct the lists

```
python scripts/review_tool.py
```

The editor opens in your browser. Go over each side block by block:

1. Press `V`, `T`, `A` or `P` and click to add a via, test pad, solder pad or part that was missed. Drag for a part.
2. Press `D` and click to remove something that is not there.
3. Press `F2` to give a part its real name, such as `R1`.
4. Press `F8` to go to the next thing that looks doubtful.

Everything is saved at once, and `Ctrl+Z` takes it back. [The editor](editor.md) has all keys and functions.

**Check the vias of one side against the other.** A via goes through the board, so it must show on both sides unless a part covers it. One that shows on one side only joins no traces until you add its partner:

```
python scripts/suggest_vias.py --side bottom
python scripts/suggest_vias.py --side top
```

## 5. Name the chips

```
python scripts/crop_parts.py --rotate
```

This cuts every chip out of the sharpest close-ups into `work/parts/`, and makes a list in `data/markings.csv` for what is written on them. With the Claude Code plugin, Claude reads the pictures and looks the codes up. Short codes such as `1A` are used by many makers, so a match on the code alone is likely, not certain. The `confidence` column says which is which.

**Place the chips you know** in `data/placement.csv`, one line each, with a footprint from KiCad's libraries:

```
ref,footprint,x_mm,y_mm,side,orient,value
U1,Package_SO:SOIC-8_3.9x4.9mm_P1.27mm,13.0,8.0,top,1:TL,555 timer
```

`orient` says which way a pad points: `1:TL` puts pad 1 at the top left, seen from the top side.

**Tell it which nets you know.** Two are enough, such as power and ground from a datasheet, in `data/netmap.csv`:

```
net,ref,pin
VCC,U1,8
GND,U1,1
```

The net list then checks itself: it fails when two nets you know are joined.

**Pin names (optional):** put a chip's pin table in `data/pins/<part>.csv` (columns `pin,function`) and name it in `data/pinouts.csv` (columns `ref,pins_file`). KiCad and the editor then show "U1 pin 8 (VCC)".

Write the KiCad board now, because the traces end at the pins it writes down:

```
python scripts/export_kicad.py
```

It needs KiCad 8 or newer and finds it by itself. If KiCad is in an unusual place, set `KICAD_PYTHON` to the python program in KiCad's own folder.

## 6. Follow the copper and measure

```
python scripts/map_traces.py
```

This makes the copper picture, with every net in a colour of its own, and the list `data/nets-auto.csv`. The list says for each connection how sure it is.

**The net list is a guess from a picture.** Read what the script prints:

- `SELF-CHECK PASSED`: the nets you named fit. The rest can still be wrong.
- `SELF-CHECK INCOMPLETE`: no two nets you know are joined, but a part of one was not found. Look at Problems for where to measure.
- `SELF-CHECK FAILED`: two nets you know are joined. Do not use the list as it is.
- "Copper and bare board are hard to tell apart": the light was uneven or the photos are not sharp. Expect missing and wrong connections, and photograph that side again.

**Then measure**, with the board without power and your multimeter on continuity:

1. In the editor, press `M`, click the two points, and press `Y` if it beeps or `N` if it does not.
2. Or let it plan: Readings, then Plan, from one part to another. It lists which pins to try first.
3. Every reading corrects the picture. A trace that beeped is joined. One that did not is cut at its thinnest place.
4. Use Traces, then Check Everything. It lists what is worth a look, and how many readings the picture agreed with. That number tells you how far you can trust the rest.

Clean flux off the pads first: it gives false beeps.

## 7. Measure volts, ohms and signals

This tells you what the board does, and finds a fault. In the editor, open Measure and press Make a List. It gives the places in a safe order and marks on the photo where the red and the black lead go. [More about it](editor.md#measure-volts-ohms-amps-and-signals).

| What you have | What it is good for here |
|---|---|
| Multimeter | Nearly everything: shorts, connections, supplies |
| Bench supply with a current limit | Switching on a board you do not know. The limit is what saves it when something is wrong, and the current it takes is the first thing to write down |
| Oscilloscope | Clocks, data lines, and supplies that are not steady. It has to be a good deal faster than the signal: a pocket one of 200 kHz shows supplies and slow signals, and not a clock of 8 MHz |
| Pocket meter that works with a phone | As its maker says. Type its values in, and put the name of a saved picture in the note |

**Stay safe:**

- **Never on a board that is connected to the mains,** such as a power supply or a charger with its cover off. That is work for someone trained for it, with the right tools.
- Ohms and beeps only with the power off and the capacitors empty.
- A supply that reads a few ohms to ground may be a short. Find it before you switch the power on.
- The ground clip of an oscilloscope goes to ground and nowhere else.

## 8. Draw it in KiCad

```
python scripts/export_kicad.py
```

Run it again after your corrections and readings, and open `kicad/<name>.kicad_pcb`. You get the outline, holes, vias, test pads, solder pads, your chips, a small part with a pad at each end for every resistor or capacitor, and both photos as locked layers `Photo.Top` and `Photo.Bottom`. Connections you measured show as thin lines.

Draw the traces over the photos with KiCad's own tools. A board you have changed in KiCad is not lost when the script runs again: it is kept next to the new one as `<name>-edited-1.kicad_pcb`.

## When something goes wrong

| What you see | What to do |
|---|---|
| "Missing file" | An earlier step has not been run. `run_steps.py` runs what is left |
| The flattened photo is crooked or cut off | Take it again on a plain background of another colour, with all four edges in the picture. `--debug` writes a picture of what was taken for the board |
| "No colour of its own" | The mask is black, white or grey. The tools need a mask with a colour |
| Few close-ups match | They are blurred, or cover less than 15 mm or more than 40 mm. Try `--second-round` |
| Many wrong vias or test pads | Look at the map. If it is blurred there, take more close-ups of that spot |
| Wrong connections | Better light is worth more than any setting. Or measure: a reading corrects the picture |
| The computer runs out of memory | `--jobs 2` |

## Files in a project

| Folder | What is in it | Who writes it |
|---|---|---|
| `photos/` | Your photos | You |
| `work/` | Flattened photos, where each photo sits, pictures of chips | The scripts. Can be made again |
| `maps/` | The map of each side, the copper pictures | The scripts. Can be made again |
| `data/` | All lists | Both, see below |
| `kicad/` | The board file, and copies of boards you changed | The scripts and you |

**Your own work in `data/`**, worth a backup: `review.csv` (corrections and names), `probes.csv` (readings), `measurements.csv` (volts, ohms and signals), `placement.csv`, `netmap.csv`, `pinouts.csv`, `pins/`, `markings.csv`.

**Made by the scripts:** `outline.csv`, `holes.csv`, `features-auto.csv`, `vias.csv`, `testpads.csv`, `pads.csv`, `components.csv`, `known-parts.csv`, `known-pads.csv`, `nets-auto.csv`, `loose-ends.csv`.

All positions are in millimetres from the top left corner of the board, seen from the top. The bottom side is mirrored, so a via has the same position on both.
