# The editor

```
python scripts/review_tool.py
```

It opens in your browser and looks and works like VS Code. It runs on your own computer: nothing is sent anywhere, and other computers cannot reach it. Start it in a folder without results and it shows the steps, which of them are done, and the command for the next one.

![The editor with a trace followed on the demo board](pictures/editor.jpg)

## The screen

| Place | What is there |
|---|---|
| Top row | Menus, the search box (`Ctrl+P`), and buttons to show or hide the bars |
| Left | Board, Search, Readings, Measure, Traces, and the settings wheel |
| Middle | A tab for each side of the board. Drag to move (or use the arrow keys), scroll to zoom |
| Right | Details of what you picked: name, kind, size, position, its trace, its readings |
| Panel (`Ctrl+J`) | Problems, all readings and all measurements in a table, and Output: what the editor did |
| Bottom row | What is worth a look, position under the mouse, block, zoom, saved or not |

## Correct the lists

| Key | Tool | Click on the board to |
|---|---|---|
| `S` | Select | pick something, or drag the board |
| `V` `T` `A` | Via, test pad, solder pad | add one there |
| `P` | Part | drag a box around one |
| `D` | Remove | remove something. It can be brought back |
| `W` | Follow a trace | see what that copper joins |
| `M` | Record a reading | choose the two points you tested for a beep |
| `E` | Measure a point | choose where the red lead goes |

With something picked: `F2` gives it a name of your own, `Delete` removes it, and a right click shows what else you can do. `N` and `Shift+N` go to the next and the previous one, `F8` to the next problem.

A name of your own is used everywhere: in the lists, the traces, your readings and KiCad. The other parts keep their numbers when you add or remove one.

## Follow a trace

Press `W` and click some copper. The editor follows it through vias to the other side and lists every pin, pad and part it reaches, **with how sure the picture is of each**. "Weakest place" takes you to the spot where a mistake is most likely.

## Readings: is it connected?

Put the meter on continuity. Press `M`, click two points, then `Y` (it beeps) or `N` (it does not). You can change sides in between. Under Plan, choose two parts and get the pins worth trying first.

A reading is stronger than the picture. One that beeps joins two traces. One that does not cuts them at the thinnest place.

## Measure: volts, ohms, amps and signals

![The editor showing where the two leads go on the demo board](pictures/measure.jpg)

Open Measure and press Make a List. You get the places worth measuring on this board, in a safe order:

1. **Power off:** ohms from every supply to ground, to find a short before it does harm.
2. **The current** the whole board takes, where the power comes in.
3. **Power on:** the volts of every supply, then of every other test pad.
4. **Signals** such as a clock, for the oscilloscope.

For each one it says how to set the meter, marks both leads on the photo, and says what to expect when the name tells it (`3V3` is 3.3 V). Type what you see: `3.3`, `4k7`, `120 mA`, or `OL` when nothing gets through. Enter saves it and goes to the next. Values stay on the board beside their points, green when as expected and red when not.

For a point of your own, press `E` and click it. You can write down a resistance, a diode test, DC or AC volts, a current, a frequency or what the oscilloscope shows, with a note.

The list goes by names. Name your supplies and ground in `data/netmap.csv`, or give pins their datasheet names in `data/pinouts.csv`, and it gets better. Without a ground it asks you to click one.

The values are typed in by you: the editor does not talk to a meter.

## Problems

Traces, then Check Everything lists what is worth a look: nets that are joined and should not be, readings the picture does not agree with, two points on one trace with different volts, values that are not as expected, traces that end in nothing, pads that nothing leads to, copper that almost touches a pad, and vias that show on one side only. Many of these say where to measure.

It also says how many of your readings the picture alone agrees with: the honest measure of how good the traces are on your board.

## Keys

`Ctrl+K Ctrl+S` shows all of them. These are used most:

| Key | Does |
|---|---|
| `Ctrl+Shift+P` or `F1` | List of all commands |
| `Ctrl+P` | Go to a part, a pin (`U1.8`) or a position (`12.5, 8`) |
| `1` `2` `X` | Top side, bottom side, the other side |
| `F` `+` `-` | Fit the board, zoom in, zoom out |
| `C` `G` `L` | Show the copper picture, the grid, the numbers |
| `Ctrl+Z` `Ctrl+Y` | Undo, redo |
| `Ctrl+B` `Ctrl+J` `Ctrl+Alt+B` | Show or hide the left bar, the panel, the right bar |
| `Ctrl+,` | Settings: colours, what is shown, the sizes of what you add |

Cmd works as Ctrl on a Mac.

## What it saves

Corrections go to `data/review.csv`, readings to `data/probes.csv` and measurements to `data/measurements.csv`, at once, with a `.bak` copy of the version before. If another program changed the file in the meantime, the editor reads it again and asks you to repeat your last change. Nothing is overwritten.
