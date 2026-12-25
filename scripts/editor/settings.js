// What can be set, and where it is kept: in this browser, for every board.
const KEY = 'board-editor.settings';

export const SETTINGS = [
  { key: 'look.theme', group: 'Look', title: 'Colour Theme', about: 'Dark or light. "system" follows your computer.', options: ['system', 'dark', 'light'], first: 'system' },
  { key: 'board.grid', group: 'Board', title: 'Show Grid', about: 'Lines every 10 mm, with the millimetres written beside them.', first: true },
  { key: 'board.numbers', group: 'Board', title: 'Show Item Numbers', about: 'The number of each via, pad and part, once you are close enough to read it.', first: true },
  { key: 'board.parts', group: 'Board', title: 'Show Named Parts', about: 'The outline and the name of the parts in data/placement.csv, such as U1.', first: true },
  { key: 'board.readings', group: 'Board', title: 'Show Readings', about: 'Your multimeter readings, green for connected and red for not connected.', first: true },
  { key: 'board.values', group: 'Board', title: 'Show Measured Values', about: 'The volts and ohms you wrote down, beside their points. Green is as expected, red is not.', first: true },
  { key: 'board.removed', group: 'Board', title: 'Show Removed Items', about: 'Items you removed, as dashed red outlines. Pick one to bring it back.', first: false },
  { key: 'board.copper', group: 'Board', title: 'Show Copper Picture', about: 'The picture map_traces.py makes, with each net in a colour of its own, in place of the photo.', first: false },
  { key: 'board.keepPlace', group: 'Board', title: 'Keep Place Between Sides', about: 'Show the same spot when you change sides. The bottom is mirrored, so a via stays where it was.', first: true },
  { key: 'add.via', group: 'Adding', title: 'Via Size', about: 'Diameter in mm of a via you add.', first: 0.6, from: 0.1, to: 5 },
  { key: 'add.testpad', group: 'Adding', title: 'Test Pad Size', about: 'Diameter in mm of a test pad you add.', first: 1, from: 0.2, to: 10 },
  { key: 'trace.vias', group: 'Traces', title: 'Go Through Vias', about: 'Follow a trace to the other side of the board.', first: true },
];
const known = new Map(SETTINGS.map((s) => [s.key, s]));

function read() {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) || '{}');
    return v && typeof v === 'object' ? v : {};
  } catch { return {}; }
}
let chosen = read();

const fits = (s, v) => (s.options ? s.options.includes(v) : typeof s.first === 'number' ? typeof v === 'number' && v >= s.from && v <= s.to : typeof v === 'boolean');

export function get(key) {
  const s = known.get(key);
  return fits(s, chosen[key]) ? chosen[key] : s.first;
}
export const isChanged = (key) => get(key) !== known.get(key).first;

/** False when the value does not fit the setting. */
export function set(key, value) {
  const s = known.get(key);
  if (!fits(s, value)) return false;
  chosen = { ...read(), [key]: value };
  if (value === s.first) delete chosen[key];
  try { localStorage.setItem(KEY, JSON.stringify(chosen)); } catch { /* private window: kept until it is closed */ }
  if (key === 'look.theme') theme();
  return true;
}

const light = matchMedia('(prefers-color-scheme: light)');
export function theme() {
  const v = get('look.theme');
  document.documentElement.dataset.theme = v === 'system' ? (light.matches ? 'light' : 'dark') : v;
}
light.addEventListener('change', theme);
