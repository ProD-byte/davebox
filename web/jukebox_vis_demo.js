/* ================================================================ „Dave-Box-Demo“ fuer „♫ DOS-Musik“
   Eine richtige DOS-Demo wie 1993, im Takt der Musik. Erst bootet der Textmodus (C:\DAVEBOX>demo.exe),
   dann laufen die grossen Effekte der Demoszene nacheinander, Szenenwechsel auf dem Bass mit Blitz:
     Copper-Balken mit Sinus-Laufschrift · Achterbahn-Fahrt (Ich-Sicht, Steilkurven, Schraubenrollen) · Glenz-Stern (durchsichtiger 3D-Vektorkoerper, waechst im Bass)
     Rotozoomer mit Dave-Box-Kacheln · Twister vor Moiré-Ringen · Voxel-Landschaft (Sturzflug durch Taeler)
     Metaballs mit Palettenrotation · Shadebobs im Kaleidoskop · Wasser-Wellen ueber dem Logo
     Lebensbaum (waechst vom Keim zum bluehenden Baum, Schub bei jedem Bassschlag)
   Zwischen den Szenen kommt das Dave-Box-Logo herein: gezoomt, wackelnd oder aus Pixeln, die explodieren.
   Gerechnet wird in halber Aufloesung (160×100 im Vollbild, 160×45 im Player) und gross gezogen,
   Logo und Laufschrift in 320×200 – pixelig wie VGA und leicht genug fuer den Pi. */
"use strict";

(function () {
  const SCHRIFT = '"DejaVu Sans", "Segoe UI", "Trebuchet MS", sans-serif';
  const GELB = [255, 210, 63], ROT = [226, 70, 43], DUNKELROT = [107, 26, 16], NACHT = [11, 22, 38];
  const rgb = (r, g, b) => (255 << 24 | (b & 255) << 16 | (g & 255) << 8 | (r & 255)) >>> 0;
  const kl = v => v < 0 ? 0 : v > 255 ? 255 : v;
  const R_ = c => c & 255, G_ = c => (c >> 8) & 255, B_ = c => (c >> 16) & 255;

  /** Farbverlauf aus Stuetzpunkten [pos 0..255, r, g, b] -> 256 Farben */
  function verlauf(stuetzen) {
    const p = new Uint32Array(256);
    for (let i = 0; i < 256; i++) {
      let k = 0;
      while (k < stuetzen.length - 2 && stuetzen[k + 1][0] < i) k++;
      const a = stuetzen[k], b = stuetzen[k + 1], t = Math.max(0, Math.min(1, (i - a[0]) / Math.max(1, b[0] - a[0])));
      p[i] = rgb(a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t, a[3] + (b[3] - a[3]) * t);
    }
    return p;
  }
  const PAL_BOB = verlauf([[0, 0, 0, 0], [60, 10, 20, 90], [130, 200, 40, 160], [200, 255, 210, 63], [255, 255, 255, 255]]);
  const PAL_META = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    const a = i / 256 * Math.PI * 2;
    PAL_META[i] = rgb(128 + 127 * Math.sin(a), 128 + 127 * Math.sin(a + 2.1), 128 + 127 * Math.sin(a + 4.2));
  }

  /* ---------------------------------------------------------------- Klang und Ablauf (einmal pro Bild) */
  const S = { letzt: -9, zeit: -1, t: 0, bass: 0, mittel: 0.15, schlag: 0, neu: false, hoch: 0,
    baender: new Float32Array(6), intro: 0, szene: 0, szT: 0, logo: null, logoNr: 0, blitz: 0,
    camX: 60, camY: 60, camH: 120, winkel: 0, bahnS: 0, vy: 0, baum: 0,
    spitzen: new Float32Array(6).fill(0.2), mittelB: new Float32Array(6), anzahl: 0, flussLog: 0, vorher: null, fluss: 0, flussH: 0, seit: 9, kick: 0, funkeln: 0, hiNeu: false, dreh: 0, farbe: 0 };
  const BAENDER = [[0, 0.01], [0.01, 0.03], [0.03, 0.07], [0.07, 0.15], [0.15, 0.3], [0.3, 0.6]];
  const INTRO = 5, LOGO_DAUER = 3.3;

  function wechsel(i) {
    S.szene = (i + SZENEN.length) % SZENEN.length; S.szT = 0; S.blitz = 1; S.baum = 0;
    S.logo = SZENEN[S.szene].ohneLogo ? null : { art: ["zoom", "wackeln", "explosion"][S.logoNr++ % 3], t: 0 };
  }

  function klang(dt) {
    if (S.zeit === jbVis.t) return;
    if (jbVis.t - S.letzt > 0.6 || jbVis.t < S.letzt) { S.intro = 0; S.szene = 0; S.szT = 0; S.logo = null; S.logoNr = 0; }
    S.letzt = S.zeit = jbVis.t; S.t += dt;
    // Genaue Klanganalyse: jedes Band regelt seinen Pegel selbst nach (leise Stuecke schlagen genauso aus),
    // schneller Anstieg, kurzes Abklingen; Schlaege erkennt der spektrale Fluss (ploetzlicher Energiezuwachs).
    const f = jbVis.freq;
    let fluss = 0, flussHoch = 0;
    if (f) {
      if (!S.vorher || S.vorher.length !== f.length) S.vorher = new Uint8Array(f.length);
      const vb = S.vorher, nb = Math.max(2, Math.floor(f.length * 0.03)), h0 = Math.floor(f.length * 0.2), h1 = Math.floor(f.length * 0.5);
      for (let i = 0; i < nb; i++) { const d = f[i] - vb[i]; if (d > 0) fluss += d; }
      for (let i = h0; i < h1; i++) { const d = f[i] - vb[i]; if (d > 0) flussHoch += d; }
      fluss /= nb * 255; flussHoch /= (h1 - h0) * 255;
      vb.set(f);
    }
    for (let k = 0; k < 6; k++) {
      const roh = jbEnergie(BAENDER[k][0], BAENDER[k][1]);
      S.spitzen[k] = Math.max(roh, S.spitzen[k] - dt * 0.12, 0.1);
      S.mittelB[k] += (roh - S.mittelB[k]) * Math.min(1, dt * 1.2);     // Grundpegel: nur was darueber geht, zaehlt
      const boden = S.mittelB[k] * 0.92;
      const n = Math.min(1, Math.pow(Math.max(0, roh - boden) / Math.max(0.04, S.spitzen[k] - boden), 1.2));
      S.baender[k] = n > S.baender[k] ? n : Math.max(n, S.baender[k] - dt * 4);
    }
    const bass = Math.max(S.baender[0], S.baender[1]), hoch = (S.baender[4] + S.baender[5]) / 2;
    S.bass = bass > S.bass ? bass : Math.max(bass, S.bass - dt * 3.5);
    S.hoch = hoch > S.hoch ? hoch : Math.max(hoch, S.hoch - dt * 5);
    S.flussLog = fluss;
    S.fluss += (fluss - S.fluss) * Math.min(1, dt * 2.5);
    S.flussH += (flussHoch - S.flussH) * Math.min(1, dt * 2.5);
    S.seit += dt;
    S.neu = false; S.hiNeu = false;
    if (fluss > S.fluss * 1.5 + 0.012 && S.bass > 0.35 && S.seit > 0.16) { S.schlag = 1; S.kick = 1; S.neu = true; S.seit = 0; S.anzahl++; }
    if (flussHoch > S.flussH * 1.6 + 0.008 && S.hoch > 0.3) { S.hiNeu = true; S.funkeln = 1; }
    S.schlag = Math.max(0, S.schlag - dt * 3.2);
    S.kick = Math.max(0, S.kick - dt * 6);
    S.funkeln = Math.max(0, S.funkeln - dt * 8);
    S.dreh += dt * (0.5 + S.bass * 2.5 + S.kick * 3);                // Drehtempo folgt der Musik
    S.farbe += dt * (30 + S.bass * 260 + S.kick * 300);
    // Ablauf: Textmodus-Start, dann Szenen; gewechselt wird auf einem Bassschlag (spaetestens nach 14 s)
    if (S.intro < INTRO) { S.intro += dt; if (S.intro >= INTRO) wechsel(0); }
    else { const sz = SZENEN[S.szene]; S.szT += dt; if ((S.szT > (sz.min || 9) && S.neu) || S.szT > (sz.max || 14)) wechsel(S.szene + 1); }
    S.baum = Math.min(1, S.baum + dt * (0.02 + S.bass * 0.04) + (S.neu ? 0.022 : 0));   // Lebensbaum waechst im Takt
    if (S.logo && (S.logo.t += dt) > LOGO_DAUER) S.logo = null;
    S.blitz = Math.max(0, S.blitz - dt * 2.6);
    if (S.neu) S.blitz = Math.max(S.blitz, 0.25);
    if (S.hiNeu) S.blitz = Math.max(S.blitz, 0.07);
    // Kamera der Voxel-Landschaft
    S.winkel = Math.sin(S.t * 0.11) * 1.3 + S.t * 0.05;
    const v = 18 + S.bass * 110 + S.kick * 60;
    S.camX += Math.cos(S.winkel) * v * dt; S.camY += Math.sin(S.winkel) * v * dt;
    // Achterbahn: oben langsam, unten schnell (wie echt), der Bass schiebt an
    const hoehe = bahn(S.bahnS)[1];
    S.bahnS += dt * (10 + Math.sqrt(Math.max(0, 44 - hoehe)) * 4.2 + S.bass * 30 + S.kick * 30);
  }

  /* ---------------------------------------------------------------- Puffer je Leinwand */
  function vorbereiten(c, w, h) {
    const pw = Math.ceil(w / 2), ph = Math.ceil(h / 2);
    if (c._dm && c._dm.pw === pw && c._dm.ph === ph && c._dm.w === w) return c._dm;
    const puffer = document.createElement("canvas"); puffer.width = pw; puffer.height = ph;
    const pctx = puffer.getContext("2d"), bild = pctx.createImageData(pw, ph);
    const zeilen = document.createElement("canvas"); zeilen.width = w; zeilen.height = h;
    const z = zeilen.getContext("2d");
    z.fillStyle = "rgba(0,0,0,0.24)";
    for (let y = 1; y < h; y += 2) z.fillRect(0, y, w, 1);
    c._dm = { w, h, pw, ph, puffer, pctx, bild, pix: new Uint32Array(bild.data.buffer), zeilen, scroll: 0 };
    return c._dm;
  }

  /* ---------------------------------------------------------------- Dave-Box-Logo (wie im Startbild) */
  let LOGO = null;
  function logoBauen() {
    const fs = 96, c = document.createElement("canvas"), x = c.getContext("2d");
    x.font = `900 ${fs}px ${SCHRIFT}`;
    const wD = x.measureText("DAVE").width, wB = x.measureText("BOX").width;
    const pad = fs * 0.2, gap = fs * 0.16, boxW = wB + fs * 0.3, boxH = fs * 1.0;
    c.width = Math.ceil(pad * 2 + wD + gap + boxW + fs * 0.12); c.height = Math.ceil(boxH + pad * 2 + fs * 0.1);
    x.font = `900 ${fs}px ${SCHRIFT}`; x.textBaseline = "middle";
    const my = c.height / 2;
    x.fillStyle = "#6b1a10"; x.fillText("DAVE", pad + fs * 0.07, my + fs * 0.07);
    x.fillStyle = "#e2462b"; x.fillText("DAVE", pad + fs * 0.035, my + fs * 0.035);
    x.fillStyle = "#ffd23f"; x.fillText("DAVE", pad, my);
    x.save(); x.translate(pad + wD + gap + boxW / 2, my); x.rotate(-3 * Math.PI / 180);
    x.fillStyle = "#e2462b"; x.fillRect(-boxW / 2 + fs * 0.07, -boxH / 2 + fs * 0.07, boxW, boxH);
    x.fillStyle = "#ffd23f"; x.fillRect(-boxW / 2, -boxH / 2, boxW, boxH);
    x.fillStyle = "#0b1626"; x.textAlign = "center"; x.fillText("BOX", 0, fs * 0.05);
    x.restore();
    // Pixel fuer die Explosion: nach Farbe sortiert (wenige fillStyle-Wechsel)
    const d = x.getImageData(0, 0, c.width, c.height).data, schritt = 5, teile = [];
    const farben = [GELB, ROT, DUNKELROT, NACHT];
    for (let y = 0; y < c.height; y += schritt) for (let xx = 0; xx < c.width; xx += schritt) {
      const o = (y * c.width + xx) * 4;
      if (d[o + 3] < 128) continue;
      let best = 0, bd = 1e9;
      farben.forEach((f, i) => { const e = (f[0] - d[o]) ** 2 + (f[1] - d[o + 1]) ** 2 + (f[2] - d[o + 2]) ** 2; if (e < bd) { bd = e; best = i; } });
      const a = Math.random() * Math.PI * 2, v = 0.6 + Math.random() * 1.4;
      teile.push({ x: xx - c.width / 2, y: y - c.height / 2, f: best, dx: Math.cos(a) * v, dy: Math.sin(a) * v - 0.4,
        sx: (Math.random() - 0.5) * c.width * 3, sy: (Math.random() - 0.5) * c.height * 6, v: Math.random() * 0.35 });
    }
    teile.sort((a, b) => a.f - b.f);
    LOGO = { bild: c, teile, schritt, farben: farben.map(f => `rgb(${f[0]},${f[1]},${f[2]})`) };
  }

  const elastisch = p => p >= 1 ? 1 : 1 - Math.pow(2, -9 * p) * Math.cos(p * Math.PI * 4.5);

  function logoZeigen(g, w, h) {
    if (!LOGO) logoBauen();
    const L = LOGO, t = S.logo.t, art = S.logo.art;
    const s = Math.min(w * 0.84 / L.bild.width, h * 0.62 / L.bild.height) * (1 + S.bass * 0.1 + S.kick * 0.18);
    const lw = L.bild.width * s, lh = L.bild.height * s, cx = w / 2, cy = h / 2;
    const raus = Math.max(0, (t - (LOGO_DAUER - 0.5)) / 0.5);      // 0..1 in der letzten halben Sekunde
    g.save();
    g.imageSmoothingEnabled = true;
    if (art === "zoom") {
      const k = elastisch(t / 0.9) * (1 - raus * raus);
      if (k > 0.01) {
        g.translate(cx, cy); g.rotate((1 - Math.min(1, t / 0.9)) * -2.5 + raus * 3 + Math.sin(S.t * 3) * 0.04 * S.bass);
        g.scale(k, k); g.drawImage(L.bild, -lw / 2, -lh / 2, lw, lh);
      }
    } else if (art === "wackeln") {
      const y0 = cy - lh / 2 + (1 - elastisch(t / 0.8)) * -h + raus * raus * h * 1.2;
      const amp = (4 + S.bass * 20 + S.kick * 22) * w / 320, streifen = Math.max(2, Math.round(h / 100));
      for (let y = 0; y < lh; y += streifen) {
        const dx = Math.sin(y * 0.09 + S.t * 7) * amp;
        g.drawImage(L.bild, 0, y / s, L.bild.width, streifen / s, cx - lw / 2 + dx, y0 + y, lw, streifen);
      }
    } else {                                                          // Explosion: Pixel fliegen zusammen und auseinander
      const px = Math.max(1, Math.ceil(L.schritt * s));
      let farbe = -1;
      for (const p of L.teile) {
        const k = Math.min(1, Math.max(0, (t - p.v) / 0.9)), e = 1 - Math.pow(1 - k, 3);
        let x = p.sx + (p.x - p.sx) * e, y = p.sy + (p.y - p.sy) * e;
        if (raus > 0) { const r = raus * 1.5; x += p.dx * r * L.bild.width * 0.6; y += (p.dy * r + r * r * 0.8) * L.bild.width * 0.3; }
        if (p.f !== farbe) { farbe = p.f; g.fillStyle = L.farben[farbe]; }
        g.fillRect(cx + x * s, cy + y * s + Math.sin(p.x * 0.05 + S.t * 6) * S.bass * 3, px, px);
      }
    }
    g.restore();
  }

  /* ---------------------------------------------------------------- 1. Copper-Balken + Sinus-Laufschrift */
  const BALKEN = [[255, 60, 60], [255, 160, 40], [255, 230, 60], [80, 230, 90], [60, 170, 255], [190, 90, 255], [255, 90, 200]];
  const LAUFTEXT = "  ***  DAVE BOX PRÄSENTIERT: DIE DOS-DEMO  ***  320×200 IN 256 FARBEN WIE 1993  ***  " +
    "GRÜSSE AN ALLE MIT ADLIB, SOUND BLASTER UND GRAVIS ULTRASOUND  ***  KEIN MODEM, KEIN PROBLEM  ***  " +
    "HIMEM.SYS GELADEN, 640 KB SIND GENUG  ***  ";

  function copper(P) {
    const { pw, ph, pix } = P;
    for (let y = 0; y < ph; y++) { const c = rgb(0, 2, 14 + 34 * y / ph); pix.fill(c, y * pw, (y + 1) * pw); }
    const reihe = BALKEN.map((f, i) => ({ f, i, a: S.dreh * 1.6 + i * 0.62 })).sort((a, b) => Math.cos(a.a) - Math.cos(b.a));
    for (const b of reihe) {                                          // hinten zuerst – wirkt wie ein Zylinder
      const yc = ph / 2 + Math.sin(b.a) * ph * 0.34 * (0.5 + S.bass * 0.6 + S.kick * 0.3);
      const hh = ph * (0.05 + 0.02 * Math.cos(b.a)) * (0.5 + S.baender[b.i % 6] * 1.8);
      for (let y = Math.max(0, Math.floor(yc - hh)); y < Math.min(ph, Math.ceil(yc + hh)); y++) {
        const k = 1 - Math.abs(y + 0.5 - yc) / hh;
        if (k <= 0) continue;
        const sh = Math.pow(k, 0.6) * (0.65 + 0.35 * Math.cos(b.a)), gl = Math.pow(k, 8) * 200;
        pix.fill(rgb(kl(b.f[0] * sh + gl), kl(b.f[1] * sh + gl), kl(b.f[2] * sh + gl)), y * pw, (y + 1) * pw);
      }
    }
  }

  function laufschrift(g, w, h, P, dt) {
    const fs = Math.round(h * 0.2);
    if (!P.lauf || P.lauf.fs !== fs) {
      const c = document.createElement("canvas"), x = c.getContext("2d");
      x.font = `900 ${fs}px ${SCHRIFT}`;
      const tw = Math.ceil(x.measureText(LAUFTEXT).width);
      c.width = tw + w; c.height = Math.ceil(fs * 1.35);
      x.font = `900 ${fs}px ${SCHRIFT}`; x.textBaseline = "middle";
      for (const ox of [0, tw]) {
        x.fillStyle = "#6b1a10"; x.fillText(LAUFTEXT, ox + fs * 0.08, c.height / 2 + fs * 0.08);
        x.fillStyle = "#ffd23f"; x.fillText(LAUFTEXT, ox, c.height / 2);
      }
      P.lauf = { fs, c, tw };
    }
    const L = P.lauf;
    P.scroll = (P.scroll + dt * w * 0.32 * (0.8 + S.bass * 1.2 + S.kick)) % L.tw;
    const scheibe = 4, amp = h * 0.2 * (0.35 + S.bass * 0.9 + S.kick * 0.5);
    g.imageSmoothingEnabled = false;
    for (let sx = 0; sx < w; sx += scheibe) {
      const src = Math.floor(P.scroll + sx) % L.tw;
      const y = h / 2 - L.c.height / 2 + Math.sin((src) * 0.018 + S.t * 2.4) * amp;
      g.drawImage(L.c, src, 0, scheibe, L.c.height, sx, y, scheibe, L.c.height);
    }
  }

  /* ---------------------------------------------------------------- 2. Glenz-Stern vor Sternenflug */
  function sternenflug(P, dt) {
    const { pw, ph, pix } = P;
    pix.fill(rgb(2, 4, 16));
    if (!P.sterne) P.sterne = Array.from({ length: 140 }, () => ({ x: Math.random() * 2 - 1, y: Math.random() * 2 - 1, z: Math.random() }));
    const v = dt * (0.15 + S.bass * 1.6 + S.kick * 2.5);
    for (const s of P.sterne) {
      s.z -= v;
      if (s.z <= 0.02) { s.z = 1; s.x = Math.random() * 2 - 1; s.y = Math.random() * 2 - 1; }
      const x = Math.round(pw / 2 + s.x / s.z * pw * 0.3), y = Math.round(ph / 2 + s.y / s.z * ph * 0.3);
      if (x < 0 || y < 0 || x >= pw || y >= ph) continue;
      const k = kl(255 * (1 - s.z) * 1.3);
      pix[y * pw + x] = rgb(k, k, kl(k + 30));
    }
  }

  const WUERFEL = [[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]];
  const FLAECHEN = [[0, 1, 2, 3, 0, 0, -1], [5, 4, 7, 6, 0, 0, 1], [4, 0, 3, 7, -1, 0, 0], [1, 5, 6, 2, 1, 0, 0], [4, 5, 1, 0, 0, -1, 0], [3, 2, 6, 7, 0, 1, 0]];

  function glenz(P) {
    const { pw, ph, pctx: x } = P, t = S.dreh;
    const spitze = 0.1 + S.bass * 1.2 + S.kick * 0.7;
    const ax = t * 0.7, ay = t * 0.93 + S.bass * 0.5, az = t * 0.31;
    const dreh = ([px, py, pz]) => {
      let y1 = py * Math.cos(ax) - pz * Math.sin(ax), z1 = py * Math.sin(ax) + pz * Math.cos(ax);
      let x2 = px * Math.cos(ay) + z1 * Math.sin(ay), z2 = -px * Math.sin(ay) + z1 * Math.cos(ay);
      return [x2 * Math.cos(az) - y1 * Math.sin(az), x2 * Math.sin(az) + y1 * Math.cos(az), z2];
    };
    const sk = Math.min(pw, ph * 1.6) * 0.15 * (1 + S.bass * 0.15 + S.kick * 0.2);
    const proj = ([px, py, pz]) => { const f = 4.5 / (4.5 + pz); return [pw / 2 + px * sk * f, ph / 2 + py * sk * f, pz]; };
    const ecken = WUERFEL.map(dreh), dreiecke = [];
    for (const [a, b, c, d, nx, ny, nz] of FLAECHEN) {
      const m = dreh([nx * (1 + spitze), ny * (1 + spitze), nz * (1 + spitze)]);
      const q = [a, b, c, d].map(i => ecken[i]);
      for (let k = 0; k < 4; k++) dreiecke.push([q[k], q[(k + 1) % 4], m]);
    }
    const mitZ = dreiecke.map((d, i) => {
      const [A, B, C] = d, ux = B[0] - A[0], uy = B[1] - A[1], uz = B[2] - A[2], vx = C[0] - A[0], vy = C[1] - A[1], vz = C[2] - A[2];
      const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx, nl = Math.hypot(nx, ny, nz) || 1;
      return { p: d.map(proj), z: (A[2] + B[2] + C[2]) / 3, licht: Math.abs(nz / nl), i };
    }).sort((a, b) => b.z - a.z);
    x.save();
    for (const d of mitZ) {
      const f = d.i % 2 ? GELB : ROT, l = 0.35 + 0.65 * d.licht;
      x.globalAlpha = 0.55;
      x.fillStyle = `rgb(${kl(f[0] * l + 90 * S.kick)},${kl(f[1] * l + 90 * S.kick)},${kl(f[2] * l + 120 * S.kick)})`;
      x.beginPath(); x.moveTo(d.p[0][0], d.p[0][1]); x.lineTo(d.p[1][0], d.p[1][1]); x.lineTo(d.p[2][0], d.p[2][1]); x.closePath(); x.fill();
    }
    x.restore();
  }

  /* ---------------------------------------------------------------- 3. Rotozoomer mit Dave-Box-Kacheln */
  let KACHEL = null;
  function kachelBauen() {
    const c = document.createElement("canvas"); c.width = c.height = 64;
    const x = c.getContext("2d");
    x.fillStyle = "#0b1626"; x.fillRect(0, 0, 64, 64);
    x.fillStyle = "#16305a"; x.fillRect(0, 0, 64, 2); x.fillRect(0, 0, 2, 64);
    x.fillStyle = "#e2462b"; x.fillRect(16, 16, 38, 38);
    x.fillStyle = "#ffd23f"; x.fillRect(12, 12, 38, 38);
    x.fillStyle = "#0b1626"; x.font = `900 32px ${SCHRIFT}`; x.textAlign = "center"; x.textBaseline = "middle";
    x.fillText("D", 31, 33);
    KACHEL = new Uint32Array(x.getImageData(0, 0, 64, 64).data.buffer.slice(0));
  }

  function rotozoom(P) {
    if (!KACHEL) kachelBauen();
    const { pw, ph, pix } = P, t = S.t;
    const zoom = Math.max(0.3, (1.15 + 0.85 * Math.sin(t * 0.37)) * (1 - S.bass * 0.45 - S.kick * 0.3));
    const a = S.dreh * 0.6 + Math.sin(t * 0.2) * 1.5, ca = Math.cos(a) * zoom, sa = Math.sin(a) * zoom;
    const ox = t * 22, oy = t * 13, cx = pw / 2, cy = ph / 2;
    const hell = S.kick > 0.35;
    for (let y = 0; y < ph; y++) {
      let u = (0 - cx) * ca - (y - cy) * sa + ox, v = (0 - cx) * sa + (y - cy) * ca + oy;
      const o = y * pw;
      for (let x = 0; x < pw; x++) {
        const c = KACHEL[((v & 63) << 6) | (u & 63)];
        pix[o + x] = hell ? rgb(kl(R_(c) + 50), kl(G_(c) + 50), kl(B_(c) + 70)) : c;
        u += ca; v += sa;
      }
    }
  }

  /* ---------------------------------------------------------------- 4. Twister vor Moiré-Ringen */
  const TW_FARBEN = [GELB, ROT, [235, 235, 225], [60, 120, 230]];
  function twister(P) {
    const { pw, ph, pix } = P, t = S.t;
    const ax = pw / 2 + Math.sin(t * 0.7) * pw * 0.3, ay = ph / 2 + Math.cos(t * 0.9) * ph * 0.3;
    const bx = pw / 2 + Math.sin(t * 0.53 + 2) * pw * 0.3, by = ph / 2 + Math.cos(t * 0.61 + 1) * ph * 0.3;
    const ring = 0.42 * 100 / Math.max(45, ph) * (1 + S.bass * 0.7 + S.kick * 0.5);
    const c0 = rgb(8, 14, 40), c1 = rgb(22, 40, 90);
    for (let y = 0; y < ph; y++) {
      const o = y * pw, dya = (y - ay) ** 2, dyb = (y - by) ** 2;
      for (let x = 0; x < pw; x++) {
        const d1 = Math.sqrt((x - ax) ** 2 + dya) * ring, d2 = Math.sqrt((x - bx) ** 2 + dyb) * ring;
        pix[o + x] = ((d1 | 0) ^ (d2 | 0)) & 1 ? c1 : c0;
      }
    }
    const R = pw * 0.11 * (0.8 + S.bass * 0.7 + S.kick * 0.4), xs = new Float32Array(4);
    for (let y = 0; y < ph; y++) {
      const yn = y / ph;
      const a = S.dreh * 1.6 + Math.sin(yn * 3 + t * 1.1) * (0.8 + S.bass * 3.5 + S.kick * 2);
      const mx = pw / 2 + Math.sin(yn * 2.2 + t * 0.8) * pw * 0.14;
      for (let k = 0; k < 4; k++) xs[k] = mx + Math.sin(a + k * Math.PI / 2) * R;
      const o = y * pw;
      for (let k = 0; k < 4; k++) {
        const x1 = xs[k], x2 = xs[(k + 1) & 3];
        if (x2 <= x1) continue;
        const l = 0.3 + 0.7 * (x2 - x1) / (R * 1.42), f = TW_FARBEN[k];
        const c = rgb(kl(f[0] * l), kl(f[1] * l), kl(f[2] * l)), kante = rgb(kl(f[0] * l * 0.5), kl(f[1] * l * 0.5), kl(f[2] * l * 0.5));
        const a1 = Math.max(0, Math.ceil(x1)), a2 = Math.min(pw, Math.ceil(x2));
        for (let x = a1; x < a2; x++) pix[o + x] = (x === a1 || x === a2 - 1) ? kante : c;
      }
    }
  }

  /* ---------------------------------------------------------------- 5. Voxel-Landschaft */
  let KARTE = null;
  function karteBauen() {
    const N = 256, H = new Uint8Array(N * N), CR = new Uint8Array(N * N), CG = new Uint8Array(N * N), CB = new Uint8Array(N * N);
    const W = Math.PI * 2 / N, roh = new Float32Array(N * N);
    let s = 3;
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
      s = (s * 16807) % 2147483647;
      roh[y * N + x] = 0.5 + 0.24 * Math.sin(x * W * 3 + Math.sin(y * W * 2) * 1.6) + 0.16 * Math.sin(y * W * 5 + x * W * 2)
        + 0.09 * Math.sin((x + y) * W * 7) + (s / 2147483647 - 0.5) * 0.012;
    }
    const WASSER = 0.33;
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
      const i = y * N + x, v = roh[i], hang = (roh[y * N + ((x + 1) & 255)] - v) * 10;
      const lv = Math.max(v, WASSER);
      H[i] = Math.round(Math.min(1, lv) * 255);
      let f;
      if (v < WASSER) f = [30, 70 + 40 * (v / WASSER), 160];
      else if (v < 0.37) f = [200, 180, 110];
      else if (v < 0.6) f = v < 0.48 ? [50, 140, 45] : [35, 105, 40];
      else if (v < 0.86) f = [120, 95, 70];
      else f = [235, 235, 245];   // Schnee
      const l = v < WASSER ? 1 : Math.max(0.45, Math.min(1.4, 1 - hang));
      CR[i] = kl(f[0] * l); CG[i] = kl(f[1] * l); CB[i] = kl(f[2] * l);
    }
    KARTE = { H, CR, CG, CB };
  }

  function voxel(P) {
    if (!KARTE) karteBauen();
    const { pw, ph, pix } = P, { H, CR, CG, CB } = KARTE;
    const hor = Math.round(ph * 0.4), himmelR = 240, himmelG = 130, himmelB = 110;
    if (!P.vhimmel || P.vhimmel.length !== ph * 2) {
      P.vhimmel = new Uint32Array(ph * 2);
      for (let y = 0; y < ph * 2; y++) { const t = Math.min(1, y / (hor + ph * 0.1 + ph * 0.5)), e = t * t; P.vhimmel[y] = rgb(10 + (himmelR - 10) * e, 10 + (himmelG - 10) * e, 50 + (himmelB - 50) * e); }
    }
    const kipp = Math.round(ph * 0.5 + S.vy * ph * 0.35);              // Himmel kippt mit
    for (let y = 0; y < ph; y++) pix.fill(P.vhimmel[Math.max(0, Math.min(ph * 2 - 1, y + kipp))], y * pw, (y + 1) * pw);
    const hm = 0.45 * (1 + S.bass * 0.6 + S.kick * 0.3);
    const boden = H[((S.camY & 255) << 8) | (S.camX & 255)] * hm;
    const ziel = Math.max(boden + 30, 95 + Math.sin(S.t * 0.45) * 45) + S.kick * 25;   // Sturzflug durch die Taeler
    const alt = S.camH;
    S.camH += (ziel - S.camH) * 0.06;
    S.vy += ((S.camH - alt) - S.vy) * 0.2;
    const k = ph * 0.7, fov = 1.1, tief = 260;
    for (let i = 0; i < pw; i++) {
      const a = S.winkel + (i / pw - 0.5) * fov, dx = Math.cos(a), dy = Math.sin(a);
      const korr = 1 / Math.cos((i / pw - 0.5) * fov);
      let ybuf = ph, z = 2, dz = 0.5;
      while (z < tief && ybuf > 0) {
        const zz = z * korr, mx = (S.camX + dx * zz) & 255, my = (S.camY + dy * zz) & 255, idx = (my << 8) | mx;
        const ys = Math.floor((S.camH - H[idx] * hm) / z * k + hor + S.vy * ph * 0.35);
        if (ys < ybuf) {
          const n = Math.pow(z / tief, 1.4);
          const c = rgb(CR[idx] + (himmelR - CR[idx]) * n, CG[idx] + (himmelG - CG[idx]) * n, CB[idx] + (himmelB - CB[idx]) * n);
          for (let y = Math.max(0, ys); y < ybuf; y++) pix[y * pw + i] = c;
          ybuf = Math.max(0, ys);
        }
        z += dz; dz *= 1.024;
      }
    }
  }

  /* ---------------------------------------------------------------- 6. Metaballs mit Palettenrotation */
  function metaballs(P) {
    const { pw, ph, pix } = P, t = S.t, kugeln = [];
    for (let i = 0; i < 5; i++) {
      const r = ph * (0.05 + S.baender[i] * 0.16);
      kugeln.push(pw / 2 + Math.sin(t * (0.5 + i * 0.17) + i * 1.3) * pw * 0.36, ph / 2 + Math.cos(t * (0.63 + i * 0.11) + i) * ph * 0.34, r * r);
    }
    const dreh = S.farbe | 0, bg = rgb(4, 2, 18);
    for (let y = 0; y < ph; y++) {
      const o = y * pw;
      for (let x = 0; x < pw; x++) {
        let f = 0;
        for (let k = 0; k < 15; k += 3) { const dx = x - kugeln[k], dy = y - kugeln[k + 1]; f += kugeln[k + 2] / (dx * dx + dy * dy + 1); }
        if (f < 0.35) { pix[o + x] = bg; continue; }
        const c = PAL_META[((Math.min(f, 1.6) * 70) + dreh) & 255];
        if (f < 1) { const l = (f - 0.35) / 0.65 * 0.7; pix[o + x] = rgb(R_(c) * l, G_(c) * l, B_(c) * l); }
        else if (f < 1.6) pix[o + x] = c;
        else { const kern = PAL_META[(112 + dreh) & 255], l = Math.min(1, (f - 1.6) * 1.5) * 120; pix[o + x] = rgb(kl(R_(kern) + l), kl(G_(kern) + l), kl(B_(kern) + l)); }
      }
    }
  }

  /* ---------------------------------------------------------------- 7. Shadebobs im Kaleidoskop */
  function shadebobs(P) {
    const { pw, ph, pix } = P, qw = Math.ceil(pw / 2), qh = Math.ceil(ph / 2);
    if (!P.bob || P.bob.length !== qw * qh) P.bob = new Uint8Array(qw * qh);
    const b = P.bob, t = S.dreh * 1.3;
    for (let i = 0; i < b.length; i++) b[i] = b[i] > 4 ? b[i] - 4 : 0;
    const r = Math.max(3, Math.round(qh * 0.22)), staerke = 3 + S.bass * 24 + S.kick * 20;
    for (let n = 0; n < 6; n++) {
      const bx = Math.round(qw * (0.5 + 0.5 * Math.sin(t * (0.9 + n * 0.23) + n * 2))), by = Math.round(qh * (0.5 + 0.5 * Math.cos(t * (1.1 + n * 0.19) + n)));
      for (let y = -r; y <= r; y++) {
        const yy = by + y; if (yy < 0 || yy >= qh) continue;
        const wx = Math.floor(Math.sqrt(r * r - y * y));
        for (let x = -wx; x <= wx; x++) {
          const xx = bx + x; if (xx < 0 || xx >= qw) continue;
          const i = yy * qw + xx; b[i] = Math.min(255, b[i] + staerke);
        }
      }
    }
    for (let y = 0; y < ph; y++) {                                   // viermal gespiegelt = Kaleidoskop
      const qy = y < qh ? y : ph - 1 - y, o = y * pw, q = qy * qw;
      for (let x = 0; x < pw; x++) pix[o + x] = PAL_BOB[b[q + (x < qw ? x : pw - 1 - x)]];
    }
  }

  /* ---------------------------------------------------------------- 8. Wasser-Wellen ueber dem Logo */
  function wasser(P) {
    const { pw, ph, pix } = P, n = pw * ph;
    if (!P.welle || P.welle.length !== n) {
      if (!LOGO) logoBauen();
      P.welle = new Int16Array(n); P.welle2 = new Int16Array(n);
      const c = document.createElement("canvas"); c.width = pw; c.height = ph;
      const x = c.getContext("2d");
      const v = x.createLinearGradient(0, 0, 0, ph); v.addColorStop(0, "#0b1626"); v.addColorStop(1, "#173a6e");
      x.fillStyle = v; x.fillRect(0, 0, pw, ph);
      x.fillStyle = "rgba(90,150,255,0.25)";
      for (let i = 0; i < pw; i += 8) x.fillRect(i, 0, 1, ph);
      for (let i = 0; i < ph; i += 8) x.fillRect(0, i, pw, 1);
      const s = Math.min(pw * 0.86 / LOGO.bild.width, ph * 0.66 / LOGO.bild.height);
      x.drawImage(LOGO.bild, (pw - LOGO.bild.width * s) / 2, (ph - LOGO.bild.height * s) / 2, LOGO.bild.width * s, LOGO.bild.height * s);
      P.wgrund = new Uint32Array(x.getImageData(0, 0, pw, ph).data.buffer.slice(0));
    }
    let a = P.welle, b = P.welle2;
    const tropfen = (tx, ty, st, r) => {
      for (let y = -r; y <= r; y++) for (let x = -r; x <= r; x++) {
        const xx = tx + x, yy = ty + y;
        if (xx > 0 && yy > 0 && xx < pw - 1 && yy < ph - 1 && x * x + y * y <= r * r) a[yy * pw + xx] = st;
      }
    };
    if (S.neu) tropfen((Math.random() * pw) | 0, (Math.random() * ph) | 0, 950, 3);
    if (S.hiNeu) tropfen((Math.random() * pw) | 0, (Math.random() * ph) | 0, 320, 1);
    if (Math.random() < 0.05) tropfen((Math.random() * pw) | 0, (Math.random() * ph) | 0, 220, 2);
    const t = S.t;                                                      // ein „Boot“ zieht Kreise, kraeftiger im Bass
    tropfen((pw / 2 + Math.sin(t * 0.8) * pw * 0.4) | 0, (ph / 2 + Math.sin(t * 1.3) * ph * 0.35) | 0, 20 + S.bass * 200, 2);
    for (let y = 1; y < ph - 1; y++) for (let x = 1, i = y * pw + 1; x < pw - 1; x++, i++) {
      const v = ((a[i - 1] + a[i + 1] + a[i - pw] + a[i + pw]) >> 1) - b[i];
      b[i] = v - (v >> 4);
    }
    P.welle = b; P.welle2 = a;
    const gr = P.wgrund;
    for (let y = 0; y < ph; y++) for (let x = 0, i = y * pw; x < pw; x++, i++) {
      if (y === 0 || x === 0 || y === ph - 1 || x === pw - 1) { pix[i] = gr[i]; continue; }
      const dx = b[i - 1] - b[i + 1], dy = b[i - pw] - b[i + pw];
      let sx = x + (dx >> 4), sy = y + (dy >> 4);
      sx = sx < 0 ? 0 : sx >= pw ? pw - 1 : sx; sy = sy < 0 ? 0 : sy >= ph ? ph - 1 : sy;
      const c = gr[sy * pw + sx], l = dx >> 3;
      pix[i] = rgb(kl(R_(c) + l), kl(G_(c) + l), kl(B_(c) + l));
    }
  }

  /* ---------------------------------------------------------------- 9. Achterbahn (Fahrt in Ich-Sicht) */
  // Die Schiene ist eine Kurve im Raum; die Kamera sitzt im Wagen, kippt in Steilkurven und Schraubenrollen mit.
  const bahn = u => [70 * Math.sin(u * 0.011) + 30 * Math.sin(u * 0.027 + 2),
    24 * Math.sin(u * 0.018) + 13 * Math.sin(u * 0.043 + 1) + 6 * Math.sin(u * 0.09),
    u];
  function neigung(u) {                                             // Querneigung: Kurven + Schraube alle 520 Einheiten
    const krumm = -70 * 0.000121 * Math.sin(u * 0.011) - 30 * 0.000729 * Math.sin(u * 0.027 + 2);
    let r = krumm * 28;
    const c = ((u % 520) + 520) % 520;
    if (c < 90) { const k = c / 90; r += Math.PI * 2 * k * k * (3 - 2 * k); }
    return r;
  }
  function basis(u) {
    const p = bahn(u), q = bahn(u + 3);
    let fx = q[0] - p[0], fy = q[1] - p[1], fz = q[2] - p[2];
    const fl = Math.hypot(fx, fy, fz); fx /= fl; fy /= fl; fz /= fl;
    let rx = fz, rz = -fx; const rl = Math.hypot(rx, rz) || 1; rx /= rl; rz /= rl;   // rechts = f × oben(Welt)
    const ux = rz * fy, uy = rx * fz - rz * fx, uz = -rx * fy;                       // oben = f × rechts
    const n = neigung(u), c = Math.cos(n), s = Math.sin(n);
    const Rx = rx * c + ux * s, Ry = uy * s, Rz = rz * c + uz * s;
    const Ux = ux * c - rx * s, Uy = uy * c, Uz = uz * c - rz * s;
    return { p, f: [fx, fy, fz], r: [Rx, Ry, Rz], u: [Ux, Uy, Uz] };
  }
  const BODEN = -48;

  function achterbahn(P) {
    const { pw, ph, pix, pctx: x } = P;
    const B = basis(S.bahnS), f = B.f, r = B.r, up = B.u;
    const cam = [B.p[0] + up[0] * 1.7, B.p[1] + up[1] * 1.7, B.p[2] + up[2] * 1.7];
    const fl = pw * 0.55, cx = pw / 2, cy = ph / 2;
    // Himmel und Boden per Strahl: kippt mit dem Wagen
    const nebelR = 255, nebelG = 90, nebelB = 170;
    for (let y = 0; y < ph; y++) {
      const sy = -(y + 0.5 - cy) / fl, o = y * pw;
      for (let xx = 0; xx < pw; xx++) {
        const sx = (xx + 0.5 - cx) / fl;
        const dx = f[0] + r[0] * sx + up[0] * sy, dy = f[1] + r[1] * sx + up[1] * sy, dz = f[2] + r[2] * sx + up[2] * sy;
        const dl = Math.sqrt(dx * dx + dy * dy + dz * dz), ny = dy / dl;
        if (ny >= -0.004) {                                           // Himmel: oben Nacht, unten Glut
          const t = Math.min(1, ny * 3), e = 1 - t;
          pix[o + xx] = rgb(10 + 230 * e * e * e, 6 + 70 * e * e * e, 40 + 110 * e * e);
        } else {
          const tt = (BODEN - cam[1]) / dy, gx = cam[0] + dx * tt, gz = cam[2] + dz * tt;
          const feld = ((Math.floor(gx / 9) + Math.floor(gz / 9)) & 1) ? 1 : 0;
          const n = Math.min(1, tt * dl / 260), n2 = n * n;
          const bR = feld ? 70 : 20, bG = feld ? 10 : 4, bB = feld ? 110 : 45;
          pix[o + xx] = rgb(bR + (nebelR - bR) * n2, bG + (nebelG - bG) * n2, bB + (nebelB - bB) * n2);
        }
      }
    }
    P.pctx.putImageData(P.bild, 0, 0);
    // Schienen, Schwellen und Stuetzen der naechsten 160 Einheiten (hinten zuerst)
    const proj = (px, py, pz) => {
      const ax = px - cam[0], ay = py - cam[1], az = pz - cam[2];
      const z = ax * f[0] + ay * f[1] + az * f[2];
      if (z < 0.4) return null;
      return [cx + (ax * r[0] + ay * r[1] + az * r[2]) / z * fl, cy - (ax * up[0] + ay * up[1] + az * up[2]) / z * fl, z];
    };
    const glanz = 0.45 + 0.8 * S.kick + 0.4 * S.bass;
    let links = null, rechts = null;
    x.save(); x.lineCap = "round";
    for (let d = 160; d >= 1; d -= 2) {
      const u = S.bahnS + d, b = basis(u), p = b.p, rr = b.r;
      const a = proj(p[0] - rr[0] * 1.3, p[1] - rr[1] * 1.3, p[2] - rr[2] * 1.3);
      const c = proj(p[0] + rr[0] * 1.3, p[1] + rr[1] * 1.3, p[2] + rr[2] * 1.3);
      if (a && c) {
        const z = (a[2] + c[2]) / 2, nebel = Math.min(1, z / 160), lw = Math.max(0.6, 3.2 / z * pw / 160);
        if (Math.round(u) % 12 < 2) {                                    // Stuetze zum Boden
          const m = proj(p[0], BODEN, p[2]), o = proj(p[0], p[1] - 0.3, p[2]);
          if (m && o) { x.strokeStyle = `rgba(120,140,200,${0.8 - nebel * 0.6})`; x.lineWidth = lw * 0.8; x.beginPath(); x.moveTo(o[0], o[1]); x.lineTo(m[0], m[1]); x.stroke(); }
        }
        x.strokeStyle = `rgba(${kl(255 * glanz)},${kl(200 * glanz)},60,${1 - nebel * 0.8})`; x.lineWidth = lw;
        x.beginPath(); x.moveTo(a[0], a[1]); x.lineTo(c[0], c[1]); x.stroke();
        if (links && rechts) {
          x.strokeStyle = `rgba(80,${kl(230 * glanz)},255,${1 - nebel * 0.7})`; x.lineWidth = lw * 0.9;
          x.beginPath(); x.moveTo(links[0], links[1]); x.lineTo(a[0], a[1]); x.moveTo(rechts[0], rechts[1]); x.lineTo(c[0], c[1]); x.stroke();
        }
      }
      links = a; rechts = c;
    }
    x.restore();
  }

  function wagen(g, w, h) {                                          // Bug des Wagens unten im Bild, mit Logo
    if (!LOGO) logoBauen();
    const wh = h * 0.16, ob = h - wh, ruck = Math.sin(S.t * 23) * (S.bass * 0.006 + S.kick * 0.02) * h;
    g.save(); g.translate(0, ruck);
    g.fillStyle = "#6b1a10"; g.beginPath(); g.moveTo(w * 0.08, h + 2); g.lineTo(w * 0.2, ob); g.lineTo(w * 0.8, ob); g.lineTo(w * 0.92, h + 2); g.fill();
    g.fillStyle = "#e2462b"; g.beginPath(); g.moveTo(w * 0.12, h + 2); g.lineTo(w * 0.22, ob + wh * 0.18); g.lineTo(w * 0.78, ob + wh * 0.18); g.lineTo(w * 0.88, h + 2); g.fill();
    g.fillStyle = "#ffd23f"; g.fillRect(w * 0.2, ob, w * 0.6, Math.max(1, wh * 0.1));
    const s = wh * 0.6 / LOGO.bild.height;
    g.imageSmoothingEnabled = true;
    g.drawImage(LOGO.bild, w / 2 - LOGO.bild.width * s / 2, ob + wh * 0.28, LOGO.bild.width * s, LOGO.bild.height * s);
    g.restore();
  }

  /* ---------------------------------------------------------------- 10. Lebensbaum: vom Keim zum bluehenden Baum */
  // Waechst im Takt: jeder Bassschlag gibt einen Schub, die Aeste wiegen sich zur Musik, am Ende bluet er,
  // und bei Baessen fallen Blueten. Die Aeste werden je Tiefe gesammelt und in einem Pfad gezeichnet (schnell).
  const BAUM_TIEFE = 9, zufall = n => { const v = Math.sin(n * 127.1 + 311.7) * 43758.5453; return v - Math.floor(v); };
  const BLUETEN = ["#ffd23f", "#e2462b", "#ff7ac8", "#fff4c0"];

  function baum(P, dt) {
    const { pw, ph, pix, pctx: x } = P;
    const boden = Math.round(ph * 0.86);
    for (let y = 0; y < ph; y++) {                                     // Nachthimmel, Huegel
      const t = y / ph;
      const c = y < boden ? rgb(6 + 40 * t * t, 8 + 20 * t * t, 30 + 60 * t) : rgb(14, 30 - 10 * (y - boden) / (ph - boden), 18);
      pix.fill(c, y * pw, (y + 1) * pw);
    }
    if (!P.himmelSterne) P.himmelSterne = Array.from({ length: 50 }, (_, i) => [zufall(i) * pw | 0, zufall(i + 99) * boden * 0.8 | 0, zufall(i + 7)]);
    for (const [sx, sy, k] of P.himmelSterne) { const v = kl(80 + 175 * k * (0.5 + 0.5 * Math.sin(S.t * 2 + k * 9)) * (0.4 + S.hoch * 1.2 + S.funkeln)); pix[sy * pw + sx] = rgb(v, v, kl(v + 30)); }
    P.pctx.putImageData(P.bild, 0, 0);

    const g = S.baum, sk = ph / 100, cx = pw / 2;
    // Keim: leuchtet in der Erde, platzt auf
    const keim = Math.min(1, g / 0.07);
    x.save();
    const glut = (0.4 + S.bass * 0.6) * (1 - Math.max(0, (g - 0.3) * 2));
    if (glut > 0) {
      const rg = x.createRadialGradient(cx, boden, 0, cx, boden, 14 * sk * (0.6 + keim));
      rg.addColorStop(0, `rgba(255,230,120,${0.8 * glut})`); rg.addColorStop(1, "rgba(255,200,60,0)");
      x.fillStyle = rg; x.fillRect(cx - 20 * sk, boden - 20 * sk, 40 * sk, 40 * sk);
    }
    x.fillStyle = "#c98a3a"; x.beginPath(); x.ellipse(cx, boden + 1.5 * sk, 3 * sk, 2 * sk, 0, 0, Math.PI * 2); x.fill();
    // Aeste
    const wachs = Math.max(0, (g - 0.04) / 0.96) * BAUM_TIEFE;
    const segs = Array.from({ length: BAUM_TIEFE }, () => []), spitzen = [];
    const wiegen = 0.02 + S.bass * 0.22 + S.kick * 0.12;
    const zweig = (x0, y0, w, len, tiefe, id) => {
      const lv = Math.min(1, wachs - tiefe);
      if (lv <= 0) return;
      const sw = Math.sin(S.t * 1.7 + tiefe * 0.8 + zufall(id) * 3) * wiegen * (tiefe + 1) * 0.35;
      const ww = w + sw, l = len * lv;
      const x1 = x0 + Math.sin(ww) * l, y1 = y0 - Math.cos(ww) * l;
      segs[tiefe].push(x0, y0, x1, y1);
      if (lv < 1 || tiefe === BAUM_TIEFE - 1) { spitzen.push(x1, y1, id); return; }
      const n = zufall(id * 3 + 1) < 0.25 ? 3 : 2;
      for (let k = 0; k < n; k++) {
        const kid = id * 3 + k + 1;
        const spreiz = (n === 2 ? (k ? 1 : -1) : (k - 1)) * (0.38 + zufall(kid) * 0.32);
        zweig(x1, y1, ww + spreiz, len * (0.7 + zufall(kid + 5) * 0.12), tiefe + 1, kid);
      }
    };
    zweig(cx, boden, 0, ph * 0.2, 0, 1);
    x.lineCap = "round";
    for (let t = 0; t < BAUM_TIEFE; t++) {
      const s = segs[t]; if (!s.length) continue;
      const k = t / (BAUM_TIEFE - 1);
      x.strokeStyle = `rgb(${kl(110 - 50 * k)},${kl(70 + 110 * k)},${kl(40 + 20 * k)})`;
      x.lineWidth = Math.max(0.5, Math.pow(BAUM_TIEFE - t, 1.35) * 0.32 * sk);
      x.beginPath();
      for (let i = 0; i < s.length; i += 4) { x.moveTo(s[i], s[i + 1]); x.lineTo(s[i + 2], s[i + 3]); }
      x.stroke();
    }
    // Blueten an den Spitzen, pulsieren mit den Hoehen
    if (g > 0.78) {
      const bl = Math.min(1, (g - 0.78) / 0.15), r = Math.max(0.8, (0.9 + S.hoch * 2 + S.kick * 1.4) * bl * sk);
      for (let f = 0; f < BLUETEN.length; f++) {
        x.fillStyle = BLUETEN[f]; x.beginPath();
        for (let i = 0; i < spitzen.length; i += 3) if ((spitzen[i + 2] & 3) === f) { x.moveTo(spitzen[i] + r, spitzen[i + 1]); x.arc(spitzen[i], spitzen[i + 1], r, 0, Math.PI * 2); }
        x.fill();
      }
    }
    // fallende Blueten bei Baessen
    if (!P.fallen) P.fallen = [];
    if (g > 0.85 && S.neu) for (let i = 0; i < 8 && spitzen.length; i++) {
      const j = (Math.random() * spitzen.length / 3 | 0) * 3;
      P.fallen.push({ x: spitzen[j], y: spitzen[j + 1], v: 6 + Math.random() * 8, f: BLUETEN[spitzen[j + 2] & 3], p: Math.random() * 6 });
    }
    P.fallen = P.fallen.filter(b => (b.y += b.v * dt * sk) < boden);
    for (const b of P.fallen) { x.fillStyle = b.f; x.fillRect(b.x + Math.sin(S.t * 3 + b.p) * 3 * sk, b.y, Math.max(1, sk), Math.max(1, sk)); }
    x.restore();
  }

  /* ---------------------------------------------------------------- Textmodus-Start */
  const BOOT = [
    ["C:\\>", "cd davebox"], ["C:\\DAVEBOX>", "demo.exe /vga /adlib"], ["", ""],
    ["#", "DAVE BOX DEMO   Version 1.0"], ["#", "VGA 320×200, 256 Farben ....... OK"],
    ["#", "Sound Blaster an Port 220h .... OK"], ["#", "Speicher: 640 KB, 1 frei ...... OK"], ["", ""], ["#", "Lade Effekte ..."],
  ];
  function boot(g, w, h) {
    g.fillStyle = "#000"; g.fillRect(0, 0, w, h);
    const fs = Math.max(7, Math.round(h / 13)), zh = Math.round(fs * 1.25), mx = Math.round(fs * 0.6);
    const oben = h < 150 ? Math.round(h * 0.24) : Math.round(fs * 0.5);  // im Player unter dem Auswahlknopf
    const passt = Math.max(1, Math.floor((h - oben) / zh));
    let zeit = S.intro * 30;                                          // 30 Zeichen pro Sekunde
    const zeilen = [];
    let cursor = true;
    for (const [vor, text] of BOOT) {
      if (zeit <= 0) break;
      const tippen = vor !== "#", n = tippen ? Math.min(text.length, Math.floor(zeit)) : text.length;
      zeilen.push({ text: (tippen ? vor : "") + text.slice(0, n), farbe: tippen ? "#aaaaaa" : "#55ffff" });
      if (tippen && n < text.length) { cursor = true; zeit = 0; break; }
      zeit -= tippen ? text.length + 7 : 9;
      cursor = zeit > 0;
      if (cursor && zeilen.length === BOOT.length) break;
    }
    g.font = `bold ${fs}px "DejaVu Sans Mono", Consolas, monospace`; g.textBaseline = "top";
    const sicht = zeilen.slice(Math.max(0, zeilen.length - passt));
    sicht.forEach((z, i) => { g.fillStyle = z.farbe; g.fillText(z.text, mx, oben + i * zh); });
    if (cursor && (S.t * 3 | 0) % 2 && sicht.length) {
      const letzte = sicht[sicht.length - 1];
      g.fillStyle = "#aaaaaa"; g.fillRect(mx + g.measureText(letzte.text).width, oben + (sicht.length - 1) * zh + fs * 0.8, fs * 0.6, fs * 0.18);
    }
    const aus = Math.max(0, (S.intro - (INTRO - 0.35)) / 0.35);       // am Ende: Bild faellt zu einem Strich zusammen
    if (aus > 0) { g.fillStyle = "#000"; g.fillRect(0, 0, w, h); g.fillStyle = `rgba(255,255,255,${1 - aus * 0.5})`; const sh = Math.max(2, h * (1 - aus) * 0.5); g.fillRect(w * aus * 0.3, h / 2 - sh / 2, w * (1 - aus * 0.6), sh); }
  }

  /** Zum Testen: Textmodus-Start zu einem Zeitpunkt zeichnen */
  window.jbDemoBoot = (g, w, h, zeit) => { const alt = S.intro; S.intro = zeit; boot(g, w, h); S.intro = alt; };

  /* ---------------------------------------------------------------- Ablaufliste */
  const SZENEN = [
    { name: "Copper", pixel: copper, oben: laufschrift },
    { name: "Achterbahn", pixel: achterbahn, oben: wagen, fertig: true },
    { name: "Glenz", pixel: sternenflug, vektor: glenz },
    { name: "Rotozoomer", pixel: rotozoom },
    { name: "Twister", pixel: twister },
    { name: "Voxel", pixel: voxel },
    { name: "Metaballs", pixel: metaballs },
    { name: "Kaleidoskop", pixel: shadebobs },
    { name: "Wasser", pixel: wasser, ohneLogo: true },
    { name: "Lebensbaum", pixel: baum, fertig: true, min: 18, max: 26 },
  ];

  function demo(g, w, h, dt, c) {
    klang(dt);
    const P = vorbereiten(c, w, h);
    g.imageSmoothingEnabled = false;
    if (S.intro < INTRO) boot(g, w, h);
    else {
      const sz = SZENEN[S.szene];
      sz.pixel(P, dt);
      if (!sz.fertig) P.pctx.putImageData(P.bild, 0, 0);
      if (sz.vektor) sz.vektor(P);
      const z = 1 + S.kick * 0.1 + S.bass * 0.025;                 // Stoss im Takt: Bild springt kurz heran und wackelt
      const rx = (Math.random() - 0.5) * S.kick * w * 0.035, ry = (Math.random() - 0.5) * S.kick * h * 0.035;
      g.drawImage(P.puffer, (w - w * z) / 2 + rx, (h - h * z) / 2 + ry, w * z, h * z);
      if (sz.oben) sz.oben(g, w, h, P, dt);
      if (S.logo) logoZeigen(g, w, h);
      if (S.blitz > 0.01) { g.fillStyle = `rgba(255,255,255,${Math.min(1, S.blitz)})`; g.fillRect(0, 0, w, h); }
    }
    g.drawImage(P.zeilen, 0, 0);
  }

  /** Zum Testen: Szene direkt waehlen (nr 0..9), ohne Textmodus-Start */
  window.jbDemoZustand = () => S;                                    // zum Testen: Klangwerte ansehen
  window.jbDemoSzene = (nr, baumStand) => { S.intro = INTRO; wechsel(nr); if (baumStand != null) S.baum = baumStand; };

  if (typeof jbVisAnmelden === "function")
    jbVisAnmelden({ id: "demo", name: "Dave-Box-Demo", text: "Die ganze DOS-Demoszene im Takt – mit Dave-Box-Logo", zeichnen: demo });
})();
