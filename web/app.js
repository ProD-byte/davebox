/* Dave Box – Oberflaeche */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const PRO_SEITE = 8;

const zustand = {
  spiele: [],
  filter: "Alle",
  seite: 0,
  gewaehlt: 0,          // Index auf der aktuellen Seite
  laeuft: null,
  downloads: [],        // Downloads im Hintergrund (Kacheln mit Vorschaubild)
  usb: [],
  lautstaerke: 50,
  attrappe: false,
};

/* ================================================================ API */

async function api(pfad, daten) {
  const opt = daten === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(daten),
  };
  const r = await fetch(pfad, opt);
  const j = await r.json();
  if (!r.ok || j.fehler) throw new Error(j.fehler || "Fehler " + r.status);
  return j;
}

/* ================================================================ Klang */

const klang = (() => {
  /* Weiche Chiptune-Klaenge mit etwas Hall – alles selbst erzeugt, keine Tondateien. */
  let ctx = null, haupt = null, hall = null, geraeusche = null, schritt = 0;
  // Regler "Geraeusche" (CD-Laufwerk, Klicks) wie am Miyoo: 50 % = normal, unabhaengig von der Musik
  const geraeuschFaktor = () => { const v = (zustand.einstellungen || {}).lautstaerke_effekte; return (typeof v === "number" ? v : 50) / 50; };
  const PENTA = [523.25, 587.33, 659.25, 783.99, 880, 1046.5, 1174.66, 1318.5];   // C-Dur-Pentatonik

  function aufbauen() {
    ctx = new AudioContext();
    // sanfter Begrenzer + etwas Waerme: alles klingt runder und nie zu laut
    const komp = ctx.createDynamicsCompressor();
    komp.threshold.value = -20; komp.knee.value = 12; komp.ratio.value = 3; komp.attack.value = 0.004; komp.release.value = 0.2;
    const waerme = ctx.createBiquadFilter(); waerme.type = "lowpass"; waerme.frequency.value = 9000; waerme.Q.value = 0.5;
    haupt = ctx.createGain(); haupt.gain.value = 0.6; haupt.connect(waerme).connect(komp).connect(ctx.destination);
    geraeusche = ctx.createGain(); geraeusche.gain.value = geraeuschFaktor(); geraeusche.connect(haupt);
    // kleiner Raumhall aus erzeugtem Rauschen
    const laenge = ctx.sampleRate * 1.6, ir = ctx.createBuffer(2, laenge, ctx.sampleRate);
    for (let k = 0; k < 2; k++) {
      const d = ir.getChannelData(k);
      for (let i = 0; i < laenge; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / laenge, 3.2);
    }
    const conv = ctx.createConvolver(); conv.buffer = ir;
    hall = ctx.createGain(); hall.gain.value = 0.22;
    hall.connect(conv).connect(geraeusche);
  }

  function ton(freq, start, dauer, { typ = "triangle", laut = 0.12, angriff = 0.006, nach = 0, filter = 0, hallAnteil = 1, pan = 0 } = {}) {
    if (!ctx || zustand.stumm) return;
    const t = ctx.currentTime + start;
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.type = typ; o.frequency.setValueAtTime(freq, t);
    if (nach) o.frequency.exponentialRampToValueAtTime(nach, t + dauer);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.linearRampToValueAtTime(laut, t + angriff);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dauer);
    let kette = o;
    if (filter) { const f = ctx.createBiquadFilter(); f.type = "lowpass"; f.frequency.value = filter; o.connect(f); kette = f; }
    kette.connect(g);
    if (pan && ctx.createStereoPanner) { const p = ctx.createStereoPanner(); p.pan.value = pan; g.connect(p).connect(geraeusche); }
    else g.connect(geraeusche);
    if (hallAnteil) { const h = ctx.createGain(); h.gain.value = hallAnteil; g.connect(h).connect(hall); }
    o.start(t); o.stop(t + dauer + 0.05);
  }
  // Glocke: Grundton + unharmonischer Oberton -> klingt wie ein kleines Glockenspiel
  function glocke(freq, start, dauer = 0.5, laut = 0.09) {
    ton(freq, start, dauer, { typ: "sine", laut });
    ton(freq * 2.76, start, dauer * 0.45, { typ: "sine", laut: laut * 0.35 });
    ton(freq * 5.4, start, dauer * 0.2, { typ: "sine", laut: laut * 0.12 });
  }
  // Marimba: weicher Holzton (Grundton + Oktave, schnell verklingend)
  function marimba(freq, start, laut = 0.06, pan = 0) {
    ton(freq, start, 0.22, { typ: "sine", laut, angriff: 0.003, hallAnteil: 0.4, pan });
    ton(freq * 4, start, 0.05, { typ: "sine", laut: laut * 0.25, angriff: 0.002, hallAnteil: 0, pan });
  }
  function rauschen(start, dauer, von, bis, laut = 0.06) {
    if (!ctx || zustand.stumm) return;
    const t = ctx.currentTime + start;
    const buf = ctx.createBuffer(1, Math.ceil(ctx.sampleRate * dauer), ctx.sampleRate), d = buf.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    const q = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain();
    q.buffer = buf; f.type = "bandpass"; f.Q.value = 1.4;
    f.frequency.setValueAtTime(von, t); f.frequency.exponentialRampToValueAtTime(bis, t + dauer);
    g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(laut, t + dauer * 0.3);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dauer);
    q.connect(f).connect(g).connect(geraeusche); q.start(t);
  }

  return {
    wecken() { if (!ctx) try { aufbauen(); } catch (e) { /* kein Ton */ } else if (ctx.state === "suspended") ctx.resume(); },
    kontext() { return ctx; },
    ziel() { return haupt; },
    geraeuschZiel() { return geraeusche || haupt; },
    geraeuscheRegeln() { if (geraeusche) geraeusche.gain.value = geraeuschFaktor(); },
    // holziges "Tock" statt Piepser
    klick() { ton(1250, 0, 0.045, { typ: "sine", laut: 0.09, nach: 820, angriff: 0.002, hallAnteil: 0.25 });
              rauschen(0, 0.025, 3500, 2000, 0.035); },
    // Auswahl: Marimba in der Pentatonik, leicht links/rechts verteilt
    wahl() { const i = schritt++ % 5; marimba(PENTA[i + 1] / 2, 0, 0.065, (i - 2) * 0.12); },
    // ganz leise beim Darueberfahren
    hover() { ton(2093, 0, 0.03, { typ: "sine", laut: 0.018, hallAnteil: 0.2 }); },
    auf() { glocke(784, 0, 0.3, 0.032); glocke(1175, 0.05, 0.35, 0.028); },
    zu() { glocke(1046.5, 0, 0.22, 0.028); glocke(698.5, 0.05, 0.25, 0.025); },
    // dezent: nur ein leiser Hauch und zwei weiche Holztoene
    menueAuf() { rauschen(0, 0.12, 800, 2400, 0.01); marimba(523.25, 0.01, 0.026, -0.1); marimba(783.99, 0.06, 0.022, 0.1); },
    menueZu() { rauschen(0, 0.1, 2200, 700, 0.008); marimba(659.25, 0, 0.02, 0.1); },
    seite(richtung = 1) { rauschen(0, 0.2, richtung > 0 ? 500 : 2600, richtung > 0 ? 2600 : 500, 0.045); ton(richtung > 0 ? 880 : 659.25, 0.08, 0.1, { laut: 0.05 }); },
    start() {
      [[523.25, 0], [659.25, 0.09], [783.99, 0.18], [1046.5, 0.27]].forEach(([f, t]) => ton(f, t, 0.22, { typ: "square", laut: 0.045, filter: 2600 }));
      ton(130.8, 0, 0.5, { typ: "triangle", laut: 0.12, hallAnteil: 0.3 }); glocke(1568, 0.36, 0.9, 0.08);
    },
    erfolg() {
      [1046.5, 1318.5, 1568, 2093, 2637].forEach((f, i) => glocke(f, i * 0.07, 0.7, 0.06));
      ton(261.6, 0, 0.6, { laut: 0.08 }); ton(392, 0.14, 0.6, { laut: 0.06 });
    },
    fehler() { ton(659.25, 0, 0.16, { laut: 0.1, filter: 1800 }); ton(523.25, 0.15, 0.3, { laut: 0.1, filter: 1400, nach: 493.9 }); },
    usb() { glocke(1174.66, 0, 0.4, 0.08); glocke(1760, 0.09, 0.6, 0.08); },
    schalter(an) { ton(an ? 880 : 587.33, 0, 0.06, { typ: "square", laut: 0.04, filter: 2000 }); ton(an ? 1318.5 : 440, 0.05, 0.08, { typ: "square", laut: 0.04, filter: 2000 }); },
    hallo() {
      // kleine Erkennungsmelodie der Dave Box
      const m = [[392, 0], [523.25, 0.14], [659.25, 0.28], [783.99, 0.42], [659.25, 0.62], [1046.5, 0.76]];
      m.forEach(([f, t], i) => ton(f, t, i === m.length - 1 ? 0.7 : 0.18, { typ: "square", laut: 0.04, filter: 2400 }));
      [[130.8, 0], [196, 0.42], [261.6, 0.76]].forEach(([f, t]) => ton(f, t, 0.4, { laut: 0.11, hallAnteil: 0.3 }));
      glocke(2093, 0.8, 1.2, 0.07);
    },
  };
})();

/* ================================================================ Pixelgrafik */

const FARBEN = {
  k: "#1b1a17", w: "#ffffff", g: "#bdb6a6", d: "#6f6a5e", y: "#ffd23f", o: "#ff8a1f",
  r: "#e2462b", b: "#2f6fb5", c: "#7fd3ef", n: "#3aa055", s: "#e8e4da", p: "#14506a",
};

function sprite(zeilen) {
  const h = zeilen.length, br = zeilen[0].length;
  const c = document.createElement("canvas"); c.width = br; c.height = h;
  const x = c.getContext("2d");
  zeilen.forEach((z, y) => [...z].forEach((ch, i) => {
    if (FARBEN[ch]) { x.fillStyle = FARBEN[ch]; x.fillRect(i, y, 1, 1); }
  }));
  return c.toDataURL();
}

const SYMBOLE = {
  usb: sprite([
    "................", "......kkkk......", "......kwwk......", "......kkkk......",
    ".....kkkkkk.....", ".....kggggk.....", ".....kgddgk.....", ".....kggggk.....",
    ".....kbbbbk.....", ".....kbccbk.....", ".....kbyybk.....", ".....kbbbbk.....",
    ".....kbbbbk.....", ".....kbbbbk.....", "......kkkk......", "................"]),
  ton: sprite([
    "................", "................", ".......k........", "......kk...k....",
    ".....kgk....k...", ".kkkkggk..k..k..", ".kwwkggk...k.k..", ".kwwkggk...k.k..",
    ".kwwkggk...k.k..", ".kwwkggk...k.k..", ".kkkkggk..k..k..", ".....kgk....k...",
    "......kk...k....", ".......k........", "................", "................"]),
  // helle Fassung fuer die dunkle Taskleiste
  ton_leiste: sprite([
    "................", "................", "......s.........", ".....ss....y....",
    "....sss..y..y...", ".ssssss...y..y..", ".ssssss.y..y..y.", ".ssssss.y..y..y.",
    ".ssssss.y..y..y.", ".ssssss...y..y..", "....sss..y..y...", ".....ss....y....",
    "......s.........", "................", "................", "................"]),
  stumm_leiste: sprite([
    "................", "................", "......s.........", ".....ss.........",
    "....sss.........", ".ssssss..r...r..", ".ssssss...r.r...", ".ssssss....r....",
    ".ssssss...r.r...", ".ssssss..r...r..", "....sss.........", ".....ss.........",
    "......s.........", "................", "................", "................"]),
  stumm: sprite([
    "................", "................", ".......k........", "......kk........",
    ".....kgk........", ".kkkkggk.r...r..", ".kwwkggk..r.r...", ".kwwkggk...r....",
    ".kwwkggk..r.r...", ".kwwkggk.r...r..", ".kkkkggk........", ".....kgk........",
    "......kk........", ".......k........", "................", "................"]),
  info: sprite([
    "................", ".....kkkkkk.....", "...kkbbbbbbkk...", "..kbbbbwwbbbbk..",
    "..kbbbbwwbbbbk..", ".kbbbbbbbbbbbbk.", ".kbbbbwwwbbbbbk.", ".kbbbbbwwbbbbbk.",
    ".kbbbbbwwbbbbbk.", ".kbbbbbwwbbbbbk.", "..kbbbbwwbbbbk..", "..kbbbwwwwbbbk..",
    "...kkbbbbbbkk...", ".....kkkkkk.....", "................", "................"]),
  aus: sprite([
    "................", ".......kk.......", "...kk..kk..kk...", "..krk..kk..krk..",
    ".krrk..kk..krrk.", ".krk...kk...krk.", "krk....kk....krk", "krk....kk....krk",
    "krk..........krk", "krk..........krk", ".krk........krk.", ".krrk......krrk.",
    "..krrkkkkkkrrk..", "...kkrrrrrrkk...", ".....kkkkkk.....", "................"]),
  update: sprite([
    "................", ".......kk.......", "......knnk......", "......knnk......",
    "......knnk......", "...kkkknnkkkk...", "...knnnnnnnnk...", "....knnnnnnk....",
    ".....knnnnk.....", "......knnk......", ".kk....kk....kk.", ".kwk........kwk.",
    ".kwkkkkkkkkkkwk.", ".kwwwwwwwwwwwwk.", ".kkkkkkkkkkkkkk.", "................"]),
  neu: sprite([
    "................", ".....kkkkk..k...", "...kknnnnnkknk..", "..knnkkkkknnnk..",
    ".knnk....knnnk..", ".knk....knnnnk..", "knk.....kkkkkk..", "knk.............",
    "knk.............", "knk.........knk.", ".knk.......knk..", ".knnk.....knnk..",
    "..knnkkkkknnk...", "...kknnnnnkk....", ".....kkkkk......", "................"]),
  spiele: sprite([
    "................", "................", ".......kk.......", "......krrk......",
    "......krrk......", ".......kk.......", ".......kk.......", ".......kk.......",
    "..kkkkkkkkkkkk..", ".kggggggggggggk.", ".kgrgggggggyggk.", ".kgggggggggggk..",
    ".kddddddddddddk.", "..kkkkkkkkkkkk..", "................", "................"]),
  ordner: sprite([
    "................", "................", ".kkkkk..........", "kyyyyyk.........",
    "kyyyyyykkkkkkkk.", "kyyyyyyyyyyyyyk.", "koooooooooooooook".slice(0, 16), "kyyyyyyyyyyyyyk.",
    "kyyyyyyyyyyyyyk.", "kyyyyyyyyyyyyyk.", "kyyyyyyyyyyyyyk.", "kyyyyyyyyyyyyyk.",
    "kyyyyyyyyyyyyyk.", ".kkkkkkkkkkkkk..", "................", "................"]),
  programm: sprite([
    "................", "................", "kkkkkkkkkkkkkkk.", "kbbbbbbbbbbbwrk.",
    "kkkkkkkkkkkkkkk.", "kwwwwwwwwwwwwwk.", "kwkkwwwwwwwwwwk.", "kwkwwkkkwwwwwwk.",
    "kwkkwwwwwwwwwwk.", "kwwwwwwwwwwwwwk.", "kwwwwwkkkkkwwwk.", "kwwwwwwwwwwwwwk.",
    "kkkkkkkkkkkkkkk.", "................", "................", "................"]),
  datei: sprite([
    "................", "..kkkkkkkk......", "..kwwwwwwkk.....", "..kwwwwwwkwk....",
    "..kwwwwwwkkkk...", "..kwwwwwwwwwk...", "..kwkkkkkkwwk...", "..kwwwwwwwwwk...",
    "..kwkkkkkkkwk...", "..kwwwwwwwwwk...", "..kwkkkkkwwwk...", "..kwwwwwwwwwk...",
    "..kkkkkkkkkkk...", "................", "................", "................"]),
  netz: sprite([
    "................", "..kkkkkkkkkkkk..", "..kccccccccccck.".slice(0, 16), "..kcbbbbbbbbck..",
    "..kcbbbbbbbbck..", "..kcbbbbbbbbck..", "..kccccccccccck.".slice(0, 16), "..kkkkkkkkkkkk..",
    ".......kk.......", ".......kk.......", "..kkkkkkkkkkkk..", "..k..........k..",
    "kkkk........kkkk", "kggk........kggk", "kkkk........kkkk", "................"]),
  archiv: sprite([
    "................", "..kkkkkkkkkkkk..", "..kyyyyyyyyyyk..", "..kyyyyyyyyyyk..",
    "..kkkkkkkkkkkk..", "..koooookooook..", "..koooowkooook..", "..kooookwooook..",
    "..koooowkooook..", "..kooookwooook..", "..koooowkooook..", "..kooookkooook..",
    "..kooookkooook..", "..kkkkkkkkkkkk..", "................", "................"]),
  cd: sprite([
    "................", ".....kkkkkk.....", "...kkssssssk....".slice(0, 16), "..ksscccsssssk..",
    "..kscccssssssk..", ".ksccsssssssssk.", ".ksssssskksssk..".slice(0, 16), ".ksssssk..ksssk.",
    ".ksssssk..ksssk.", ".kssssssskksssk.", ".kssssssssssrrk.", "..kssssssssrrk..",
    "..ksssssssrrsk..", "...kkssssssk....", ".....kkkkkk.....", "................"]),
  diskette: sprite([
    "................", ".kkkkkkkkkkkkk..", ".kbbkgggggkbbbk.", ".kbbkgkkgkbbbbk.",
    ".kbbkgkkgkbbbbk.", ".kbbkgggggkbbbk.", ".kbbbbbbbbbbbbk.", ".kbwwwwwwwwwwbk.",
    ".kbwkkkkkkkkwbk.", ".kbwwwwwwwwwwbk.", ".kbwkkkkkkwwwbk.", ".kbwwwwwwwwwwbk.",
    ".kbwwwwwwwwwwbk.", ".kkkkkkkkkkkkkk.", "................", "................"]),
  welt: sprite([
    "................", ".....kkkkkk.....", "...kkbbnnbbkk...", "..kbbbnnnnbbbk..",
    ".kbbbbnnnbbbbbk.", ".kbnnbbnbbbbbbk.", "kbnnnnbbbbnnbbbk".slice(0, 16), "kbnnnnnbbbnnnbk.",
    "kbbnnnbbbbnnnbk.", "kbbbnnbbbbbnbbk.", ".kbbbnbbbbbbbbk.", ".kbbbbbbbnnbbbk.",
    "..kbbbbbbnnbbk..", "...kkbbbbbbkk...", ".....kkkkkk.....", "................"]),
  plus: sprite([
    "................", "................", "......kkkk......", "......kyyk......",
    "......kyyk......", "......kyyk......", "..kkkkkyykkkkk..", "..kyyyyyyyyyyk..",
    "..kyyyyyyyyyyk..", "..kkkkkyykkkkk..", "......kyyk......", "......kyyk......",
    "......kyyk......", "......kkkk......", "................", "................"]),
  hoch: sprite([
    "................", "................", ".......kk.......", "......kyyk......",
    ".....kyyyyk.....", "....kyyyyyyk....", "...kkkyyyykkk...", ".....kyyyyk.....",
    ".....kyyyyk.....", ".....kyyyyk.....", ".....kkkkkk.....", "................",
    "................", "................", "................", "................"]),
};

// 3x5-Pixelschrift fuer die Aufschrift der Spiele-Symbole
const SCHRIFT = {
  A: "010101111101101", B: "110101110101110", C: "011100100100011", D: "110101101101110",
  E: "111100110100111", F: "111100110100100", G: "011100101101011", H: "101101111101101",
  I: "111010010010111", J: "001001001101010", K: "101101110101101", L: "100100100100111",
  M: "101111111101101", N: "110101101101101", O: "010101101101010", P: "110101110100100",
  Q: "010101101110011", R: "110101110101101", S: "011100010001110", T: "111010010010010",
  U: "101101101101111", V: "101101101101010", W: "101101111111101", X: "101101010101101",
  Y: "101101010010010", Z: "111001010100111", 0: "111101101101111", 1: "010110010010111",
  2: "110001010100111", 3: "110001010001110", 4: "101101111001001", 5: "111100110001110",
  6: "011100111101111", 7: "111001010010010", 8: "111101111101111", 9: "111101111001110",
  "+": "000010111010000", "-": "000000111000000", " ": "000000000000000",
};

function kurzname(s) {
  if (s.kurz) return s.kurz.toUpperCase();
  const woerter = s.name.toUpperCase().replace(/[^A-Z0-9 ]/g, "").split(" ")
    .filter(w => w && !["THE", "DIE", "DER", "DAS", "COMMANDER"].includes(w))
    .map(w => ({ II: "2", III: "3", IV: "4" })[w] || w);
  if (woerter.length === 1 && woerter[0].length <= 5) return woerter[0];
  if (woerter.length >= 2 && /^\d+$/.test(woerter[1]) && woerter[0].length <= 4) return woerter[0] + woerter[1];
  return woerter.slice(0, 3).map(w => w[0]).join("");
}

function schreibe(x, text, px, py, groesse, farbe) {
  x.fillStyle = farbe;
  [...text].forEach((ch, i) => {
    const g = SCHRIFT[ch] || SCHRIFT[" "];
    for (let b = 0; b < 15; b++) if (g[b] === "1")
      x.fillRect(px + i * 4 * groesse + (b % 3) * groesse, py + Math.floor(b / 3) * groesse, groesse, groesse);
  });
}

function textBreite(text, groesse) { return (text.length * 4 - 1) * groesse; }

function mischen(hex, faktor) {
  const n = parseInt(hex.slice(1), 16);
  const k = v => Math.max(0, Math.min(255, Math.round(faktor < 0 ? v * (1 + faktor) : v + (255 - v) * faktor)));
  return `rgb(${k(n >> 16)},${k((n >> 8) & 255)},${k(n & 255)})`;
}

const symbolCache = new Map();

/** Zeichnet das 32x32-Pixelsymbol eines Spiels: Diskette oder CD-Huelle. */
function spielSymbol(s, ziel) {
  const c = ziel || document.createElement("canvas");
  c.width = 32; c.height = 32;
  const x = c.getContext("2d");
  const farbe = s.farbe || "#2f6fb5";
  const hell = mischen(farbe, 0.35), dunkel = mischen(farbe, -0.45);
  const K = FARBEN.k;
  const text = kurzname(s);
  const gr = textBreite(text, 2) <= 20 ? 2 : 1;

  if (s.cd && Object.keys(s.cd).length) {
    // Scheibe hinter der Huelle
    x.fillStyle = K; x.beginPath(); x.arc(22, 15, 10, 0, 7); x.fill();
    x.fillStyle = "#d9dde4"; x.beginPath(); x.arc(22, 15, 9, 0, 7); x.fill();
    x.fillStyle = "#9fe3ff"; x.beginPath(); x.arc(22, 15, 7, -0.6, 0.9); x.lineTo(22, 15); x.fill();
    x.fillStyle = "#ffb3e0"; x.beginPath(); x.arc(22, 15, 7, 2.4, 3.4); x.lineTo(22, 15); x.fill();
    x.fillStyle = K; x.fillRect(21, 14, 2, 2);
    // Huelle
    x.fillStyle = K; x.fillRect(2, 3, 22, 26);
    x.fillStyle = farbe; x.fillRect(3, 4, 20, 24);
    x.fillStyle = hell; x.fillRect(3, 4, 20, 2); x.fillRect(3, 4, 2, 24);
    x.fillStyle = dunkel; x.fillRect(3, 26, 20, 2); x.fillRect(21, 4, 2, 24);
    x.fillStyle = "rgba(255,255,255,.35)"; x.fillRect(6, 6, 1, 6); x.fillRect(7, 6, 3, 1);
    const tb = textBreite(text, gr);
    schreibe(x, text, 3 + Math.round((20 - tb) / 2) + 1, 16 - (5 * gr) / 2 + 1, gr, K);
    schreibe(x, text, 3 + Math.round((20 - tb) / 2), 16 - (5 * gr) / 2, gr, "#fff");
  } else {
    // Diskette
    x.fillStyle = K; x.fillRect(2, 2, 28, 28);
    x.fillStyle = farbe; x.fillRect(3, 3, 26, 26);
    x.fillStyle = hell; x.fillRect(3, 3, 26, 1); x.fillRect(3, 3, 1, 26);
    x.fillStyle = dunkel; x.fillRect(3, 28, 26, 1); x.fillRect(28, 3, 1, 26);
    x.fillStyle = K; x.fillRect(27, 2, 3, 3);              // Ecke
    x.fillStyle = "#cfd4da"; x.fillRect(9, 3, 14, 9);       // Metallschieber
    x.fillStyle = "#8c939b"; x.fillRect(9, 11, 14, 1);
    x.fillStyle = K; x.fillRect(18, 4, 3, 6);
    x.fillStyle = "#f8f5ec"; x.fillRect(5, 15, 22, 13);     // Etikett
    x.fillStyle = "#e3dccb"; x.fillRect(5, 15, 22, 1);
    x.fillStyle = farbe; x.fillRect(5, 16, 22, 1);
    const tb = textBreite(text, gr);
    schreibe(x, text, 5 + Math.round((22 - tb) / 2), 19 + (gr === 1 ? 2 : 0), gr, K);
  }
  return c;
}

function symbolElement(s) {
  if (s.icon) {
    // Alle Cover gleich gross: Rahmen im Schachtel-Format (3:4). Quadratische CD-Cover o.ae. werden nicht
    // beschnitten; der Rest des Rahmens zeigt dasselbe Bild verschwommen und dunkel.
    const url = s.icon + "?v=" + (s.icon_zeit || "");
    const r = document.createElement("div"); r.className = "cover-rahmen";
    r.style.setProperty("--bild", `url("${url}")`);
    const img = new Image(); img.src = url; img.alt = ""; img.className = "cover";
    r.appendChild(img);
    return r;
  }
  return spielSymbol(s);
}

/* ================================================================ Buehne skalieren */

// Monitor-Gehaeuse (Rand in Buehnen-Pixeln): links/rechts, oben, unten (Kinn mit Logo und LED)
const GEHAEUSE = { seite: 62, oben: 54, unten: 104 };

function rahmenAn() {
  const w = ((zustand && zustand.einstellungen) || {}).rahmen || "auto";
  // auto: nur wenn genug Platz ist – auf kleinen Touch-Displays zaehlt jeder Pixel
  return w === "an" || (w === "auto" && Math.min(screen.width, screen.height) >= 700);
}

function skalieren() {
  const r = rahmenAn();
  document.documentElement.classList.toggle("rahmen", r);
  let G = r ? GEHAEUSE : { seite: 0, oben: 0, unten: 0 };
  let W = 1280 + 2 * G.seite, H = 720 + G.oben + G.unten;
  const f = Math.min(innerWidth / W, innerHeight / H);
  if (r) {
    // Gehaeuse fuellt den ganzen Bildschirm (16:9, 4:3 ...): der uebrige Platz wird breiterer bzw.
    // hoeherer Rand statt schwarzer Balken; die Roehre selbst bleibt 1280x720 in der Mitte.
    const mehrB = Math.max(0, innerWidth / f - W) / 2, mehrH = Math.max(0, innerHeight / f - H) / 2;
    G = { seite: G.seite + mehrB, oben: G.oben + mehrH, unten: G.unten + mehrH };
    W = 1280 + 2 * G.seite; H = 720 + G.oben + G.unten;
    const g = $("#gehaeuse");
    if (g) {
      g.style.width = W + "px"; g.style.height = H + "px";
      g.style.borderRadius = "0";           // fuellt den Bildschirm: keine runden Ecken mit Dunkel dahinter
      g.style.setProperty("--g-seite", G.seite + "px");
      g.style.setProperty("--g-oben", G.oben + "px");
      g.style.setProperty("--g-unten", G.unten + "px");
    }
  }
  const x0 = (innerWidth - W * f) / 2, y0 = (innerHeight - H * f) / 2;
  const setze = (e, x, y) => {
    if (!e) return;
    e.style.left = x + "px"; e.style.top = y + "px";
    e.style.transform = `scale(${f})`; e.style.transformOrigin = "0 0";
  };
  const b = $("#buehne");
  setze(b, x0 + G.seite * f, y0 + G.oben * f);
  setze($("#glas"), x0 + G.seite * f, y0 + G.oben * f);
  setze($("#gehaeuse"), x0, y0);
  b.dataset.f = f;
  document.documentElement.classList.add("skaliert");   // erst jetzt sichtbar (siehe style.css #buehne)
}
const faktor = () => parseFloat($("#buehne").dataset.f || 1);

/* ================================================================ Schreibtisch */

// Diese Arten liegen auf dem Schreibtisch gesammelt in einer Ordner-Kachel,
// damit z.B. viele Demos nicht den ganzen Bildschirm zupflastern.
const ORDNER_GENRES = ["Demoszene"];
const ist_pseudo = s => s && (s.ordner_kachel || s.zurueck || s.download || s.plus);

const ZULETZT = "Weiterspielen";

// Alphabetisch (ohne Der/Die/Das/The vorne), Erweiterungen direkt hinter ihrem Hauptspiel
const titelSchluessel = n => (n || "").toLowerCase().replace(/^(der|die|das|the|a|an)\s+/, "");
function hauptspielVon(s) {
  if (s.erweiterung_von) return zustand.spiele.find(x => x.id === s.erweiterung_von && x.id !== s.id);
  if (s.c_von) return zustand.spiele.find(x => x.c_ordner === s.c_von && x.id !== s.id);
  return null;
}
function sortiert(liste) {
  const schluessel = s => {
    const h = hauptspielVon(s);
    return h ? [titelSchluessel(h.name), 1, titelSchluessel(s.name)] : [titelSchluessel(s.name), 0, ""];
  };
  const k = new Map(liste.map(s => [s, schluessel(s)]));
  const vgl = (a, b) => a.localeCompare(b, "de", { numeric: true, sensitivity: "base" });
  return [...liste].sort((a, b) => {
    const x = k.get(a), y = k.get(b);
    return vgl(x[0], y[0]) || x[1] - y[1] || vgl(x[2], y[2]);
  });
}

function gefiltert() {
  if (zustand.suche != null) return suchTreffer();      // Suchfeld offen (suche.js)
  if (zustand.filter === ZULETZT) {
    return zustand.spiele.filter(s => s.zuletzt).sort((a, b) => b.zuletzt - a.zuletzt);
  }
  if (zustand.filter !== "Alle") {
    const l = sortiert(zustand.spiele.filter(s => (s.genre || "Sonstiges") === zustand.filter));
    return ORDNER_GENRES.includes(zustand.filter) ? [{ zurueck: true, id: "_zurueck", name: "Zurück" }, ...l] : l;
  }
  const aus = zustand.downloads.map(d => ({ ...d, download: true, aufgabe: d.id, id: "_dl_" + d.id })), ordner = {};
  const ordnerKacheln = [];
  sortiert(zustand.spiele).forEach(s => {
    if (!ORDNER_GENRES.includes(s.genre)) { aus.push(s); return; }
    if (!ordner[s.genre]) {
      ordner[s.genre] = { ordner_kachel: true, id: "_ordner_" + s.genre, name: s.genre, genre: s.genre, inhalt: [] };
      ordnerKacheln.push(ordner[s.genre]);
    }
    ordner[s.genre].inhalt.push(s);
  });
  // „Spiel hinzufügen“ immer ganz vorn (Seite 1), Sammel-Ordner (Demos) ans Ende
  return [{ plus: true, id: "_plus", name: "Spiel hinzufügen" }, ...aus, ...ordnerKacheln];
}

function ordnerOeffnen(genre) {
  klang.auf();
  zustand.filter = genre; zustand.seite = 0;
  zustand.gewaehlt = gefiltert().length > 1 ? 1 : 0;
  zeichneFilter(); zeichneRaster(1);
}

function ordnerZu() {
  const genre = zustand.filter;
  klang.zu();
  zustand.filter = "Alle";
  const i = Math.max(0, gefiltert().findIndex(x => x.ordner_kachel && x.genre === genre));
  zustand.seite = Math.floor(i / PRO_SEITE); zustand.gewaehlt = i % PRO_SEITE;
  zeichneFilter(); zeichneRaster(-1);
}

function ordnerSymbol(s) {
  const d = document.createElement("div"); d.className = "ordner-symbol";
  d.innerHTML = '<div class="ordner-lasche"></div><div class="ordner-mosaik"></div>';
  const m = d.lastChild;
  const bilder = s.inhalt.filter(x => x.icon).slice(0, 4);
  if (bilder.length >= 2) {
    bilder.forEach(x => { const img = new Image(); img.src = x.icon + "?v=" + (x.icon_zeit || ""); img.alt = ""; m.appendChild(img); });
    m.dataset.anzahl = bilder.length;
  } else {
    const img = new Image(); img.src = SYMBOLE.demo || SYMBOLE.ordner; img.className = "ordner-einzel"; m.appendChild(img);
  }
  return d;
}
function seitenZahl() { return Math.max(1, Math.ceil(gefiltert().length / PRO_SEITE)); }
function seitenSpiele() { const a = zustand.seite * PRO_SEITE; return gefiltert().slice(a, a + PRO_SEITE); }
function gewaehltesSpiel() { return seitenSpiele()[zustand.gewaehlt]; }

function zeichneFilter() {
  const zaehl = {};
  zustand.spiele.forEach(s => { const g = s.genre || "Sonstiges"; zaehl[g] = (zaehl[g] || 0) + 1; });
  // "Weiterspielen" ganz vorne, sobald schon etwas gespielt wurde (zuletzt gespielte zuerst)
  const gespielt = zustand.spiele.some(s => s.zuletzt);
  // Arten alphabetisch; "Neu" (noch nicht einsortiert) und Sammel-Arten wie Demoszene hinten
  const hinten = g => (ORDNER_GENRES.includes(g) ? 2 : g === "Neu" || g === "Sonstiges" ? 1 : 0);
  const arten = Object.keys(zaehl).sort((a, b) => hinten(a) - hinten(b) || a.localeCompare(b, "de"));
  const genres = [...(gespielt ? [ZULETZT] : []), "Alle", ...arten];
  if (!gespielt && zustand.filter === ZULETZT) zustand.filter = "Alle";
  const f = $("#filter"); f.innerHTML = "";
  if (typeof suchLeiste === "function" && suchLeiste(f)) return;   // Suchfeld statt Reitern (suche.js)
  genres.forEach(g => {
    const b = document.createElement("button");
    b.className = "chip" + (g === zustand.filter ? " aktiv" : "") + (g === ZULETZT ? " zuletzt" : "");
    b.textContent = g;
    b.onclick = () => { klang.klick(); zustand.filter = g; zustand.seite = 0; zustand.gewaehlt = 0; zeichneAlles(); };
    f.appendChild(b);
  });
}

function zeichneRaster(richtung) {
  const r = $("#raster"); r.innerHTML = "";
  r.classList.remove("von-rechts", "von-links"); void r.offsetWidth;
  if (richtung) r.classList.add(richtung > 0 ? "von-rechts" : "von-links");
  const liste = seitenSpiele();
  if (!liste.length && zustand.suche != null) suchLeer(r);
  else if (!liste.length) {
    r.innerHTML = '<div class="leer-hinweis">Noch keine Spiele.<br>Steck einen USB-Stick ein, um welche hinzuzufügen.</div>';
  }
  liste.forEach((s, i) => {
    const k = document.createElement("button");
    k.className = "kachel" + (i === zustand.gewaehlt ? " gewaehlt" : "");
    k.style.animationDelay = (i * 45) + "ms";
    if (s.download) {
      downloadKachel(k, s);
      k.onclick = () => { if (zustand.gewaehlt !== i) { klang.wahl(); waehle(i); } else downloadOeffnen(s); };
      k.ondblclick = () => downloadOeffnen(s);
      k.oncontextmenu = e => { e.preventDefault(); waehle(i); };
      r.appendChild(k);
      return;
    }
    if (s.plus) {
      k.classList.add("plus-kachel");
      k.innerHTML = `<div class="plus-feld"><img src="${SYMBOLE.plus}"></div><div class="name">Spiel hinzufügen</div><div class="neben">ZIP · CD · Diskette</div>`;
      k.onclick = () => { if (zustand.gewaehlt !== i) { klang.wahl(); waehle(i); } else { klang.klick(); dateiFenster(); } };
      k.ondblclick = () => dateiFenster();
      k.oncontextmenu = e => { e.preventDefault(); waehle(i); };
      r.appendChild(k);
      return;
    }
    if (ist_pseudo(s)) {
      // Ordner-Kachel bzw. Zurueck-Kachel
      k.classList.add(s.zurueck ? "zurueck-kachel" : "ordner-kachel");
      if (s.zurueck) k.innerHTML = `<div class="plus-feld"><span class="zurueck-pfeil">◀</span></div><div class="name">Zurück</div><div class="neben">zu allen Spielen</div>`;
      else {
        k.appendChild(ordnerSymbol(s));
        const n = document.createElement("div"); n.className = "name"; n.textContent = s.name; k.appendChild(n);
        const z = document.createElement("div"); z.className = "neben";
        z.textContent = `${s.inhalt.length} ${s.genre === "Demoszene" ? (s.inhalt.length === 1 ? "Stück" : "Stücke") : "Spiele"} · Ordner`; k.appendChild(z);
        if (s.inhalt.some(x => x.neu)) { const m = document.createElement("div"); m.className = "marke neu-marke"; m.textContent = "NEU"; k.appendChild(m); }
      }
      k.onclick = () => { if (zustand.gewaehlt !== i) { klang.wahl(); waehle(i); } else starteSpiel(s); };
      k.ondblclick = () => starteSpiel(s);
      k.oncontextmenu = e => { e.preventDefault(); waehle(i); };
      r.appendChild(k);
      return;
    }
    k.appendChild(symbolElement(s));
    const n = document.createElement("div"); n.className = "name kein-tr"; n.textContent = s.name; k.appendChild(n);   // Spielname bleibt im Original
    const z = document.createElement("div"); z.className = "neben";
    z.textContent = [s.jahr, s.gruppe || s.genre].filter(Boolean).join(" · "); k.appendChild(z);
    if (s.status === "installieren") { const m = document.createElement("div"); m.className = "marke gelb"; m.textContent = "HALB FERTIG"; k.appendChild(m); }
    else if (s.neu) { const m = document.createElement("div"); m.className = "marke neu-marke"; m.textContent = "NEU"; k.appendChild(m); }
    const los = document.createElement("div"); los.className = "los"; los.innerHTML = "&#9654;"; los.title = "Spielen";
    los.onclick = e => { e.stopPropagation(); starteSpiel(s); };
    k.appendChild(los);
    // 1. Klick markiert, 2. Klick oeffnet die Info ("Rueckseite der Packung").
    // Gestartet wird nur mit dem ▶ oben rechts (Gamepad: Start).
    k.onclick = () => {
      gesehen(s, k);
      if (zustand.gewaehlt !== i) { klang.wahl(); waehle(i); return; }
      klang.klick(); spielInfo(s);
    };
    k.oncontextmenu = e => { e.preventDefault(); waehle(i); kontextMenue(e, s); };
    r.appendChild(k);
  });
  const p = $("#punkte"); p.innerHTML = "";
  for (let i = 0; i < seitenZahl(); i++) {
    const d = document.createElement("span"); if (i === zustand.seite) d.className = "aktiv";
    d.onclick = () => blaettern(i - zustand.seite); p.appendChild(d);
  }
  $("#zurueck").disabled = zustand.seite === 0;
  $("#weiter").disabled = zustand.seite >= seitenZahl() - 1;
  const anzahl = zustand.suche != null ? gefiltert().length : zustand.filter === "Alle" ? zustand.spiele.length : gefiltert().filter(x => !ist_pseudo(x)).length;
  $("#seiteninfo").textContent = zustand.filter === "Demoszene" ? `${anzahl} ${anzahl === 1 ? "Stück" : "Stücke"}`
    : `${anzahl} ${anzahl === 1 ? "Spiel" : "Spiele"}`;
}

function waehle(i) {
  zustand.gewaehlt = i;
  $$(".kachel").forEach((k, j) => k.classList.toggle("gewaehlt", j === i));
  // schon beim Anwaehlen (Maus, Tastatur, Gamepad) verschwindet "NEU"
  const s = seitenSpiele()[i];
  if (s && !ist_pseudo(s)) gesehen(s, $$(".kachel")[i]);
}

function blaettern(d) {
  const neu = Math.max(0, Math.min(seitenZahl() - 1, zustand.seite + d));
  if (neu === zustand.seite) return false;
  zustand.seite = neu; zustand.gewaehlt = Math.min(zustand.gewaehlt, seitenSpiele().length - 1);
  klang.seite(d); zeichneRaster(d); return true;
}

function zeichneAlles() { zeichneFilter(); zeichneRaster(); }

async function ladeSpiele() {
  zustand.spiele = await api("/api/spiele");
  zustand.seite = Math.min(zustand.seite, seitenZahl() - 1);
  zeichneAlles();
}

/* ================================================================ Fenster */

let fensterZaehler = 0;

/**
 * Oeffnet ein Fenster. opt: {titel, inhalt (Element|HTML), knoepfe:[{text, haupt, aktion}], breite, modal, id}
 * aktion() darf false liefern, um das Fenster offen zu lassen.
 */
function fenster(opt) {
  if (opt.id) { const alt = $(`.fenster[data-id="${opt.id}"]`); if (alt) alt._schliessen(); }
  const ebene = $("#fenster-ebene");
  const f = document.createElement("div");
  f.className = "fenster";
  if (opt.id) f.dataset.id = opt.id;
  f.dataset.modal = opt.modal ? "1" : "";
  f.style.width = (opt.breite || 640) + "px";
  f.innerHTML = `<div class="titel"><span class="titel-text"></span><button class="knopf zu" aria-label="Schließen">&#10005;</button></div><div class="inhalt"></div><div class="knopfreihe"></div>`;
  $(".titel-text", f).textContent = opt.titel;
  const inhalt = $(".inhalt", f);
  if (typeof opt.inhalt === "string") inhalt.innerHTML = opt.inhalt; else if (opt.inhalt) inhalt.appendChild(opt.inhalt);
  const reihe = $(".knopfreihe", f);
  (opt.knoepfe || [{ text: "OK", haupt: true }]).forEach(k => {
    const b = document.createElement("button");
    // „Schließen“ ist nie der orange Hauptknopf – so sieht er in allen Fenstern gleich aus
    b.className = "knopf" + (k.haupt && k.text !== "Schließen" ? " haupt" : "");
    if (k.text === "Schließen") b.dataset.schliessen = "1";     // fuer Enter/Gamepad A, wenn es keinen Hauptknopf gibt
    b.textContent = k.text;
    if (k.id) b.dataset.k = k.id;
    b.onclick = async () => {
      klang.klick();
      const r = k.aktion ? await k.aktion(f) : true;
      if (r !== false) f._schliessen();
    };
    reihe.appendChild(b);
  });
  if (!reihe.children.length) reihe.remove();

  f._schliessen = () => {
    if (f.classList.contains("geht")) return;
    klang.zu();
    // sofort "weg" fuer die Logik, sichtbar noch kurz zusammenschrumpfen
    f.classList.add("geht"); f.classList.remove("vorne");
    delete f.dataset.id; f.dataset.modal = "";
    setTimeout(() => f.remove(), 170);
    if (opt.beimSchliessen) opt.beimSchliessen();
    ebeneAktualisieren();
  };
  $(".zu", f).onclick = () => f._schliessen();

  // Ziehen an der Titelleiste
  $(".titel", f).addEventListener("pointerdown", e => {
    if (e.target.closest(".zu")) return;
    nachVorne(f);
    const sx = e.clientX, sy = e.clientY, ox = f.offsetLeft, oy = f.offsetTop;
    const bewegen = ev => {
      const fk = faktor();
      f.style.left = Math.max(-f.offsetWidth + 120, Math.min(1160, ox + (ev.clientX - sx) / fk)) + "px";
      f.style.top = Math.max(0, Math.min(600, oy + (ev.clientY - sy) / fk)) + "px";
    };
    const ende = () => { removeEventListener("pointermove", bewegen); removeEventListener("pointerup", ende); };
    addEventListener("pointermove", bewegen); addEventListener("pointerup", ende);
  });
  f.addEventListener("pointerdown", () => nachVorne(f));

  ebene.appendChild(f);
  // mittig platzieren, leicht versetzt bei mehreren Fenstern
  const versatz = (fensterZaehler++ % 4) * 24;
  f.style.left = Math.round((1280 - f.offsetWidth) / 2 + versatz) + "px";
  f.style.top = Math.round(Math.max(4, (644 - f.offsetHeight) / 2 + (f.offsetHeight < 560 ? versatz : 0))) + "px";
  // Waechst der Inhalt spaeter (Listen laden nach), das Fenster nach oben schieben, damit die Knoepfe
  // unten nie hinter der Taskleiste verschwinden
  if (window.ResizeObserver) new ResizeObserver(() => {
    const unten = f.offsetTop + f.offsetHeight;
    if (unten > 644) f.style.top = Math.max(4, 644 - f.offsetHeight) + "px";
  }).observe(f);
  nachVorne(f);
  klang.auf();
  return f;
}

function nachVorne(f) {
  if (f.classList.contains("geht")) return;
  $$(".fenster").forEach(x => x.classList.remove("vorne"));
  f.classList.add("vorne");
  // Nur umhaengen, wenn noetig: Umhaengen waehrend eines Klicks verschluckt den Klick.
  if ($("#fenster-ebene").lastElementChild !== f) $("#fenster-ebene").appendChild(f);
  ebeneAktualisieren();
}

function ebeneAktualisieren() {
  const alle = $$(".fenster:not(.geht)");
  if (alle.length && !$(".fenster.vorne")) alle[alle.length - 1].classList.add("vorne");
  $("#fenster-ebene").classList.toggle("modal", alle.some(f => f.dataset.modal));
}

function vordersteFenster() { return $(".fenster.vorne"); }

function meldung(titel, text, fehler) {
  if (fehler) klang.fehler();
  const d = document.createElement("div");
  d.style.display = "flex"; d.style.gap = "20px"; d.style.alignItems = "center";
  d.innerHTML = `<img class="sym" style="width:64px;height:64px" src="${fehler ? SYMBOLE.aus : SYMBOLE.info}"><div></div>`;
  d.lastChild.textContent = text;
  return fenster({ titel, inhalt: d, breite: 620, modal: true });
}

/* Alles, was man teilen kann (Netz-ID, Adressen, Links, Befehle): Antippen kopiert es in die Zwischenablage.
   teilbar(codeElement, text) haengt einen „Kopieren“-Knopf an und macht den Text selbst anklickbar. */
async function kopieren(text) {
  try { await navigator.clipboard.writeText(text); return true; }
  catch (e) {
    const t = document.createElement("textarea");
    t.value = text; t.style.position = "fixed"; t.style.opacity = "0";
    document.body.appendChild(t); t.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e2) { ok = false; }
    t.remove();
    return ok;
  }
}

function teilbar(code, text) {
  if (!code) return;
  text = text ?? code.textContent;
  code.classList.add("teilbar", "kein-tr");
  code.title = "Antippen zum Kopieren";
  let k = code.nextElementSibling;
  if (!k || !k.classList.contains("kopier-knopf")) {
    k = document.createElement("button");
    k.className = "knopf klein kopier-knopf";
    code.after(k);
  }
  k.textContent = "📋 Kopieren";
  const los = async e => {
    e.preventDefault(); e.stopPropagation();
    klang.klick();
    if (await kopieren(text)) {
      k.textContent = "Kopiert ✓"; k.classList.add("kopiert"); code.classList.add("kopiert");
      setTimeout(() => { k.textContent = "📋 Kopieren"; k.classList.remove("kopiert"); code.classList.remove("kopiert"); }, 1800);
    } else {
      const r = document.createRange(); r.selectNodeContents(code);
      getSelection().removeAllRanges(); getSelection().addRange(r);
      k.textContent = "Markiert – Strg+C";
    }
  };
  code.onclick = los; k.onclick = los;
}

function frage(titel, text, jaText, aktion) {
  const d = document.createElement("div"); d.textContent = text;
  return fenster({ titel, inhalt: d, breite: 600, modal: true, knoepfe: [
    { text: jaText, haupt: true, aktion }, { text: "Abbrechen" }] });
}

/* ================================================================ Menues */

function menueSchliessen() {
  if (!$("#dave-menue").classList.contains("versteckt")) klang.menueZu();
  $("#dave-menue").classList.add("versteckt");
  $("#kontext").classList.add("versteckt");
  $("#dave-knopf").classList.remove("gedrueckt");
}

const MENUE_SYMBOLE = { neu: "plus", archiv: "welt", alle: "spiele", usb: "usb", sdkarte: "diskette", sdmiyoo: "diskette", musik: "cd", einstellungen: "zahnrad",
                        ueber: "info", updates: "update", neustart: "neu", aus: "aus" };
function menueSymbole() {
  $$("#dave-menue button").forEach(b => {
    const i = $(".sym", b), sym = SYMBOLE[MENUE_SYMBOLE[b.dataset.aktion]];
    if (i && sym) i.style.backgroundImage = `url(${sym})`;
  });
}

function daveMenue() {
  const m = $("#dave-menue");
  const offen = !m.classList.contains("versteckt");
  menueSchliessen();
  if (!offen) {
    menueSymbole();
    const n = (zustand.spiele || []).length;
    $('[data-unter="alle"]', m).textContent = n ? `${n} ${n === 1 ? "Spiel" : "Spiele"} in deiner Sammlung` : "Noch leer – leg los!";
    $('[data-unter="usb"]', m).textContent = (zustand.usb || []).length ? `${zustand.usb[0].name} · ${zustand.usb[0].groesse}` : "Kein Stick eingesteckt";
    // ungerade Zahl sichtbarer Eintraege im Zweier-Raster: der letzte geht ueber beide Spalten (keine Luecke)
    $$(".menue-zwei", m).forEach(g => {
      const da = [...g.children].filter(b => !b.classList.contains("versteckt"));
      da.forEach((b, i) => b.classList.toggle("breit", da.length % 2 === 1 && i === da.length - 1));
    });
    m.classList.remove("versteckt"); $("#dave-knopf").classList.add("gedrueckt"); klang.menueAuf();
    $$("button", m).forEach(b => b.classList.remove("fokus"));
  }
}

function handbuchZeigen(s, name) {
  const liste = s.handbuecher || [];
  if (!name && liste.length > 1) {
    const d = el(`<div><p style="margin-top:0">Welches Handbuch?</p><div class="liste"></div></div>`);
    const l = $(".liste", d);
    liste.forEach(n => {
      const b = el(`<button><img class="art"><span class="dname kein-tr"></span></button>`);
      $("img", b).src = SYMBOLE.datei; $(".dname", b).textContent = n;
      b.onclick = () => { f._schliessen(); handbuchZeigen(s, n); };
      l.appendChild(b);
    });
    const f = fenster({ titel: "Handbuch – " + s.name, inhalt: d, breite: 820, modal: true, knoepfe: [{ text: "Schließen" }] });
    return;
  }
  name = name || liste[0];
  const d = el(`<iframe class="handbuch-ansicht"></iframe>`);
  d.src = `/handbuch/${encodeURIComponent(s.id)}/${encodeURIComponent(name)}`;
  fenster({ titel: "Handbuch – " + s.name, inhalt: d, breite: 1200, modal: true, knoepfe: [{ text: "Schließen", haupt: true }] });
}

function kontextMenue(e, s) {
  menueSchliessen();
  const m = $("#kontext"); m.innerHTML = "";
  const punkte = [
    ["Spielen", "spiele", () => starteSpiel(s)],
    s.setup ? ["Einstellungen (Setup)", "programm", () => starteSpiel(s, "setup")] : null,
    s.handbuecher && s.handbuecher.length ? ["Handbuch", "datei", () => handbuchZeigen(s)] : null,
    s.soundtrack && typeof soundtrackZeigen === "function" ? ["Soundtrack anhören", "spiele", () => soundtrackZeigen(s)] : null,
    s.archiv_id ? ["Download-Seite (" + quelleName(s.archiv_id) + ")", "welt", () => archivDateiWahl({ id: s.archiv_id, titel: s.name }, s)] : null,
    s.engine !== "scummvm" && s.engine !== "devilutionx" && s.genre !== "Demoszene" && typeof lanEroeffnen === "function" ? ["LAN-Party eröffnen", "lan", () => lanEroeffnen(s)] : null,
    zustand.desktop && !s.windows && typeof uebertragenFenster === "function" ? ["Auf Dave Box übertragen", "netz", () => uebertragenFenster(s)] : null,
    !s.windows && s.status !== "installieren" && typeof schickenFenster === "function" ? ["An andere Dave Box schicken", "netz", () => schickenFenster(s)] : null,
    ["Info", "info", () => spielInfo(s)],
    ["Bearbeiten", "datei", () => bearbeiten(s.id)],
  ].filter(Boolean);
  punkte.forEach(([t, sym, f]) => {
    const b = document.createElement("button");
    b.innerHTML = `<i class="sym" style="background-image:url(${SYMBOLE[sym]})"></i>`;
    b.append(t); b.onclick = () => { menueSchliessen(); klang.klick(); f(); };
    m.appendChild(b);
  });
  m.classList.remove("versteckt");
  const r = $("#buehne").getBoundingClientRect(), fk = faktor();
  let x = (e.clientX - r.left) / fk, y = (e.clientY - r.top) / fk;
  x = Math.min(x, 1280 - m.offsetWidth - 8); y = Math.min(y, 644 - m.offsetHeight);
  m.style.left = x + "px"; m.style.top = y + "px";
  klang.auf();
}

const MENUE_AKTIONEN = {
  alle() { zustand.filter = "Alle"; zustand.seite = 0; zeichneAlles(); },
  neu() { dateiFenster(); },
  archiv() { archivFenster(); },
  cover() { coverFuerAlle(); },
  usb() { zustand.usb.length ? dateiFenster("usb:" + zustand.usb[0].geraet) : meldung("USB-Stick", "Es ist kein USB-Stick eingesteckt."); },
  ton() { tonFenster(); },
  wlan() { wlanFenster(); },
  bt() { btFenster(); },
  einstellungen() { einstellungenFenster(); },
  ueber() {
    const f = fenster({ titel: "Über Dave Box", breite: 700, inhalt:
      `<div style="text-align:center"><div style="display:flex;justify-content:center;margin:10px 0 24px"><div class="logo" style="font-size:64px"><span class="logo-dave">DAVE</span><span class="logo-box">BOX</span></div></div>
       Die Spielkiste für DOS-Klassiker.<br><span class="ueber-version">Version wird geladen …</span><br>
       <small style="color:#5d574b">Maus, Tastatur und Gamepads (Xbox, PlayStation, 8BitDo) werden unterstützt.<br>Spiel anklicken = markieren, noch einmal = Info · ▶ oben rechts startet (Gamepad: A = Info, Start = spielen, Select = Menü, X = Bildschirmtastatur).<br>In Maus-Spielen: linker Stick = Zeiger, A = Klick, B = Rechtsklick.<br>Spiel hängt? F12 zwei Sekunden halten (Gamepad: Select + Start).</small></div>` });
    ueberVersion(f);
  },
  updates() { updateFenster(); },
  neustart() { frage("Neu starten", "Soll die Dave Box neu gestartet werden?", "Neu starten", () => systemAktion("neustart")); },
  aus() { frage("Ausschalten", "Soll die Dave Box ausgeschaltet werden?", "Ausschalten", () => systemAktion("aus")); },
};

/* „Über Dave Box“: installierte Version und ob es die neueste ist (fragt GitHub) */
async function ueberVersion(f) {
  const z = $(".ueber-version", f);
  const zeigen = (st, fertig) => {
    if (!z.isConnected || !st || !st.version) return;
    const v = st.version;
    let status;
    if (!fertig) status = "prüfe auf Updates …";
    else if (st.neu && st.neu.length && st.auto_fehler) status = "Update geht nicht: " + st.auto_fehler + " (Dave-Menü → Updates)";
    else if (st.neu && st.neu.length) status = st.app || zustand.desktop ? "Update da – kommt von selbst, sobald die Box frei ist (oder Dave-Menü → Updates)"
      : "Update da – Einstellungen → Updates";
    else if (st.geprueft) status = "✔ neueste Version";
    else status = "ob es Neues gibt, ließ sich gerade nicht prüfen";
    z.innerHTML = "";
    const teil = (text, roh) => { const s = document.createElement("span"); if (roh) s.className = "kein-tr"; s.textContent = text; z.appendChild(s); };
    if (v.nummer) teil(`Version ${v.nummer}`, true); else teil("Stand");
    teil(` ${typeof updateDatum === "function" ? updateDatum(v.datum) : v.datum} (${v.commit}) · `, true);
    teil(status);
    if (st.kanal && st.kanal !== "stabil") { teil(" · ", true); teil("Test-Kanal"); }
  };
  try { zeigen(await api("/api/update?pruefen=0"), false); } catch (e) { z.textContent = ""; return; }
  try { zeigen(await api("/api/update?pruefen=1"), true); } catch (e) { }
}

async function coverFuerAlle() {
  const d = document.createElement("div");
  d.innerHTML = `<div class="gross-text">Suche Cover für alle Spiele ohne Bild …</div>
    <div class="balken"><div></div></div><div class="balken-text">Bitte warten …</div>`;
  const f = fenster({ titel: "Cover suchen", inhalt: d, breite: 760, modal: true, knoepfe: [] });
  try {
    const a = await api("/api/cover", { alle: true });
    const erg = await aufgabeAbwarten(a, $(".balken div", d), $(".balken-text", d));
    f._schliessen();
    await ladeSpiele();
    meldung("Cover suchen", erg.gesucht === 0 ? "Alle Spiele haben schon ein Bild."
      : `${erg.gefunden} von ${erg.gesucht} Cover gefunden.` + (erg.gefunden < erg.gesucht ? " Die übrigen behalten ihr Pixel-Symbol." : ""));
  } catch (e) { f._schliessen(); meldung("Cover suchen", e.message, true); }
}

/* Installiertes Windows-Programm (Desktop-Modus): Rechner aus- oder neu starten gibt es nicht,
   „Ausschalten“ beendet nur die Dave Box. */
function desktopModus() {
  const neu = $('#dave-menue button[data-aktion="neustart"]');
  if (neu) neu.classList.add("versteckt");
  const aus = $('#dave-menue button[data-aktion="aus"] b');
  if (aus) aus.textContent = "Dave Box beenden";
  MENUE_AKTIONEN.aus = () => frage("Beenden", "Soll die Dave Box beendet werden?", "Beenden", () => systemAktion("aus"));
  // Dave-Box-Flasher: SD-Karte fuer den Pi schreiben (eigenes kleines Programm, fragt per UAC)
  const sd = $('#dave-menue button[data-aktion="sdkarte"]');
  if (sd) sd.classList.remove("versteckt");
  MENUE_AKTIONEN.sdkarte = async () => {
    try {
      await api("/api/flasher", { sprache: I18N.lang });
      meldung("Dave Box auf SD-Karte schreiben", "Der SD-Karten-Schreiber startet. Windows fragt gleich, ob er Änderungen vornehmen darf – mit „Ja“ bestätigen.");
    } catch (e) { meldung("Dave Box auf SD-Karte schreiben", e.message, true); }
  };
  // derselbe Flasher, gleich mit „Miyoo Mini Plus“: Karte FAT32 formatieren und Dave OS draufkopieren
  const sdm = $('#dave-menue button[data-aktion="sdmiyoo"]');
  if (sdm) sdm.classList.remove("versteckt");
  MENUE_AKTIONEN.sdmiyoo = async () => {
    try {
      await api("/api/flasher", { sprache: I18N.lang, geraet: "miyoo" });
      meldung("Dave OS auf SD-Karte schreiben", "Der SD-Karten-Schreiber startet mit „Miyoo Mini Plus“. Windows fragt gleich, ob er Änderungen vornehmen darf – mit „Ja“ bestätigen.");
    } catch (e) { meldung("Dave OS auf SD-Karte schreiben", e.message, true); }
  };
}

async function systemAktion(a) {
  try {
    await api("/api/system", { aktion: a });
    if (zustand.attrappe) meldung("Vorschau", a === "aus" ? "Auf der echten Dave Box würde sie jetzt ausgehen." : "Auf der echten Dave Box würde sie jetzt neu starten.");
  } catch (e) { meldung("Fehler", e.message, true); }
}

/* ================================================================ Spiele */

// "NEU" verschwindet, sobald man ein Spiel anklickt oder startet
function gesehen(s, kachel) {
  if (!s || !s.neu) return;
  s.neu = false;
  const echt = (zustand.spiele || []).find(x => x.id === s.id); if (echt) echt.neu = false;
  const m = kachel && kachel.querySelector(".neu-marke");
  if (m) { m.classList.add("weg"); setTimeout(() => m.remove(), 300); }
  api("/api/gesehen", { id: s.id }).catch(() => {});
}

async function starteSpiel(s, modus) {
  menueSchliessen();
  if (s && s.plus) { klang.klick(); dateiFenster(); return; }
  if (s && !s.ordner_kachel && !s.zurueck) gesehen(s);
  if (s && s.ordner_kachel) { ordnerOeffnen(s.genre); return; }
  if (s && s.zurueck) { ordnerZu(); return; }
  if (s && s.download) { downloadOeffnen(s); return; }
  if (zustand.laeuft) {
    if (zustand.laeuft.pausiert) meldung("Spiel pausiert", `„${zustand.laeuft.name}“ ist nur pausiert. Erst weiterspielen oder beenden – dann kann ein anderes Spiel starten.`);
    return;
  }
  if (s.status === "installieren") { bearbeiten(s.id, true); return; }
  try {
    const l = await api("/api/start", { id: s.id, modus });
    klang.start();
    zeigeLaeuft(l && l.id ? l : { id: s.id, name: s.name },
      s.engine === "scummvm" ? ["Läuft mit ScummVM. Menü im Spiel (Speichern, Laden, Beenden): Strg + F5."] :
      s.engine === "devilutionx" ? ["Läuft mit DevilutionX. Menü im Spiel (Speichern, Einstellungen, Beenden): Esc."] : []);
  } catch (e) { meldung("Spiel starten", e.message, true); }
}

const NOTAUSGANG_HINWEIS = "Notausgang: F12 zwei Sekunden halten (Gamepad: Select + Start).";
const PAUSE_HINWEIS = "Pause & Handbuch: Pause-Taste oder F11 (Gamepad: Select + Y).";
const TASTATUR_HINWEIS = "Text eintippen ohne Tastatur: Gamepad Select + X.";

function zeigeLaeuft(l, hinweise) {
  zustand.laeuft = l;
  if (l.pausiert) { zeigePause(l); return; }
  pauseLeisteWeg();
  if (typeof spielTastaturZu === "function") spielTastaturZu();
  const s = zustand.spiele.find(x => x.id === l.id) || { name: l.name, farbe: "#14506a" };
  spielSymbol(s, $("#laeuft-icon"));
  $(".laeuft-titel").textContent = l.name;
  const h = $(".laeuft-hinweis"); h.innerHTML = "";
  [...(typeof lanHinweis === "function" && lanHinweis(l) ? [lanHinweis(l)] : []), ...(hinweise || []), PAUSE_HINWEIS, TASTATUR_HINWEIS, NOTAUSGANG_HINWEIS,
   ...(zustand.attrappe ? ["(Vorschau: Auf der Dave Box läuft jetzt DOSBox im Vollbild – hier nur simuliert.)"] : [])]
    .forEach(t => { const p = document.createElement("div"); p.textContent = t; h.appendChild(p); });
  $("#laeuft").classList.remove("versteckt");
  if (typeof laufwerkAktualisieren === "function") laufwerkAktualisieren(l);
  const a = $("#leiste-aufgabe"); a.innerHTML = "";
  const b = document.createElement("button"); b.className = "knopf gedrueckt kein-tr";
  b.appendChild(Object.assign(document.createElement("span"), { className: "le-text", textContent: "▶ " + l.name }));
  if (typeof leisteSpielKnopf === "function") leisteSpielKnopf(b, l);
  a.appendChild(b);
}

/* ---------- Pause: Spiel eingefroren, Oberflaeche frei (Handbuch, Downloads) ---------- */
async function pausieren() {
  try { const l = await api("/api/pause", {}); if (l && l.id) zeigeLaeuft(l); } catch (e) { meldung("Pause", e.message, true); }
}

async function weiterspielen() {
  try { const l = await api("/api/weiter", {}); klang.start(); if (l && l.id) zeigeLaeuft(l); } catch (e) { meldung("Weiterspielen", e.message, true); }
}

function pauseLeisteWeg() {
  const p = $("#pause-leiste");
  if (p) p.parentNode.removeChild(p);
}

function zeigePause(l) {
  $("#laeuft").classList.add("versteckt");
  const s = zustand.spiele.find(x => x.id === l.id);
  let p = $("#pause-leiste");
  if (!p) {
    p = el(`<div id="pause-leiste"><span class="pause-zeichen">⏸</span><span class="pause-text"><b class="kein-tr"></b> ist pausiert</span>
      <button class="knopf haupt" data-k="weiter">▶ Weiterspielen</button>
      <button class="knopf" data-k="handbuch">📖 Handbuch</button>
      <button class="knopf" data-k="tastatur">⌨ Tastatur</button>
      <button class="knopf" data-k="beenden">Beenden</button></div>`);
    $('[data-k="weiter"]', p).onclick = () => weiterspielen();
    $('[data-k="tastatur"]', p).onclick = async () => {
      try { const n = await api("/api/spieltastatur", { aktion: "auf" }); if (n && n.id) { zustand.laeuft = n; spielTastatur(n); } }
      catch (e) { meldung("Tastatur", e.message, true); }
    };
    $('[data-k="beenden"]', p).onclick = () => frage("Spiel beenden", `„${l.name}“ beenden? Nicht gespeicherte Spielstände gehen verloren.`, "Beenden",
      async () => { await api("/api/beenden", {}); versteckeLaeuft(); nachInstallation(); });
    document.body.appendChild(p);
    klang.zu();
  }
  $("b", p).textContent = l.name;
  const hb = $('[data-k="handbuch"]', p);
  hb.classList.toggle("versteckt", !(s && s.handbuecher && s.handbuecher.length));
  hb.onclick = () => { if (s) handbuchZeigen(s); };
  if (l.tastatur && typeof spielTastatur === "function") spielTastatur(l);   // Gamepad Select + X im Spiel
  const a = $("#leiste-aufgabe"); a.innerHTML = "";
  const b = document.createElement("button"); b.className = "knopf kein-tr";
  b.appendChild(Object.assign(document.createElement("span"), { className: "le-text", textContent: "⏸ " + l.name }));
  b.onclick = () => weiterspielen();
  if (typeof leisteSpielKnopf === "function") leisteSpielKnopf(b, l);
  a.appendChild(b);
}

/* ---------- Downloads im Hintergrund: Kachel mit Vorschaubild, danach Vorlage zum Installieren ---------- */
function downloadKachel(k, d) {
  k.classList.add("download-kachel");
  k.innerHTML = "";
  const img = new Image(); img.className = "cover"; img.alt = ""; img.src = d.bild;
  img.onerror = () => { img.replaceWith(spielSymbol({ name: d.name, farbe: "#14506a" })); };
  k.appendChild(img);
  const n = document.createElement("div"); n.className = "name kein-tr"; n.textContent = d.name; k.appendChild(n);
  const z = document.createElement("div"); z.className = "neben"; k.appendChild(z);
  k.appendChild(el(`<div class="dl-balken"><div></div></div>`));
  const m = document.createElement("div"); m.className = "marke"; k.appendChild(m);
  downloadKachelAktualisieren(k, d);
}

function downloadKachelAktualisieren(k, d) {
  $(".neben", k).textContent = d.fehler ? "Download fehlgeschlagen" : d.fertig ? "Bereit zum Installieren" : `Lädt … ${d.prozent} %`;
  $(".dl-balken", k).classList.toggle("versteckt", !!d.fertig);
  $(".dl-balken div", k).style.width = d.prozent + "%";
  const m = $(".marke", k);
  m.textContent = d.fehler ? "FEHLER" : d.fertig ? "VORLAGE" : "DOWNLOAD";
  m.className = "marke" + (d.fertig && !d.fehler ? " gelb" : "");
}

async function downloadOeffnen(d) {
  klang.klick();
  if (d.fehler) {
    frage("Download", `„${d.name}“ konnte nicht geladen werden: ${d.fehler} – Kachel entfernen?`, "Entfernen",
      async () => { await api("/api/download/weg", { id: d.aufgabe }); statusHolen(); });
    return;
  }
  if (!d.fertig) { meldung("Download läuft", `„${d.name}“ wird noch geladen (${d.prozent} %). Du kannst solange weiter stöbern oder spielen.`); return; }
  let a;
  try { a = await api("/api/aufgabe?id=" + d.aufgabe); } catch (e) { meldung("Download", e.message, true); return; }
  if (!a || !a.ergebnis) { meldung("Download", "Die Daten sind nicht mehr da. Bitte noch einmal laden.", true); return; }
  vorschlagFenster(a.ergebnis);
}

function downloadsAktualisieren(liste) {
  const kennung = l => JSON.stringify(l.map(d => [d.id, d.fertig, d.fehler]));
  const alt = kennung(zustand.downloads);
  zustand.downloads = liste || [];
  if (alt !== kennung(zustand.downloads)) {
    if (zustand.filter === "Alle") zeichneRaster();
    return;
  }
  // nur der Fortschritt hat sich geaendert: Kacheln an Ort und Stelle auffrischen
  const seite = seitenSpiele();
  $$("#raster .kachel").forEach((k, i) => {
    const s = seite[i];
    if (s && s.download) { const d = zustand.downloads.find(x => x.id === s.aufgabe); if (d) downloadKachelAktualisieren(k, d); }
  });
}

function versteckeLaeuft() {
  zustand.laeuft = null;
  pauseLeisteWeg();
  if (typeof spielTastaturZu === "function") spielTastaturZu();
  $("#laeuft").classList.add("versteckt");
  $("#leiste-aufgabe").innerHTML = "";
}

/* ---------- Info-Fenster: wie die Rueckseite der Spielepackung ---------- */
const GENRE_DE = {
  "Shooter": "Shooter", "Strategy": "Strategie", "Adventure": "Adventure", "Action": "Action", "Horror": "Horror",
  "Construction and Management Simulation": "Aufbauspiel", "Puzzle": "Knobelspiel", "Platform": "Jump ’n’ Run",
  "Racing": "Rennspiel", "Sports": "Sport", "Role-Playing": "Rollenspiel", "Simulation": "Simulation",
  "Education": "Lernspiel", "Fighting": "Prügelspiel", "Flight Simulator": "Flugsimulation", "Board Game": "Brettspiel",
  "Casino": "Kasino", "Compilation": "Sammlung", "Beat 'em Up": "Beat ’em up", "Shoot 'em Up": "Shoot ’em up",
  "Stealth": "Schleichspiel", "Music": "Musik", "Quiz": "Quiz", "Sandbox": "Sandbox", "Life Simulation": "Lebenssimulation",
  "Party": "Partyspiel", "Vehicle Simulation": "Fahrzeugsimulation", "Pinball": "Flipper", "Cards": "Kartenspiel",
};

async function spielInfo(s) {
  if (ist_pseudo(s)) return;
  const d = el(`<div class="packung">
    <div class="pk-links"><div class="pk-cover"></div><button class="knopf pk-hinten versteckt">Echte Rückseite ansehen</button></div>
    <div class="pk-rechts">
      <h2 class="kein-tr"></h2>
      <div class="pk-fakten"></div>
      <div class="pk-text"><span class="pk-laden">Ich lese die Packungsrückseite …</span></div>
      <div class="pk-quelle"></div>
      <div class="pk-bilder"></div>
    </div></div>`);
  $("h2", d).textContent = s.name;
  if (s.icon) { const img = new Image(); img.src = s.icon + "?v=" + (s.icon_zeit || 0); img.alt = ""; $(".pk-cover", d).appendChild(img); }
  else $(".pk-cover", d).appendChild(symbolElement(s));
  const knoepfe = [{ text: "▶ Spielen", haupt: true, aktion: () => { starteSpiel(s); } }];
  if (s.handbuecher && s.handbuecher.length) knoepfe.push({ text: "📖 Handbuch", aktion: () => { handbuchZeigen(s); return false; } });
  if (s.soundtrack && typeof soundtrackZeigen === "function") knoepfe.push({ text: "♫ Soundtrack", aktion: () => { soundtrackZeigen(s); return false; } });
  if (s.setup) knoepfe.push({ text: "Setup", aktion: () => { starteSpiel(s, "setup"); } });
  knoepfe.push({ text: "Technik", aktion: () => { spielTechnik(s); return false; } });
  knoepfe.push({ text: "Schließen" });
  const f = fenster({ titel: s.name, inhalt: d, breite: 1120, knoepfe, id: "info" });

  // Der Server kann kurz weg sein (Neustart) oder das Internet hakt: dann ein paar Mal nachfassen,
  // statt sofort „keine Beschreibung“ zu behaupten.
  let info = null, fehler = false;
  for (let versuch = 0; versuch < 3 && f.isConnected; versuch++) {
    try { info = await api("/api/spielinfo?id=" + encodeURIComponent(s.id)); fehler = false; break; }
    catch (e) { fehler = true; await new Promise(r => setTimeout(r, 1500 * (versuch + 1))); }
  }
  if (!f.isConnected) return;
  const fakten = [];
  const jahr = (info && info.jahr) || s.jahr;
  if (jahr) fakten.push(jahr);
  if (info && info.entwickler.length) fakten.push(info.entwickler.join(", "));
  const genres = info && info.genres.length ? info.genres.map(g => GENRE_DE[g] || g) : (s.genre && s.genre !== "Neu" ? [s.genre] : []);
  if (genres.length) fakten.push(genres.join(", "));
  if (info && info.spieler) fakten.push(info.spieler > 1 ? `1–${info.spieler} Spieler` : "1 Spieler");
  fakten.push(s.maus ? "Maus" : s.gamepad_fertig ? "Gamepad fertig belegt" : "Tastatur / Gamepad");
  $(".pk-fakten", d).textContent = fakten.join("  ·  ");
  if (s.zuletzt && typeof zuletztText === "function") {
    const z = document.createElement("div"); z.className = "pk-gespielt";
    z.textContent = `Zuletzt gespielt ${zuletztText(s.zuletzt)}  ·  insgesamt ${dauerText(s.spielzeit || 0)}`;
    $(".pk-fakten", d).after(z);
  }
  const t = $(".pk-text", d); t.innerHTML = "";
  if (info && info.text) {
    info.text.split(/\n+/).forEach(absatz => { const p = document.createElement("p"); p.textContent = absatz; t.appendChild(p); });
    $(".pk-quelle", d).textContent = "Text: " + info.text_quelle + (info.verlag.length ? "   ·   Verlag: " + info.verlag.join(", ") : "");
  } else if (fehler) {
    t.innerHTML = '<p class="pk-leer">Die Beschreibung konnte ich gerade nicht laden. <button class="knopf pk-nochmal">Nochmal versuchen</button></p>';
    $(".pk-nochmal", t).onclick = () => { klang.klick(); f._schliessen(); spielInfo(s); };
  } else {
    t.innerHTML = '<p class="pk-leer">Zu diesem Spiel habe ich keine Beschreibung gefunden.</p>';
  }
  if (info && info.mehr) {
    // weitere Info-Seite (ganzer Artikel, z. B. von ClassicReload) – in der Sprache der Box
    const m = document.createElement("button"); m.className = "knopf pk-mehr";
    m.textContent = "📰 Mehr Infos";
    m.title = "Ausführlicher Artikel (" + info.mehr.quelle + ")";
    m.onclick = () => { klang.klick(); mehrInfos(s); };
    $(".pk-quelle", d).after(m);
  }
  const leiste = $(".pk-bilder", d);
  if (info && info.video) {
    // Video zuerst: Vorschaubild mit Abspiel-Knopf, das Video selbst erst auf Klick (braucht Internet)
    const b = document.createElement("button"); b.className = "pk-bild pk-video";
    b.title = info.video.titel || "Video ansehen";
    const img = new Image(); img.src = info.video.bild; img.alt = ""; b.appendChild(img);
    b.insertAdjacentHTML("beforeend", '<span class="pk-play"></span><span class="pk-video-text">Video</span>');
    b.onclick = () => { klang.klick(); videoAnsehen(info.video, s.name); };
    leiste.appendChild(b);
  }
  (info ? info.bilder : []).slice(0, info && info.video ? 3 : 4).forEach((u, i) => {
    const b = document.createElement("button"); b.className = "pk-bild";
    const img = new Image(); img.src = u; img.alt = ""; b.appendChild(img);
    b.onclick = () => { klang.klick(); bildAnsehen(info.bilder, i, s.name); };
    leiste.appendChild(b);
  });
  if (info && info.rueckseite) {
    const h = $(".pk-hinten", d); h.classList.remove("versteckt");
    h.onclick = () => { klang.klick(); bildAnsehen([info.rueckseite], 0, s.name + " – Rückseite"); };
  }
}

/** Video zum Spiel (YouTube, ohne Werbe-Cookies) in einem grossen Fenster.
 *  Gesteuert wird der Player von aussen (YouTube-IFrame-Schnittstelle per postMessage): Der schlanke
 *  Browser cog erzeugt in fremden Rahmen keine Klicks, dort liesse sich nichts antippen. Darum startet
 *  das Video von selbst (stumm, dann Ton an), und ein Tipp aufs Bild schaltet Pause/Weiter. */
function videoAnsehen(video, spielname) {
  const d = el(`<div class="video-gross"><div class="video-rahmen"><iframe allow="autoplay; encrypted-media; fullscreen" allowfullscreen
      referrerpolicy="strict-origin-when-cross-origin"></iframe><button class="video-tipp" aria-label="Pause / Weiter"></button>
      <button class="video-raus" title="Vollbild beenden (Esc)">✕ Vollbild beenden</button></div>
      <div class="video-quelle"></div></div>`);
  const rahmen = $("iframe", d), tipp = $(".video-tipp", d);
  rahmen.src = `https://www.youtube-nocookie.com/embed/${encodeURIComponent(video.id)}?autoplay=1&mute=1&enablejsapi=1` +
    `&origin=${encodeURIComponent(location.origin)}&rel=0&modestbranding=1&playsinline=1&controls=0` +
    (video.start ? `&start=${Math.round(video.start)}` : "");
  $(".video-quelle", d).textContent = (video.titel || "") + (video.kanal ? "  ·  YouTube: " + video.kanal : "");
  // Ohne Internet bleibt der Rahmen leer – dann lieber ehrlich Bescheid sagen
  if (zustand.wlan && zustand.wlan.an === false) {
    d.innerHTML = '<p class="pk-leer" style="padding:40px;text-align:center">Für das Video braucht die Dave Box Internet (WLAN ist aus).</p>';
    fenster({ titel: spielname + " – Video", inhalt: d, breite: 1000, modal: true, knoepfe: [{ text: "Schließen", haupt: true }] });
    return;
  }
  const befehl = (func, args = []) => {
    try { rahmen.contentWindow.postMessage(JSON.stringify({ event: "command", func, args }), "*"); } catch (e) { /* Rahmen weg */ }
  };
  let spielt = true;
  const zeigen = () => tipp.classList.toggle("pause", !spielt);
  // Zustand vom Player mitlesen (1 = spielt, 2 = Pause, 0 = Ende)
  const post = e => {
    if (!d.isConnected) { removeEventListener("message", post); return; }
    if (e.source !== rahmen.contentWindow) return;
    let m; try { m = typeof e.data === "string" ? JSON.parse(e.data) : e.data; } catch (x) { return; }
    const st = m && m.info && m.info.playerState;
    if (typeof st === "number") { spielt = st === 1 || st === 3; zeigen(); }
  };
  addEventListener("message", post);
  rahmen.addEventListener("load", () => {
    // anmelden, damit der Player seinen Zustand schickt; dann starten und Ton an (mehrmals, bis er bereit ist)
    [300, 1200, 2500, 4500].forEach(t => setTimeout(() => {
      try { rahmen.contentWindow.postMessage(JSON.stringify({ event: "listening", id: 1, channel: "widget" }), "*"); } catch (e) { /* */ }
      befehl("playVideo"); befehl("unMute"); befehl("setVolume", [100]);
    }, t));
  });
  tipp.onclick = () => {
    klang.klick();
    befehl("unMute");
    befehl(spielt ? "pauseVideo" : "playVideo");
    spielt = !spielt; zeigen();
  };
  // Vollbild: das Video fuellt den ganzen Bildschirm. Erst echtes Vollbild des Browsers; geht das nicht
  // (z. B. im schlanken Browser auf dem Pi), deckt der Rahmen die ganze Oberflaeche ab.
  const box = $(".video-rahmen", d);
  const istVoll = () => document.fullscreenElement === box || box.classList.contains("vollbild");
  const tasten = e => {
    if (!box.classList.contains("vollbild")) return;
    if (["Escape", "Backspace"].includes(e.key) || e.key.toLowerCase() === "f") {
      e.preventDefault(); e.stopImmediatePropagation(); vollbild(false);
    }
  };
  function vollbild(an) {
    if (an) {
      const ersatz = () => {
        box.classList.add("vollbild"); box.closest(".fenster")?.classList.add("video-voll");
        document.documentElement.classList.add("video-vollbild");
        addEventListener("keydown", tasten, true);
      };
      if (box.requestFullscreen) box.requestFullscreen().catch(ersatz); else ersatz();
    } else {
      if (document.fullscreenElement === box) document.exitFullscreen().catch(() => {});
      box.classList.remove("vollbild"); box.closest(".fenster")?.classList.remove("video-voll");
      document.documentElement.classList.remove("video-vollbild");
      removeEventListener("keydown", tasten, true);
    }
  }
  $(".video-raus", d).onclick = e => { e.stopPropagation(); klang.klick(); vollbild(false); };
  tipp.ondblclick = () => vollbild(!istVoll());
  fenster({ titel: spielname + " – Video", inhalt: d, breite: 1000, modal: true,
    beimSchliessen: () => vollbild(false),           // Fenster zu (auch per Esc/Gamepad B): Vollbild mit beenden
    knoepfe: [{ text: "⛶ Vollbild", aktion: () => { vollbild(true); return false; } },
              { text: "Schließen", haupt: true }] });
}

/** Seite "Mehr Infos": ganzer Artikel zum Spiel. Fremdsprachig wird er beim ersten Oeffnen
 *  uebersetzt (KI-Helfer, sonst Offline-Uebersetzer) – das kann etwas dauern. */
async function mehrInfos(s) {
  const d = el(`<div class="mehr-info"><p class="pk-laden">Ich hole den Artikel – ist er nur auf Englisch da, übersetze ich ihn. Das kann eine Minute dauern …</p></div>`);
  const f = fenster({ titel: s.name + " – Mehr Infos", inhalt: d, breite: 1000, modal: true, knoepfe: [{ text: "Schließen", haupt: true }] });
  let m;
  try { m = await api("/api/spielinfo/mehr?id=" + encodeURIComponent(s.id)); }
  catch (e) { d.innerHTML = '<p class="pk-leer"></p>'; $(".pk-leer", d).textContent = e.message; return; }
  if (!f.isConnected) return;
  d.innerHTML = "";
  if (m.hinweis) { const h = document.createElement("p"); h.className = "pk-leer"; h.textContent = m.hinweis; d.appendChild(h); }
  (m.text || "").split(/\n\s*\n/).forEach(absatz => {
    absatz = absatz.trim();
    if (!absatz) return;
    let e;
    if (absatz.startsWith("## ")) { e = document.createElement("h3"); e.textContent = absatz.slice(3); }
    else if (absatz.startsWith("• ")) { e = document.createElement("p"); e.className = "mehr-punkt"; e.textContent = absatz; }
    else { e = document.createElement("p"); e.textContent = absatz; }
    d.appendChild(e);
  });
  const q = document.createElement("div"); q.className = "pk-quelle";
  q.textContent = "Text: " + m.quelle + (m.uebersetzt ? ", " + m.uebersetzt : "") + "  ·  " + m.url;
  d.appendChild(q);
}

/** Grosses Bild (Bildschirmfoto / Rueckseite), mit Blaettern. */
function bildAnsehen(liste, start, titel) {
  let i = start;
  const d = el(`<div class="bild-gross"><img alt=""></div>`);
  const zeige = () => { $("img", d).src = liste[i]; };
  zeige();
  const knoepfe = liste.length > 1 ? [
    { text: "◀", aktion: () => { i = (i + liste.length - 1) % liste.length; zeige(); return false; } },
    { text: "▶", aktion: () => { i = (i + 1) % liste.length; zeige(); return false; } },
    { text: "Schließen", haupt: true }] : [{ text: "Schließen", haupt: true }];
  fenster({ titel, inhalt: d, breite: 1000, modal: true, knoepfe });
}

/** Technische Angaben (Ordner, Startdatei …) – frueher das Info-Fenster. */
function spielTechnik(s) {
  if (ist_pseudo(s)) return;
  const d = document.createElement("div"); d.className = "info";
  d.appendChild(symbolElement(s));
  const rechts = document.createElement("div");
  const zeilen = [["Erschienen", s.jahr], ["Art", s.genre], ["Gruppe", s.gruppe], ["Steuerung", s.maus ? "Maus + Tastatur" : "Tastatur / Gamepad"],
    ["Ordner", "D:\\" + (s.ordner || "")], ["Start", s.start], ["CD", s.cd ? Object.keys(s.cd).map(k => k + ":").join(" ") : "–"]];
  rechts.innerHTML = '<h2 class="kein-tr"></h2><dl></dl>';
  $("h2", rechts).textContent = s.name;
  zeilen.filter(z => z[1]).forEach(([k, v]) => {
    const dt = document.createElement("dt"); dt.textContent = k;
    const dd = document.createElement("dd"); dd.textContent = v;
    if (["Ordner", "Start", "CD"].includes(k)) dd.className = "kein-tr";   // Datei-/Ordnernamen bleiben
    $("dl", rechts).append(dt, dd);
  });
  d.appendChild(rechts);
  fenster({ titel: "Technik – " + s.name, inhalt: d, breite: 760, knoepfe: [{ text: "OK", haupt: true }], id: "technik" });
}

/* ================================================================ Lautstaerke */

function tonSymbol() {
  $("#ton-knopf").style.backgroundImage = `url(${zustand.lautstaerke > 0 ? SYMBOLE.ton_leiste : SYMBOLE.stumm_leiste})`;
}

function tonFenster() {
  const d = document.createElement("div");
  d.innerHTML = `<div class="regler"><img class="sym" src="${SYMBOLE.ton}" style="width:48px;height:48px">
    <input type="range" min="0" max="100" step="5"><span class="wert"></span></div>
    <div class="regler musik-regler"><span class="musik-note" title="Hintergrundmusik">♫</span>
      <span class="musik-name">Musik</span><input type="range" min="0" max="100" step="5"><span class="wert"></span></div>
    <div class="regler geraeusch-regler"><span class="musik-note" title="CD-Laufwerk, Klicks">🔔</span>
      <span class="musik-name">Geräusche</span><input type="range" min="0" max="100" step="5"><span class="wert"></span></div>
    <label class="musik-schalter"><input type="checkbox"> Leise Musik im Menü</label>
    <div class="musik-quelle"><span>Musik:</span><select></select></div>
    <div class="musik-radio-info"></div>`;
  const r = $("input", d), w = $(".wert", d);
  const m = $(".musik-schalter input", d);
  m.checked = (zustand.einstellungen || {}).musik !== false;
  m.onchange = async () => {
    klang.schalter(m.checked);
    try { zustand.einstellungen = await api("/api/einstellungen", { musik: m.checked }); } catch (e) { /* egal */ }
    if (typeof musikAnpassen === "function") musikAnpassen();
  };
  // Musikquelle: eingebaute Chiptunes oder ein Retro-Internetradio (web/radio.js)
  const q = $(".musik-quelle select", d), qi = $(".musik-radio-info", d);
  const qInfo = () => {
    const k = typeof radio !== "undefined" ? radio.aufloesen(q.value) : "";
    const s = k && RADIO_SENDER.find(x => x.k === k);
    qi.textContent = !s ? "" : (q.value === "zufall" ? `Heute läuft „${s.name}“ (${s.info}). ` : "") +
      "Internetradio – braucht Internet. Ohne Netz spielt die eingebaute Musik.";
  };
  q.add(new Option("📻 Zufälliger Retro-Sender (bei jedem Start)", "zufall"));
  q.add(new Option("Eingebaute Chiptunes (ohne Internet)", ""));
  (typeof RADIO_SENDER !== "undefined" ? RADIO_SENDER : []).forEach(s => q.add(new Option(`📻 ${s.name} – ${s.info}`, s.k)));
  q.value = (zustand.einstellungen || {}).radio ?? "zufall";
  qInfo();
  q.onchange = async () => {
    klang.klick(); qInfo();
    try { zustand.einstellungen = await api("/api/einstellungen", { radio: q.value }); } catch (e) { /* egal */ }
    if (q.value && !m.checked) { m.checked = true; m.onchange(); }
    if (typeof musikAnpassen === "function") musikAnpassen();
  };
  // eigener Regler nur fuer die Hintergrundmusik (eingebaut und Radio), unabhaengig von der Gesamtlautstaerke
  const mr = $(".musik-regler input", d), mw = $(".musik-regler .wert", d);
  const mWert = () => { const v = (zustand.einstellungen || {}).musik_lautstaerke; return typeof v === "number" ? v : 50; };
  mr.value = mWert(); mw.textContent = mr.value + " %";
  let mTimer;
  mr.oninput = () => {
    mw.textContent = mr.value + " %";
    zustand.einstellungen = { ...(zustand.einstellungen || {}), musik_lautstaerke: +mr.value };
    if (typeof musik !== "undefined") musik.regeln();
    if (typeof radio !== "undefined") radio.regeln();
    if (typeof musikAnpassen === "function") musikAnpassen();
    clearTimeout(mTimer);
    mTimer = setTimeout(async () => {
      try { zustand.einstellungen = await api("/api/einstellungen", { musik_lautstaerke: +mr.value }); } catch (e) { /* egal */ }
    }, 300);
  };
  // Geraeusche (CD-Laufwerk, Klicks) – wie am Miyoo
  const gr = $(".geraeusch-regler input", d), gw = $(".geraeusch-regler .wert", d);
  const gWert = () => { const v = (zustand.einstellungen || {}).lautstaerke_effekte; return typeof v === "number" ? v : 50; };
  gr.value = gWert(); gw.textContent = gr.value + " %";
  let gTimer;
  gr.oninput = () => {
    gw.textContent = gr.value + " %";
    zustand.einstellungen = { ...(zustand.einstellungen || {}), lautstaerke_effekte: +gr.value };
    klang.geraeuscheRegeln();
    clearTimeout(gTimer);
    gTimer = setTimeout(async () => {
      klang.wahl();
      try { zustand.einstellungen = await api("/api/einstellungen", { lautstaerke_effekte: +gr.value }); } catch (e) { /* egal */ }
    }, 300);
  };
  r.value = zustand.lautstaerke; w.textContent = zustand.lautstaerke + " %";
  let timer;
  r.oninput = () => {
    w.textContent = r.value + " %"; zustand.lautstaerke = +r.value; tonSymbol();
    clearTimeout(timer); timer = setTimeout(() => { api("/api/lautstaerke", { wert: +r.value }); klang.wahl(); }, 120);
  };
  const f = fenster({ titel: "Lautstärke", inhalt: d, breite: 560, id: "ton", knoepfe: [{ text: "OK", haupt: true }] });
  f._regler = r;
  return f;
}

/* ================================================================ Status */

// Mehrere offene Oberflaechen: nur die zuletzt bediente spielt Musik (Server entscheidet)
const SEITEN_ID = Math.random().toString(36).slice(2, 10);
let letzteEingabe = 0;
["pointerdown", "keydown", "touchstart"].forEach(e =>
  document.addEventListener(e, () => { letzteEingabe = Date.now() / 1000; }, true));

let bekannteSticks = new Set();
let ersterStatus = true;

async function statusHolen() {
  let st;
  try { st = await api(`/api/status?seite=${SEITEN_ID}&eingabe=${letzteEingabe}`); } catch (e) { return; }
  zustand.attrappe = st.attrappe;
  if (st.desktop && !zustand.desktop) desktopModus();
  zustand.desktop = !!st.desktop;
  // Testseiten (Entwicklungsserver am PC, ?stumm in der Adresse): keine Musik, keine Klaenge
  zustand.stumm = !!st.stumm || new URLSearchParams(location.search).has("stumm");
  zustand.musikHier = st.musik_hier !== false && !zustand.stumm;
  if (!$(".fenster[data-id=ton]")) { zustand.lautstaerke = st.lautstaerke; tonSymbol(); }
  if (typeof netzLeiste === "function") netzLeiste(st);

  downloadsAktualisieren(st.downloads);
  if (typeof kiInstallStatus === "function" && (st.ki_install || kiInstallLetzt)) kiInstallStatus(st.ki_install);
  if (typeof kopplungAnzeigen === "function") kopplungAnzeigen(st.kopplung);     // Pi: „Diesen PC zulassen?“
  if (typeof empfangAnzeigen === "function") empfangAnzeigen(st.empfang);        // Pi: Spiel kommt vom PC
  if (typeof angeboteAnzeigen === "function") angeboteAnzeigen(st.angebote);     // andere Box schickt ein Spiel
  // Server hat sich aktualisiert (auch automatisch): Oberflaeche neu laden, damit sie zum neuen Code passt
  if (st.version) {
    if (zustand.version && zustand.version !== st.version && !st.laeuft) { location.reload(); return; }
    zustand.version = zustand.version || st.version;
  }
  if (st.aktualisiert && typeof updateGemeldet === "function") updateGemeldet(st.aktualisiert);
  if (st.update_laeuft && typeof updateLaeuftZeigen === "function") updateLaeuftZeigen();
  if (st.laeuft && (!zustand.laeuft || !!st.laeuft.pausiert !== !!zustand.laeuft.pausiert ||
      !!st.laeuft.tastatur !== !!zustand.laeuft.tastatur)) zeigeLaeuft(st.laeuft);
  else if (st.laeuft && zustand.laeuft && typeof laufwerkAktualisieren === "function") { zustand.laeuft = st.laeuft; laufwerkAktualisieren(st.laeuft); }
  if (st.auswurf && typeof laufwerkAuswurf === "function") laufwerkAuswurf(st.auswurf);
  if (!st.laeuft && zustand.laeuft) { versteckeLaeuft(); nachInstallation(); ladeSpiele(); }   // neu laden: Spielzeit / Weiterspielen
  if (st.meldung) { klang.zu(); meldung("Notausgang", st.meldung); }
  if (st.absturz && typeof absturzFenster === "function") absturzFenster(st.absturz);

  zustand.usb = st.usb;
  const k = $("#usb-knopf");
  k.classList.toggle("versteckt", !st.usb.length);
  k.style.backgroundImage = `url(${SYMBOLE.usb})`;
  const jetzt = new Set(st.usb.map(s => s.geraet));
  if (!ersterStatus) {
    st.usb.filter(s => !bekannteSticks.has(s.geraet)).forEach(s => {
      klang.usb();
      fenster({ titel: "USB-Stick erkannt", id: "usb-neu", breite: 620,
        inhalt: `<div style="display:flex;gap:20px;align-items:center"><img class="sym" style="width:64px;height:64px" src="${SYMBOLE.usb}"><div><b class="kein-tr"></b><br>wurde eingesteckt.</div></div>`,
        knoepfe: [{ text: "Öffnen", haupt: true, aktion: () => { dateiFenster("usb:" + s.geraet); } }, { text: "Später" }] });
      $(".fenster[data-id=usb-neu] b").textContent = `${s.name} (${s.groesse})`;
    });
    [...bekannteSticks].filter(g => !jetzt.has(g)).forEach(() => {
      const u = $(".fenster[data-id=usb]"); if (u) u._schliessen();
    });
  }
  bekannteSticks = jetzt;
  ersterStatus = false;
}

function uhr() {
  const d = new Date();
  $("#uhr").textContent = d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
}

/* ================================================================ Tastatur & Gamepad */

function bewege(dx, dy) {
  if (window.tastenFang && window.tastenFang("bewege", dx, dy)) return;   // Vollbild-Auswahl (z. B. Ersteinrichtung)
  // Menue offen? Dann darin navigieren.
  const menue = [$("#dave-menue"), $("#kontext")].find(m => !m.classList.contains("versteckt"));
  if (menue) {
    const bs = $$("button", menue).filter(b => b.offsetParent !== null);   // versteckte Eintraege ueberspringen
    let i = bs.findIndex(b => b.classList.contains("fokus"));
    if (dy) { i = (i + dy + bs.length) % bs.length; bs.forEach(b => b.classList.remove("fokus")); bs[i].classList.add("fokus"); bs[i].scrollIntoView({ block: "nearest" }); klang.wahl(); }
    return;
  }
  const f = vordersteFenster();
  if (f) {
    if (f._regler && dx) { f._regler.value = +f._regler.value + dx * 5; f._regler.oninput(); return; }
    if (f._liste && dy) {
      const bs = $$("button", f._liste()); if (!bs.length) return;
      let i = bs.findIndex(b => b.classList.contains("gewaehlt"));
      i = Math.max(0, Math.min(bs.length - 1, i + dy)); bs[i].click(); bs[i].scrollIntoView({ block: "nearest" });
      return;
    }
    const ks = $$(".knopfreihe .knopf:not(:disabled)", f); if (!ks.length || !dx) return;
    let i = ks.findIndex(k => k.classList.contains("haupt-fokus"));
    if (i < 0) i = ks.findIndex(k => k.classList.contains("haupt"));
    i = (i + dx + ks.length) % ks.length;
    ks.forEach(k => k.classList.remove("haupt", "haupt-fokus")); ks[i].classList.add("haupt", "haupt-fokus");
    klang.wahl();
    return;
  }
  if (zustand.laeuft) return;
  const n = seitenSpiele().length; if (!n) return;
  let i = zustand.gewaehlt;
  if (dx) {
    const neu = i + dx;
    if (neu < 0 || (dx > 0 && i % 4 === 3) || neu >= n) {
      if (blaettern(dx)) { waehle(dx > 0 ? 0 : Math.min(3, seitenSpiele().length - 1)); }
      return;
    }
    if (dx < 0 && i % 4 === 0) { if (blaettern(-1)) waehle(Math.min(3, seitenSpiele().length - 1)); return; }
    i = neu;
  }
  if (dy) { const neu = i + dy * 4; if (neu >= 0 && neu < n) i = neu; else if (dy > 0 && i < 4 && n > 4) i = n - 1; }
  if (i !== zustand.gewaehlt) { klang.wahl(); waehle(i); }
}

function bestaetigen() {
  if (window.tastenFang && window.tastenFang("ok")) return;
  const menue = [$("#dave-menue"), $("#kontext")].find(m => !m.classList.contains("versteckt"));
  if (menue) { const b = $("button.fokus", menue) || $("button", menue); b.click(); return; }
  const f = vordersteFenster();
  if (f) {
    const alle = $$(".knopfreihe .knopf:not(:disabled)", f);
    const k = $(".knopfreihe .knopf.haupt:not(:disabled)", f) || $(".knopfreihe .knopf[data-schliessen]", f)
      || (alle.length === 1 ? alle[0] : null);
    if (k) k.click();
    return;
  }
  // wie der 2. Klick: Spiel -> Info-Fenster; Ordner/Zurueck/Download -> oeffnen
  const s = gewaehltesSpiel(); if (!s) return;
  if (ist_pseudo(s)) starteSpiel(s); else { klang.klick(); spielInfo(s); }
}

/** Gamepad-Start bzw. Taste S: das markierte Spiel starten (oder das, dessen Info offen ist). */
function startTaste() {
  const menueOffen = [$("#dave-menue"), $("#kontext")].some(m => !m.classList.contains("versteckt"));
  if (menueOffen) return;
  const f = vordersteFenster();
  if (f) { if (f.dataset.id === "info") { const k = $(".knopfreihe .knopf.haupt", f); if (k) k.click(); } return; }
  const s = gewaehltesSpiel(); if (s && !ist_pseudo(s)) starteSpiel(s);
}

function zurueck() {
  if (window.tastenFang && window.tastenFang("zurueck")) return;
  const menueOffen = [$("#dave-menue"), $("#kontext")].some(m => !m.classList.contains("versteckt"));
  if (menueOffen) { menueSchliessen(); klang.zu(); return; }
  const f = vordersteFenster(); if (f) f._schliessen();
}

/** Taste zuerst ans Vollbild bzw. vorderste Fenster (f._taste), wie die eigenen Tasten am Miyoo.
    k: links rechts hoch runter a b x y lb rb lt rt start select – true = erledigt */
function fensterTaste(k) {
  if (window.jbVollbildTaste && $("#jb-vollbild")) return jbVollbildTaste(k);
  const menueOffen = [$("#dave-menue"), $("#kontext")].some(m => !m.classList.contains("versteckt"));
  if (menueOffen) return false;
  const f = vordersteFenster();
  return !!(f && f._taste && f._taste(k));
}

function menueTaste() {
  const f = vordersteFenster(); if (f && f.dataset.modal) return;
  daveMenue();
  const m = $("#dave-menue");
  if (!m.classList.contains("versteckt")) $("button", m).classList.add("fokus");
}

addEventListener("keydown", e => {
  klang.wecken();
  if (e.target.tagName === "INPUT" && ["text", "search"].includes(e.target.type) && !["Enter", "Escape", "ArrowUp", "ArrowDown"].includes(e.key)) return;
  const name = { ArrowLeft: "links", ArrowRight: "rechts", ArrowUp: "hoch", ArrowDown: "runter", Enter: "a", " ": "a",
    Escape: "b", PageUp: "lb", PageDown: "rb", F1: "select" }[e.key];
  if (name && fensterTaste(name)) { e.preventDefault(); return; }
  const tasten = {
    ArrowLeft: () => bewege(-1, 0), ArrowRight: () => bewege(1, 0),
    ArrowUp: () => bewege(0, -1), ArrowDown: () => bewege(0, 1),
    Enter: bestaetigen, " ": bestaetigen, Escape: zurueck,
    PageDown: () => blaettern(1), PageUp: () => blaettern(-1),
    F1: menueTaste, Meta: menueTaste, i: () => { const s = gewaehltesSpiel(); if (s && !vordersteFenster()) spielInfo(s); },
  };
  if (tasten[e.key]) { e.preventDefault(); tasten[e.key](); }
});

// Gamepad: Steuerkreuz/Stick bewegen, A = Info (wie 2. Klick), Start = Spiel starten, B zurueck,
// Select = Dave-Menue, LB/RB blaettern, Y = Info
const pad = { vorher: {}, wiederholung: {}, server: {} };
// Gamepad-Bruecke (padbruecke.py): Nicht jeder Kiosk-Browser meldet Gamepads an die Seite – dann
// liest der Server sie per evdev und schickt den Knopf-Zustand. Genommen nur ohne Browser-Gamepad.
function padStromStarten() {
  if (!window.EventSource) return;
  const q = new EventSource("/api/pad/strom");
  q.onmessage = e => { try { pad.server = JSON.parse(e.data) || {}; } catch (x) { pad.server = {}; } };
  q.onerror = () => { pad.server = {}; };          // Verbindung weg: nichts "haengt" gedrueckt (baut sich selbst neu auf)
}
function gamepadSchleife() {
  const pads = navigator.getGamepads ? [...navigator.getGamepads()].filter(Boolean) : [];
  const jetzt = performance.now();
  const gedrueckt = pads.length ? {} : Object.assign({}, pad.server);
  pads.forEach(g => {
    const knopf = i => g.buttons[i] && g.buttons[i].pressed;
    const ax = g.axes[0] || 0, ay = g.axes[1] || 0;
    gedrueckt.links ||= knopf(14) || ax < -0.6;
    gedrueckt.rechts ||= knopf(15) || ax > 0.6;
    gedrueckt.hoch ||= knopf(12) || ay < -0.6;
    gedrueckt.runter ||= knopf(13) || ay > 0.6;
    gedrueckt.a ||= knopf(0); gedrueckt.b ||= knopf(1); gedrueckt.x ||= knopf(2); gedrueckt.y ||= knopf(3);
    gedrueckt.lb ||= knopf(4); gedrueckt.rb ||= knopf(5); gedrueckt.start ||= knopf(9); gedrueckt.select ||= knopf(8);
    gedrueckt.lt ||= knopf(6); gedrueckt.rt ||= knopf(7);
  });
  if (Object.values(gedrueckt).some(Boolean)) letzteEingabe = Date.now() / 1000;   // zaehlt als Bedienung
  const vkb = typeof tastatur !== "undefined" && tastatur.offen();
  if (typeof tastatur !== "undefined" && Object.values(gedrueckt).some(Boolean)) tastatur.padBenutzt();
  // Bildschirmtastatur offen: alle Knoepfe gehen an die Tastatur
  const aktionen = vkb ? Object.fromEntries(["links", "rechts", "hoch", "runter", "a", "b", "x", "y", "lb", "rb", "start", "select"]
    .map(k => [k, () => tastatur.pad(k)])) : {
    links: () => bewege(-1, 0), rechts: () => bewege(1, 0), hoch: () => bewege(0, -1), runter: () => bewege(0, 1),
    a: bestaetigen, b: zurueck, start: startTaste, select: menueTaste, lb: () => blaettern(-1), rb: () => blaettern(1),
    y: () => { const s = gewaehltesSpiel(); if (s && !vordersteFenster()) spielInfo(s); },
    x: () => { if (typeof tastatur !== "undefined") tastatur.fuerVorne(); },     // Bildschirmtastatur fuer das Textfeld
    lt: () => {}, rt: () => {},
  };
  // ein Fenster mit eigenen Tasten (z. B. DOS-Musik) bekommt sie zuerst
  if (!vkb) for (const k of Object.keys(aktionen)) { const f = aktionen[k]; aktionen[k] = () => { if (!fensterTaste(k)) f(); }; }
  // im Spiel schweigt das Gamepad hier – ausser die Bildschirmtastatur oder ein Fenster in der Pause ist offen
  if (!zustand.laeuft || vkb || (zustand.laeuft.pausiert && vordersteFenster())) {
    for (const [k, f] of Object.entries(aktionen)) {
      const war = pad.vorher[k], ist = gedrueckt[k];
      const richtung = ["links", "rechts", "hoch", "runter"].includes(k);
      if (ist && !war) { klang.wecken(); f(); pad.wiederholung[k] = jetzt + 400; }
      else if (ist && richtung && jetzt > pad.wiederholung[k]) { f(); pad.wiederholung[k] = jetzt + 140; }
    }
  }
  pad.vorher = gedrueckt;
  requestAnimationFrame(gamepadSchleife);
}

/* ================================================================ Start */

function verdrahten() {
  addEventListener("resize", skalieren);
  addEventListener("pointerdown", e => {
    klang.wecken();
    if (!e.target.closest(".menue") && !e.target.closest("#dave-knopf")) menueSchliessen();
  });
  addEventListener("contextmenu", e => e.preventDefault());
  $("#dave-knopf").onclick = () => { klang.klick(); daveMenue(); };
  $$("#dave-menue button").forEach(b => {
    b.onclick = () => { menueSchliessen(); klang.klick(); MENUE_AKTIONEN[b.dataset.aktion](); };
    b.onmouseenter = () => klang.hover();
  });
  menueSymbole();
  $("#zurueck").onclick = () => blaettern(-1);
  $("#weiter").onclick = () => blaettern(1);
  $("#schreibtisch").addEventListener("wheel", e => { if (!vordersteFenster()) blaettern(e.deltaY > 0 ? 1 : -1); }, { passive: true });
  // Leisten-Knoepfe: erster Klick oeffnet das Fenster, zweiter Klick schliesst es wieder
  const umschalten = (id, oeffnen) => () => {
    const offen = $(`.fenster[data-id="${id}"]:not(.geht)`);
    if (offen) { offen._schliessen(); return; }
    klang.klick(); oeffnen();
  };
  $("#ton-knopf").onclick = umschalten("ton", () => tonFenster());
  $("#wlan-knopf").onclick = umschalten("wlan", () => wlanFenster());
  $("#bt-knopf").onclick = umschalten("bt", () => btFenster());
  $("#cd-knopf").onclick = umschalten("cd", () => cdKnopfMenue());
  $("#disk-knopf").onclick = umschalten("diskette", () => diskKnopfMenue());
  $("#usb-knopf").onclick = umschalten("dateien", () => { if (zustand.usb[0]) dateiFenster("usb:" + zustand.usb[0].geraet); });
  $("#laeuft-beenden").onclick = async () => { await api("/api/beenden", {}); versteckeLaeuft(); nachInstallation(); };
  $("#laeuft-pause").onclick = () => pausieren();
}

async function hochfahren() {
  skalieren();
  // Erkennungsmelodie (auf der Dave Box darf der Browser sofort Ton abspielen)
  klang.wecken(); if (klang.kontext() && klang.kontext().state === "running") klang.hallo();
  verdrahten();
  padStromStarten();
  uhr(); setInterval(uhr, 5000);
  try { await ladeSpiele(); } catch (e) { meldung("Dave Box", "Die Spieleliste konnte nicht geladen werden: " + e.message, true); }
  await statusHolen();
  setInterval(statusHolen, 1000);
  requestAnimationFrame(gamepadSchleife);
  setTimeout(() => { $("#start").classList.add("weg"); setTimeout(() => $("#start").remove(), 600); }, 1900);
}

hochfahren();
