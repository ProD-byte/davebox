/* ================================================================ „♫ Soundtrack“
   Viele CD-Spiele haben ihre Musik als Audio-Spuren auf der CD. Hat die CD welche (Server: soundtrack.py,
   /api/spiele meldet dann s.soundtrack = Anzahl), kann man sie hier wie eine Musik-CD anhoeren.
   Die Menue-Musik schweigt waehrenddessen; startet ein Spiel, haelt der Soundtrack an. */
"use strict";

let soundtrackAudio = null;

/** Laeuft gerade ein Soundtrack? (fuer musikAnpassen) */
function soundtrackSpielt() {
  return !!(soundtrackAudio && !soundtrackAudio.paused) || (typeof jukeboxSpielt === "function" && jukeboxSpielt());
}

function soundtrackZeit(sek) {
  if (!isFinite(sek) || sek < 0) return "–:––";
  sek = Math.round(sek);
  return Math.floor(sek / 60) + ":" + String(sek % 60).padStart(2, "0");
}

function soundtrackStil() {
  if ($("#soundtrack-stil")) return;
  const st = document.createElement("style");
  st.id = "soundtrack-stil";
  st.textContent = `
  .st-kopf { display:flex; gap:16px; align-items:center; margin-bottom:12px; }
  .st-cover { width:96px; height:96px; flex:none; border-radius:6px; overflow:hidden; background:rgba(0,0,0,.25);
    display:flex; align-items:center; justify-content:center; }
  .st-cover img { width:100%; height:100%; object-fit:cover; }
  .st-jetzt { font-size:20px; font-weight:bold; }
  .st-unter { opacity:.7; margin-top:2px; }
  .st-steuer { display:flex; gap:8px; align-items:center; margin-top:10px; }
  .st-steuer .knopf { min-width:52px; font-size:18px; }
  .st-leiste { flex:1; accent-color:#e8a33a; }
  .st-zeit { min-width:92px; text-align:right; font-variant-numeric:tabular-nums; opacity:.8; }
  .st-liste { max-height:300px; overflow:auto; display:flex; flex-direction:column; gap:3px; }
  .st-liste button { display:flex; justify-content:space-between; gap:12px; text-align:left; padding:8px 12px; }
  .st-liste button.an { outline:2px solid #e8a33a; font-weight:bold; }
  .st-liste .st-dauer { opacity:.7; font-variant-numeric:tabular-nums; }`;
  document.head.appendChild(st);
}

async function soundtrackZeigen(s) {
  let spuren = [];
  try { spuren = (await api("/api/soundtrack?id=" + encodeURIComponent(s.id))).spuren || []; }
  catch (e) { meldung("Soundtrack", e.message, true); return; }
  if (!spuren.length) { meldung("Soundtrack", "Auf dieser CD ist keine Musik als Audio-Spur."); return; }
  soundtrackStil();
  const mehrereCds = new Set(spuren.map(x => x.cd)).size > 1;
  const titel = (sp, i) => `Titel ${i + 1}` + (mehrereCds ? ` · CD ${sp.cd + 1}` : "");

  const d = el(`<div>
    <div class="st-kopf"><div class="st-cover"></div>
      <div style="flex:1"><div class="st-jetzt">Soundtrack</div><div class="st-unter kein-tr"></div>
        <div class="st-steuer">
          <button class="knopf" data-k="zurueck" aria-label="Vorheriger Titel">⏮</button>
          <button class="knopf haupt" data-k="spielen" aria-label="Abspielen">▶</button>
          <button class="knopf" data-k="vor" aria-label="Nächster Titel">⏭</button>
          <input class="st-leiste" type="range" min="0" max="1000" value="0">
          <span class="st-zeit">0:00 / –:––</span>
        </div></div></div>
    <div class="st-liste"></div></div>`);
  $(".st-unter", d).textContent = s.name;
  if (s.icon) { const img = new Image(); img.src = s.icon + "?v=" + (s.icon_zeit || 0); img.alt = ""; $(".st-cover", d).appendChild(img); }
  else $(".st-cover", d).appendChild(symbolElement(s));

  // nur ein Soundtrack zur Zeit
  if (soundtrackAudio) { soundtrackAudio.pause(); soundtrackAudio = null; }
  const a = new Audio();
  a.preload = "auto";
  soundtrackAudio = a;
  let nr = -1, ziehen = false;

  const liste = $(".st-liste", d);
  spuren.forEach((sp, i) => {
    const b = el(`<button class="knopf"><span class="st-name"></span><span class="st-dauer"></span></button>`);
    $(".st-name", b).textContent = titel(sp, i);
    $(".st-dauer", b).textContent = soundtrackZeit(sp.sekunden);
    b.onclick = () => spielen(i);
    liste.appendChild(b);
  });

  function spielen(i) {
    if (i < 0 || i >= spuren.length) return;
    nr = i;
    const sp = spuren[i];
    a.src = `/api/soundtrack/spur?id=${encodeURIComponent(s.id)}&cd=${sp.cd}&nr=${sp.nr}`;
    a.play().catch(() => { /* Browser will erst eine Eingabe – der Knopf startet dann */ });
    $(".st-jetzt", d).textContent = titel(sp, i);
    [...liste.children].forEach((b, j) => b.classList.toggle("an", j === i));
    liste.children[i].scrollIntoView({ block: "nearest" });
    anzeigen();
  }
  function anzeigen() {
    $('[data-k="spielen"]', d).textContent = a.paused ? "▶" : "⏸";
    const dauer = isFinite(a.duration) ? a.duration : (spuren[nr] || {}).sekunden;
    $(".st-zeit", d).textContent = `${soundtrackZeit(a.currentTime || 0)} / ${soundtrackZeit(dauer)}`;
    if (!ziehen && dauer) $(".st-leiste", d).value = Math.round(1000 * (a.currentTime || 0) / dauer);
    musikAnpassen();
  }
  a.addEventListener("timeupdate", anzeigen);
  a.addEventListener("play", anzeigen);
  a.addEventListener("pause", anzeigen);
  a.addEventListener("ended", () => { if (nr + 1 < spuren.length) spielen(nr + 1); else anzeigen(); });

  $('[data-k="spielen"]', d).onclick = () => { if (nr < 0) spielen(0); else if (a.paused) a.play(); else a.pause(); };
  $('[data-k="zurueck"]', d).onclick = () => { if (a.currentTime > 3 || nr <= 0) { a.currentTime = 0; if (nr < 0) spielen(0); } else spielen(nr - 1); };
  $('[data-k="vor"]', d).onclick = () => spielen(Math.min(spuren.length - 1, nr + 1));
  const leiste = $(".st-leiste", d);
  leiste.addEventListener("input", () => { ziehen = true; });
  leiste.addEventListener("change", () => {
    ziehen = false;
    const dauer = isFinite(a.duration) ? a.duration : (spuren[nr] || {}).sekunden;
    if (nr >= 0 && dauer) a.currentTime = dauer * leiste.value / 1000;
  });

  // startet ein Spiel, haelt der Soundtrack an
  const wache = setInterval(() => { if (zustand.laeuft && !a.paused) a.pause(); }, 1000);
  fenster({
    titel: "Soundtrack – " + s.name, inhalt: d, breite: 760, id: "soundtrack",
    knoepfe: [{ text: "Schließen", haupt: true }],
    beimSchliessen: () => {
      clearInterval(wache);
      a.pause(); a.removeAttribute("src"); a.load();
      if (soundtrackAudio === a) soundtrackAudio = null;
      musikAnpassen();
    },
  });
  spielen(0);
}
