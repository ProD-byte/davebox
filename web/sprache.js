/* ================================================================ Sprache
   In welcher Sprache die Dave Box Spielbeschreibungen zeigt (Info-Fenster "Rückseite der Packung").
   Gibt es keinen Text in der Sprache, wird offline übersetzt. Weitere Sprachen folgen. */

const SPRACHEN = [
  ["de", "Deutsch", "Die Dave Box spricht Deutsch."],
  ["en", "English", "Dave Box speaks English."],
];

// kleiner Globus fuer die Einstellungen
SYMBOLE.sprache = sprite([
  "................", ".....kkkkkk.....", "...kkbbnnbbkk...", "..kbbbnnnnbbbk..",
  ".kbbnnnnnbbbbbk.", ".kbbnnnnbbbnnbk.", "kbbbbnnbbbnnnnbk", "kbbbbbnbbbnnnnbk",
  "kbbbbbbbbbbnnbbk", "kbbbnnbbbbbbbbbk", ".kbbnnnnbbbbbbk.", ".kbbbnnnbbbnbbk.",
  "..kbbbnnbbbbbk..", "...kkbbbbbbkk...", ".....kkkkkk.....", "................"]);

function spracheName() {
  const s = (zustand.einstellungen || {}).sprache || "de";
  return (SPRACHEN.find(x => x[0] === s) || SPRACHEN[0])[1];
}

function spracheFenster() {
  const jetzt = (zustand.einstellungen || {}).sprache || "de";
  const d = el(`<div><p>In welcher Sprache soll die Dave Box laufen?</p>
    <div class="roehre-wahl" style="grid-template-columns: repeat(2, 1fr)"></div>
    <p><small>Menüs, Meldungen und Spielbeschreibungen wechseln die Sprache. Spielnamen bleiben im Original.
    Weitere Sprachen folgen.</small></p></div>`);
  const w = $(".roehre-wahl", d);
  SPRACHEN.forEach(([k, name, text]) => {
    const b = el(`<button class="roehre-karte"><b></b><small></small></button>`);
    $("b", b).textContent = name;
    $("small", b).textContent = text;
    b.classList.toggle("gewaehlt", k === jetzt);
    b.onclick = async () => {
      klang.klick();
      $$(".roehre-karte", w).forEach(x => x.classList.toggle("gewaehlt", x === b));
      try { zustand.einstellungen = await api("/api/einstellungen", { sprache: k }); if (k !== I18N.lang) i18nWechseln(k); }
      catch (e) { meldung("Sprache", e.message, true); }
    };
    w.appendChild(b);
  });
  fenster({ titel: "Sprache", inhalt: d, breite: 700, id: "sprache", knoepfe: [{ text: "Fertig", haupt: true }] });
}
