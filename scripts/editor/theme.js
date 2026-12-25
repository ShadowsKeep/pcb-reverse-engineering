// Dark or light before the first paint, so the wrong one never flashes: as chosen in Settings, or as the system is set.
(function () {
  var theme = matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
  try {
    var saved = JSON.parse(localStorage.getItem('board-editor.settings') || '{}')['look.theme'];
    if (saved === 'light' || saved === 'dark') theme = saved;
  } catch (e) { /* no storage, or not ours: the system decides */ }
  document.documentElement.setAttribute('data-theme', theme);
})();
