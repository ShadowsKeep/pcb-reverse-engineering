# Changelog

## 0.4.0 (2026-12-25)

### New

- **One command for all steps:** `run_steps.py` runs what is not done yet, from the photos to the traces.
- **Try it without a board:** `demo_board.py` draws a made-up board and photographs it.
- **A new editor** that looks and works like VS Code: tabs, side bars, a panel with problems, a command list, search, right-click menus, undo and redo, settings, dark and light. It opens in an empty project too and shows the steps.
- **Names of your own** for parts (`F2`), used in the lists, the traces, readings and KiCad.
- **Boards with a blue, red or purple mask.** The colour is measured on your photos. Yellow should work too, but has not been tried.
- **How sure is it?** Every connection in the net list and every trace in the editor says so.
- **Readings correct the traces:** what beeped is joined, what did not is cut.
- **Where to measure:** a list of places for volts, ohms, amps and signals, in a safe order, with both leads marked on the photo. What you type in is kept in `data/measurements.csv`, shown on the board, and compared with the traces.
- `rectify_photo.py --turn` for a board that lies on its side in the photo.
- A guide, a page about the editor, and one about how it works and how well.

### Better

- **Copper is told by its edges** and no longer by how light it is, so uneven light does less harm. Poor light is noticed and said, and then the tool guesses less.
- **The line where two photos meet** is no longer taken for a trace when one photo is lighter than the other.
- **Traces end at the pad they point at.** One that only passes close by is no longer joined to it.
- **Vias, test pads and parts:** far fewer that are not there. Printed letters are no longer taken for parts.
- The parts keep their numbers when one is added or removed.
- KiCad: small parts are real parts with a pad at each end. A board you changed is kept when a new one is written. The script finds KiCad's own Python by itself.
- Mistakes in `board.json`, photos of a kind that cannot be read, and steps that were left out are explained in plain words.

### Safer

- The editor answers this computer only, refuses other web pages, and loads nothing from the internet.

### Gone

- `scoring.py`: its work is done by `trace_graph.py`.

## 0.3.0

- Pictures of every chip, cut from the sharpest close-ups, for reading its marking.
- Datasheet pin names in KiCad and the editor.

## 0.2.0

- Multimeter readings in the editor, a plan of what to measure, and nets from readings in KiCad.

## 0.1.0 to 0.1.2

- The first version: maps from close-ups, lists of vias, pads and parts, the editor, the copper picture, KiCad export.
- Forms for board results and problems. Plain words when an input file is missing.
