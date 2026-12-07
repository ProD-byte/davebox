/* ================================================================ Bildschirm & Touch
   Zeigt, welcher Bildschirm und welcher Touchscreen erkannt wurden, und stellt
   Drehung, Display-Modell (fuer DSI-Displays) und Touch-Kalibrierung ein.
   Die Arbeit macht werkzeuge/pi/anzeige/davebox_anzeige.py (ueber /api/anzeige).
   Am PC laeuft alles auf einem nachgebauten Pi-Dateisystem (Demo). */

// flacher Bildschirm mit Finger davor
SYMBOLE.anzeige = sprite([
  "................", ".kkkkkkkkkkkkkk.", ".kccccccccccccck", ".kcbbbbbbbbbbbck", ".kcbppppppppbck.",
  ".kcbpyyppppbbck.", ".kcbppppppppbck.", ".kcbbbbbbbbbbck.", ".kccccccccccccck", ".kkkkkkkkkkkkkk.",
  "......kwk.......", ".....kwwwk......", ".....kwwwkkk....", "....kwwwwwwwk...", "....kwwwwwwwk...", ".....kkkkkkk...."]);

const DREHUNGEN = [[0, "Normal"], [90, "90° rechts"], [180, "Kopfüber"], [270, "90° links"]];

function anzeigeFenster() {
  const d = el(`<div class="anzeige">
      <div class="lan-kopf"><img class="sym"><div><b>Bildschirm &amp; Touch.</b>
        Hier siehst du, welcher Bildschirm an der Dave Box hängt, und kannst ihn drehen und den Touchscreen genau einstellen.
        <span class="lan-tipp">Touch funktioniert überall wie die Maus: tippen = klicken, zweimal tippen = Doppelklick, lange drücken = Menü, wischen = blättern.</span></div></div>
      <div class="anzeige-box"><div class="anzeige-leer">Suche Bildschirme …</div></div>
    </div>`);
  $(".lan-kopf img", d).src = SYMBOLE.anzeige;
  const box = $(".anzeige-box", d);
  const f = fenster({ titel: "Bildschirm", inhalt: d, breite: 1080, id: "anzeige", knoepfe: [{ text: "Fertig", haupt: true }] });
  let st = null, beschaeftigt = false;

  async function senden(daten, text) {
    if (beschaeftigt) return;
    beschaeftigt = true; box.classList.add("arbeitet");
    try { st = await api("/api/anzeige", daten); malen(); if (text) klang.klick(); }
    catch (e) { meldung("Bildschirm", e.message, true); }
    finally { beschaeftigt = false; box.classList.remove("arbeitet"); }
  }

  function malen() {
    box.innerHTML = "";
    if (!st || !st.da) {
      box.innerHTML = `<div class="freunde-netz"><i class="freunde-lampe aus"></i><div class="freunde-text">
        <b>Nicht verfügbar</b><small>Bildschirm-Einstellungen gibt es nur auf der Dave Box selbst.</small></div></div>`;
      return;
    }
    if (st.demo) box.appendChild(el(`<div class="anzeige-demo"><b>Vorschau am PC:</b> Die Werte stammen von einem nachgebauten Raspberry Pi
      (Touch Display 2 an DSI, Waveshare 7″ HDMI mit USB-Touch). Änderungen landen nur dort. <button class="knopf klein">Demo zurücksetzen</button></div>`));
    if (st.demo) $(".anzeige-demo button", box).onclick = () => senden({ aktion: "demo_zuruecksetzen" });
    if (!st.installiert) box.appendChild(el(`<div class="anzeige-warnung">Die Einrichtung ist auf dieser Box nicht installiert – anzeigen geht, ändern nicht.
      (Beim Bau des SD-Images: werkzeuge/pi/anzeige/installieren.sh)</div>`));
    if (st.neustart_noetig) {
      const n = el(`<div class="anzeige-neustart"><span>Gespeichert. Wirkt nach einem Neustart der Dave Box.</span><button class="knopf haupt">Jetzt neu starten</button></div>`);
      $("button", n).onclick = () => MENUE_AKTIONEN.neustart ? MENUE_AKTIONEN.neustart() : null;
      box.appendChild(n);
    }

    // ---- erkannte Bildschirme
    const verbunden = st.anzeigen.filter(a => a.verbunden);
    const liste = el(`<div class="anzeige-abschnitt"><h3>Erkannte Bildschirme</h3><div class="anzeige-geraete"></div></div>`);
    const g = $(".anzeige-geraete", liste);
    if (!verbunden.length) g.appendChild(el(`<div class="anzeige-leer">Kein Bildschirm gemeldet. Ein DSI-Display (Flachbandkabel) erscheint erst, wenn unten sein Modell gewählt und neu gestartet wurde.</div>`));
    verbunden.forEach(a => {
      const m = a.modell || {};
      const k = el(`<div class="anzeige-geraet"><span class="anzeige-stecker"></span><div><b></b><small></small><small class="anzeige-hinweis"></small></div></div>`);
      $(".anzeige-stecker", k).textContent = a.art === "dsi" ? "DSI" : a.art === "hdmi" ? "HDMI" : a.art.toUpperCase();
      $("b", k).textContent = m.name || a.anschluss;
      const ed = a.edid || {};
      $("small", k).textContent = [a.anschluss, a.modi[0] || ed.bevorzugt, ed.name && ed.name !== m.name ? `meldet sich als „${ed.name}“` : "",
        m.touch ? `Touch: ${m.touch.controller}` : m.id === null ? "" : "ohne Touch"].filter(Boolean).join(" · ");
      $(".anzeige-hinweis", k).textContent = m.hinweis || "";
      g.appendChild(k);
    });
    box.appendChild(liste);

    // ---- Touch-Geraete
    const t = el(`<div class="anzeige-abschnitt"><h3>Touchscreen</h3><div class="anzeige-geraete"></div>
        <div class="anzeige-reihe"><button class="knopf haupt gross-touch" data-k="kal">Touch kalibrieren</button>
        <button class="knopf gross-touch" data-k="weg">Kalibrierung zurücksetzen</button><span class="anzeige-matrix"></span></div></div>`);
    const tg = $(".anzeige-geraete", t);
    if (!st.touch.length) tg.appendChild(el(`<div class="anzeige-leer">Kein Touchscreen gefunden – bedienen mit Maus oder Gamepad.</div>`));
    st.touch.forEach(x => {
      const k = el(`<div class="anzeige-geraet"><span class="anzeige-stecker"></span><div><b></b><small></small></div></div>`);
      $(".anzeige-stecker", k).textContent = (x.bus || "?").toUpperCase();
      $("b", k).textContent = x.name;
      $("small", k).textContent = [x.event, x.usb_id, x.hersteller, x.mehrfinger ? "Mehrfinger" : "ein Finger"].filter(Boolean).join(" · ");
      tg.appendChild(k);
    });
    (st.usb_touch_ohne_treiber || []).forEach(x => tg.appendChild(el(`<div class="anzeige-warnung"></div>`)).textContent =
      `USB-Touch ${x.usb_id} (${x.hersteller}) steckt, hat aber keinen Treiber geladen.`);
    $(".anzeige-matrix", t).textContent = st.matrix !== "1 0 0 0 1 0" ? "Matrix: " + st.matrix : "nicht kalibriert";
    $('[data-k="kal"]', t).onclick = () => { klang.klick(); touchKalibrieren(m => senden({ aktion: "kalibrieren", matrix: m }, true)); };
    $('[data-k="weg"]', t).onclick = () => senden({ aktion: "kalibrierung_weg" }, true);
    $('[data-k="weg"]', t).disabled = st.zustand.kalibrierung.join(" ") === "1 0 0 0 1 0";
    box.appendChild(t);

    // ---- Drehung
    const dr = el(`<div class="anzeige-abschnitt"><h3>Drehung</h3><div class="anzeige-drehungen"></div></div>`);
    DREHUNGEN.forEach(([grad, text]) => {
      const b = el(`<button class="anzeige-drehung"><span class="anzeige-mini"><i>D</i></span><b></b></button>`);
      $(".anzeige-mini", b).style.transform = `rotate(${grad}deg)`;
      $("b", b).textContent = text;
      b.classList.toggle("gewaehlt", st.zustand.drehung === grad);
      b.onclick = () => { if (st.zustand.drehung !== grad) senden({ aktion: "drehen", grad }, true); };
      $(".anzeige-drehungen", dr).appendChild(b);
    });
    box.appendChild(dr);

    // ---- Bildlage (HDMI): Bild verschieben/verkleinern, passend zu Gehaeuse und Monitor
    if (verbunden.some(a => a.art === "hdmi")) {
      const r = st.zustand.rand || { links: 0, rechts: 0, oben: 0, unten: 0 };
      const bl = el(`<div class="anzeige-abschnitt"><h3>Bildlage <small>(Bild verschieben oder verkleinern, passend zu Gehäuse und Monitor)</small></h3>
          <div class="anzeige-reihe"><button class="knopf haupt gross-touch">Bildlage einstellen</button><span class="anzeige-matrix"></span></div></div>`);
      $(".anzeige-matrix", bl).textContent = Object.values(r).some(v => v)
        ? `Rand: links ${r.links}, rechts ${r.rechts}, oben ${r.oben}, unten ${r.unten} Pixel` : "kein Rand eingestellt";
      const hd = verbunden.find(a => a.art === "hdmi"), modus = ((hd && hd.modi[0]) || "").split("x").map(Number);
      if (st.zustand.drehung % 180) modus.reverse();   // hochkant: Breite und Hoehe tauschen
      $("button", bl).onclick = () => { klang.klick(); bildlageEinstellen(r, st.rand_aktiv || r, modus, w => senden({ aktion: "rand", rand: w }, true)); };
      box.appendChild(bl);
    }

    // ---- Display-Modell (wichtig fuer DSI, die sich nicht selbst melden)
    const mo = el(`<div class="anzeige-abschnitt"><h3>Display-Modell <small>(für Displays am Flachbandkabel nötig)</small></h3>
        <div class="anzeige-reihe"><select class="anzeige-wahl"></select>
        <div class="anzeige-ports"><button data-port="dsi1">DISP 1</button><button data-port="dsi0">DISP 0</button></div>
        <button class="knopf haupt gross-touch">Übernehmen</button></div>
        <div class="anzeige-config"></div></div>`);
    const sel = $("select", mo);
    sel.appendChild(new Option("Automatisch erkennen", ""));
    st.modelle.filter(x => x.anschluss !== "hdmi").forEach(x => sel.appendChild(new Option(x.name + (x.nicht_empfohlen ? " – nicht empfohlen" : ""), x.id)));
    sel.value = st.zustand.modell || "";
    let port = st.zustand.port || "dsi1";
    const ports = $$(".anzeige-ports button", mo);
    const portMalen = () => ports.forEach(p => p.classList.toggle("gewaehlt", p.dataset.port === port));
    ports.forEach(p => p.onclick = () => { klang.wahl(); port = p.dataset.port; portMalen(); });
    portMalen();
    $(".knopf.haupt", mo).onclick = () => senden({ aktion: "modell", id: sel.value, port }, true);
    const cfg = $(".anzeige-config", mo);
    cfg.textContent = st.config.block.length
      ? "config.txt: " + st.config.block.filter(z => z !== "[all]").join(" · ")
      : "config.txt: keine Zusatz-Overlays (HDMI braucht keine).";
    box.appendChild(mo);
  }

  async function laden() {
    try { st = await api("/api/anzeige?neu=1"); } catch (e) { st = { da: false }; }
    malen();
  }
  laden();
  return f;
}

/* ---------------------------------------------------------------- Bildlage
   Vollbild mit Rahmen: Mit den Pfeilen schiebt man das Bild, mit +/- macht man es
   kleiner/groesser, bis der Rahmen ringsum ganz zu sehen ist (z. B. im Gehaeuse-Ausschnitt).
   Die Vorschau verschiebt nur den Rahmen; der Pi uebernimmt es als Rand (cmdline.txt)
   beim naechsten Start - dann gilt es fuer alles, auch DOSBox und ScummVM. */
function bildlageEinstellen(start, aktiv, modus, fertig) {
  const SCHRITT = 10, MAX = 400, SEITEN = ["links", "rechts", "oben", "unten"];
  const alt = { links: 0, rechts: 0, oben: 0, unten: 0, ...aktiv };   // der Rand, der gerade wirklich wirkt
  let r = { ...start };
  const o = el(`<div class="bildlage"><div class="bildlage-rahmen">
        <div class="bildlage-kante links"><button class="knopf" data-kante="links" data-d="-1">◀</button><button class="knopf" data-kante="links" data-d="1">▶</button></div>
        <div class="bildlage-kante rechts"><button class="knopf" data-kante="rechts" data-d="1">◀</button><button class="knopf" data-kante="rechts" data-d="-1">▶</button></div>
        <div class="bildlage-kante oben"><button class="knopf" data-kante="oben" data-d="-1">▲</button><button class="knopf" data-kante="oben" data-d="1">▼</button></div>
        <div class="bildlage-kante unten"><button class="knopf" data-kante="unten" data-d="1">▲</button><button class="knopf" data-kante="unten" data-d="-1">▼</button></div>
      </div><div class="bildlage-mitte">
      <b>Bildlage einstellen</b>
      <span>Der weiße Rahmen muss ringsum ganz zu sehen sein. Verschieben mit den Pfeilen hier, Größe mit + und −. Die Pfeile an jedem Rand schieben nur diese eine Kante.</span>
      <div class="bildlage-tasten">
        <button class="knopf" data-k="oben">▲</button>
        <div><button class="knopf" data-k="links">◀</button><button class="knopf" data-k="rechts">▶</button></div>
        <button class="knopf" data-k="unten">▼</button>
      </div>
      <div class="bildlage-tasten2"><button class="knopf" data-k="kleiner">− kleiner</button><button class="knopf" data-k="groesser">+ größer</button></div>
      <small class="bildlage-werte"></small><small class="bildlage-hinweis"></small>
      <div class="bildlage-knoepfe"><button class="knopf haupt" data-k="ok">Übernehmen</button>
        <button class="knopf" data-k="null">Kein Rand</button><button class="knopf" data-k="ab">Abbrechen</button></div>
      </div></div>`);
  document.body.appendChild(o);
  const rahmen = $(".bildlage-rahmen", o), werte = $(".bildlage-werte", o), hinweis = $(".bildlage-hinweis", o);
  const begrenzen = v => Math.max(0, Math.min(MAX, v));
  function malen() {
    // Vorschau: nur der Unterschied zum gerade aktiven Rand ist sichtbar. Der aktive Rand
    // verkleinert das ganze Bild, darum Bildschirm-Pixel in Seiten-Pixel umrechnen.
    // modus = Aufloesung des Ausgangs (z. B. 1280x720); die Seite fuellt sie, verkleinert um den aktiven Rand
    const dpr = devicePixelRatio || 1;
    const B = modus && modus[0] > 0 ? modus[0] : innerWidth * dpr, H = modus && modus[1] > 0 ? modus[1] : innerHeight * dpr;
    const fx = innerWidth / Math.max(1, B - alt.links - alt.rechts), fy = innerHeight / Math.max(1, H - alt.oben - alt.unten);
    for (const [seite, css, f] of [["links", "left", fx], ["rechts", "right", fx], ["oben", "top", fy], ["unten", "bottom", fy]])
      rahmen.style[css] = Math.max(0, (r[seite] - alt[seite]) * f) + "px";
    const kleiner = SEITEN.some(x => r[x] < alt[x]);
    hinweis.textContent = kleiner ? "Weniger Rand als jetzt lässt sich erst nach dem Neustart sehen." : "";
    werte.textContent = `Rand: links ${r.links}, rechts ${r.rechts}, oben ${r.oben}, unten ${r.unten} Pixel`;
  }
  function schieben(k) {
    const n = { ...r };
    if (k === "links") { n.links -= SCHRITT; n.rechts += SCHRITT; }
    if (k === "rechts") { n.links += SCHRITT; n.rechts -= SCHRITT; }
    if (k === "oben") { n.oben -= SCHRITT; n.unten += SCHRITT; }
    if (k === "unten") { n.oben += SCHRITT; n.unten -= SCHRITT; }
    if (k === "kleiner") SEITEN.forEach(x => n[x] += SCHRITT / 2);
    if (k === "groesser") SEITEN.forEach(x => n[x] -= SCHRITT / 2);
    SEITEN.forEach(x => n[x] = begrenzen(n[x]));
    r = n; klang.wahl(); malen();
  }
  const schliessen = () => { removeEventListener("keydown", taste, true); o.parentNode && o.parentNode.removeChild(o); };
  const TASTEN = { ArrowLeft: "links", ArrowRight: "rechts", ArrowUp: "oben", ArrowDown: "unten", "+": "groesser", "-": "kleiner" };
  const taste = e => {
    if (e.key === "Escape") { e.stopPropagation(); schliessen(); }
    else if (e.key === "Enter") { e.stopPropagation(); schliessen(); fertig(SEITEN.map(x => r[x])); }
    else if (TASTEN[e.key]) { e.preventDefault(); e.stopPropagation(); schieben(TASTEN[e.key]); }
  };
  addEventListener("keydown", taste, true);
  $$(".bildlage-tasten button, .bildlage-tasten2 button", o).forEach(b => b.onclick = () => schieben(b.dataset.k));
  $$(".bildlage-kante button", o).forEach(b => b.onclick = () => {
    const k = b.dataset.kante;
    r = { ...r, [k]: begrenzen(r[k] + Number(b.dataset.d) * SCHRITT) }; klang.wahl(); malen();
  });
  $('[data-k="null"]', o).onclick = () => { r = { links: 0, rechts: 0, oben: 0, unten: 0 }; klang.wahl(); malen(); };
  $('[data-k="ab"]', o).onclick = schliessen;
  $('[data-k="ok"]', o).onclick = () => { schliessen(); fertig(SEITEN.map(x => r[x])); };
  malen();
}

/* ---------------------------------------------------------------- Kalibrierung
   Vollbild mit vier Zielkreuzen. Gemessen wird in Bildschirm-Koordinaten (0..1);
   daraus wird per kleinster Quadrate eine affine Korrektur [a b c d e f] berechnet,
   die das Skript mit Drehung und alter Kalibrierung verrechnet. */
function touchKalibrieren(fertig) {
  const ZIELE = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]];
  const o = el(`<div class="kalib"><div class="kalib-text"><b>Touch kalibrieren</b><span></span></div>
      <i class="kalib-kreuz"></i><div class="kalib-knoepfe versteckt">
      <button class="knopf haupt" data-k="ok">Übernehmen</button><button class="knopf" data-k="nochmal">Nochmal</button>
      <button class="knopf" data-k="ab">Abbrechen</button></div></div>`);
  document.body.appendChild(o);
  const kreuz = $(".kalib-kreuz", o), text = $(".kalib-text span", o), knoepfe = $(".kalib-knoepfe", o);
  let gemessen = [], matrix = null, uhr = null;
  const zu = () => { clearTimeout(uhr); removeEventListener("keydown", taste, true); window.tastenFang = null; o.remove(); };
  // Gamepad: B bricht ab, sonst nichts an die Fenster dahinter durchreichen
  window.tastenFang = art => { if (art === "zurueck") zu(); return true; };
  const taste = e => { if (e.key === "Escape") { e.stopPropagation(); zu(); } };
  addEventListener("keydown", taste, true);
  const wach = () => { clearTimeout(uhr); uhr = setTimeout(zu, 40000); };   // falls Touch gar nicht geht

  function ziel() {
    const [x, y] = ZIELE[gemessen.length];
    kreuz.style.left = x * 100 + "%"; kreuz.style.top = y * 100 + "%"; kreuz.classList.remove("versteckt");
    kreuz.classList.remove("puls"); void kreuz.offsetWidth; kreuz.classList.add("puls");
    text.textContent = `Tippe genau in die Mitte des Kreuzes (${gemessen.length + 1} von 4). Esc bricht ab.`;
    wach();
  }
  function start() { gemessen = []; matrix = null; knoepfe.classList.add("versteckt"); $$(".kalib-probe", o).forEach(p => p.remove()); ziel(); }

  o.addEventListener("pointerdown", e => {
    if (e.target.closest(".kalib-knoepfe")) return;
    e.preventDefault(); e.stopPropagation(); wach();
    const p = [e.clientX / innerWidth, e.clientY / innerHeight];
    if (matrix) {   // Probe-Modus: zeigen, wo der Finger nach der Korrektur landen wuerde
      const q = el(`<i class="kalib-probe"></i>`);
      q.style.left = (matrix[0] * p[0] + matrix[1] * p[1] + matrix[2]) * 100 + "%";
      q.style.top = (matrix[3] * p[0] + matrix[4] * p[1] + matrix[5]) * 100 + "%";
      o.appendChild(q); setTimeout(() => q.remove(), 1500);
      return;
    }
    klang.wahl();
    gemessen.push(p);
    if (gemessen.length < ZIELE.length) return ziel();
    kreuz.classList.add("versteckt");
    matrix = affinAusgleich(gemessen, ZIELE);
    const fehler = Math.max(...gemessen.map((m, i) => Math.hypot(m[0] - ZIELE[i][0], m[1] - ZIELE[i][1])));
    if (!matrix) { text.textContent = "Die Punkte passen nicht zusammen. Bitte nochmal."; setTimeout(start, 1500); return; }
    text.textContent = fehler < 0.01 ? "Der Touchscreen sitzt schon genau. Du kannst trotzdem übernehmen." :
      "Fertig! Tippe zum Ausprobieren irgendwo hin – der gelbe Punkt zeigt, wo der Finger künftig landet.";
    knoepfe.classList.remove("versteckt");
  }, true);
  $('[data-k="ok"]', o).onclick = () => { const m = matrix; zu(); fertig(m.map(v => Math.round(v * 1e6) / 1e6)); };
  $('[data-k="nochmal"]', o).onclick = start;
  $('[data-k="ab"]', o).onclick = zu;
  start();
}

// kleinste Quadrate: [a b c; d e f] mit a*mx + b*my + c = zx (und d,e,f fuer y)
function affinAusgleich(mess, ziel) {
  const S = [[0, 0, 0], [0, 0, 0], [0, 0, 0]], bx = [0, 0, 0], by = [0, 0, 0];
  mess.forEach(([x, y], i) => {
    const v = [x, y, 1];
    for (let r = 0; r < 3; r++) { for (let c = 0; c < 3; c++) S[r][c] += v[r] * v[c]; bx[r] += v[r] * ziel[i][0]; by[r] += v[r] * ziel[i][1]; }
  });
  const det = m => m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0]) + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]);
  const D = det(S);
  if (Math.abs(D) < 1e-9) return null;
  const loese = b => [0, 1, 2].map(k => det(S.map((z, r) => z.map((w, c) => c === k ? b[r] : w))) / D);
  const m = [...loese(bx), ...loese(by)];
  return m.some(v => !isFinite(v) || Math.abs(v) > 4) ? null : m;
}
