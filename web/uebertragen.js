/* ================================================================ Auf Dave Box übertragen
   Windows-App: ein Spiel 1:1 (C:, eingelegte CDs, Disketten, Spielstände, Handbücher, Bild) auf eine
   gekoppelte Dave Box (Pi) im Heimnetz schicken – über den Tunnel der Fernsteuerung (Server: uebertragen.py). */
"use strict";

async function uebertragenFenster(s) {
  const d = el(`<div><p style="margin-top:0">„<b class="kein-tr"></b>“ kommt <b>genau so</b> auf die Dave Box, wie es hier ist –
      mit Laufwerk C:, eingelegten CD-Abbildern, Spielständen, Handbüchern und Bild.</p>
    <p class="ub-groesse" style="opacity:.75"></p>
    <div class="liste"></div><div class="ub-hinweis" style="margin-top:10px;opacity:.75"></div></div>`);
  $("b", d).textContent = s.name;
  const l = $(".liste", d), hinweis = $(".ub-hinweis", d);
  const f = fenster({ titel: "Auf Dave Box übertragen – " + s.name, inhalt: d, breite: 820, modal: true, id: "uebertragen", knoepfe: [
    { text: "Neu suchen", aktion: () => { suchen(); return false; } }, { text: "Abbrechen" }] });

  api("/api/uebertragen?id=" + encodeURIComponent(s.id))
    .then(i => { $(".ub-groesse", d).textContent = `Größe: ${mb(i.mb * 1e6)} in ${i.dateien} Dateien.`; })
    .catch(() => {});

  async function suchen() {
    l.innerHTML = '<div class="leer">Ich suche Dave Boxen im Heimnetz … (ein paar Sekunden)</div>';
    hinweis.textContent = "";
    let r;
    try { r = await api("/api/fern?suchen=1"); } catch (e) { l.innerHTML = ""; meldung("Übertragen", e.message, true); return; }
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
      $(".dgroesse", z).textContent = b.gekoppelt ? "▶ Übertragen" : "erst koppeln";
      z.onclick = () => {
        klang.klick();
        if (!b.gekoppelt) {
          hinweis.textContent = "Diese Dave Box ist noch nicht mit diesem PC gekoppelt. Das geht einmalig im Dave-Menü unter „Dave Box fernsteuern“.";
          if (typeof fernFenster === "function") { f._schliessen(); fernFenster(); }
          return;
        }
        f._schliessen();
        uebertragenStarten(s, b, false);
      };
      l.appendChild(z);
    });
  }
  suchen();
}

async function uebertragenStarten(s, box, ersetzen) {
  const w = el(`<div><div class="gross-text"></div><div class="balken"><div></div></div><div class="balken-text">Bitte warten …</div></div>`);
  $(".gross-text", w).textContent = `Ich übertrage „${s.name}“ auf ${box.name} …`;
  const warte = fenster({ titel: "Auf Dave Box übertragen – " + s.name, inhalt: w, breite: 820, modal: true, knoepfe: [] });
  let r;
  try {
    const a = await api("/api/uebertragen", { id: s.id, adresse: box.adresse, ersetzen });
    r = await aufgabeAbwarten(a, $(".balken div", w), $(".balken-text", w));
  } catch (e) { warte._schliessen(); meldung("Übertragen", e.message, true); return; }
  warte._schliessen();
  if (r && r.frage === "vorhanden") {
    frage("Gibt es schon", `„${s.name}“ ist schon auf ${box.name}. Ersetzen? Spielstände, die nur dort gespeichert sind, gehen dabei verloren.`,
      "Ersetzen", () => uebertragenStarten(s, box, true));
    return;
  }
  klang.erfolg && klang.erfolg();
  meldung("Übertragen", `„${s.name}“ ist jetzt auf ${box.name}${r.ersetzt ? " (ersetzt)" : ""} – ${mb(r.mb * 1e6)} in ${r.dateien} Dateien.`);
}

/* ---------- Dave Box: ein Spiel kommt vom PC an (Fenster mit Prozent) ---------- */
let empfangOffen = null;       // id der angezeigten Uebertragung
const empfangErledigt = new Set();

function empfangAnzeigen(e) {
  let f = $('.fenster[data-id="empfang"]');
  if (e && e.lan) e = null;          // LAN-Party: das holende Fenster zeigt den Fortschritt schon selbst
  if (!e || empfangErledigt.has(e.id)) {
    if (f && empfangOffen && (!e || e.id !== empfangOffen)) { f._schliessen(); empfangOffen = null; }
    return;
  }
  if (!f || empfangOffen !== e.id) {
    if (f) f._schliessen();
    const d = el(`<div><div class="gross-text"></div><div class="balken"><div></div></div><div class="balken-text"></div></div>`);
    f = fenster({ titel: "Spiel wird übertragen", inhalt: d, breite: 820, id: "empfang", knoepfe: [] });
    empfangOffen = e.id;
    klang.auf && klang.auf();
  }
  const kopf = $(".gross-text", f), balken = $(".balken div", f), text = $(".balken-text", f);
  if (e.zustand === "laeuft") {
    kopf.textContent = e.von ? `„${e.name}“ kommt vom PC „${e.von}“ …` : `„${e.name}“ kommt vom PC …`;
    balken.style.width = e.prozent + "%";
    text.textContent = `${e.prozent} % – ${e.mb} von ${e.gesamt_mb} MB`;
    return;
  }
  // fertig oder abgebrochen: Fenster mit OK, Spieleliste neu laden
  empfangErledigt.add(e.id);
  empfangOffen = null;
  f._schliessen();
  if (e.zustand === "fertig") {
    klang.erfolg && klang.erfolg();
    ladeSpiele();
    meldung("Spiel übertragen", `„${e.name}“ ist angekommen und steht jetzt in der Spieleliste.`);
  } else {
    meldung("Spiel übertragen", `Die Übertragung von „${e.name}“ wurde abgebrochen.`, true);
  }
}
