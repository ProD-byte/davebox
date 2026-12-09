/* ================================================================ Eigene Ansicht fuer „♫ DOS-Musik“: Synthwave
   80er-Neon wie auf alten Plattenhuellen: eine gestreifte Sonne sinkt hinter Berge, die aus dem Spektrum
   wachsen (aussen Bass, innen Hoehen), ein Neon-Gitter fliegt auf einen zu und pumpt im Bass, Sterne
   funkeln mit den Hoehen, und ueber allem liegen die Zeilen eines Roehrenmonitors.
   Gerechnet wird Pixel fuer Pixel in halber Aufloesung (160×45 im Player, 160×100 im Vollbild) und gross
   gezogen – pixelig wie VGA und leicht genug fuer den Pi. Die Schnittstelle steht oben in jukebox_vis.js. */
"use strict";

(function () {
  const S = { zeit: -1, bass: 0, mittel: 0.15, schlag: 0, hoehen: 0, fahrt: 0, phase: 0 };
  const rgb = (r, g, b) => (255 << 24 | (b & 255) << 16 | (g & 255) << 8 | (r & 255)) >>> 0;
  const klemm = v => v < 0 ? 0 : v > 255 ? 255 : v;

  /** Klang einmal pro Bild auswerten (Player und Vollbild teilen sich den Zustand) */
  function klangAuswerten(dt) {
    if (S.zeit === jbVis.t) return;
    S.zeit = jbVis.t;
    const bass = jbEnergie(0, 0.025);
    S.bass += (bass - S.bass) * Math.min(1, dt * 12);
    S.mittel += (bass - S.mittel) * Math.min(1, dt * 1.5);
    if (bass > 0.3 && bass > S.mittel * 1.18 && S.schlag < 0.35) S.schlag = 1;       // Bassschlag
    S.schlag = Math.max(0, S.schlag - dt * 3.2);
    S.hoehen += (jbEnergie(0.2, 0.55) - S.hoehen) * Math.min(1, dt * 8);
    S.fahrt += dt * (1.1 + S.bass * 3.5 + S.schlag * 2.5);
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
    const f = jbVis.freq, cx = pw / 2, schlag = S.schlag;

    // --- Berge aus dem Spektrum: aussen Bass, zur Mitte hin Hoehen, die Mitte bleibt frei fuer die Sonne
    const maxH = hy * 0.5;
    for (let x = 0; x < pw; x++) {
      const d = Math.abs(x + 0.5 - cx) / cx;
      const huelle = d < 0.18 ? 0 : Math.min(1, (d - 0.18) / 0.5);
      let v = 0;
      if (f) {
        const i = Math.floor(2 + Math.pow(1 - d, 2.2) * f.length * 0.22);
        v = (f[i] + f[i + 1] + f[i + 2]) / 765;
        v = Math.max(0, (v - 0.15) / 0.85);
      }
      roh[x] = (gestalt[x] * 0.35 + v * 0.9) * huelle * maxH;
    }
    for (let x = 0; x < pw; x++) {                                     // etwas glaetten, sonst zackt es zu sehr
      const ziel = (roh[x > 0 ? x - 1 : x] + 2 * roh[x] + roh[x < pw - 1 ? x + 1 : x]) / 4;
      berge[x] = ziel > berge[x] ? berge[x] + (ziel - berge[x]) * 0.6 : Math.max(ziel, berge[x] - dt * maxH * 1.4);
    }

    // --- Himmel, Sonne, Berge
    const r = ph * 0.32 * (1 + S.bass * 0.08 + schlag * 0.05), sy = hy - r * 0.15;
    const glow = r * 1.9, streifen = S.phase * 0.35;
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
          if (e < glow) { const k = (1 - e / glow); const k2 = k * k * (0.55 + schlag * 0.4); R += 255 * k2; G += 50 * k2; B += 120 * k2; }
        }
        const hoehe = hy - berge[x];
        if (y >= hoehe) {                                              // Berg davor, mit Neonkante
          if (y < hoehe + 1) { R = 60 + 195 * S.hoehen; G = 220; B = 255; }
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
      const k = s.h * (0.35 + 0.65 * Math.abs(Math.sin(S.phase * (1.5 + s.h * 3) + s.p))) * (0.6 + S.hoehen * 1.2);
      const v = klemm(255 * k);
      pix[o] = rgb(v, v, klemm(v + 40));
    }

    // --- Horizontlinie und Neon-Gitter, das auf einen zufliegt (Linien weich gerechnet, sonst flimmert es)
    const hell = 0.6 + 0.5 * schlag + 0.25 * S.bass;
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
    g.drawImage(P.puffer, 0, 0, w, h);
    g.drawImage(P.zeilen, 0, 0);
  }

  if (typeof jbVisAnmelden === "function")
    jbVisAnmelden({ id: "synthwave", name: "Synthwave", text: "Neon-Sonne, Berge und Gitter im 80er-Stil", zeichnen: synthwave });
})();
