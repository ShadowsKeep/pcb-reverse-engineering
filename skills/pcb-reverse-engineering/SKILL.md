---
name: pcb-reverse-engineering
description: Reverse engineer a printed circuit board (PCB) from phone photos. Use when the user wants to map, document, clone or repair a board with no schematic - stitch close-up photos into a to-scale map of each side, find vias, test pads, solder pads and components, follow copper traces, record multimeter readings, check the result in a point-and-click editor, and export a KiCad board file with the photos as tracing layers.
argument-hint: "[project folder]"
---

# PCB reverse engineering from photos

Turn phone photos of a two-sided circuit board into a to-scale map, checked lists of what is on it, traces that can be followed, and a KiCad board file. All scripts are in `${CLAUDE_PLUGIN_ROOT}/scripts` and need only Python 3.9+, Pillow and numpy (`pip install pillow numpy`). The KiCad export also needs KiCad 8 or newer.

Run every script **from the project folder** (the folder that holds `board.json`), like this:

```
python "${CLAUDE_PLUGIN_ROOT}/scripts/run_steps.py"
```

Below, a script is named without the path. `${CLAUDE_PLUGIN_ROOT}/docs/guide.md` has every step for a person, `docs/editor.md` the editor, `docs/how-it-works.md` the method and the measured results.

## What this can and cannot do

Say this to the user before starting, and again when reporting results.

- **Works well:** a sharp, to-scale picture of each side; lists of vias, test pads and parts that a person then corrects in the editor; a KiCad board with outline, holes, vias, pads, parts and the photos underneath.
- **Experimental:** the automatic net list. It does well on the drawn demo board. On the one real board it was tried on, an older version failed its own check, and the present one has not been tried on a real board. Treat it as a guess until the readings say otherwise.
- **Limits:** the solder mask needs a colour of its own (green, blue, red, purple; yellow has not been tried). Black, white and grey boards, inner layers and anything under a part are out of reach. Positions are good to about 0.5 mm.
- **A multimeter beats the picture.** For any connection that matters, tell the user to measure it.

**No board or photos at hand?** `demo_board.py my-demo` draws a made-up board and "photographs" it. Then run the steps in that folder. Say that it is a drawing.

## 1. Set up the project

1. Make a folder with a `photos/` folder inside it.
2. Ask the user for the board's width and height in millimetres, measured with calipers. Do not guess the size from a photo. If they cannot measure it, a chip with a known lead pitch in the picture gives the scale; say that this is less accurate.
3. Write `board.json`:

```json
{ "name": "my board", "width_mm": 60.0, "height_mm": 40.0 }
```

Width is left to right and height top to bottom, as the top side is shown in the photos.

## 2. Photos the user needs to take

- **One photo of each whole side**, straight on, on a plain background of another colour than the board, all four edges in the picture. Named `whole-top.jpg` and `whole-bottom.jpg`, or given with `--top` and `--bottom`.
- **Many close-ups per side** (50 to 150 for a credit-card-sized board), each covering 20 to 35 mm, overlapping, straight on. Any names.
- **Soft, even light, and no reflection of a lamp.** Copper cannot be told from bare board in a reflection. Daylight from a window is good; a polarising filter helps.
- JPG or PNG. The scripts name photos they cannot read (HEIC and others).
- A flatbed scanner does not help: parts hold the board off the glass and the scan is blurred.

## 3. Build everything that can be built

```
python "${CLAUDE_PLUGIN_ROOT}/scripts/run_steps.py" --second-round
```

It runs every step that has no result yet: flatten, outline, match, map, find, traces. Matching takes about 4 seconds per photo per core, so run it in the background. If it stops, solve what it says and run it again.

Then look yourself, before the user does:

- `work/flat-top.jpg` and `work/flat-bottom.jpg`: straight, and not cut off? If the board lies on its side, run `rectify_photo.py` again with `--turn 90`. If the outline is ragged, tidy `data/outline.csv` by hand; it is never overwritten.
- `maps/top-grid.jpg` and `maps/bottom-grid.jpg`: sharp, and no block out of place? Run `check_blocks.py`. A block on a repeating pattern (a row of connector holes) can land one step along it. Fix a clearly misplaced block (more than 1 mm) with `build_grid_map.py --base flat --only-blocks bottom:2:0` (side:column:row). The check is only good to about 0.6 mm, so do not move a block for a smaller report unless `suggest_vias.py` agrees.

**Run `find_features.py --detect` once per map** (`run_steps.py` does it). It numbers everything (tv12 = top via 12, bc3 = bottom part 3) and `data/review.csv` refers to those numbers. If the maps must change after reviewing has started, change as little as possible and check the corrections again.

## 4. Review in the editor

```
python "${CLAUDE_PLUGIN_ROOT}/scripts/review_tool.py"
```

It opens `http://localhost:8765` and looks and works like VS Code: a tab for each side, tools and lists at the left, details at the right, `Ctrl+Shift+P` for every command, `Ctrl+Z` to undo. It is the right place for a person to fix the lists: add (`V` via, `T` test pad, `A` solder pad, `P` part), remove (`D`), change the kind (right click), give a part its real name (`F2`), and go through what looks doubtful (`F8`). Every change saves at once to `data/review.csv`.

Rules for you while the user is reviewing:

- **Let the user place things in the editor rather than typing coordinates yourself.** Positions estimated by eye from a picture are easily 0.5 to 1 mm off, which is enough to sit on the wrong item. If you must add rows yourself, compute positions from pixel coordinates and the picture's scale, and say they are unchecked.
- **Never edit `data/review.csv` on disk while the editor is open.** The editor refuses to overwrite a file that changed underneath it, but the user then loses their last action. To change it safely, GET `/api/state`, edit the `review` rows, and POST `/api/review` as `application/json` with `{"base": <version>, "rows": [...]}`. A row that makes no sense is refused with the reason, and nothing is saved.
- Do not report a side as "checked" unless every block was actually looked at. Say which side and how.

To review by picture instead, `find_features.py --tiles` writes one annotated picture per 10 mm block to `work/review/`.

## 5. Cross-check the two sides

```
python "${CLAUDE_PLUGIN_ROOT}/scripts/suggest_vias.py" --side bottom
python "${CLAUDE_PLUGIN_ROOT}/scripts/suggest_vias.py" --side top
```

A via goes through the board, so each one must show on both sides unless a part covers it. **One that shows on one side only joins no traces,** so this step decides how many connections are found. This lists vias with no partner and looks for one nearby. It is the best objective check of the via lists. Look at each lonely via before changing anything: chip leads and connector pins can look like vias.

## 6. Identify the chips

```
python "${CLAUDE_PLUGIN_ROOT}/scripts/crop_parts.py" --rotate
```

Cuts every chip and larger part out of the close-ups into `work/parts/`: one picture per part, up to two more from other photos (`-photo2`, `-photo3`), a four-angle strip (`-rotations`), and `sheet-N.jpg` with 12 parts each. It adds one row per part to `data/markings.csv` and never overwrites the reading columns.

Then, for each part:

1. Look at the sheets first, then the single crops and rotations where text is unclear. Bottom-side crops are already flipped back.
2. Write what you read in `marking`, exactly as seen; mark unsure characters with `?`. Do not "correct" a marking towards a part you expect.
3. Look the code up: full part numbers in the maker's catalogue; short SMD codes (2 to 4 characters on SOT-23, SOD-123 and similar) in SMD marking-code lists, filtered by package. Many makers reuse the same short code, so check that the package and pin count match.
4. Fill `part_number`, `manufacturer`, `package`, `function`, `datasheet` (a link you actually opened), `note` and `confidence`:
   - `high`: full part number legible, or a code that matches one part in the right package
   - `medium`: code and package match a common part, but other parts share the code
   - `low`: partly legible, or the match fits the code but not the package
   - `none`: not a single part, or nothing visible
5. For chips the user wants pin names on, write the datasheet pin table to `data/pins/<part>.csv` (columns `pin,function`) and add a row `ref,pins_file` to `data/pinouts.csv`. KiCad and the editor then show "U1 pin 1 (VDD)". Check that the pin count matches the footprint; the export warns if not.

Never present a `medium` or `low` identification as fact. List the unreadable parts and say what would help: a sharper straight-on close-up in even light, or the user reading the part with a loupe.

**Place the identified chips** in `data/placement.csv` with a KiCad footprint each (the format is in the header of `export_kicad.py`), and run the export once **before** following the copper. It writes `data/known-pads.csv`, and traces can only end at pins that are in it:

```
python "${CLAUDE_PLUGIN_ROOT}/scripts/export_kicad.py"
```

Any Python will do: the script finds the one that comes with KiCad. If it does not, set `KICAD_PYTHON` to that program.

## 7. Follow the copper (experimental)

Ask the user for two or more nets they are sure of, for example the power and ground pins of a chip from its datasheet, and put them in `data/netmap.csv` (`net,ref,pin`). Export to KiCad again, then:

```
python "${CLAUDE_PLUGIN_ROOT}/scripts/map_traces.py"
```

It writes `maps/top-copper.jpg` and `maps/bottom-copper.jpg` (every net in its own colour), `data/nets-auto.csv` (with how sure each connection is) and `data/loose-ends.csv`. In the editor, `C` shows the copper picture and `W` follows a clicked trace through vias to the pins it reaches.

**Report what it prints as it is:**

- `SELF-CHECK FAILED`: two nets the user is sure of are joined. Say the net list must not be used as it is.
- `SELF-CHECK INCOMPLETE`: no two known nets are joined, but some connections of a known net were not found. Say which net, and that Check Everything in the editor shows where to measure.
- No self-check possible, because no nets are named: say the list is unverified.
- "Copper and bare board are hard to tell apart": the light was uneven or the photos are not sharp. Say so, and that new photos will help more than anything else.
- `SELF-CHECK PASSED` means only that the named nets fit. It is not proof of the rest.

## 8. Measure connections

The traces are a guide; the connection map has to come from a multimeter. In the editor, "Record a Reading" (`M`) stores readings in `data/probes.csv`: the user clicks the two points and presses `Y` (it beeped) or `N`.

- **Every reading corrects the traces.** One that beeped joins, one that did not cuts at the thinnest place. So measure where the picture is least sure.
- Suggest a plan: Readings, then Plan, between two parts (a connector and the chip it serves). It lists the pins to try first.
- Traces, then Check Everything lists what is worth a look and says how many readings the picture alone agrees with. **Report that number:** it says how far the picture can be trusted on this board.
- The board must be without power. Remind the user to clean flux off first: residue gives false beeps.
- Never record readings yourself; they must come from the user's meter.

**Volts, ohms, amps and signals** are for finding out what the board does, or a fault. In the editor: Measure, then Make a List. It lists the places in a safe order (ohms with the power off, the current, the supplies, test pads, signals), marks on the photo where both leads go, and stores what the user types in `data/measurements.csv`. `scripts/measure.py` says what is in each column.

- The list goes by names: fill in `data/netmap.csv` and `data/pinouts.csv` for the supplies and ground first.
- Read `measurements.csv` when it is there and explain it: a supply that is missing, a value that is not as expected, two points on one trace with different volts.
- **Safety comes first.** Ask how the board is powered before you suggest switching it on. Never guide a user through measuring on a board that is connected to the mains. A supply that reads a few ohms to ground: find out why before the power goes on. Suggest a bench supply with a current limit.
- Never fill in or guess a value. An empty one is still to do.

## 9. Export to KiCad

Run `export_kicad.py` once more. It writes `kicad/<name>.kicad_pcb` with the outline, holes, vias, test pads, solder pads, the placed chips, a named part with a pad at each end for every small part, and both maps as locked underlays on layers `Photo.Top` and `Photo.Bottom`. Readings between pins become nets (thin ratsnest lines), and datasheet pin names go on the pads. No traces are generated: the user draws them in KiCad over the photos.

A board the user changed in KiCad is kept when this runs again, as `<name>-edited-1.kicad_pcb`. Tell the user which file is theirs.

## Reporting

- Lead with what the user can do next.
- Give counts with their status: "291 top vias, checked block by block" or "353 bottom vias, automatic only".
- Name what is not done and what is unverified. Never present the automatic net list as fact.
- At the end of a finished run (not every turn), mention once that results from real boards help improve the tools, and link https://github.com/ShadowsKeep/pcb-reverse-engineering/issues/new?template=board_result.yml . Never send anything yourself, and remind the user to share only boards they are allowed to share.
