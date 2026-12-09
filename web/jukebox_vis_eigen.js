/* ================================================================ Eigene Ansicht fuer „♫ DOS-Musik“: Synthwave
   80er-Neon wie auf alten Plattenhuellen: eine gestreifte Sonne sinkt hinter Berge, die aus dem Spektrum
   wachsen (aussen Bass, innen Hoehen), ein Neon-Gitter fliegt auf einen zu und pumpt im Bass, Sterne
   funkeln mit den Hoehen, und ueber allem liegen die Zeilen eines Roehrenmonitors.
   Gerechnet wird Pixel fuer Pixel in halber Aufloesung (160×45 im Player, 160×100 im Vollbild) und gross
   gezogen – pixelig wie VGA und leicht genug fuer den Pi. Die Schnittstelle steht oben in jukebox_vis.js. */
"use strict";

(function () {
  const S = { zeit: -1, bass: 0, schlag: 0, kick: 0, hoehen: 0, funkeln: 0, fahrt: 0, phase: 0, streifen: 0,
    baender: new Float32Array(6), spitzen: new Float32Array(6).fill(0.2), mittelB: new Float32Array(6),
    vorher: null, fluss: 0, flussH: 0, seit: 9, hiNeu: false, bergSpitze: 0.3, bergBoden: 0.1 };
  const BAENDER = [[0, 0.01], [0.01, 0.03], [0.03, 0.07], [0.07, 0.15], [0.15, 0.3], [0.3, 0.6]];
  const rgb = (r, g, b) => (255 << 24 | (b & 255) << 16 | (g & 255) << 8 | (r & 255)) >>> 0;
  const klemm = v => v < 0 ? 0 : v > 255 ? 255 : v;

  /** Klang einmal pro Bild auswerten (Player und Vollbild teilen sich den Zustand).
      Jedes Band regelt seinen Pegel selbst nach (leise Stuecke schlagen genauso aus), schneller Anstieg,
      kurzes Abklingen; Schlaege erkennt der spektrale Fluss (ploetzlicher Energiezuwachs im Bass). */
  function klangAuswerten(dt) {
    if (S.zeit === jbVis.t) return;
    S.zeit = jbVis.t;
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
      S.mittelB[k] += (roh - S.mittelB[k]) * Math.min(1, dt * 1.2);
      const boden = S.mittelB[k] * 0.92;
      const n = Math.min(1, Math.pow(Math.max(0, roh - boden) / Math.max(0.04, S.spitzen[k] - boden), 1.2));
      S.baender[k] = n > S.baender[k] ? n : Math.max(n, S.baender[k] - dt * 4);
    }
    const bass = Math.max(S.baender[0], S.baender[1]), hoch = (S.baender[4] + S.baender[5]) / 2;
    S.bass = bass > S.bass ? bass : Math.max(bass, S.bass - dt * 3.5);
    S.hoehen = hoch > S.hoehen ? hoch : Math.max(hoch, S.hoehen - dt * 5);
    S.fluss += (fluss - S.fluss) * Math.min(1, dt * 2.5);
    S.flussH += (flussHoch - S.flussH) * Math.min(1, dt * 2.5);
    S.seit += dt; S.hiNeu = false;
    if (fluss > S.fluss * 1.5 + 0.012 && S.bass > 0.35 && S.seit > 0.16) { S.schlag = 1; S.kick = 1; S.seit = 0; }
    if (flussHoch > S.flussH * 1.6 + 0.008 && S.hoehen > 0.3) { S.hiNeu = true; S.funkeln = 1; }
    S.schlag = Math.max(0, S.schlag - dt * 3.2);
    S.kick = Math.max(0, S.kick - dt * 6);
    S.funkeln = Math.max(0, S.funkeln - dt * 8);
    S.fahrt += dt * (0.7 + S.bass * 5 + S.kick * 6);
    S.streifen += dt * (0.2 + S.bass * 1.5 + S.kick * 2);
    S.phase += dt;
  }

  /** Puffer, Himmelsfarben, Sterne und Roehrenzeilen je Leinwandgroesse einmal anlegen */
  function vorbereiten(c, w, h) {
    const pw = Math.ceil(w / 2), ph = Math.ceil(h / 2);
    if (c._swPw === pw && c._swPh === ph) return c._sw;
    c._swPw = pw; c._swPh = ph;
    const puffer = document.createElement("canvas"); puffer.width = pw; puffer.height = ph;
    const pctx = puffer.getContext("2d"), bild = pctx.createImageData(pw, ph);
    const hy = Math.round(ph * 0.6);                                  // Horizont
    const himmel = new Array(hy);
    for (let y = 0; y < hy; y++) {
      const t = y / hy, glut = Math.pow(t, 5);
      himmel[y] = [8 + 90 * t + 150 * glut, 2 + 14 * t + 40 * glut, 28 + 70 * t + 40 * glut];
    }
    let s = 7;
    const zufall = () => (s = (s * 16807) % 2147483647) / 2147483647;
    const sterne = [];
    for (let i = 0; i < pw * hy / 55; i++) sterne.push({ x: Math.floor(zufall() * pw), y: Math.floor(zufall() * hy * 0.8), h: 0.3 + zufall() * 0.7, p: zufall() * 6.3 });
    const gestalt = new Float32Array(pw);                             // feste Bergform, spiegelgleich
    for (let x = 0; x < pw; x++) {
      const d = Math.abs(x - pw / 2) / (pw / 2);
      gestalt[x] = 0.55 + 0.25 * Math.sin(d * 23) + 0.2 * Math.sin(d * 57 + 1);
    }
    const zeilen = document.createElement("canvas"); zeilen.width = w; zeilen.height = h;
    const z = zeilen.getContext("2d");
    z.fillStyle = "rgba(0,0,0,0.32)";
    for (let y = 1; y < h; y += 2) z.fillRect(0, y, w, 1);
    const rand = z.createRadialGradient(w / 2, h / 2, Math.min(w, h) * 0.35, w / 2, h / 2, Math.max(w, h) * 0.62);
    rand.addColorStop(0, "rgba(0,0,0,0)"); rand.addColorStop(1, "rgba(0,0,0,0.55)");
    z.fillStyle = rand; z.fillRect(0, 0, w, h);
    c._sw = { pw, ph, hy, puffer, pctx, bild, pix: new Uint32Array(bild.data.buffer), himmel, sterne, gestalt,
      berge: new Float32Array(pw), roh: new Float32Array(pw), zeilen };
    return c._sw;
  }

  function synthwave(g, w, h, dt, c) {
    klangAuswerten(dt);
    const P = vorbereiten(c, w, h), { pw, ph, hy, pix, himmel, berge, roh, gestalt } = P;
    const f = jbVis.freq, cx = pw / 2, schlag = S.kick;

    // --- Berge aus dem Spektrum: aussen Bass, zur Mitte hin Hoehen, die Mitte bleibt frei fuer die Sonne
    const maxH = hy * 0.62;
    let fMax = 0, fSum = 0;                                            // Pegel der Berge selbst nachregeln
    for (let x = 0; x < pw; x++) {
      const d = Math.abs(x + 0.5 - cx) / cx;
      const huelle = d < 0.18 ? 0 : Math.min(1, (d - 0.18) / 0.5);
      let v = 0;
      if (f) {
        const i = Math.floor(2 + Math.pow(1 - d, 2.2) * f.length * 0.22);
        v = (f[i] + f[i + 1] + f[i + 2]) / 765;
        fMax = Math.max(fMax, v); fSum += v;
        v = Math.min(1, Math.max(0, (v - S.bergBoden) / Math.max(0.05, S.bergSpitze - S.bergBoden)));
      }
      roh[x] = (gestalt[x] * 0.25 + v * 1.0) * huelle * maxH;
    }
    if (S.bergZeit !== jbVis.t) {
      S.bergZeit = jbVis.t;
      S.bergSpitze = Math.max(fMax, S.bergSpitze - dt * 0.1, 0.12);
      S.bergBoden += (fSum / pw * 0.8 - S.bergBoden) * Math.min(1, dt * 1.2);
    }
    for (let x = 0; x < pw; x++) {                                     // etwas glaetten, sonst zackt es zu sehr
      const ziel = (roh[x > 0 ? x - 1 : x] + 2 * roh[x] + roh[x < pw - 1 ? x + 1 : x]) / 4;
      berge[x] = ziel > berge[x] ? berge[x] + (ziel - berge[x]) * 0.85 : Math.max(ziel, berge[x] - dt * maxH * 2.6);
    }

    // --- Himmel, Sonne, Berge
    const r = ph * 0.32 * (0.92 + S.bass * 0.16 + schlag * 0.14), sy = hy - r * 0.15;
    const glow = r * 1.9, streifen = S.streifen;
    for (let y = 0; y < hy; y++) {
      const hm = himmel[y], dy = (y - sy) / r, o = y * pw;
      for (let x = 0; x < pw; x++) {
        let R = hm[0], G = hm[1], B = hm[2];
        const dx = (x + 0.5 - cx) / r, dd = dx * dx + dy * dy;
        if (dd < 1) {                                                  // Sonne: gelb oben, pink unten, Streifen unten
          const t = (dy + 1) / 2;
          const luecke = dy > -0.45 && ((dy * 6 + streifen) % 1 + 1) % 1 < (dy + 0.45) * 0.6;
          if (!luecke) { R = 255; G = 225 - 190 * t; B = 70 + 90 * t; }
        } else {
          const e = Math.sqrt(dd) * r;
          if (e < glow) { const k = (1 - e / glow); const k2 = k * k * (0.35 + S.bass * 0.5 + schlag * 0.6); R += 255 * k2; G += 50 * k2; B += 120 * k2; }
        }
        const hoehe = hy - berge[x];
        if (y >= hoehe) {                                              // Berg davor, mit Neonkante
          if (y < hoehe + 1) { R = 60 + 195 * Math.max(S.hoehen, S.funkeln); G = 220; B = 255; }
          else { const t = (y - hoehe) / (berge[x] + 1); R = 40 - 25 * t; G = 6; B = 70 - 30 * t; }
        }
        pix[o + x] = rgb(klemm(R), klemm(G), klemm(B));
      }
    }
    for (const s of P.sterne) {                                        // Sterne funkeln mit den Hoehen
      const o = s.y * pw + s.x;
      if (s.y >= hy - berge[s.x]) continue;
      const dx = (s.x - cx) / r, dy = (s.y - sy) / r;
      if (dx * dx + dy * dy < 1.4) continue;
      const k = s.h * (0.35 + 0.65 * Math.abs(Math.sin(S.phase * (1.5 + s.h * 3) + s.p))) * (0.3 + S.hoehen * 1.3 + S.funkeln);
      const v = klemm(255 * k);
      pix[o] = rgb(v, v, klemm(v + 40));
    }

    // --- Horizontlinie und Neon-Gitter, das auf einen zufliegt (Linien weich gerechnet, sonst flimmert es)
    const hell = 0.45 + 0.9 * schlag + 0.4 * S.bass;
    for (let x = 0; x < pw; x++) pix[hy * pw + x] = rgb(255, klemm(110 + 120 * schlag), 230);
    const tief = ph - hy, K = tief * 1.6, fahrt = S.fahrt, breit = K * 0.3;
    const lR = 255 * hell, lG = (40 + 110 * schlag) * hell, lB = 215 * hell;
    for (let y = hy + 1; y < ph; y++) {
      const dz = y - hy, zA = K / (dz - 0.5), zB = K / (dz + 0.5), zm = K / dz;
      const nah = dz / tief;                                           // 0 am Horizont .. 1 vorn
      const u = zm + fahrt, uf = u - Math.floor(u);
      const quer = Math.max(0, 1 - Math.min(uf, 1 - uf) / Math.max(0.0001, zA - zB));
      const schritt = zm / breit;                                      // Weltbreite je Pixel
      const dicht = schritt > 0.28 ? Math.min(1, (schritt - 0.28) * 1.8) : 0;
      const sicht = 0.25 + 0.75 * Math.min(1, nah * 2.2);
      const o = y * pw;
      for (let x = 0; x < pw; x++) {
        const wx = (x + 0.5 - cx) * schritt, wf = wx - Math.floor(wx);
        let senk = Math.max(0, 1 - Math.min(wf, 1 - wf) / schritt);
        senk += (0.45 - senk) * dicht;                                 // ganz hinten nur noch Schimmer
        const a = Math.min(1, Math.max(quer, senk)) * sicht;
        const sx = (x + 0.5 - cx) / (r * 1.3), spiegel = Math.max(0, 1 - sx * sx) * (1 - nah) * (1 - nah);
        const gR = 14 + 40 * (1 - nah) + 150 * spiegel, gG = 2 + 6 * (1 - nah) + 50 * spiegel, gB = 32 + 30 * (1 - nah) + 60 * spiegel;
        pix[o + x] = rgb(klemm(gR + (lR - gR) * a), klemm(gG + (lG - gG) * a), klemm(gB + (lB - gB) * a));
      }
    }

    // --- gross ziehen, Roehrenzeilen drueber
    P.pctx.putImageData(P.bild, 0, 0);
    g.imageSmoothingEnabled = false;
    const z = 1 + S.kick * 0.09 + S.bass * 0.02;                     // Stoss im Takt: Bild springt kurz heran und wackelt
    const rx = (Math.random() - 0.5) * S.kick * w * 0.03, ry = (Math.random() - 0.5) * S.kick * h * 0.03;
    g.drawImage(P.puffer, (w - w * z) / 2 + rx, (h - h * z) / 2 + ry, w * z, h * z);
    const blitz = S.kick * 0.22 + S.funkeln * 0.05;
    if (blitz > 0.02) { g.fillStyle = `rgba(255,190,240,${blitz})`; g.fillRect(0, 0, w, h); }
    g.drawImage(P.zeilen, 0, 0);
  }

  window.jbSynthZustand = () => S;                                   // zum Testen: Klangwerte ansehen

  if (typeof jbVisAnmelden === "function")
    jbVisAnmelden({ id: "synthwave", name: "Synthwave", text: "Neon-Sonne, Berge und Gitter im 80er-Stil", zeichnen: synthwave });
})();
