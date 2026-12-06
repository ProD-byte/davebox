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
  const zu = () => { clearTimeout(uhr); removeEventListener("keydown", taste, true); o.remove(); };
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
