/* ================================================================ Updates
   Neue Versionen der Dave Box kommen von GitHub. Das Fenster zeigt die installierte Version,
   was es Neues gibt, und spielt das Update ein (Server startet danach selbst neu). */

// Pfeil nach unten in eine Kiste
SYMBOLE.update = sprite([
  "................", ".......kk.......", "......knnk......", "......knnk......",
  "......knnk......", "...kkkknnkkkk...", "....knnnnnnk....", ".....knnnnk.....",
  "......knnk......", ".k.....kk.....k.", ".kk...........kk", ".kgk.........kgk",
  ".kggkkkkkkkkkggk", ".kggggggggggggk.", "..kkkkkkkkkkkkk.", "................"]);

function updateDatum(iso) {
  try { return new Date(iso).toLocaleDateString(I18N.lang === "en" ? "en-GB" : "de-DE", { day: "numeric", month: "long", year: "numeric" }); }
  catch (e) { return iso; }
}

// kurze Zeile fuer die Einstellungs-Kachel
async function updateKurz() {
  const st = await api("/api/update");
  if (!st.da) return "nicht verfügbar";
  if (st.neu && st.neu.length) return st.neu.length === 1 ? "1 Update da" : `${st.neu.length} Updates da`;
  return st.geprueft ? "aktuell" : "offline";
}

async function updateFenster() {
  const d = el(`<div class="update-fenster"><p class="upd-zeile">Ich schaue bei GitHub nach …</p></div>`);
  const f = fenster({ titel: "Updates", inhalt: d, breite: 640, id: "update",
                      knoepfe: [{ text: "Schließen", haupt: true }] });
  let st;
  try { st = await api("/api/update"); }
  catch (e) { d.innerHTML = ""; d.appendChild(el(`<p></p>`)).textContent = e.message; return; }
  d.innerHTML = "";
  if (!st.da) { d.appendChild(el(`<p></p>`)).textContent = st.grund; return; }

  const v = el(`<div class="upd-version"><b>Installiert:</b> <span class="upd-datum"></span> <small class="kein-tr"></small></div>`);
  $(".upd-datum", v).textContent = updateDatum(st.version.datum);
  $("small", v).textContent = "(" + st.version.commit + ")";
  d.appendChild(v);

  const zeile = el(`<p class="upd-zeile"></p>`);
  d.appendChild(zeile);
  if (st.fehler) zeile.textContent = st.fehler;
  else if (!st.neu.length) zeile.textContent = "Die Dave Box ist auf dem neuesten Stand.";
  else {
    zeile.textContent = st.neu.length === 1 ? "Es gibt 1 Update:" : `Es gibt ${st.neu.length} Updates:`;
    const liste = el(`<ul class="upd-liste kein-tr"></ul>`);     // Commit-Texte bleiben wie geschrieben
    st.neu.slice(0, 8).forEach(c => { const li = el(`<li></li>`); li.textContent = c.titel; liste.appendChild(li); });
    if (st.neu.length > 8) liste.appendChild(el(`<li>…</li>`));
    d.appendChild(liste);
    const hinweis = el(`<p class="upd-hinweis"></p>`);
    d.appendChild(hinweis);
    const knopf = el(`<button class="knopf haupt">Jetzt aktualisieren</button>`);
    d.appendChild(knopf);
    if (st.am_pc) {
      knopf.disabled = true;
      hinweis.textContent = "Am PC wird nicht aktualisiert – das ist der Entwicklungsordner.";
    } else if (st.eigene_aenderungen) {
      knopf.disabled = true;
      hinweis.textContent = "Auf der Box wurde am Code etwas geändert – Update abgebrochen, damit nichts verloren geht.";
    } else hinweis.textContent = "Die Dave Box startet danach kurz neu. Spiele und Spielstände bleiben.";
    knopf.onclick = async () => {
      klang.klick();
      knopf.disabled = true;
      zeile.textContent = "Update wird geladen …";
      try {
        const r = await api("/api/update", {});
        if (!r.neustart) { zeile.textContent = "Die Dave Box ist auf dem neuesten Stand."; return; }
        zeile.textContent = "Fertig! Die Dave Box startet neu …";
        updateWarten();
      } catch (e) { zeile.textContent = e.message; knopf.disabled = false; }
    };
  }
}

// nach dem Update: warten, bis der Server wieder antwortet, dann neu laden
function updateWarten() {
  const start = Date.now();
  const t = setInterval(async () => {
    try { await fetch("/api/update?pruefen=0", { cache: "no-store" }).then(r => { if (!r.ok) throw 0; }); }
    catch (e) { if (Date.now() - start < 120000) return; }
    if (Date.now() - start > 3000) { clearInterval(t); location.reload(); }
  }, 1500);
}
