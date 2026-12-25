# Rework: a tested toolkit and an editor that works like VS Code

2026-12-25. Status: built, waiting for review. Every choice that was open is listed under [Choices](#choices) with its
reason, so it can be turned back.

## In short

The scripts turn phone photos of a circuit board into a map, lists, copper traces and a KiCad board. They work, but
nothing tests them, nobody can try them without a board and a camera, and the editor looks like a control panel.

This rework gives the project five things:

1. **A drawn demo board**, made by a script. Anyone can try every step in a few minutes, and the tests know the right
   answer because the script drew it.
2. **Logic that does what is promised.** The demo board showed that the net list joined next to nothing and that the
   lists were half invented. Finding copper, traces, vias, pads and parts was made anew against the known answers.
3. **A test suite**, with a workflow on GitHub, and one run of the whole road from photo to traces.
4. **An editor that looks and works like VS Code**, with every function it had.
5. **Docs**: a README with a feature list and pictures, a guide, a changelog.

## Goals

- Someone who knows VS Code knows where to click in the editor.
- Every fault that is fixed has a test that failed first.
- Someone without a board sees the editor with something in it after three commands.
- A person can lose no work: not a correction, not a reading, not a trace drawn in KiCad.

## Not goals

- Inner layers, and boards with a black, white or grey mask.
- Machine learning, or any package besides Pillow and numpy.
- A desktop app, an npm package or a VS Code extension. The tool is Python, it is used now and then, and the plugin and
  the scripts already reach the people who need it.
- Running the scripts from the page. The page saves corrections and readings, and starts no other program.
- Phones.

## What must stay true

- The scripts keep their names, options and file formats. A project made with 0.3.0 opens.
- Pillow and numpy only, and no build step: the page is plain HTML, CSS and JavaScript.
- The claims stay honest. The tools were tried on one real board (green, two layers). The demo board is a drawing, not
  a photo, and good numbers on it promise nothing about a real board. The automatic net list stays experimental.
- Nothing from a real board is in the repository: no photo, map, list, name or size.

## The logic

| Before | After | Why |
|---|---|---|
| Copper is what is lighter than its surroundings | Copper is told by its edges, which are sharp steps | Uneven light differs more than copper does |
| Copper that touches is one net | Every trace becomes a line, and its end is followed to what it points at | A trace that passes close by a pad was joined to it |
| A connection is there or not | Every connection has a number for how sure it is, and a doubtful one is shown and not joined | A person can check the weakest place first |
| Readings are listed beside the picture | A reading joins or cuts | The meter is right and the picture is a guess |
| Fixed colours for a green board | The colour of the mask is measured | Blue, red and purple boards |
| A meter is for beeps only | Volts, ohms, amps and signals too, with the places to measure worked out from the names of nets and pins | Knowing where to put the leads is the hard part for most people |
| Bright and round is a via or a test pad | The whole shape is checked: hole, ring, mask beyond it; print is found first | Letters were taken for parts |
| Poor light gives a poor list, silently | How clearly copper shows is measured, and said when it is too little | Nobody could know |

**What is allowed to go wrong:** a missed connection is better than a wrong one. A missed one is looked for; a wrong one
is believed.

## The editor

| Now | After, as VS Code does it |
|---|---|
| One long side panel with everything | A bar of icons with five places: Board, Search, Readings, Measure, Traces |
| Two buttons for the sides | A tab for each side, and `1` and `2` |
| "What a click does", eight buttons | Tools in the side bar, and as icons at the right end of the tab row |
| Counts and check boxes | A tree of what was found, by kind, and "Shown on the board" with check boxes |
| "Selected item" somewhere in the panel | Details in the second side bar, and a menu on a right click |
| Position in a corner of the picture | Status bar: position, block, zoom, side, saved or not |
| Keys only for tools | A command list (`Ctrl+Shift+P`), search for an item, a pin or a position (`Ctrl+P`), a list of keys, undo and redo |
| No settings | Settings (`Ctrl+,`) with a search: colours, what is shown, sizes of what a click adds |
| The program stops when there is no list yet | A Welcome page with the steps, which are done, and the command for the next one |
| Dark only | Dark or light, as the system is set |

One row at the top, as in VS Code: icon, menus, search, layout icons.

**Everything is a command.** Menus, icons, keys, right-click menus and the command list are made from one list in
`scripts/editor/commands.js`, so none of them can forget a function.

The page keeps the single keys of today (`S V T A P D W M C F`), and dragging to move the board.

**Names and numbers.** A person can give a part its real name (`F2`). It is saved in `data/review.csv` and used in every
list, trace, reading and KiCad file. A part without a name keeps its number when others are added or removed.

## The demo board

`scripts/demo_board.py <folder>` draws a small two-sided board with vias, test pads, solder pads, chips, resistors,
capacitors, a connector, printed text and copper under the mask. It then takes "photos": one of each whole side and
close-ups from different spots, each at an angle, with uneven light, blur and noise. It also writes the truth: what is
where, and which pins are joined.

All names and sizes on it are made up.

## Tests

- `python -m unittest discover -s tests`: no download, nothing but Python, Pillow and numpy.
- `python tests/road.py demo --must`: the whole road on the demo board, then every result against the truth. It takes
  minutes, so it is not one of the unit tests, and has a job of its own on GitHub.
- The server: what it saves, what it refuses, and who may talk to it.
- The page's logic with Node's own test runner, which needs no packages.
- The KiCad step runs only where KiCad is installed, and says when it was left out.

## Choices

| Choice | Other way | Why this one |
|---|---|---|
| The page as files in `scripts/editor/`, plain JavaScript modules | One big string in a Python file, as today; or a framework with a build | Can be read and tested, and still nothing to install |
| Colours of VS Code's default themes, with its licence notice; own icons | VS Code's icon font | Same as lay, and no download |
| Details at the right, not in the panel below | In the panel, as lay does | A list of pins is tall and narrow, and a board needs the height |
| `unittest` | `pytest` | Nothing to install |
| One command, `run_steps.py`, beside the separate scripts | Only the separate scripts | Nine commands are a reason to give up; the separate ones are still there |
| Small parts in KiCad are parts with two pads | An outline, as before | A net can only end at a pad |
| The version stays 0.3.0 until a release is asked for | Set 0.4.0 now | The plugin updates for people when the number changes |
| Measured values are typed in | Read the meter over Bluetooth | Every meter speaks its own language, and none was here to try it with |
| Ideas such as other export formats or "find more like this" stay out | Build them now | They are new functions; this is about what is there |
