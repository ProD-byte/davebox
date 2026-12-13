/* ================================================================ „♫ DOS-Musik“ – Musik-Player
   Spielemusik aus drei Quellen (Server: jukebox.py, /api/jukebox…):
   - Internet: MS-DOS-Soundtracks von Zophar's Domain und Soundtracks auf Archive.org (gestreamt, nichts gespeichert)
   - Meine Spiele: CD-Audiospuren der CD-Abbilder und Musikdateien in installierten Spielen
   - Eigene Musik: Ordner <Daten>/musik (Unterordner = Alben)
   Spielt weiter, wenn das Fenster zu ist (Lauftext in der Taskleiste); startet ein Spiel, haelt er an.
   Waehrenddessen schweigt die Hintergrundmusik. Visualisierungen (Spektrum, Oszilloskop, Plasma, Feuer,
   auch im Vollbild): web/jukebox_vis.js. */
"use strict";

const jukebox = { audio: null, album: null, nr: -1, quelle: "internet" };

function jukeboxSpielt() { return !!(jukebox.audio && !jukebox.audio.paused); }

/** Fuer den Lauftext: "♫ Album · Titel" oder null */
function jukeboxJetzt() {
  if (!jukeboxSpielt() || !jukebox.album) return null;
  const sp = jukebox.album.spuren[jukebox.nr];
  return `♫ ${jukebox.album.name}` + (sp ? `  ·  ${sp.name}` : "");
}

function jukeboxStil() {
  if ($("#jukebox-stil")) return;
  const st = document.createElement("style");
  st.id = "jukebox-stil";
  st.textContent = `
  .jb { display:flex; gap:14px; height:440px; }
  .jb-links { width:360px; flex:none; display:flex; flex-direction:column; gap:8px; min-height:0; }
  .jb-reiter { display:flex; gap:4px; }
  .jb-reiter .knopf { flex:1; font-size:15px; padding:6px 2px; white-space:nowrap; }
  .jb-reiter .knopf.an { background:var(--petrol); color:#fff; }
  .jb-suche { font-size:18px; padding:6px 10px; }
  .jb-alben { flex:1; overflow:auto; display:flex; flex-direction:column; gap:2px; min-height:0; }
  .jb-alben button { text-align:left; padding:7px 10px; font-size:17px; display:flex; gap:8px; align-items:center; }
  .jb-alben button.an { outline:2px solid #e8a33a; font-weight:bold; }
  .jb-alben img { width:28px; height:28px; object-fit:cover; flex:none; image-rendering:auto; }
  .jb-alben .jb-zahl { margin-left:auto; opacity:.6; font-size:14px; }
  .jb-hinweis { font-size:14px; opacity:.75; }
  .jb-rechts { flex:1; display:flex; flex-direction:column; min-width:0; min-height:0; }
  .jb-kopf { display:flex; gap:14px; align-items:center; margin-bottom:10px; }
  .jb-cover { width:96px; height:96px; flex:none; background:#10160f; display:flex; align-items:center; justify-content:center;
    font-size:46px; color:#ffb52e; border:3px solid; border-color:var(--grau-dunkel) var(--grau-hell) var(--grau-hell) var(--grau-dunkel); }
  .jb-cover img { width:100%; height:100%; object-fit:cover; }
  .jb-name { font-size:22px; font-weight:bold; }
  .jb-unter { opacity:.7; font-size:15px; margin-top:2px; }
  .jb-titel { font-size:17px; margin-top:6px; color:#b25c00; font-weight:bold; min-height:21px; }
  .jb-steuer { display:flex; gap:8px; align-items:center; margin:4px 0 10px; }
  .jb-steuer .knopf { min-width:52px; font-size:18px; }
  .jb-steuer .knopf.an { background:var(--petrol); color:#fff; }
  .jb-leiste { flex:1; accent-color:#e8a33a; }
  .jb-zeit { min-width:96px; text-align:right; font-variant-numeric:tabular-nums; opacity:.8; }
  .jb-spuren { flex:1; overflow:auto; display:flex; flex-direction:column; gap:2px; min-height:0; }
  .jb-spuren button { text-align:left; padding:7px 12px; font-size:17px; }
  .jb-spuren button.an { outline:2px solid #e8a33a; font-weight:bold; }
  .jb-quelle { font-size:13px; opacity:.6; margin-top:6px; }
  .jb .pad-fokus { background:#f08a24 !important; color:#fff !important; outline:none; }
  .jb .jb-leiste.pad-fokus, .jb .jb-vis.pad-fokus { background:none !important; outline:3px solid #f08a24; outline-offset:2px; }
  .jb-pad { display:none; font-size:13px; opacity:.6; margin-top:4px; }
  .jb.pad .jb-pad { display:block; }`;
  document.head.appendChild(st);
}

function jbZeit(sek) {
  if (!isFinite(sek) || sek < 0) return "–:––";
  sek = Math.round(sek);
  return Math.floor(sek / 60) + ":" + String(sek % 60).padStart(2, "0");
}

function jukeboxAudio() {
  if (jukebox.audio) return jukebox.audio;
  const a = jukebox.audio = new Audio();
  a.preload = "auto";
  a.addEventListener("ended", () => jukeboxSpiele(jukebox.nr + 1, true));
  a.addEventListener("error", () => { if (jukebox.album && a.src) setTimeout(() => jukeboxSpiele(jukebox.nr + 1, true), 1500); });
  a.addEventListener("play", () => { if (typeof jbVisVerbinden === "function") jbVisVerbinden(a); });
  ["play", "pause"].forEach(e => a.addEventListener(e, () => { if (typeof musikAnpassen === "function") musikAnpassen(); }));
  // startet ein Spiel, haelt die Musik an
  setInterval(() => { if (zustand.laeuft && !a.paused) a.pause(); }, 1000);
  return a;
}

/** Titel i des aktuellen Albums spielen (weiter = automatisch, am Ende aufhoeren) */
function jukeboxSpiele(i, weiter) {
  const al = jukebox.album;
  if (!al || !al.spuren.length) return;
  if (i >= al.spuren.length) { if (weiter) { jukebox.nr = -1; jukeboxAudio().pause(); jukeboxAnzeigen(); return; } i = 0; }
  if (i < 0) i = 0;
  jukebox.nr = i;
  const a = jukeboxAudio();
  a.volume = Math.min(1, 0.8 * (typeof musikFaktor === "function" ? Math.min(1.25, musikFaktor()) : 1));
  a.src = al.spuren[i].url;
  if (typeof jbVisVerbinden === "function") jbVisVerbinden(a);     // noch im Tipp: Web Audio darf starten
  a.play().catch(() => { /* Browser will erst eine Eingabe – der Knopf startet dann */ });
  jukeboxAnzeigen();
}

let jukeboxAnzeigen = () => {};

/* Gleiche Tasten wie am Miyoo (auch im Vollbild): Start ▶/⏸, LT/RT Titel zurück/vor */
function jukeboxPlayPause() {
  const a = jukeboxAudio();
  if (!jukebox.album || jukebox.nr < 0) { const g = jukebox.gezeigt; if (g) { jukebox.album = g; jukeboxSpiele(0); } return; }
  if (a.paused) a.play().catch(() => {}); else a.pause();
}
function jukeboxZurueck() {
  const a = jukeboxAudio();
  if (jukebox.nr < 0) return;
  if (a.currentTime > 3 || jukebox.nr <= 0) a.currentTime = 0; else jukeboxSpiele(jukebox.nr - 1);
}
function jukeboxVor() { if (jukebox.nr >= 0) jukeboxSpiele(jukebox.nr + 1, true); }

async function jukeboxFenster() {
  jukeboxStil();
  const d = el(`<div class="jb">
    <div class="jb-links">
      <div class="jb-reiter">
        <button class="knopf" data-q="internet" title="MS-DOS-Soundtracks von Zophar's Domain">🌐 Zophar</button>
        <button class="knopf" data-q="archiv" title="Soundtracks auf Archive.org">🏛 Archive</button>
        <button class="knopf" data-q="spiele" title="Musik deiner Spiele (CD-Spuren und Musikdateien)">💾 Spiele</button>
        <button class="knopf" data-q="eigen" title="Eigene Musik (Ordner Daten/musik)">📁 Eigene</button>
      </div>
      <input class="jb-suche" type="search" placeholder="Suchen …">
      <div class="jb-alben"></div>
      <div class="jb-hinweis"></div>
    </div>
    <div class="jb-rechts">
      <div class="jb-kopf"><div class="jb-cover">♫</div>
        <div style="flex:1;min-width:0"><div class="jb-name kein-tr">DOS-Musik</div><div class="jb-unter kein-tr">Links ein Album wählen</div>
          <div class="jb-titel kein-tr"></div></div></div>
      <div class="jb-steuer">
        <button class="knopf" data-k="zurueck" aria-label="Vorheriger Titel">⏮</button>
        <button class="knopf haupt" data-k="spielen" aria-label="Abspielen">▶</button>
        <button class="knopf" data-k="vor" aria-label="Nächster Titel">⏭</button>
        <input class="jb-leiste" type="range" min="0" max="1000" value="0">
        <span class="jb-zeit">0:00 / –:––</span>
      </div>
      <div class="jb-vis" title="Antippen: Vollbild"><button class="knopf jb-wahl" title="Visualisierung wählen">☰ <span class="kein-tr"></span> ▾</button>
        <button class="knopf jb-voll" title="Vollbild">⛶</button></div>
      <div class="jb-spuren"></div>
      <div class="jb-quelle kein-tr"></div>
      <div class="jb-pad">A wählen · Start ▶/⏸ · LB/RB Quelle · LT/RT Titel · X Suche · Y Ansicht · Select Vollbild · B zu</div>
    </div></div>`);
  const alben = $(".jb-alben", d), spurenEl = $(".jb-spuren", d), suche = $(".jb-suche", d), hinweis = $(".jb-hinweis", d);
  let liste = [], ziehen = false, gezeigt = null;     // gezeigt = Album rechts (kann ein anderes sein als das laufende)

  async function quelleWaehlen(q) {
    jukebox.quelle = q;
    $$(".jb-reiter .knopf", d).forEach(b => b.classList.toggle("an", b.dataset.q === q));
    alben.innerHTML = '<p class="pk-laden">Lade …</p>'; hinweis.textContent = "";
    try {
      const r = await api("/api/jukebox?quelle=" + q + (q === "archiv" && suche.value.trim() ? "&suche=" + encodeURIComponent(suche.value.trim()) : ""));
      if (jukebox.quelle !== q) return;
      liste = r.alben || [];
      hinweis.textContent = {
        internet: `${liste.length} MS-DOS-Soundtracks von Zophar's Domain – braucht Internet.`,
        archiv: suche.value.trim() ? `${liste.length} Treffer auf Archive.org.` :
          "Soundtracks auf Archive.org – oben suchen (z. B. „Monkey Island“). Braucht Internet.",
        spiele: liste.length ? "CD-Musik und Musikdateien deiner Spiele." : "Keins deiner Spiele hat Musik als CD-Spur oder Musikdatei.",
        eigen: liste.length ? `Eigene Musik aus ${r.ordner || "Daten/musik"}.` :
          `Noch leer – MP3/OGG/FLAC-Dateien in den Ordner „${r.ordner || "Daten/musik"}“ legen (Unterordner = Alben).`,
      }[q];
    } catch (e) { liste = []; hinweis.textContent = e.message; }
    zeichneAlben();
  }

  function zeichneAlben() {
    const s = jukebox.quelle === "archiv" ? "" : suche.value.trim().toLowerCase();   // Archive sucht der Server
    alben.innerHTML = "";
    liste.filter(a => !s || a.name.toLowerCase().includes(s)).forEach(a => {
      const b = el(`<button class="knopf"><span class="kein-tr"></span></button>`);
      if (a.icon) { const img = new Image(); img.src = a.icon; img.alt = ""; b.prepend(img); }
      $("span", b).textContent = a.name;
      if (a.anzahl) b.insertAdjacentHTML("beforeend", `<span class="jb-zahl">${a.anzahl}</span>`);
      b.classList.toggle("an", !!(gezeigt && gezeigt._q === jukebox.quelle && gezeigt._id === a.id));
      b.onclick = () => { klang.klick(); albumZeigen(jukebox.quelle, a.id, true); };
      alben.appendChild(b);
    });
  }

  async function albumZeigen(q, id, starten) {
    spurenEl.innerHTML = '<p class="pk-laden">Lade die Titel …</p>';
    let al;
    try { al = await api(`/api/jukebox/album?quelle=${q}&id=${encodeURIComponent(id)}`); }
    catch (e) { spurenEl.innerHTML = '<p class="pk-leer"></p>'; $(".pk-leer", spurenEl).textContent = e.message; return; }
    if (!d.isConnected) return;
    al._q = q; al._id = id;
    gezeigt = jukebox.gezeigt = al;
    if (starten) { jukebox.album = al; jukeboxSpiele(0); }
    zeichneAlben(); zeichneAlbum();
  }

  function zeichneAlbum() {
    const al = gezeigt;
    if (!al) return;
    $(".jb-name", d).textContent = al.name;
    $(".jb-unter", d).textContent = al.unter || "";
    const c = $(".jb-cover", d); c.textContent = "♫";
    if (al.bild) { c.textContent = ""; const img = new Image(); img.src = al.bild; img.alt = ""; img.onerror = () => { c.textContent = "♫"; }; c.appendChild(img); }
    $(".jb-quelle", d).textContent = al.quelle ? "Quelle: " + al.quelle : "";
    spurenEl.innerHTML = "";
    al.spuren.forEach((sp, i) => {
      const b = el(`<button class="knopf kein-tr"></button>`);
      b.textContent = `${i + 1}.  ${sp.name}`;
      b.onclick = () => { klang.klick(); jukebox.album = al; jukeboxSpiele(i); };
      spurenEl.appendChild(b);
    });
    if (!al.spuren.length) spurenEl.innerHTML = '<p class="pk-leer">In diesem Album sind keine Titel.</p>';
    jukeboxAnzeigen();
    fokusZeigen();
  }

  jukeboxAnzeigen = () => {
    if (!d.isConnected) return;
    const a = jukebox.audio, laeuftHier = gezeigt && jukebox.album === gezeigt;
    $('[data-k="spielen"]', d).textContent = a && !a.paused ? "⏸" : "▶";
    const sp = jukebox.album && jukebox.album.spuren[jukebox.nr];
    $(".jb-titel", d).textContent = sp ? (a && !a.paused ? "▶ " : "⏸ ") + sp.name + (laeuftHier ? "" : "  –  " + jukebox.album.name) : "";
    [...spurenEl.children].forEach((b, j) => b.classList && b.classList.toggle("an", laeuftHier && j === jukebox.nr));
    if (a) {
      $(".jb-zeit", d).textContent = `${jbZeit(a.currentTime || 0)} / ${jbZeit(a.duration)}`;
      if (!ziehen && isFinite(a.duration) && a.duration) $(".jb-leiste", d).value = Math.round(1000 * a.currentTime / a.duration);
    }
  };
  const a = jukeboxAudio();
  const vis = $(".jb-vis", d);
  if (typeof jbVisLeinwand === "function") {
    const c = jbVisLeinwand(320, 90);
    c._wechsel = () => { $(".jb-wahl span", d).textContent = jbVisAnsichtName(); };
    c._wechsel();
    vis.prepend(c);
    $(".jb-wahl", vis).onclick = e => { e.stopPropagation(); klang.klick(); jbVisListe(vis); };
    vis.onclick = e => { if (e.target.closest(".jb-auswahl")) return; klang.klick(); jbVisVollbild(); };
  } else vis.remove();
  const tick = () => jukeboxAnzeigen();
  a.addEventListener("timeupdate", tick); a.addEventListener("play", tick); a.addEventListener("pause", tick);

  $('[data-k="spielen"]', d).onclick = () => jukeboxPlayPause();
  $('[data-k="zurueck"]', d).onclick = () => jukeboxZurueck();
  $('[data-k="vor"]', d).onclick = () => jukeboxSpiele(jukebox.nr + 1);
  const leiste = $(".jb-leiste", d);
  leiste.addEventListener("input", () => { ziehen = true; });
  leiste.addEventListener("change", () => { ziehen = false; if (isFinite(a.duration) && a.duration) a.currentTime = a.duration * leiste.value / 1000; });
  $$(".jb-reiter .knopf", d).forEach(b => b.onclick = () => { klang.klick(); suche.value = ""; quelleWaehlen(b.dataset.q); });
  let sucheTimer;
  suche.addEventListener("input", () => {
    if (jukebox.quelle !== "archiv") return zeichneAlben();
    clearTimeout(sucheTimer); sucheTimer = setTimeout(() => quelleWaehlen("archiv"), 600);
  });

  /* Gamepad und Tastatur wie am Miyoo: Bereiche Quellen · Alben · Steuerung · Visualisierung · Titel */
  const fk = { bereich: "alben", i: 0, steuer: 1 };
  const knoepfe = () => ({
    reiter: $$(".jb-reiter .knopf", d), alben: $$("button", alben), spuren: $$("button", spurenEl),
    steuer: [$('[data-k="zurueck"]', d), $('[data-k="spielen"]', d), $('[data-k="vor"]', d), $(".jb-leiste", d)],
  });
  function fokusZeigen() {
    $$(".pad-fokus", d).forEach(x => x.classList.remove("pad-fokus"));
    if (!d.classList.contains("pad")) return;
    const k = knoepfe();
    let z = null;
    if (fk.bereich === "reiter") z = k.reiter.find(b => b.dataset.q === jukebox.quelle);
    else if (fk.bereich === "alben") { fk.i = Math.max(0, Math.min(k.alben.length - 1, fk.i)); z = k.alben[fk.i]; }
    else if (fk.bereich === "spuren") { fk.i = Math.max(0, Math.min(k.spuren.length - 1, fk.i)); z = k.spuren[fk.i]; }
    else if (fk.bereich === "steuer") z = k.steuer[fk.steuer];
    else if (fk.bereich === "vis") z = vis.isConnected ? vis : null;
    if (z) { z.classList.add("pad-fokus"); z.scrollIntoView({ block: "nearest" }); }
  }
  function bereich(b, i = 0) { fk.bereich = b; fk.i = i; }
  function quelleSchritt(dx) {
    const qs = ["internet", "archiv", "spiele", "eigen"];
    suche.value = "";
    quelleWaehlen(qs[(qs.indexOf(jukebox.quelle) + dx + 4) % 4]).then(() => { bereich(alben.children.length ? "alben" : "reiter"); fokusZeigen(); });
  }
  function taste(k) {
    if ($(".jb-auswahl", vis)) {                       // Ansichtsliste offen: wie im Vollbild
      const l = $(".jb-auswahl", vis), ks = $$(".knopf", l), i = ks.indexOf(document.activeElement);
      if (k === "runter" || k === "rechts") ks[(i + 1) % ks.length].focus();
      else if (k === "hoch" || k === "links") ks[(i - 1 + ks.length) % ks.length].focus();
      else if (k === "a") document.activeElement.click();
      else l.remove();
      return true;
    }
    d.classList.add("pad");
    const kn = knoepfe();
    if (k === "b") return false;                       // Fenster zu (Musik spielt weiter)
    if (k === "start") { jukeboxPlayPause(); return true; }
    if (k === "lb" || k === "rb") { quelleSchritt(k === "rb" ? 1 : -1); return true; }
    if (k === "lt") { jukeboxZurueck(); return true; }
    if (k === "rt") { jukeboxVor(); return true; }
    if (k === "y") { if (vis.isConnected) jbVisListe(vis); return true; }
    if (k === "select") { if (typeof jbVisVollbild === "function") jbVisVollbild(); return true; }
    if (k === "x") { suche.focus(); if (typeof tastatur !== "undefined") tastatur.fuerVorne(); return true; }
    const B = fk.bereich;
    if (B === "reiter") {
      if (k === "links" || k === "rechts") { quelleSchritt(k === "rechts" ? 1 : -1); return true; }
      if (k === "runter" && kn.alben.length) bereich("alben");
    } else if (B === "alben") {
      if (k === "hoch") { if (fk.i > 0) fk.i--; else bereich("reiter"); }
      else if (k === "runter") fk.i++;
      else if (k === "rechts") bereich(kn.spuren.length ? "spuren" : "steuer");
      else if (k === "a" && kn.alben[fk.i]) { kn.alben[fk.i].click(); bereich("spuren"); }
    } else if (B === "steuer") {
      if (k === "links") { if (fk.steuer === 3) a.currentTime = Math.max(0, a.currentTime - 10); else if (fk.steuer > 0) fk.steuer--; else bereich("alben"); }
      else if (k === "rechts") { if (fk.steuer === 3) { if (isFinite(a.duration)) a.currentTime = Math.min(a.duration - 0.5, a.currentTime + 10); } else fk.steuer++; }
      else if (k === "runter") bereich(vis.isConnected ? "vis" : "spuren");
      else if (k === "hoch") bereich("reiter");
      else if (k === "a" && fk.steuer < 3) kn.steuer[fk.steuer].click();
    } else if (B === "vis") {
      if (k === "hoch") bereich("steuer");
      else if (k === "runter" && kn.spuren.length) bereich("spuren");
      else if (k === "links" || k === "rechts") jbVisWechseln(k === "rechts" ? 1 : -1);
      else if (k === "a") jbVisVollbild();
    } else if (B === "spuren") {
      if (k === "hoch") { if (fk.i > 0) fk.i--; else bereich(vis.isConnected ? "vis" : "steuer"); }
      else if (k === "runter") fk.i++;
      else if (k === "links") bereich(kn.alben.length ? "alben" : "reiter");
      else if (k === "a" && kn.spuren[fk.i]) kn.spuren[fk.i].click();
    }
    klang.wahl();
    fokusZeigen();
    return true;
  }
  d.addEventListener("pointerdown", () => { d.classList.remove("pad"); fokusZeigen(); });

  fenster({
    titel: "♫ DOS-Musik", inhalt: d, breite: 1100, id: "jukebox",
    knoepfe: [
      { text: "⏹ Stopp", aktion: () => { a.pause(); jukebox.nr = -1; jukeboxAnzeigen(); return false; } },
      { text: "Schließen", haupt: true }],
    beimSchliessen: () => { a.removeEventListener("timeupdate", tick); a.removeEventListener("play", tick); a.removeEventListener("pause", tick); },
  });
  const f = d.closest(".fenster");
  if (f) f._taste = taste;
  if (jukebox.album) {
    gezeigt = jukebox.gezeigt = jukebox.album; jukebox.quelle = jukebox.album._q || jukebox.quelle; zeichneAlbum();
    if (jukebox.nr >= 0) bereich("spuren", jukebox.nr);
  }
  quelleWaehlen(jukebox.quelle);
}

MENUE_AKTIONEN.musik = () => jukeboxFenster();
