# Contributing

Feedback from real boards is the most useful thing you can give.

- **It worked, or it didn't, on your board:** open an issue with the "How it worked on my board" form. Bad results are just as welcome as good ones.
- **A script failed or gave a wrong answer:** open an issue with the "Something went wrong" form, and paste the last lines it printed.
- **A question, or a board you want to show:** start a [discussion](https://github.com/ShadowsKeep/pcb-reverse-engineering/discussions).

Please only share photos of boards you are allowed to share.

## Code

Pull requests are welcome.

- Python standard library, Pillow and numpy only. The editor is plain HTML, CSS and JavaScript, with nothing to build or install.
- A fix comes with a test that failed before it.
- Say which board you tried it on, or that it was the demo board only.
- No photo, list, name or size from a real board goes into the repository. `.gitignore` keeps project files out.

## Tests

```
python -m unittest discover -s tests       the scripts and the editor's server
node --test                                the editor's page (Node 20 or newer)
```

The KiCad tests are left out on a computer without KiCad.

**The whole road**, from photos to traces, on a board that was drawn for it. It takes a few minutes and compares every result with the known answer:

```
python tests/road.py demo --must
python tests/road.py demo-blue --mask blue --seed 2
```

`--must` fails when something is missed, invented or wrongly joined. `--seed` gives other photos of the same board. Changing how copper or parts are found? Try several seeds and colours: it is easy to make one board better and another worse.

## Where things are

| File | What it does |
|---|---|
| `scripts/board.py` | The project folder, `board.json`, reading and writing lists |
| `scripts/colour.py`, `shapes.py` | The colour of the mask; blurring, labelling and thinning pictures |
| `scripts/copper.py` | Which pixels are copper |
| `scripts/trace_graph.py` | What is joined to what, readings, the self-check |
| `scripts/review_tool.py`, `scripts/editor/` | The editor's server and its page. `model.js` has the logic, `commands.js` everything it can do |
| `scripts/demo_board.py`, `demo_board.json` | The drawn board, and where its traces run |
| `skills/pcb-reverse-engineering/SKILL.md` | What Claude is told |
