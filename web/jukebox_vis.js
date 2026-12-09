/* ================================================================ Visualisierungen fuer „♫ DOS-Musik“
   Wie im Cubic Player (DOS, 1994) und bei den Demos der Zeit – vier Ansichten, gerechnet in kleiner
   VGA-Aufloesung und gross gezogen (pixelig wie damals, und leicht genug fuer den Pi):
     balken  – Spektrum-Balken mit fallenden Spitzen (gruen/gelb/rot)
     oszi    – Oszilloskop: Wellenform als leuchtende Linie mit Nachleuchten
     plasma  – Farbwabern der Demoszene, pulsiert mit dem Bass
     feuer   – der VGA-Feuereffekt, schlaegt bei Baessen hoch
   Die Klangdaten kommen ueber Web Audio (AnalyserNode). Internet-Musik reicht der Server durch
   (/api/jukebox/strom), sonst gaebe der Browser die Daten nicht frei. */
"use strict";

const JB_ANSICHTEN = [
  { id: "balken", name: "Spektrum" },
  { id: "oszi", name: "Oszilloskop" },
  { id: "plasma", name: "Plasma" },
  { id: "feuer", name: "Feuer" },
];

const jbVis = {
  ctx: null, analyser: null, ausgang: null, freq: null, welle: null,
  ansicht: (() => { try { return localStorage.getItem("davebox-jb-ansicht") || "balken"; } catch (e) { return "balken"; } })(),
  ziele: new Set(),           // sichtbare Leinwaende
  laeuft: false,
  zuletzt: 0,
  spitzen: [], balken: [],
  feuer: null, t: 0,
};

/** Web Audio einmal an den Player haengen (beim ersten Abspielen, also nach einem Tipp) */
function jbVisVerbinden(audio) {
  try {
    if (!jbVis.ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      jbVis.ctx = new AC();
      const quelle = jbVis.ctx.createMediaElementSource(audio);
      jbVis.analyser = jbVis.ctx.createAnalyser();
      jbVis.analyser.fftSize = 2048;
      jbVis.analyser.smoothingTimeConstant = 0.72;
      jbVis.ausgang = jbVis.ctx.createGain();
      quelle.connect(jbVis.analyser);
      jbVis.analyser.connect(jbVis.ausgang);
      jbVis.ausgang.connect(jbVis.ctx.destination);
      jbVis.freq = new Uint8Array(jbVis.analyser.frequencyBinCount);
      jbVis.welle = new Uint8Array(jbVis.analyser.fftSize);
    }
    if (jbVis.ctx.state === "suspended") jbVis.ctx.resume().catch(() => {});
  } catch (e) { /* ohne Web Audio spielt die Musik trotzdem, nur ohne Bilder */ }
}

function jbVisAnsichtName() { return (JB_ANSICHTEN.find(a => a.id === jbVis.ansicht) || JB_ANSICHTEN[0]).name; }

function jbVisWechseln(schritt = 1) {
  const i = JB_ANSICHTEN.findIndex(a => a.id === jbVis.ansicht);
  jbVis.ansicht = JB_ANSICHTEN[(i + schritt + JB_ANSICHTEN.length) % JB_ANSICHTEN.length].id;
  try { localStorage.setItem("davebox-jb-ansicht", jbVis.ansicht); } catch (e) { }
  jbVis.ziele.forEach(c => c._wechsel && c._wechsel());
}

/** Leinwand anmelden (Fenster oder Vollbild); sie zeichnet, solange sie im Dokument ist */
function jbVisLeinwand(breite, hoehe) {
  const c = document.createElement("canvas");
  c.width = breite; c.height = hoehe;
  c.className = "jb-leinwand";
  jbVis.ziele.add(c);
  if (!jbVis.laeuft) { jbVis.laeuft = true; requestAnimationFrame(jbVisSchleife); }
  return c;
}

function jbVisSchleife(jetzt) {
  for (const c of [...jbVis.ziele]) if (!c.isConnected && c._angemeldet) jbVis.ziele.delete(c); else c._angemeldet = true;
  if (!jbVis.ziele.size) { jbVis.laeuft = false; return; }
  requestAnimationFrame(jbVisSchleife);
  if (jetzt - jbVis.zuletzt < 33) return;          // ~30 Bilder/s reichen und schonen den Pi
  const dt = Math.min(0.1, (jetzt - jbVis.zuletzt) / 1000);
  jbVis.zuletzt = jetzt; jbVis.t += dt;
  const spielt = typeof jukeboxSpielt === "function" && jukeboxSpielt() && jbVis.analyser;
  if (spielt) { jbVis.analyser.getByteFrequencyData(jbVis.freq); jbVis.analyser.getByteTimeDomainData(jbVis.welle); }
  else if (jbVis.freq) { jbVis.freq.fill(0); jbVis.welle.fill(128); }
  for (const c of jbVis.ziele) {
    if (!c.isConnected) continue;
    const g = c.getContext("2d");
    ({ balken: jbBalken, oszi: jbOszi, plasma: jbPlasma, feuer: jbFeuer }[jbVis.ansicht] || jbBalken)(g, c.width, c.height, dt, c);
  }
}

/** Energie im Frequenzbereich (Bruchteile 0..1 des Spektrums) -> 0..1 */
function jbEnergie(von, bis) {
  const f = jbVis.freq;
  if (!f) return 0;
  const a = Math.floor(von * f.length), b = Math.max(a + 1, Math.floor(bis * f.length));
  let s = 0;
  for (let i = a; i < b; i++) s += f[i];
  return s / (b - a) / 255;
}

/* ---- 1. Spektrum-Balken (Cubic Player) ---- */
function jbBalken(g, w, h, dt, c) {
  const n = w >= 300 ? 32 : 24, f = jbVis.freq;
  g.fillStyle = "#000"; g.fillRect(0, 0, w, h);
  const bw = Math.floor(w / n), seg = h >= 150 ? 5 : 4, segs = Math.floor((h - 4) / seg);
  if (jbVis.balken.length !== n) { jbVis.balken = new Array(n).fill(0); jbVis.spitzen = new Array(n).fill(0); }
  for (let i = 0; i < n; i++) {
    let v = 0;
    if (f) {                                          // logarithmisch verteilt: links Bass, rechts Hoehen
      const a = Math.floor(2 * Math.pow(f.length / 4, i / n)), b = Math.max(a + 1, Math.floor(2 * Math.pow(f.length / 4, (i + 1) / n)));
      for (let k = a; k < b; k++) v = Math.max(v, f[k]);
      v = Math.min(1, Math.pow(Math.max(0, (v / 255 - 0.18) / 0.82), 1.35) * (1 + i / n * 0.5));   // Luft nach oben lassen
    }
    jbVis.balken[i] = Math.max(v, jbVis.balken[i] - dt * 2.2);
    if (jbVis.balken[i] >= jbVis.spitzen[i]) jbVis.spitzen[i] = jbVis.balken[i];
    else jbVis.spitzen[i] = Math.max(0, jbVis.spitzen[i] - dt * 0.45);
    const an = Math.round(jbVis.balken[i] * segs), x = i * bw + 1;
    for (let s = 0; s < an; s++) {
      const anteil = s / segs;
      g.fillStyle = anteil > 0.82 ? "#ff3b2f" : anteil > 0.6 ? "#ffd23a" : "#3be04a";
      g.fillRect(x, h - 2 - (s + 1) * seg, bw - 2, seg - 1);
    }
    const sp = Math.round(jbVis.spitzen[i] * segs);
    if (sp > 0) { g.fillStyle = "#fff"; g.fillRect(x, h - 2 - (sp + 1) * seg, bw - 2, 2); }
  }
}

/* ---- 2. Oszilloskop ---- */
function jbOszi(g, w, h) {
  g.fillStyle = "rgba(0,12,4,0.35)"; g.fillRect(0, 0, w, h);      // Nachleuchten der Roehre
  g.strokeStyle = "rgba(40,120,60,0.35)"; g.lineWidth = 1;
  for (let x = 0; x <= w; x += w / 8) { g.beginPath(); g.moveTo(x + 0.5, 0); g.lineTo(x + 0.5, h); g.stroke(); }
  for (let y = 0; y <= h; y += h / 4) { g.beginPath(); g.moveTo(0, y + 0.5); g.lineTo(w, y + 0.5); g.stroke(); }
  const d = jbVis.welle;
  if (!d) return;
  let start = 0;                                      // an einem Nulldurchgang beginnen: das Bild steht still
  for (let i = 1; i < d.length / 2; i++) if (d[i - 1] < 128 && d[i] >= 128) { start = i; break; }
  const schritt = (d.length / 2) / w;
  g.strokeStyle = "#7dff8a"; g.lineWidth = h >= 150 ? 2 : 1.5;
  g.shadowColor = "#3dff5a"; g.shadowBlur = 6;
  g.beginPath();
  for (let x = 0; x < w; x++) {
    const v = d[start + Math.floor(x * schritt)] / 128 - 1;
    const y = h / 2 + v * h * 0.45;
    x ? g.lineTo(x, y) : g.moveTo(x, y);
  }
  g.stroke();
  g.shadowBlur = 0;
}

/* ---- 3. Plasma ---- */
function jbPlasma(g, w, h, dt, c) {
  const pw = Math.ceil(w / 2), ph = Math.ceil(h / 2);
  if (!c._puffer || c._puffer.width !== pw) {
    c._puffer = document.createElement("canvas"); c._puffer.width = pw; c._puffer.height = ph;
    c._bild = c._puffer.getContext("2d").createImageData(pw, ph);
    c._palette = new Uint8Array(256 * 3);
    for (let i = 0; i < 256; i++) {
      const a = i / 256 * Math.PI * 2;
      c._palette[i * 3] = 128 + 127 * Math.sin(a);
      c._palette[i * 3 + 1] = 128 + 127 * Math.sin(a + 2.1);
      c._palette[i * 3 + 2] = 128 + 127 * Math.sin(a + 4.2);
    }
  }
  const bass = jbEnergie(0, 0.04), t = jbVis.t * (1 + bass * 1.5);
  c._schub = (c._schub || 0) + dt * (20 + bass * 160);
  const p = c._bild.data, pal = c._palette, helle = 0.45 + bass * 0.7;
  for (let y = 0; y < ph; y++) {
    const sy = Math.sin(y / 9 + t * 0.9);
    for (let x = 0; x < pw; x++) {
      const v = Math.sin(x / 11 + t) + sy + Math.sin((x + y) / 14 + t * 0.6) + Math.sin(Math.hypot(x - pw / 2, y - ph / 2) / 7 - t * 1.4);
      const idx = ((v * 32 + c._schub) & 255) * 3, o = (y * pw + x) * 4;
      p[o] = Math.min(255, pal[idx] * helle); p[o + 1] = Math.min(255, pal[idx + 1] * helle); p[o + 2] = Math.min(255, pal[idx + 2] * helle); p[o + 3] = 255;
    }
  }
  c._puffer.getContext("2d").putImageData(c._bild, 0, 0);
  g.imageSmoothingEnabled = false;
  g.drawImage(c._puffer, 0, 0, w, h);
}

/* ---- 4. Feuer (VGA-Klassiker) ---- */
function jbFeuer(g, w, h, dt, c) {
  const fw = Math.ceil(w / 2), fh = Math.ceil(h / 2);
  if (!c._feuer || c._feuer.length !== fw * fh) {
    c._feuer = new Uint8Array(fw * fh);
    c._puffer = document.createElement("canvas"); c._puffer.width = fw; c._puffer.height = fh;
    c._bild = c._puffer.getContext("2d").createImageData(fw, fh);
    c._palette = new Uint8Array(256 * 3);
    for (let i = 0; i < 256; i++) {                    // schwarz -> rot -> gelb -> weiss
      c._palette[i * 3] = Math.min(255, i * 3);
      c._palette[i * 3 + 1] = Math.max(0, Math.min(255, (i - 85) * 3));
      c._palette[i * 3 + 2] = Math.max(0, Math.min(255, (i - 170) * 3));
    }
  }
  const f = c._feuer, bass = jbEnergie(0, 0.05), mitte = jbEnergie(0.05, 0.3);
  const glut = 120 + bass * 135;
  for (let x = 0; x < fw; x++) f[(fh - 1) * fw + x] = Math.random() < 0.35 + bass * 0.6 ? glut + Math.random() * (255 - glut) : 0;
  const abkuehlen = (10 - Math.min(6.5, bass * 6 + mitte * 3)) * 100 / fh;   // laute Stellen: hoehere Flammen
  for (let y = 0; y < fh - 1; y++) {
    for (let x = 0; x < fw; x++) {
      const u = (y + 1) * fw, l = x > 0 ? x - 1 : x, r = x < fw - 1 ? x + 1 : x;
      const u2 = Math.min(fh - 1, y + 2) * fw;
      const s = (f[u + l] + f[u + x] + f[u + r] + f[u2 + x]) / 4 - abkuehlen * Math.random();
      f[y * fw + x] = s > 0 ? s : 0;
    }
  }
  const p = c._bild.data, pal = c._palette;
  for (let i = 0; i < f.length; i++) { const k = f[i] * 3, o = i * 4; p[o] = pal[k]; p[o + 1] = pal[k + 1]; p[o + 2] = pal[k + 2]; p[o + 3] = 255; }
  c._puffer.getContext("2d").putImageData(c._bild, 0, 0);
  g.imageSmoothingEnabled = false;
  g.drawImage(c._puffer, 0, 0, w, h);
}

/* ---- Vollbild: Visualisierung ueber den ganzen Schirm, unten Album und Titel ----
   Antippen oder eine Taste schliesst; Pfeil links/rechts wechselt die Ansicht. */
function jbVisVollbild() {
  if ($("#jb-vollbild")) return;
  const o = el(`<div id="jb-vollbild"><div class="jbv-titel kein-tr"></div>
    <div class="jbv-hilfe">Antippen oder Taste: zurück  ·  ◀ ▶ andere Ansicht</div></div>`);
  const c = jbVisLeinwand(320, 200);
  o.prepend(c);
  const titel = $(".jbv-titel", o);
  const stand = () => {
    if (!o.isConnected) return clearInterval(uhr);
    titel.textContent = (typeof jukeboxJetzt === "function" && jukeboxJetzt()) || "♫ DOS-Musik  ·  " + jbVisAnsichtName();
  };
  const uhr = setInterval(stand, 1000); stand();
  const zu = () => { o.remove(); removeEventListener("keydown", taste, true); clearInterval(uhr); };
  const taste = e => {
    if (["Shift", "Control", "Alt", "Meta"].includes(e.key)) return;
    e.preventDefault(); e.stopImmediatePropagation();
    if (e.key === "ArrowRight" || e.key === "ArrowUp") return jbVisWechseln(1);
    if (e.key === "ArrowLeft" || e.key === "ArrowDown") return jbVisWechseln(-1);
    zu();
  };
  c._wechsel = stand;
  $("#buehne").appendChild(o);
  setTimeout(() => { o.addEventListener("pointerdown", e => { e.preventDefault(); zu(); }); addEventListener("keydown", taste, true); }, 300);
}

(function jbVisStil() {
  const st = document.createElement("style");
  st.textContent = `
  .jb-vis { position:relative; height:96px; margin:0 0 8px; background:#000; flex:none; cursor:pointer;
    border:3px solid; border-color:var(--grau-dunkel) var(--grau-hell) var(--grau-hell) var(--grau-dunkel); }
  .jb-leinwand { width:100%; height:100%; display:block; image-rendering:pixelated; }
  .jb-vis-name { position:absolute; left:6px; top:4px; font:13px/1 monospace; color:#7dff8a; opacity:.75; pointer-events:none; }
  .jb-vis .jb-voll { position:absolute; right:4px; top:4px; font-size:15px; padding:2px 8px; min-width:0; }
  #jb-vollbild { position:absolute; inset:0; z-index:3500; background:#000; cursor:pointer; }
  #jb-vollbild .jb-leinwand { position:absolute; inset:0; }
  #jb-vollbild .jbv-titel { position:absolute; left:0; right:0; bottom:46px; text-align:center; font:bold 28px/1.2 monospace;
    color:#ffb52e; text-shadow:2px 2px 0 #000; padding:6px 20px; background:rgba(0,0,0,.55); }
  #jb-vollbild .jbv-hilfe { position:absolute; left:0; right:0; bottom:14px; text-align:center; font:15px monospace; color:#aaa;
    text-shadow:1px 1px 0 #000; opacity:.8; }`;
  document.head.appendChild(st);
})();
