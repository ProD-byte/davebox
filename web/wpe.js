// Dave Box - Ausgleich fuer den schlanken Browser cog (WPE WebKit).
// cog unter Wayland liefert pointerdown/pointerup, erzeugt daraus aber kein "click".
// Hier wird der Klick nachgereicht - nur wenn der Browser selbst keinen schickt
// (cog gibt sich als Safari aus, daher keine Browser-Erkennung; Chromium klickt selbst,
// dort bleibt das hier wirkungslos).
(function () {
  let start = null;
  addEventListener('pointerdown', (e) => {
    start = e.button === 0 ? { ziel: e.target, x: e.clientX, y: e.clientY } : null;
  }, true);
  addEventListener('pointerup', (e) => {
    const s = start;
    start = null;
    if (!s || e.button !== 0) return;
    if (Math.abs(e.clientX - s.x) > 12 || Math.abs(e.clientY - s.y) > 12) return;
    // gemeinsamer Vorfahre von Druck- und Loslass-Ziel, wie beim echten click
    let ziel = s.ziel;
    while (ziel && !(ziel.contains && ziel.contains(e.target))) ziel = ziel.parentNode;
    if (!ziel || ziel === document) return;
    let echt = false;
    const merken = () => { echt = true; };
    addEventListener('click', merken, true);
    setTimeout(() => {
      removeEventListener('click', merken, true);
      if (echt || !ziel.isConnected) return;
      ziel.dispatchEvent(new MouseEvent('click', {
        bubbles: true, cancelable: true, composed: true, view: window,
        clientX: e.clientX, clientY: e.clientY, screenX: e.screenX, screenY: e.screenY,
        button: 0, detail: 1,
      }));
    }, 40);
  }, true);
})();
