/* ================================================================ Fernsteuern
   Windows-App: eine Dave Box (Pi) im selben Netz finden, einmal koppeln (Bestaetigung am Pi-Bildschirm)
   und dann fernsteuern – Live-Bild (noVNC) und Bedienoberflaeche des Pi ueber einen SSH-Tunnel
   (Server: fernsteuern.py). Auf dem Pi: der Dialog „Diesen PC zulassen?“ (Server: koppeln.py). */
"use strict";

/* ---------- Pi: Kopplungsanfrage am Bildschirm ---------- */
let kopplungOffen = null;      // id der angezeigten Anfrage

function kopplungAnzeigen(k) {
  const f = $('.fenster[data-id="kopplung"]');
  if (!k) { if (f && kopplungOffen) { kopplungOffen = null; f._schliessen(); } return; }
  if (kopplungOffen === k.id && f) { const r = $(".kp-rest", f); if (r) r.textContent = `Noch ${k.rest} Sekunden.`; return; }
  kopplungOffen = k.id;
  const d = el(`<div style="text-align:center">
      <p style="margin-top:0">Der PC „<b class="kein-tr"></b>“ möchte diese Dave Box fernsteuern.</p>
      <div style="font-size:56px;font-weight:bold;letter-spacing:12px;margin:8px 0" class="kein-tr"></div>
      <p>Zeigt der PC denselben Code? Dann „Zulassen“.<br><small>Danach kann er Bild und Bedienung dieser Box über das Heimnetz nutzen – sonst nichts.</small></p>
      <small class="kp-rest"></small></div>`);
  $("b", d).textContent = k.name;
  $("div", d).textContent = k.code;
  $(".kp-rest", d).textContent = `Noch ${k.rest} Sekunden.`;
  const antwort = async zulassen => {
    try { await api("/api/kopplung", { id: k.id, zulassen }); kopplungOffen = null; }
    catch (e) { meldung("Fernsteuern", e.message, true); }
  };
  fenster({ titel: "Diesen PC zulassen?", inhalt: d, breite: 720, modal: true, id: "kopplung", knoepfe: [
    { text: "Zulassen", haupt: true, aktion: () => antwort(true) },
    { text: "Ablehnen", aktion: () => antwort(false) }] });
  klang.auf();
}

/* ---------- Windows-App: Menue-Eintrag ---------- */
function fernMenueEintrag() {
  const lan = $('#dave-menue button[data-aktion="lan"]');
  if (!lan || $('#dave-menue button[data-aktion="fern"]')) return;
  const b = el(`<button data-aktion="fern"><i class="sym"></i><span class="m-text"><b>Dave Box fernsteuern</b><small>Einen Pi im Heimnetz bedienen</small></span></button>`);
  lan.after(b);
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
  const d = el(`<div><p style="margin-top:0">Dave Boxen in deinem Heimnetz. Beim ersten Mal koppelst du diesen PC:
      am Pi-Bildschirm erscheint „Diesen PC zulassen?“ – dort bestätigen, ein Passwort braucht es nicht.</p>
    <div class="liste"></div><div class="fern-hinweis" style="margin-top:10px;opacity:.75"></div></div>`);
  const l = $(".liste", d), hinweis = $(".fern-hinweis", d);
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
      const z = el(`<button><img class="art"><span class="dname kein-tr"></span><span class="dgroesse"></span></button>`);
      $("img", z).src = SYMBOLE.netz || SYMBOLE.datei;
      $(".dname", z).textContent = `${b.name} (${b.adresse})`;
      $(".dgroesse", z).textContent = b.gekoppelt ? "▶ Verbinden" : "Koppeln";
      z.onclick = () => { klang.klick(); b.gekoppelt ? verbinden(b) : koppeln(b); };
      l.appendChild(z);
    });
  }

  async function koppeln(b) {
    let r;
    try { r = await api("/api/fern", { aktion: "koppeln", adresse: b.adresse }); }
    catch (e) { meldung("Koppeln", e.message, true); return; }
    if (r.schon) { verbinden(b); return; }
    const w = el(`<div style="text-align:center"><p style="margin-top:0">Am Bildschirm von „<b class="kein-tr"></b>“ erscheint jetzt
        <b>„Diesen PC zulassen?“</b> mit diesem Code:</p>
      <div style="font-size:56px;font-weight:bold;letter-spacing:12px;margin:8px 0" class="kein-tr"></div>
      <p class="kp-stand">Bitte dort „Zulassen“ wählen …</p></div>`);
    $("b", w).textContent = b.name;
    $("div", w).textContent = r.code;
    const fw = fenster({ titel: "Koppeln – " + b.name, inhalt: w, breite: 720, modal: true, id: "fernkoppeln",
      knoepfe: [{ text: "Abbrechen" }] });
    for (let i = 0; i < 90 && fw.isConnected; i++) {
      await new Promise(x => setTimeout(x, 1500));
      let st;
      try { st = await api("/api/fern?stand=" + encodeURIComponent(b.adresse)); } catch (e) { continue; }
      if (st.stand === "wartet") continue;
      fw._schliessen();
      if (st.stand === "zugelassen") { klang.erfolg(); verbinden(b); }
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
