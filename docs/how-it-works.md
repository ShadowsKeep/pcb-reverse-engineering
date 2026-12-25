# How it works, and how well

## The steps

1. **Flatten.** The four outer edges of the board in the photo of a whole side give the tilt of the camera. The photo is warped until those edges make a rectangle of the size you measured.
2. **Match.** Every close-up is looked for on the flattened photo, in all turns and sizes, and then fitted patch by patch.
3. **Map.** For every 10 mm block, the close-ups that cover it are fitted once more on that block alone, and the sharpest one is used. One photo per block means nothing is blurred by mixing.
4. **Colour.** The colour of the solder mask is measured on your photos. Pads, print, solder and parts do not have it.
5. **Find.** A via is a small dark hole in a bright ring, with mask beyond the ring. A test pad is an evenly bright disc. A part is a dark or tan body, and bright metal on two opposite sides makes it a part with two ends. Printed letters and lines are found first and left out.
6. **Copper.** Under the mask, copper and bare board differ only a little, and uneven light differs more. So copper is told by its **edges**, which are sharp steps, and not by how light it is. What the edges enclose is copper on one side of the step. Each block is looked at by itself, so the jump in light from one photo to the next is not taken for an edge.
7. **Traces.** Each trace is worn down to a line. Where a line ends, it is followed a little further in its own direction, to the pad, via or trace it points at. A trace that only passes close by a pad is not joined to it. A via joins the two sides only when it shows on both, or when a part lies on its other end. Every joint gets a number for how sure it is, and a doubtful one is shown and not joined. In poor light the tool guesses less: it leaves more open and calls nothing sure.
8. **Your readings.** A pair that beeped is joined. A pair that did not is cut at the thinnest place between the two.
9. **Check.** The nets you named are compared with the result. If two of them are joined, the check fails and says so. Your volts are compared too: one trace has one voltage, so two points on it with different ones tell of a wrong or a broken trace.

## How well it does on drawn boards

`demo_board.py` draws a board with 65 pins and pads, 20 nets, vias, parts and printed text, then takes tilted, unevenly lit, slightly blurred photos of it. The right answer is known, so every step can be counted.

These numbers come from ten boards that were not used to build the tool: other photos, other traces on nearly all, and four colours (green, blue, red, purple).

| | Six boards in ordinary light | Four boards with a lamp reflected in the photos |
|---|---|---|
| Vias, test pads and parts | all found, none invented | 6 missed, 13 invented |
| Pairs of pins that belong together, joined | 609 of 738 (83%) | 224 of 492 (46%) |
| Pairs joined that do not belong together | **0** | **22** |
| What the tool says itself | self-check passed on five, incomplete on one | "hard to tell apart: photograph this side again" |

So on a good photo of a drawn board it finds most connections, and it made no wrong one here. In bad light it finds fewer than half, some are wrong, and it tells you to take new photos. For the rest you measure: Problems in the editor lists the places.

On the demo board itself, version 0.3.0 joined next to nothing and invented 54 vias, pads and parts. Now 112 of its 123 pairs are joined, none is wrong and nothing is invented.

**These are drawings.** A real photo is harder: glare, dust, flux, parts that stand in the way, a hand that shakes. Good numbers here do not promise good results on your board.

## What it cannot do

- **It was used on one real board only:** green, two layers, about the size of a credit card. The net list failed its own check there. That was with version 0.3.0, and the newer way of finding copper has not been tried on it.
- **Black, white and grey boards.** The mask needs a colour of its own.
- **Inner layers,** and anything under a part.
- **Exact positions.** Expect about 0.5 mm, and the two sides to line up about as well.
- **Do your work for you.** A person has to go over the lists, and a multimeter has the last word.

## Why it is built this way

- **Python with Pillow and numpy, nothing else.** No OpenCV, no account, no server. The editor is plain HTML and JavaScript that comes with it.
- **Files you can read.** Every result is a CSV file or a picture, so you can look at it, change it, and use it elsewhere.
- **Nothing is lost.** Corrections and readings are kept apart from what the scripts found, and a KiCad board you changed is kept when a new one is written.
