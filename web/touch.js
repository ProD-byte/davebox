/* ================================================================ Touch-Bedienung
   Macht die Dave Box mit dem Finger voll bedienbar, ohne die Mausbedienung zu aendern:
   - lange druecken (0,55 s)  -> Kontextmenue (wie Rechtsklick)
   - zweimal tippen           -> Doppelklick (WLAN verbinden, Ordner oeffnen …; Spiele startet nur das ▶)
   - waagerecht wischen       -> Seite blaettern auf dem Schreibtisch
   - <html class="touch">     -> groessere Trefferflaechen, kein „klebendes“ Hover
   Die Browser-eigenen Gesten (Kontextmenue/Doppelklick vom Touch) werden geschluckt,
   damit nichts doppelt ausgeloest wird. */
(() => {
  const LANG = 550, WACKEL = 12, DOPPEL = 380, WISCH = 90;
  let gedrueckt = null, langTimer = null, letzterTipp = null, klickSchlucken = 0, eigen = false;

  const nimm = (typ, ziel, x, y) => {
    eigen = true;
    try { ziel.dispatchEvent(new MouseEvent(typ, { bubbles: true, cancelable: true, clientX: x, clientY: y, button: typ === "contextmenu" ? 2 : 0, detail: typ === "dblclick" ? 2 : 1 })); }
    finally { eigen = false; }
  };

  addEventListener("pointerdown", e => {
    document.documentElement.classList.toggle("touch", e.pointerType === "touch");
    if (e.pointerType !== "touch" || !e.isPrimary) return;
    gedrueckt = { x: e.clientX, y: e.clientY, ziel: e.target, zeit: Date.now() };
    clearTimeout(langTimer);
    langTimer = setTimeout(() => {
      if (!gedrueckt) return;
      klickSchlucken = Date.now() + 700;            // das „click“ nach dem Loslassen nicht ausfuehren
      nimm("contextmenu", gedrueckt.ziel, gedrueckt.x, gedrueckt.y);
      gedrueckt = null;
    }, LANG);
  }, true);

  addEventListener("pointermove", e => {
    if (!gedrueckt || e.pointerType !== "touch") return;
    if (Math.hypot(e.clientX - gedrueckt.x, e.clientY - gedrueckt.y) > WACKEL) clearTimeout(langTimer);
  }, true);

  addEventListener("pointerup", e => {
    if (e.pointerType !== "touch") return;
    clearTimeout(langTimer);
    const g = gedrueckt; gedrueckt = null;
    if (!g) return;
    const dx = e.clientX - g.x, dy = e.clientY - g.y;
    // Wischen auf dem Schreibtisch = blaettern (nur wenn kein Fenster/Menue vorne liegt)
    if (Math.abs(dx) > WISCH && Math.abs(dx) > 2 * Math.abs(dy) && Date.now() - g.zeit < 700 &&
        g.ziel.closest && g.ziel.closest("#schreibtisch") && typeof blaettern === "function" &&
        !(typeof vordersteFenster === "function" && vordersteFenster())) {
      klickSchlucken = Date.now() + 400;
      blaettern(dx < 0 ? 1 : -1);
      return;
    }
    if (Math.hypot(dx, dy) > WACKEL) return;
    // Doppel-Tipp: zweites Tippen kurz nach dem ersten, an fast derselben Stelle, auf demselben Element
    const jetzt = Date.now();
    if (letzterTipp && jetzt - letzterTipp.zeit < DOPPEL && Math.hypot(e.clientX - letzterTipp.x, e.clientY - letzterTipp.y) < 40) {
      const ziel = letzterTipp.ziel; letzterTipp = null;
      setTimeout(() => nimm("dblclick", ziel, e.clientX, e.clientY), 0);   // nach dem zweiten click
      return;
    }
    letzterTipp = { zeit: jetzt, x: e.clientX, y: e.clientY, ziel: g.ziel };
  }, true);

  addEventListener("pointercancel", () => { clearTimeout(langTimer); gedrueckt = null; }, true);

  // Browser-eigene Touch-Gesten schlucken (wir loesen sie selbst aus)
  const istTouch = () => document.documentElement.classList.contains("touch");
  addEventListener("contextmenu", e => { if (!eigen && istTouch()) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
  addEventListener("dblclick", e => { if (!eigen && istTouch()) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
  addEventListener("click", e => { if (Date.now() < klickSchlucken) { klickSchlucken = 0; e.preventDefault(); e.stopImmediatePropagation(); } }, true);
})();
