/* ================================================================ CD-Laufwerk
   Einlegen beim Start, Wechseln im Spiel, Auswerfen nach dem Spiel – mit kleiner
   Animation, Laufwerksgeraeusch und Symbol in der Leiste. */

/* ---------- Geraeusch (selbst erzeugt, kein fremder Ton) ---------- */
klang.laufwerk = function (art) {
  klang.wecken();
  const ctx = klang.kontext(), ziel = klang.ziel();
  if (!ctx) return;
  const t0 = ctx.currentTime;
  const motor = (start, dauer, von, bis, laut = 0.035) => {
    const o = ctx.createOscillator(), g = ctx.createGain(), f = ctx.createBiquadFilter();
    o.type = "sawtooth"; f.type = "lowpass"; f.frequency.value = 900;
    o.frequency.setValueAtTime(von, t0 + start); o.frequency.linearRampToValueAtTime(bis, t0 + start + dauer);
    g.gain.setValueAtTime(0.0001, t0 + start); g.gain.linearRampToValueAtTime(laut, t0 + start + 0.05);
    g.gain.setValueAtTime(laut, t0 + start + dauer - 0.06); g.gain.linearRampToValueAtTime(0.0001, t0 + start + dauer);
    o.connect(f).connect(g).connect(ziel); o.start(t0 + start); o.stop(t0 + start + dauer + 0.02);
  };
  const klack = (start, laut = 0.25) => {
    const n = ctx.createBuffer(1, ctx.sampleRate * 0.04, ctx.sampleRate), d = n.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / d.length, 4);
    const q = ctx.createBufferSource(), g = ctx.createGain(), f = ctx.createBiquadFilter();
    q.buffer = n; f.type = "bandpass"; f.frequency.value = 1800; g.gain.value = laut;
    q.connect(f).connect(g).connect(ziel); q.start(t0 + start);
  };
  const surren = (start, dauer) => {
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.type = "sine"; o.frequency.setValueAtTime(180, t0 + start); o.frequency.exponentialRampToValueAtTime(1400, t0 + start + dauer);
    g.gain.setValueAtTime(0.0001, t0 + start); g.gain.linearRampToValueAtTime(0.02, t0 + start + 0.2);
    g.gain.linearRampToValueAtTime(0.0001, t0 + start + dauer);
    o.connect(g).connect(ziel); o.start(t0 + start); o.stop(t0 + start + dauer + 0.02);
  };
  if (art === "aus") { klack(0); motor(0.02, 0.38, 70, 90); klack(0.42, 0.18); motor(0.85, 0.35, 90, 70); klack(1.22); }
  else { klack(0); motor(0.02, 0.32, 70, 90); motor(0.55, 0.32, 90, 70); klack(0.9); surren(0.95, 0.7); }
};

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

function cdAnimation(art, text, unten) {
  $$(".cd-anim").forEach(x => x.remove());
  const a = el(`<div class="cd-anim ${art}">
      <div class="cd-laufwerk"><div class="cd-welt">
        <div class="cd-oben"></div><div class="cd-seite"></div>
        <div class="cd-lade"><div class="cd-mulde"></div><div class="cd-scheibe"><div class="cd-druck"></div><div class="cd-marker"><b class="kein-tr"></b><span></span></div></div><div class="cd-blende"></div></div>
        <div class="cd-front"><div class="cd-schlitz"></div><div class="cd-led"></div><div class="cd-knopf"></div></div>
      </div></div>
      <div class="cd-text kein-tr"></div><div class="cd-unten"></div></div>`);
  const l = zustand.laeuft;
  beschriften($(".cd-scheibe", a), laufwerkSpiel(), scheibenNummer(text, l && l.cds ? l.cds.length : undefined), "CD");
  $(".cd-text", a).textContent = text || "";
  $(".cd-unten", a).textContent = unten || "";
  $("#buehne").appendChild(a);
  klang.laufwerk(art === "aus" ? "aus" : "ein");
  setTimeout(() => a.classList.add("weg"), art === "aus" ? 2300 : 2000);
  setTimeout(() => a.remove(), art === "aus" ? 2700 : 2400);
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
  const ctx = klang.kontext(), ziel = klang.ziel();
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
