/* ================================================================ CD-Laufwerk
   Einlegen beim Start, Wechseln im Spiel, Auswerfen nach dem Spiel – mit Animation,
   echtem Laufwerksgeraeusch und Symbol in der Leiste. */

/* ---------- Animation ---------- */
// Name und Cover des laufenden Spiels (fuer CD-Aufdruck und Disketten-Etikett).
// Beim Auswerfen laeuft das Spiel schon nicht mehr – dann gilt das zuletzt bekannte.
let laufwerkSpielZuletzt = null;
function laufwerkSpiel() {
  const l = zustand.laeuft;
  if (l) {
    const s = (zustand.spiele || []).find(x => x.id === l.id);
    laufwerkSpielZuletzt = { name: (s && s.name) || l.name || "", cover: s && s.icon ? s.icon + "?v=" + (s.icon_zeit || "") : null,
                             scheiben: (s && s.scheiben) || [] };
  }
  return laufwerkSpielZuletzt || { name: "", cover: null, scheiben: [] };
}

// Foto der echten CD/Diskette (von LaunchBox), passend zur Nummer – oder null
function scheibenFoto(spiel, art, nummer) {
  const fotos = (spiel.scheiben || []).filter(x => x.art === art);
  if (!fotos.length) return null;
  const i = Math.max(0, (parseInt(nummer, 10) || 1) - 1) % fotos.length;
  return fotos[i];
}

function scheibenNummer(text, gesamt) {
  const m = String(text || "").match(/(\d+)(?!.*\d)/);
  return m && (gesamt === undefined || gesamt > 1) ? m[1] : "";
}

// Aufdruck: echtes Cover, sonst wie frueher mit schwarzem Filzstift beschriftet
function beschriften(feld, spiel, nummer, wort) {
  // am schoensten: das Foto der echten Scheibe
  const foto = scheibenFoto(spiel, wort === "CD" ? "cd" : "diskette", nummer);
  const traeger = wort === "CD" ? feld : (feld.closest(".dk-disk") || feld);
  traeger.classList.toggle("mit-scan", !!foto);
  if (foto) traeger.style.setProperty("--scan", `url("${foto.url}")`);
  // Foto mit Schieber unten: drehen, damit der Schieber zuerst ins Laufwerk geht (wie beim Original)
  traeger.classList.toggle("gedreht", !!(foto && foto.stehend && wort !== "CD"));
  feld.classList.toggle("mit-cover", !!spiel.cover);
  if (spiel.cover) feld.style.setProperty("--cover", `url("${spiel.cover}")`);
  // mit Filzstift schreibt man nur den Kurznamen: "Monkey Island 2: LeChuck's Revenge" -> "Monkey Island 2"
  $("b", feld).textContent = (spiel.name || wort).split(/\s*[:–]\s+|\s+-\s+/)[0];
  $("span", feld).textContent = nummer ? `${wort.toUpperCase()} ${nummer}` : "";
}

/* Klassisches beiges Schubladen-Laufwerk der 90er – dieselbe Zeichnung wie auf dem Miyoo
   (miyoo/oberflaeche/main.c, cd_bild): Schublade fährt heraus, die CD wird hineingelegt, Schublade
   zu, Leuchte blinkt. Gezeichnet auf ein 640×480-Canvas, Geräusche aus web/klang (CC0, freesound). */
const CD = { R: 118, RY: 40, SCHLITZ: 236, W: 640, H: 480 };
const cdTon = {};
function cdGeraeusch(art) {
  klang.wecken();
  const ctx = klang.kontext(), ziel = klang.geraeuschZiel();
  if (!ctx || zustand.stumm) return;
  const datei = art === "aus" ? "klang/cd_aus.wav" : "klang/cd_ein.wav";
  const spielen = buf => { const q = ctx.createBufferSource(), g = ctx.createGain(); g.gain.value = 1.3;
                           q.buffer = buf; q.connect(g).connect(ziel); q.start(); };
  if (cdTon[datei]) return spielen(cdTon[datei]);
  fetch(datei).then(r => r.arrayBuffer()).then(b => ctx.decodeAudioData(b))
    .then(buf => { cdTon[datei] = buf; spielen(buf); }).catch(() => {});
}
klang.laufwerk = cdGeraeusch;

const sanft = t => { t = Math.max(0, Math.min(1, t)); return t * t * (3 - 2 * t); };
function cdZustand(einlegen, t) {
  if (einlegen) return { auf: t < 1.3 ? sanft(t / 0.45) : 1 - sanft((t - 1.3) / 0.55),
                         hoch: 1 - sanft((t - 0.45) / 0.6), led: t > 1.85 && (Math.floor(t * 8) & 1) };
  return { auf: sanft((t - 0.3) / 0.5), hoch: 0, led: t < 0.3 && (Math.floor(t * 8) & 1) };
}

function cdZeichner(c) {
  const g = c.getContext("2d", { willReadFrequently: true });
  const hx = n => "#" + n.toString(16).padStart(6, "0");
  const rgba = (f, a = 255) => typeof f === "string" ? f : `rgba(${f[0]},${f[1]},${f[2]},${a / 255})`;
  const re = (x, y, w, h, f, a) => { if (w <= 0 || h <= 0) return; g.fillStyle = rgba(f, a); g.fillRect(x, y, w, h); };
  const rund = (x, y, w, h, r, f, a) => { g.fillStyle = rgba(f, a); g.beginPath(); g.roundRect(x, y, w, h, r); g.fill(); };
  const rahmen = (x, y, w, h, r, f) => { g.strokeStyle = rgba(f); g.lineWidth = 1; g.beginPath(); g.roundRect(x + .5, y + .5, w - 1, h - 1, r); g.stroke(); };
  const kreis = (x, y, r, f, a) => { g.fillStyle = rgba(f, a); g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); };
  const verlauf = (x, y, w, h, o, u) => { const v = g.createLinearGradient(0, y, 0, y + h); v.addColorStop(0, o); v.addColorStop(1, u); g.fillStyle = v; g.fillRect(x, y, w, h); };
  const ellipse = (cx, cy, rx, ry, f, ymin, ymax, a = 255) => {
    g.save(); g.beginPath(); g.rect(0, ymin, CD.W, ymax - ymin); g.clip();
    g.fillStyle = rgba(f, a); g.beginPath(); g.ellipse(cx, cy, rx, ry, 0, 0, 7); g.fill(); g.restore();
  };
  // CD flach liegend, Pixel für Pixel wie eine echte gepresste Scheibe (Loch, klarer Ring, Spiegel, Aufdruck)
  function scheibe(cx, cy, skala, minY, vorne, cover) {
    const RR = Math.round(CD.R * skala), RYY = Math.round(CD.RY * skala), k = RR / RYY;
    const x0 = cx - RR, y0 = Math.max(0, minY, cy - RYY), y1 = Math.min(vorne, CD.H, cy + RYY + 4);
    if (y1 <= y0) return;
    const bild = g.getImageData(x0, y0, 2 * RR + 1, y1 - y0), p = bild.data;
    for (let y = y0; y < y1; y++) for (let x = cx - RR; x <= cx + RR; x++) {
      const dx = x - cx, dy = (y - cy) * k, rr = dx * dx + dy * dy, i = ((y - y0) * bild.width + (x - x0)) * 4;
      let R, G, B;
      if (rr > RR * RR) {
        const dy2 = (y - 3 - cy) * k;
        if (y > cy && dx * dx + dy2 * dy2 <= RR * RR) { R = 120; G = 124; B = 134; } else continue;
      } else {
        const r = Math.sqrt(rr) / RR;
        if (r < 0.125) continue;
        if (r < 0.275) {                                  // durchsichtig: Untergrund schimmert durch
          const a = p[i + 3] / 255;
          R = (p[i] * a + 11 * (1 - a) + 200) / 2; G = (p[i + 1] * a + 22 * (1 - a) + 206) / 2; B = (p[i + 2] * a + 38 * (1 - a) + 214) / 2;
          if (r > 0.26 || r < 0.14) { R -= 30; G -= 30; B -= 30; }
        } else if (r < 0.38 || !cover) {                  // Spiegel mit Regenbogen
          const w = Math.atan2(dy, dx), h = w * 2 + r * 6, glanz = 0.5 + 0.5 * Math.cos(2 * w - 0.9);
          const basis = 178 + 60 * glanz;
          R = basis + 28 * Math.sin(h); G = basis + 28 * Math.sin(h + 2.1); B = basis + 28 * Math.sin(h + 4.2) + 8;
          if (r > 0.37 && cover) { R -= 40; G -= 40; B -= 40; }
        } else if (r > 0.975) { R = 168; G = 172; B = 182; }
        else {                                            // Aufdruck: Cover, Licht von links oben
          const sx = Math.min(cover.w - 1, Math.max(0, Math.floor((dx + RR) * cover.w / (2 * RR))));
          const sy = Math.min(cover.h - 1, Math.max(0, Math.floor((dy + RR) * cover.h / (2 * RR))));
          const j = (sy * cover.w + sx) * 4, licht = 0.9 + 0.18 * (-dx - dy) / (2 * RR);
          R = cover.d[j] * licht; G = cover.d[j + 1] * licht; B = cover.d[j + 2] * licht;
        }
      }
      p[i] = R; p[i + 1] = G; p[i + 2] = B; p[i + 3] = 255;
    }
    g.putImageData(bild, x0, y0);
  }
  return function bild(auf, hoch, led, name, cover, zeile) {
    g.clearRect(0, 0, CD.W, CD.H);
    const X0 = 130, X1 = 510, OBEN = 150, VORN = 196, UNTEN = 300, TX0 = 150, TX1 = 490, TY = 210, TH = 40, M = CD.W / 2;
    const O = Math.round(auf * 150);
    for (let y = OBEN; y < VORN; y++) {                  // Blechdeckel mit Aufkleber
      const q = (y - OBEN) / (VORN - OBEN), xa = 168 + Math.round((X0 - 168) * q), xb = 472 + Math.round((X1 - 472) * q);
      const hell = 206 + Math.round(20 * q);
      re(xa, y, xb - xa, 1, [hell, hell - 2, hell - 8]);
    }
    re(262, 160, 110, 14, hx(0xf1d56b)); re(300, 162, 56, 5, hx(0xfaf7ee)); re(278, 168, 40, 3, hx(0x9a8a4a));
    verlauf(X0, VORN, X1 - X0, UNTEN - VORN, "#eee9dc", "#d6cfbd");
    re(X0, VORN, X1 - X0, 1, "#fdfbf5");
    rahmen(X0, VORN, X1 - X0, UNTEN - VORN, 3, "#9d9686");
    rund(TX0 - 3, TY - 3, TX1 - TX0 + 6, TH + 8, 4, "#b9b19c");
    if (O > 0) re(TX0, TY, TX1 - TX0, TH, "#151412");
    kreis(176, 274, 6, "#6e675a"); kreis(176, 274, 3, "#2a2722");
    rund(206, 268, 18, 12, 2, "#6e675a"); rund(210, 271, 10, 6, 1, "#3a3631");
    g.textBaseline = "top"; g.textAlign = "left";
    g.fillStyle = "#5d574a"; g.font = "12px DejaVu Sans, sans-serif"; g.fillText("COMPACT", 372, 260);
    g.fillStyle = "#4a4539"; g.font = "bold 14px DejaVu Sans, sans-serif"; g.fillText("disc", 372, 272);
    kreis(426, 279, 3, led ? "#6dff4a" : "#33402b");
    if (led) kreis(426, 279, 7, [0x6d, 0xff, 0x4a], 60);
    rund(442, 268, 46, 20, 5, "#cfc7b2"); rahmen(442, 268, 46, 20, 5, "#6e675a");
    for (let j = 0; j < 5; j++) re(465 - j, 255 + j, 2 * j + 1, 1, "#4a4539");
    re(460, 261, 11, 2, "#4a4539");
    if (O > 0) {                                         // Schublade: schwarz, Mulden, Laserschlitz, Drehteller
      const vorne = TY + O, SX0 = TX0 + 12, SX1 = TX1 - 12, S = CD.SCHLITZ;
      re(SX0, S, SX1 - SX0, vorne - S, "#26262a"); re(SX0, S, 2, vorne - S, "#3c3c42"); re(SX1 - 2, S, 2, vorne - S, "#19191c");
      const cy = vorne - CD.RY - 12;
      ellipse(M, cy, CD.R + 8, CD.RY + 3, "#3a3a40", S, vorne);
      ellipse(M, cy + 1, CD.R + 7, CD.RY + 2, "#1c1c1f", S, vorne);
      ellipse(M, cy, CD.R * 2 / 3 + 2, CD.RY * 2 / 3 + 1, "#34343a", S, vorne);
      ellipse(M, cy + 1, CD.R * 2 / 3, CD.RY * 2 / 3, "#151517", S, vorne);
      const lx0 = M - 22, lx1 = M + 22, bis = Math.min(cy, vorne);
      re(lx0, S, lx1 - lx0, bis - S, "#060607"); re(lx0 + 6, S, 2, bis - S, "#4a4d55"); re(lx1 - 8, S, 2, bis - S, "#4a4d55");
      re(lx0 - 1, S, 1, Math.max(0, cy - S), "#3a3a40");
      const ly = cy - CD.RY / 2 - 4;
      if (ly > S + 4 && ly < vorne) {
        ellipse(M, ly, 13, 6, "#3d4048", S, vorne); ellipse(M, ly, 7, 3, "#1d2c66", S, vorne); ellipse(M - 2, ly - 1, 2, 1, "#b9c8ff", S, vorne);
      }
      ellipse(M, cy, CD.R / 4, CD.RY / 4 + 1, "#060607", S, vorne);
      ellipse(M, cy + 2, CD.R / 7, CD.RY / 7 + 1, "#55585f", S, vorne);
      ellipse(M, cy + 1, CD.R / 16, CD.RY / 16 + 1, "#8b8f98", S, vorne);
      if (hoch > 0.001 && hoch < 0.999)                  // Schatten der schwebenden CD
        ellipse(M, cy + 6, CD.R * (1 + 0.25 * hoch), CD.RY, [5, 5, 6], S, vorne, 150 * (1 - hoch));
      if (hoch < 0.999) scheibe(M, cy - Math.round(hoch * 300), 1 + 0.15 * hoch, hoch > 0.001 ? 0 : S, vorne, cover);
    }
    rund(TX0, TY + O, TX1 - TX0, TH, 3, "#e2dbc7");      // Schubladenblende
    verlauf(TX0 + 2, TY + O + 2, TX1 - TX0 - 4, TH - 4, "#ece6d4", "#d9d1bb");
    re(TX0 + 2, TY + O + TH - 2, TX1 - TX0 - 4, 1, "#a59d88");
    g.textAlign = "center"; g.fillStyle = "#fff"; g.font = "bold 20px DejaVu Sans, sans-serif";
    g.fillText(name, M, 408, CD.W - 40);
    g.fillStyle = "#d8d2c4"; g.font = "15px DejaVu Sans, sans-serif"; g.fillText(zeile, M, 438, CD.W - 40);
  };
}

// Cover als Pixel (für den Aufdruck); null, wenn es keins gibt oder es nicht lädt
function cdCover(url) {
  return new Promise(fertig => {
    if (!url) return fertig(null);
    const b = new Image();
    b.onload = () => {
      try {
        const c = document.createElement("canvas"); c.width = c.height = 240;
        const g = c.getContext("2d"), s = Math.max(240 / b.width, 240 / b.height);
        g.fillStyle = "#222"; g.fillRect(0, 0, 240, 240);
        g.drawImage(b, (240 - b.width * s) / 2, (240 - b.height * s) / 2, b.width * s, b.height * s);
        fertig({ w: 240, h: 240, d: g.getImageData(0, 0, 240, 240).data });
      } catch (e) { fertig(null); }
    };
    b.onerror = () => fertig(null);
    b.src = url;
  });
}

async function cdAnimation(art, text, unten) {
  $$(".cd-anim").forEach(x => x.remove());
  const spiel = laufwerkSpiel(), einlegen = art !== "aus";
  const l = zustand.laeuft, nr = scheibenNummer(text, l && l.cds ? l.cds.length : undefined);
  const name = (spiel.name || "").split(/\s*[:–]\s+|\s+-\s+/)[0];
  const zeile = tr(einlegen ? (nr ? `CD ${nr} wird eingelegt …` : "CD wird eingelegt …")
                            : unten && unten !== "ausgeworfen" ? "CD " + unten : "CD ausgeworfen");
  const a = el(`<div class="cd-anim"><canvas width="${CD.W}" height="${CD.H}"></canvas></div>`);
  $("#buehne").appendChild(a);
  const cover = await cdCover(spiel.cover);
  const zeichne = cdZeichner($("canvas", a)), dauer = einlegen ? 2800 : 1700, start = performance.now();
  cdGeraeusch(einlegen ? "ein" : "aus");
  const schritt = jetzt => {
    if (!a.isConnected) return;
    const t = (jetzt - start) / 1000, z = cdZustand(einlegen, Math.min(t, dauer / 1000));
    zeichne(z.auf, z.hoch, z.led, name, cover, zeile);
    if (t * 1000 < dauer) requestAnimationFrame(schritt);
    else { a.classList.add("weg"); setTimeout(() => a.remove(), 400); }
  };
  requestAnimationFrame(schritt);
}

/* ---------- Zustand waehrend des Spiels ---------- */
let laufwerkZuletzt = { seit: null, pos: null, wechsel: null };

function aktuelleCd(l) {
  if (!l || !l.cds || !l.cds.length) return null;
  const nr = l.cd_reihe[l.cd_pos];
  return { nr, titel: l.cds[nr], rolle: (l.cd_rollen || [])[nr] };
}

function laufwerkAktualisieren(l) {
  const knopf = $("#cd-knopf"), feld = $(".laeuft-cd");
  const cd = aktuelleCd(l);
  diskAktualisieren(l, feld);
  if (knopf) {
    knopf.classList.toggle("versteckt", !cd);
    knopf.style.backgroundImage = `url(${SYMBOLE.cd})`;
    knopf.title = cd ? `Im Laufwerk: ${cd.titel}` + (l.cds.length > 1 ? " (Klick: CD wechseln)" : "") : "";
  }
  if (feld) {
    $$(":scope > :not(.laeuft-disk)", feld).forEach(x => x.remove());
    if (cd) {
      const z = el(`<div class="laeuft-cd-zeile"><img class="art"><span></span></div>`);
      $("img", z).src = SYMBOLE.cd; $("span", z).textContent = "Im Laufwerk: " + cd.titel;
      feld.appendChild(z);
      if (l.cds.length > 1) {
        const r = el(`<div class="laeuft-cd-knoepfe"></div>`);
        l.cds.forEach((t, nr) => {
          const b = document.createElement("button"); b.className = "knopf" + (nr === cd.nr ? " gedrueckt" : "");
          b.textContent = `CD ${nr + 1}`; b.title = t;
          b.onclick = () => cdWechseln(nr);
          r.appendChild(b);
        });
        feld.appendChild(r);
        feld.appendChild(el(`<div class="laeuft-cd-tipp">Im Spiel: Strg + F4 oder Gamepad Select + R1 = nächste CD</div>`));
      }
    }
  }
  if (!cd) return;
  // Animation beim Einlegen und bei jedem Wechsel
  if (laufwerkZuletzt.seit !== l.seit) {
    laufwerkZuletzt = { seit: l.seit, pos: l.cd_pos, wechsel: l.cd_wechsel || null };
    cdAnimation("ein", cd.titel, "wird eingelegt");
  } else if (laufwerkZuletzt.pos !== l.cd_pos || laufwerkZuletzt.wechsel !== (l.cd_wechsel || null)) {
    laufwerkZuletzt.pos = l.cd_pos; laufwerkZuletzt.wechsel = l.cd_wechsel || null;
    cdAnimation("wechsel", cd.titel, "eingelegt");
  }
}

async function cdWechseln(nr) {
  klang.klick();
  try {
    const l = await api("/api/cd", { nr });
    zustand.laeuft = l;
    laufwerkAktualisieren(l);
  } catch (e) { meldung("CD wechseln", e.message, true); }
}

function cdKnopfMenue() {
  const l = zustand.laeuft;
  if (!l || !l.cds || !l.cds.length) return;
  const cd = aktuelleCd(l);
  const d = el(`<div><p style="margin-top:0">Im Laufwerk: <b class="kein-tr"></b></p><div class="liste" style="height:auto;max-height:300px"></div></div>`);
  $("b", d).textContent = cd.titel;
  const liste = $(".liste", d);
  l.cds.forEach((t, nr) => {
    const b = el(`<button><img class="art"><span class="dname kein-tr"></span><span class="dgroesse"></span></button>`);
    const foto = scheibenFoto(laufwerkSpiel(), "cd", nr + 1);
    $("img", b).src = foto ? foto.url : SYMBOLE.cd; if (foto) $("img", b).classList.add("scheibe-foto");
    $(".dname", b).textContent = t;
    $(".dgroesse", b).textContent = nr === cd.nr ? "im Laufwerk" : { installation: "Installation", filme: "Filme", spiel: "Spiel", daten: "" }[(l.cd_rollen || [])[nr]] || "";
    if (nr === cd.nr) b.classList.add("gewaehlt");
    b.onclick = () => { f._schliessen(); if (nr !== cd.nr) cdWechseln(nr); };
    liste.appendChild(b);
  });
  const f = fenster({ titel: "CD-Laufwerk", inhalt: d, breite: 700, id: "cd", knoepfe: [{ text: "Schließen" }] });
}

/* ---------- nach dem Spiel ---------- */
function laufwerkAuswurf(a) {
  laufwerkZuletzt = { seit: null, pos: null, wechsel: null };
  const knopf = $("#cd-knopf"); if (knopf) knopf.classList.add("versteckt");
  const dk = $("#disk-knopf"); if (dk) dk.classList.add("versteckt");
  $$('.fenster[data-id="diskette"], .fenster[data-id="cd"]').forEach(f => f._schliessen && f._schliessen());
  diskZuletzt = { seit: null, pos: null, wechsel: null };
  if (a.cd) cdAnimation("aus", a.cd, a.stick ? "ausgeworfen – der USB-Stick kann jetzt entfernt werden" : "ausgeworfen");
  else if (a.diskette) diskAnimation("aus", a.diskette, a.stick ? "ausgeworfen – der USB-Stick kann jetzt entfernt werden" : "ausgeworfen");
  else if (a.stick) {
    klang.usb();
    meldung("USB-Stick", "Das Spiel ist beendet. Der USB-Stick kann jetzt entfernt werden.");
  }
}

/* ================================================================ Diskettenlaufwerk
   Wie beim CD-Laufwerk: Symbol in der Leiste, Fenster zum Wechseln, Animation
   (3,5-Zoll-Laufwerk, die Diskette rutscht in den Schlitz) und das typische Rattern. */

klang.diskette = function (art) {
  klang.wecken();
  const ctx = klang.kontext(), ziel = klang.geraeuschZiel();
  if (!ctx) return;
  const t0 = ctx.currentTime;
  const klack = (start, laut = 0.3, hoch = 2200) => {
    const n = ctx.createBuffer(1, ctx.sampleRate * 0.03, ctx.sampleRate), d = n.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / d.length, 5);
    const q = ctx.createBufferSource(), g = ctx.createGain(), f = ctx.createBiquadFilter();
    q.buffer = n; f.type = "bandpass"; f.frequency.value = hoch; g.gain.value = laut;
    q.connect(f).connect(g).connect(ziel); q.start(t0 + start);
  };
  // Schrittmotor des Lesekopfs: kurze, harte Tick-Folgen ("rrrt  rrt")
  const rattern = (start, schritte, abstand) => {
    for (let i = 0; i < schritte; i++) {
      const o = ctx.createOscillator(), g = ctx.createGain(), s = t0 + start + i * abstand;
      o.type = "square"; o.frequency.value = 95 + (i % 3) * 18;
      g.gain.setValueAtTime(0.0001, s); g.gain.linearRampToValueAtTime(0.05, s + 0.004);
      g.gain.exponentialRampToValueAtTime(0.0001, s + abstand * 0.8);
      o.connect(g).connect(ziel); o.start(s); o.stop(s + abstand);
    }
  };
  const motor = (start, dauer) => {
    const o = ctx.createOscillator(), g = ctx.createGain(), f = ctx.createBiquadFilter();
    o.type = "sawtooth"; o.frequency.value = 52; f.type = "lowpass"; f.frequency.value = 400;
    g.gain.setValueAtTime(0.0001, t0 + start); g.gain.linearRampToValueAtTime(0.02, t0 + start + 0.15);
    g.gain.setValueAtTime(0.02, t0 + start + dauer - 0.2); g.gain.linearRampToValueAtTime(0.0001, t0 + start + dauer);
    o.connect(f).connect(g).connect(ziel); o.start(t0 + start); o.stop(t0 + start + dauer + 0.05);
  };
  if (art === "aus") { klack(0, 0.25, 1500); klack(0.12, 0.4, 2600); }
  else { klack(0.55, 0.35, 1800); klack(0.78, 0.45, 2800); motor(0.9, 1.0); rattern(1.0, 7, 0.035); rattern(1.45, 4, 0.05); }
};

function diskAnimation(art, text, unten) {
  $$(".cd-anim").forEach(x => x.remove());
  const nr = (String(text).match(/\d+/) || [""])[0];
  const a = el(`<div class="cd-anim dk-anim ${art}">
      <div class="cd-laufwerk"><div class="cd-welt">
        <div class="cd-oben"></div><div class="cd-seite"></div>
        <div class="dk-disk"><div class="dk-schieber"><i></i></div><div class="dk-etikett"><b class="kein-tr"></b><span></span></div></div>
        <div class="cd-front dk-front"><div class="dk-schlitz"><div class="dk-klappe"></div></div><div class="cd-led"></div><div class="dk-auswurf"></div></div>
      </div></div>
      <div class="cd-text kein-tr"></div><div class="cd-unten"></div></div>`);
  beschriften($(".dk-etikett", a), laufwerkSpiel(), nr, "Disk");
  $(".cd-text", a).textContent = text || "";
  $(".cd-unten", a).textContent = unten || "";
  $("#buehne").appendChild(a);
  klang.diskette(art === "aus" ? "aus" : "ein");
  setTimeout(() => a.classList.add("weg"), art === "aus" ? 2100 : 2300);
  setTimeout(() => a.remove(), art === "aus" ? 2500 : 2700);
}

let diskZuletzt = { seit: null, pos: null, wechsel: null };

function aktuelleDiskette(l) {
  if (!l || !l.disketten || !l.disketten.length) return null;
  return { nr: l.disk_pos || 0, titel: l.disketten[l.disk_pos || 0] };
}

function diskAktualisieren(l, feld) {
  const knopf = $("#disk-knopf");
  const dk = aktuelleDiskette(l);
  if (knopf) {
    knopf.classList.toggle("versteckt", !dk);
    knopf.style.backgroundImage = `url(${SYMBOLE.diskette})`;
    knopf.title = dk ? `Im Laufwerk A: ${dk.titel}` + (l.disketten.length > 1 ? " (Klick: Diskette wechseln)" : "") : "";
  }
  if (feld) {
    let z = $(".laeuft-disk", feld);
    if (!dk) { if (z) z.remove(); }
    else {
      if (!z) { z = el(`<div class="laeuft-disk"></div>`); feld.prepend(z); }
      z.innerHTML = "";
      const zeile = el(`<div class="laeuft-cd-zeile"><img class="art"><span></span></div>`);
      $("img", zeile).src = SYMBOLE.diskette; $("span", zeile).textContent = "Laufwerk A: " + dk.titel;
      z.appendChild(zeile);
      if (l.disketten.length > 1) {
        const r = el(`<div class="laeuft-cd-knoepfe"></div>`);
        l.disketten.forEach((t, nr) => {
          const b = document.createElement("button"); b.className = "knopf" + (nr === dk.nr ? " gedrueckt" : "");
          b.textContent = `Diskette ${nr + 1}`;
          b.onclick = () => diskWechseln(nr);
          r.appendChild(b);
        });
        z.appendChild(r);
      }
    }
  }
  if (!dk) return;
  if (diskZuletzt.seit !== l.seit) {
    diskZuletzt = { seit: l.seit, pos: l.disk_pos, wechsel: l.disk_wechsel || null };
    // beim Start nur animieren, wenn keine CD-Animation laeuft
    if (!aktuelleCd(l)) diskAnimation("ein", dk.titel, "wird eingelegt");
  } else if (diskZuletzt.pos !== l.disk_pos || diskZuletzt.wechsel !== (l.disk_wechsel || null)) {
    diskZuletzt.pos = l.disk_pos; diskZuletzt.wechsel = l.disk_wechsel || null;
    diskAnimation("wechsel", dk.titel, "eingelegt");
  }
}

async function diskWechseln(nr) {
  klang.klick();
  try {
    const l = await api("/api/diskette", { nr });
    zustand.laeuft = l;
    laufwerkAktualisieren(l);
  } catch (e) { meldung("Diskette wechseln", e.message, true); }
}

function diskKnopfMenue() {
  const l = zustand.laeuft;
  if (!l || !l.disketten || !l.disketten.length) return;
  const dk = aktuelleDiskette(l);
  const d = el(`<div><p style="margin-top:0">Im Laufwerk A: <b class="kein-tr"></b></p><div class="liste" style="height:auto;max-height:300px"></div>
      <p class="laeuft-cd-tipp" style="margin-bottom:0">Tipp: Wechseln, sobald das Spiel nach der nächsten Diskette fragt – dann Enter drücken.</p></div>`);
  $("b", d).textContent = dk.titel;
  const liste = $(".liste", d);
  l.disketten.forEach((t, nr) => {
    const b = el(`<button><img class="art"><span class="dname kein-tr"></span><span class="dgroesse"></span></button>`);
    const foto = scheibenFoto(laufwerkSpiel(), "diskette", nr + 1);
    $("img", b).src = foto ? foto.url : SYMBOLE.diskette; if (foto) $("img", b).classList.add("scheibe-foto");
    $(".dname", b).textContent = t;
    $(".dgroesse", b).textContent = nr === dk.nr ? "im Laufwerk" : "";
    if (nr === dk.nr) b.classList.add("gewaehlt");
    b.onclick = () => { f._schliessen(); if (nr !== dk.nr) diskWechseln(nr); };
    liste.appendChild(b);
  });
  const f = fenster({ titel: "Diskettenlaufwerk A:", inhalt: d, breite: 700, id: "diskette", knoepfe: [{ text: "Schließen" }] });
}
