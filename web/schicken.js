/* ================================================================ Spiel an eine andere Dave Box schicken
   Jede Dave Box (Pi oder Windows-App) kann ein Spiel an eine andere Dave Box im Heimnetz (oder im
   Freunde-Netz) schicken. Dort erscheint „… möchte dir … schicken – Annehmen?“. Nur wenn die andere
   Box annimmt, holt sie sich das Spiel – vorher wird nichts übertragen (Server: /api/schicken, /api/angebot). */
"use strict";

const SCHICKEN_TEXT = {
  wartet: "wartet auf Antwort …", angenommen: "angenommen – gleich geht's los …", laeuft: "wird geholt",
  fertig: "✔ angekommen", abgelehnt: "✖ abgelehnt", abgebrochen: "abgebrochen", zurueckgezogen: "zurückgezogen",
  abgelaufen: "abgelaufen",
};

function schickenFenster(s) {
  const d = el(`<div><p style="margin-top:0">„<b class="kein-tr"></b>“ an eine andere Dave Box schicken.
      Die andere Box wird gefragt und muss es <b>annehmen</b> – erst dann wird es übertragen.</p>
    <div class="schicken-firewall versteckt" style="margin-bottom:10px">
      <span>Die Windows-Firewall lässt das noch nicht durch – andere Dave Boxen sehen dich dann nicht
      und können das Spiel nicht abholen. Einmal freigeben (nur fürs Heimnetz):</span>
      <button class="knopf haupt">Freigeben</button></div>
    <div class="liste"></div>
    <div class="schicken-stand" style="margin-top:12px"></div></div>`);
  $("b", d).textContent = s.name;
  const l = $(".liste", d), standEl = $(".schicken-stand", d), fw = $(".schicken-firewall", d);
  const meine = new Set();          // Schluessel der Angebote, die in diesem Fenster geschickt wurden
  const f = fenster({ titel: "An Dave Box schicken – " + s.name, inhalt: d, breite: 820, id: "schicken", knoepfe: [
    { text: "Neu suchen", aktion: () => { suchen(); return false; } }, { text: "Schließen" }] });

  $("button", fw).onclick = async () => {
    const k = $("button", fw);
    k.disabled = true; k.textContent = "Bitte bei Windows bestätigen …";
    try { await api("/api/lan/firewall", {}); klang.erfolg && klang.erfolg(); fw.classList.add("versteckt"); }
    catch (e) { k.disabled = false; k.textContent = "Freigeben"; meldung("Schicken", e.message, true); }
  };

  async function suchen() {
    l.innerHTML = '<div class="leer">Ich suche andere Dave Boxen im Netz … (ein paar Sekunden)</div>';
    let r;
    try { r = await api("/api/schicken?suchen=1"); } catch (e) { l.innerHTML = ""; meldung("Schicken", e.message, true); return; }
    if (!f.isConnected) return;
    fw.classList.toggle("versteckt", r.firewall !== false);
    l.innerHTML = "";
    if (!r.boxen.length) {
      l.innerHTML = '<div class="leer">Keine andere Dave Box gefunden. Ist sie an und im selben WLAN bzw. Netz?</div>';
      return;
    }
    r.boxen.forEach(b => {
      const z = el(`<button><img class="art"><span class="dname kein-tr"></span><span class="dgroesse">▶ Schicken</span></button>`);
      $("img", z).src = (b.freunde && SYMBOLE.freunde) || SYMBOLE.netz || SYMBOLE.datei;
      $(".dname", z).textContent = `${b.box}${b.desktop ? " (Windows)" : ""}${b.freunde ? " – Freunde-Netz" : ""}`;
      z.onclick = async () => {
        klang.klick();
        z.disabled = true;
        try {
          const a = await api("/api/schicken", { id: s.id, an: b.ich, ip: b.ip, box: b.box });
          meine.add(a.t);
          klang.erfolg && klang.erfolg();
          stand();
        } catch (e) { meldung("Schicken", e.message, true); }
        z.disabled = false;
      };
      l.appendChild(z);
    });
  }

  // Stand der geschickten Spiele (wartet / wird geholt / angekommen / abgelehnt)
  async function stand() {
    if (!f.isConnected) return;
    let r;
    try { r = await api("/api/schicken"); } catch (e) { return; }
    standEl.innerHTML = "";
    r.geschickt.filter(g => meine.has(g.t)).forEach(g => {
      const z = el(`<div class="schicken-zeile" style="display:flex;gap:12px;align-items:center;margin:4px 0">
          <span class="kein-tr" style="flex:1"></span><span class="schicken-zustand"></span></div>`);
      z.firstElementChild.textContent = `„${g.name}“ → ${g.box}`;
      let text = SCHICKEN_TEXT[g.zustand] || g.zustand;
      if (g.zustand === "laeuft") text += ` … ${g.prozent} %`;
      $(".schicken-zustand", z).textContent = text;
      if (g.zustand === "wartet") {
        const k = el(`<button class="knopf">Zurückziehen</button>`);
        k.onclick = async () => { klang.klick(); try { await api("/api/schicken", { zurueck: g.t }); } catch (e) { } stand(); };
        z.appendChild(k);
      }
      standEl.appendChild(z);
    });
  }
  const uhr = setInterval(() => { if (!f.isConnected) clearInterval(uhr); else if (meine.size) stand(); }, 1000);
  suchen();
}

/* ---------- Empfänger: „… möchte dir … schicken. Annehmen?“ ---------- */
const angebotGezeigt = new Set();

function angeboteAnzeigen(liste) {
  (liste || []).forEach(o => {
    if (angebotGezeigt.has(o.t) || o.holen) return;
    angebotGezeigt.add(o.t);
    const d = el(`<div style="display:flex;gap:20px;align-items:center"><img class="sym" style="width:64px;height:64px">
        <div><div class="gross-text"></div><div class="angebot-hinweis" style="margin-top:8px;opacity:.8"></div></div></div>`);
    $("img", d).src = SYMBOLE.netz || SYMBOLE.info;
    $(".gross-text", d).textContent = `${o.box} möchte dir „${o.spiel}“ schicken (${mb(o.mb * 1e6)}).`;
    $(".angebot-hinweis", d).textContent = o.vorhanden
      ? "Das Spiel gibt es bei dir schon. Annehmen ersetzt es – Spielstände, die nur bei dir liegen, gehen dabei verloren."
      : "Annehmen? Dann kommt es gleich in deine Spieleliste.";
    klang.auf && klang.auf();
    fenster({ titel: "Ein Spiel für dich", inhalt: d, breite: 760, modal: true, knoepfe: [
      { text: "Annehmen", haupt: true, aktion: () => { angebotAnnehmen(o, !!o.vorhanden); } },
      { text: "Ablehnen", aktion: () => { api("/api/angebot", { t: o.t, annehmen: false }).catch(() => { }); } }] });
  });
}

async function angebotAnnehmen(o, ersetzen) {
  const w = el(`<div><div class="gross-text"></div><div class="balken"><div></div></div><div class="balken-text">Bitte warten …</div></div>`);
  $(".gross-text", w).textContent = `Ich hole „${o.spiel}“ von ${o.box} …`;
  const warte = fenster({ titel: "Spiel annehmen", inhalt: w, breite: 820, modal: true, knoepfe: [] });
  let r;
  try {
    const a = await api("/api/angebot", { t: o.t, annehmen: true, ersetzen: !!ersetzen });
    r = await aufgabeAbwarten(a, $(".balken div", w), $(".balken-text", w));
  } catch (e) { warte._schliessen(); meldung("Spiel annehmen", e.message, true); return; }
  warte._schliessen();
  if (r && r.frage === "vorhanden") {
    const t = document.createElement("div");        // Namen kommen von der anderen Box: nur als Text
    t.textContent = `„${o.spiel}“ ist schon in deiner Dave Box. Durch die Fassung von ${o.box} ersetzen? ` +
      "Spielstände, die nur bei dir liegen, gehen dabei verloren.";
    fenster({ titel: "Gibt es schon", inhalt: t, breite: 600, modal: true, knoepfe: [
      { text: "Ersetzen", haupt: true, aktion: () => { angebotAnnehmen(o, true); } },
      { text: "Ablehnen", aktion: () => { api("/api/angebot", { t: o.t, annehmen: false }).catch(() => { }); } }] });
    return;
  }
  klang.erfolg && klang.erfolg();
  try { await ladeSpiele(); } catch (e) { }
  meldung("Spiel angekommen", `„${o.spiel}“ von ${o.box} ist jetzt in deiner Spieleliste.`);
}
