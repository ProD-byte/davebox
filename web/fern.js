/* ================================================================ Fernsteuern
   Windows-App: eine Dave Box (Pi) im selben Netz finden, einmal koppeln (Bestaetigung am Pi-Bildschirm)
   und dann fernsteuern – Live-Bild (noVNC) und Bedienoberflaeche des Pi ueber einen SSH-Tunnel
   (Server: fernsteuern.py). Auf dem Pi: der Dialog „Diesen PC zulassen?“ (Server: koppeln.py).
   Kommandozeile: eigener Schluessel, am Pi gesondert (mit Warnung) zuzulassen; die App oeffnet dann
   Windows Terminal bzw. ein Konsolenfenster mit ssh als dave. */
"use strict";

/* ---------- Pi: Kopplungsanfrage am Bildschirm ---------- */
let kopplungOffen = null;      // id der angezeigten Anfrage

function kopplungAnzeigen(k) {
  const f = $('.fenster[data-id="kopplung"]');
  if (!k) { if (f && kopplungOffen) { kopplungOffen = null; f._schliessen(); } return; }
  if (kopplungOffen === k.id && f) { const r = $(".kp-rest", f); if (r) r.textContent = `Noch ${k.rest} Sekunden.`; return; }
  kopplungOffen = k.id;
  const konsole = k.art === "konsole";
  const d = el(`<div style="text-align:center">
      <p style="margin-top:0">${konsole ? "Der PC „<b class=\"kein-tr\"></b>“ möchte die Kommandozeile dieser Dave Box öffnen."
        : "Der PC „<b class=\"kein-tr\"></b>“ möchte diese Dave Box fernsteuern."}</p>
      <div style="font-size:56px;font-weight:bold;letter-spacing:12px;margin:8px 0" class="kein-tr"></div>
      <p>Zeigt der PC denselben Code? Dann „Zulassen“.<br>${konsole
        ? "<small><b>Achtung:</b> Auf der Kommandozeile kann man das System dieser Box verändern oder beschädigen. Nur zulassen, wenn du weißt, was du tust.</small>"
        : "<small>Danach kann er Bild und Bedienung dieser Box über das Heimnetz nutzen – sonst nichts.</small>"}</p>
      <small class="kp-rest"></small></div>`);
  $("b", d).textContent = k.name;
  $("div", d).textContent = k.code;
  $(".kp-rest", d).textContent = `Noch ${k.rest} Sekunden.`;
  const antwort = async zulassen => {
    try { await api("/api/kopplung", { id: k.id, zulassen }); kopplungOffen = null; }
    catch (e) { meldung("Fernsteuern", e.message, true); }
  };
  fenster({ titel: konsole ? "Kommandozeile zulassen?" : "Diesen PC zulassen?", inhalt: d, breite: 720, modal: true, id: "kopplung", knoepfe: [
    { text: "Zulassen", haupt: true, aktion: () => antwort(true) },
    { text: "Ablehnen", aktion: () => antwort(false) }] });
  klang.auf();
}

/* ---------- Windows-App: Menue-Eintrag ---------- */
function fernMenueEintrag() {
  const lan = $('#dave-menue button[data-aktion="lan"]');
  if (!lan || $('#dave-menue button[data-aktion="fern"]')) return;
  const b = el(`<button data-aktion="fern"><i class="sym"></i><span class="m-text"><b>Fernsteuern</b><small>Andere Dave Box bedienen</small></span></button>`);
  const ziel = $('#dave-menue button[data-aktion="einstellungen"]');   // gehoert zur Gruppe „Dave Box“
  if (ziel) ziel.after(b); else lan.after(b);
  const sym = SYMBOLE.netz || SYMBOLE.lan;
  if (sym) $(".sym", b).style.backgroundImage = `url(${sym})`;
  b.onclick = () => { menueSchliessen(); klang.klick(); fernFenster(); };
  b.onmouseenter = () => klang.hover();
  MENUE_AKTIONEN.fern = fernFenster;
}
// erst wenn klar ist, dass das die Windows-App ist (Status meldet desktop)
const fernWache = setInterval(() => { if (zustand.desktop) { fernMenueEintrag(); clearInterval(fernWache); } }, 1000);

/* ---------- Windows-App: suchen, koppeln, verbinden ---------- */
async function fernFenster() {
  const d = el(`<div><div class="lan-kopf"><img class="sym"><div><b>Eine Dave Box im Heimnetz von hier aus bedienen.</b>
      Beim ersten Mal koppelst du diesen PC: Am Pi-Bildschirm erscheint „Diesen PC zulassen?“ – dort bestätigen,
      ein Passwort braucht es nicht.</div></div>
    <div class="liste"></div><div class="fern-hinweis" style="margin-top:10px;opacity:.75"></div></div>`);
  const l = $(".liste", d), hinweis = $(".fern-hinweis", d);
  $(".lan-kopf img", d).src = SYMBOLE.netz || SYMBOLE.lan;
  const f = fenster({ titel: "Dave Box fernsteuern", inhalt: d, breite: 820, id: "fern", knoepfe: [
    { text: "Neu suchen", aktion: () => { suchen(); return false; } }, { text: "Schließen" }] });

  async function suchen() {
    l.innerHTML = '<div class="leer">Ich suche im Heimnetz … (ein paar Sekunden)</div>';
    hinweis.textContent = "";
    let r;
    try { r = await api("/api/fern?suchen=1"); } catch (e) { l.innerHTML = ""; meldung("Fernsteuern", e.message, true); return; }
    if (!f.isConnected) return;
    l.innerHTML = "";
    if (!r.boxen.length) {
      l.innerHTML = '<div class="leer">Keine Dave Box gefunden. Ist der Pi an und im selben WLAN bzw. Netz?</div>';
      return;
    }
    r.boxen.forEach(b => {
      const zeile = el(`<div style="display:flex;gap:6px;align-items:stretch">
          <button style="flex:1"><img class="art"><span class="dname kein-tr"></span><span class="dgroesse"></span></button>
          <button class="knopf fern-konsole" title="Kommandozeile öffnen">⌨ Kommandozeile</button></div>`);
      const z = zeile.firstElementChild;
      $("img", z).src = SYMBOLE.netz || SYMBOLE.datei;
      $(".dname", z).textContent = `${b.name} (${b.adresse})`;
      $(".dgroesse", z).textContent = b.gekoppelt ? "▶ Verbinden" : "Koppeln";
      z.onclick = () => { klang.klick(); b.gekoppelt ? verbinden(b) : koppeln(b, "fern", () => verbinden(b)); };
      $(".fern-konsole", zeile).onclick = () => { klang.klick(); kommandozeile(b); };
      l.appendChild(zeile);
    });
  }

  async function kommandozeile(b) {
    if (b.konsole) return konsoleOeffnen(b);
    const w = el(`<div><p style="margin-top:0">Öffnet die Kommandozeile (Linux-Shell) von „<b class="kein-tr"></b>“ in einem Terminalfenster –
        angemeldet als Benutzer <b>dave</b>, ohne Passwort.</p>
      <p><b>Achtung:</b> Dort kann man das System der Box verändern oder kaputt machen. Das ist für Leute gedacht, die wissen, was sie tun.</p>
      <p>Beim ersten Mal muss das am Pi-Bildschirm extra zugelassen werden.</p></div>`);
    $("b", w).textContent = b.name;
    fenster({ titel: "Kommandozeile – " + b.name, inhalt: w, breite: 720, modal: true, knoepfe: [
      { text: "Weiter", haupt: true, aktion: () => { koppeln(b, "konsole", () => { b.konsole = true; konsoleOeffnen(b); }); } },
      { text: "Abbrechen" }] });
  }

  async function konsoleOeffnen(b) {
    hinweis.textContent = `Öffne die Kommandozeile von ${b.name} …`;
    try { await api("/api/fern", { aktion: "konsole", adresse: b.adresse, name: b.name }); hinweis.textContent = ""; }
    catch (e) { hinweis.textContent = ""; if (/neu zulassen/.test(e.message)) b.konsole = false; meldung("Kommandozeile", e.message, true); }
  }

  async function koppeln(b, art, danach) {
    let r;
    try { r = await api("/api/fern", { aktion: "koppeln", adresse: b.adresse, art }); }
    catch (e) { meldung("Koppeln", e.message, true); return; }
    if (r.schon) { danach(); return; }
    const w = el(`<div style="text-align:center"><p style="margin-top:0">Am Bildschirm von „<b class="kein-tr"></b>“ erscheint jetzt
        <b>${art === "konsole" ? "„Kommandozeile zulassen?“" : "„Diesen PC zulassen?“"}</b> mit diesem Code:</p>
      <div style="font-size:56px;font-weight:bold;letter-spacing:12px;margin:8px 0" class="kein-tr"></div>
      <p class="kp-stand">Bitte dort „Zulassen“ wählen …</p></div>`);
    $("b", w).textContent = b.name;
    $("div", w).textContent = r.code;
    const fw = fenster({ titel: "Koppeln – " + b.name, inhalt: w, breite: 720, modal: true, id: "fernkoppeln",
      knoepfe: [{ text: "Abbrechen" }] });
    for (let i = 0; i < 90 && fw.isConnected; i++) {
      await new Promise(x => setTimeout(x, 1500));
      let st;
      try { st = await api("/api/fern?stand=" + encodeURIComponent(b.adresse) + "&art=" + art); } catch (e) { continue; }
      if (st.stand === "wartet") continue;
      fw._schliessen();
      if (st.stand === "zugelassen") { klang.erfolg(); danach(); }
      else meldung("Koppeln", st.stand === "abgelehnt" ? "Am Pi wurde „Ablehnen“ gewählt." : "Die Anfrage ist abgelaufen – bitte noch einmal koppeln.", true);
      return;
    }
  }

  async function verbinden(b) {
    hinweis.textContent = `Verbinde mit ${b.name} …`;
    let t;
    try { t = await api("/api/fern", { aktion: "verbinden", adresse: b.adresse, name: b.name }); }
    catch (e) { hinweis.textContent = ""; meldung("Verbinden", e.message, true); return; }
    hinweis.textContent = "";
    if (f.isConnected) f._schliessen();
    fernAnsicht(t);
  }

  suchen();
}

/** Vollbild-Ansicht der ferngesteuerten Box: Live-Bild oder Bedienoberflaeche, Trennen. */
function fernAnsicht(t) {
  let p = $("#fern-ansicht");
  if (p) p.remove();
  p = el(`<div id="fern-ansicht" style="position:absolute;inset:0;z-index:60;display:flex;flex-direction:column;background:#111">
      <div style="display:flex;gap:8px;align-items:center;padding:6px 10px;background:#2b2a27;color:#eee">
        <b class="kein-tr" style="margin-right:auto"></b>
        <button class="knopf" data-k="bild">📺 Live-Bild</button>
        <button class="knopf" data-k="ui">🕹 Bedienoberfläche</button>
        <button class="knopf haupt" data-k="trennen">Trennen</button></div>
      <iframe style="flex:1;border:0;width:100%;background:#000" allow="autoplay; fullscreen; clipboard-read; clipboard-write"></iframe>
    </div>`);
  $("b", p).textContent = "Ferngesteuert: " + t.name;
  const rahmen = $("iframe", p);
  const zeige = art => {
    rahmen.src = art === "ui" ? t.ui : t.bild;
    $('[data-k="bild"]', p).classList.toggle("haupt", art === "bild");
    $('[data-k="ui"]', p).classList.toggle("haupt", art === "ui");
  };
  $('[data-k="bild"]', p).onclick = () => zeige("bild");
  $('[data-k="ui"]', p).onclick = () => zeige("ui");
  $('[data-k="trennen"]', p).onclick = async () => {
    try { await api("/api/fern", { aktion: "trennen" }); } catch (e) { /* egal */ }
    clearInterval(wache); p.remove(); musikAnpassen();
  };
  // bricht der Tunnel ab (Pi aus, WLAN weg): Ansicht schliessen
  const wache = setInterval(async () => {
    try { const z = await api("/api/fern"); if (!z.verbunden) { clearInterval(wache); p.remove(); meldung("Fernsteuern", "Die Verbindung zum Pi ist weg.", true); } }
    catch (e) { /* Server kurz weg */ }
  }, 4000);
  ($("#buehne") || document.body).appendChild(p);
  zeige("bild");
  if (typeof musik !== "undefined") musik.aus();
}
