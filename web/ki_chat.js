/* ================================================================ KI-Assistent
   Knopf „KI“ unten in der Leiste (und „KI-Assistent“ im Dave-Menue) – nur, wenn eine KI eingerichtet ist.
   Fragen per Tastatur, Bildschirmtastatur (Gamepad X) oder Touch; Antworten kurz in der Sprache der Box.
   Die KI darf die Box ueber eine feste Liste geprueften Aktionen bedienen (ki_chat.py prueft sie);
   ausgefuehrt wird hier ueber die vorhandenen Funktionen/APIs. Was Daten veraendert oder schwer
   rueckgaengig ist, fragt vorher im Fenster nach (Ja / Nein). Der Verlauf lebt, solange das Fenster offen ist. */
"use strict";

let kiChatDa = false;
let kiChatAbsturz = null;          // letzter Absturz-Bericht (damit die KI helfen kann)

// Absturz-Fenster mitlesen
if (typeof absturzFenster === "function") {
  const altesAbsturzFenster = absturzFenster;
  absturzFenster = function (b, probe) {
    if (b) kiChatAbsturz = { name: b.name, grund: b.grund, rat: b.rat, meldung: b.meldung, loesung: b.loesung };
    return altesAbsturzFenster.apply(this, arguments);
  };
}

const KIC_VORSCHLAEGE = ["Was kann ich dich fragen?", "Gibt es ein Update?", "Mein Spiel hat keinen Ton", "WLAN einrichten"];

// Fenster, die die KI oeffnen darf (wie ki_chat.FENSTER)
const KIC_FENSTER = {
  einstellungen: () => einstellungenFenster(), wlan: () => wlanFenster(), bluetooth: () => btFenster(),
  archiv: () => archivFenster(), hinzufuegen: () => dateiFenster(), lautstaerke: () => tonFenster(),
  updates: () => updateFenster(), bildschirm: () => anzeigeFenster(), sprache: () => spracheFenster(),
  ki_helfer: () => kiFenster(), lan: () => lanFenster(), freunde: () => freundeFenster(), zuschauen: () => zuschauFenster(),
  demoszene: () => MENUE_AKTIONEN.demoszene(), ueber: () => MENUE_AKTIONEN.ueber(),
};
const KIC_NUR_BOX = ["wlan", "bluetooth", "bildschirm", "updates"];

/* ---------- Knopf in der Leiste + Eintrag im Dave-Menue ---------- */
function kiChatKnopfBauen() {
  if ($("#ki-knopf")) return;
  const k = el(`<button id="ki-knopf" class="knopf leiste-knopf versteckt" title="KI-Assistent"><img class="ki-knopf-sym" alt="">KI</button>`);
  $("img", k).src = SYMBOLE.ki;
  $("#dave-knopf").after(k);
  k.onclick = () => {
    const offen = $('.fenster[data-id="ki-chat"]:not(.geht)');
    if (offen) { offen._schliessen(); return; }
    klang.klick(); menueSchliessen(); kiChat();
  };
  const m = el(`<button data-aktion="ki" class="versteckt"><i class="sym"></i><span class="m-text"><b>KI-Assistent</b><small>Fragen & Hilfe zur Dave Box</small></span></button>`);
  ($("#dave-menue .menue-spiele") || $("#dave-menue .menue-eintraege")).prepend(m);
  MENUE_SYMBOLE.ki = "ki";
  MENUE_AKTIONEN.ki = () => kiChat();
  m.onclick = () => { menueSchliessen(); klang.klick(); kiChat(); };
  m.onmouseenter = () => klang.hover();
  menueSymbole();
}

async function kiChatPruefen() {
  let da = false;
  try { const st = await api("/api/ki"); da = !!(st.aktiv || st.demo); } catch (e) { da = kiChatDa; }
  kiChatDa = da;
  const k = $("#ki-knopf"), m = $('#dave-menue button[data-aktion="ki"]');
  if (k) k.classList.toggle("versteckt", !da);
  if (m) m.classList.toggle("versteckt", !da);
  if (!da) { const f = $('.fenster[data-id="ki-chat"]:not(.geht)'); if (f) f._schliessen(); }
}

/* ---------- Chat-Fenster ---------- */
function kiChat() {
  const d = el(`<div class="kic">
      <div class="kic-verlauf"></div>
      <div class="kic-vorschlaege"></div>
      <div class="kic-zeile"><input class="eingabe kic-feld" type="text" autocomplete="off" spellcheck="false"
        placeholder="Frag mich etwas zur Dave Box …" maxlength="400"></div>
      <div class="kic-tipp">Gamepad: X = Tastatur · A = Senden · B = Schließen</div>
    </div>`);
  const verlaufEl = $(".kic-verlauf", d), feld = $(".kic-feld", d), vorschl = $(".kic-vorschlaege", d);
  const verlauf = [];          // [{rolle: "nutzer"|"ki", text}] – nur fuer dieses Fenster
  let beschaeftigt = false, offen = true, nachfrageAbbrechen = null;

  const f = fenster({ titel: "KI-Assistent", inhalt: d, breite: 900, id: "ki-chat",
    beimSchliessen: () => { offen = false; if (nachfrageAbbrechen) nachfrageAbbrechen(); },
    knoepfe: [{ text: "Senden", haupt: true, id: "senden", aktion: () => { senden(); return false; } },
              { text: "Schließen" }] });
  const reihe = $(".knopfreihe", f), sendenK = $('[data-k="senden"]', f);

  function blase(art, text, uebersetzen) {
    const b = el(`<div class="kic-blase"></div>`);
    b.classList.add("kic-" + art);
    if (!uebersetzen) b.classList.add("kein-tr");     // Nutzer- und KI-Texte nicht uebersetzen
    b.textContent = text;
    verlaufEl.appendChild(b);
    verlaufEl.scrollTop = verlaufEl.scrollHeight;
    return b;
  }

  blase("ki", "Hallo! Ich bin der KI-Assistent der Dave Box. Frag mich, wie etwas geht – ich kann auch Spiele starten, Fenster öffnen oder nach Updates schauen.", true);
  KIC_VORSCHLAEGE.forEach(t => {
    const b = el(`<button class="kic-vorschlag"></button>`);
    b.textContent = t;
    b.onclick = () => { klang.klick(); feld.value = b.textContent; senden(); };
    vorschl.appendChild(b);
  });
  // Enter im Feld sendet – und darf NICHT das vorderste Fenster bestaetigen (das kann eins sein, das die KI geoeffnet hat)
  feld.addEventListener("keydown", e => {
    if (e.key !== "Enter") return;
    e.preventDefault(); e.stopPropagation();
    senden();
  });
  setTimeout(() => { try { feld.focus({ preventScroll: true }); } catch (e) { feld.focus(); } }, 60);

  function sperren(an) {
    beschaeftigt = an;
    sendenK.disabled = an; feld.disabled = an;
    $$("button", vorschl).forEach(b => { b.disabled = an; });
  }

  async function senden() {
    const text = feld.value.trim();
    if (beschaeftigt) return;
    if (!text) { feld.focus(); return; }
    feld.value = "";
    vorschl.classList.add("versteckt");
    blase("nutzer", text);
    sperren(true);
    const denkt = blase("denkt", "Die KI denkt nach …", true);
    const andere = $$(".fenster:not(.geht)").filter(x => x !== f).map(x => $(".titel-text", x).textContent);
    let erg;
    try {
      erg = await kiFrage({ chat: text, verlauf: verlauf.slice(-12), fenster: andere[andere.length - 1] || "",
                            absturz: kiChatAbsturz });
    } catch (e) {
      denkt.remove();
      if (!offen) return;
      blase("fehler", "Die KI ist gerade nicht erreichbar: " + e.message, true);
      sperren(false); feld.focus();
      return;
    }
    denkt.remove();
    if (!offen) return;
    verlauf.push({ rolle: "nutzer", text });
    if (erg.antwort) { blase("ki", erg.antwort); verlauf.push({ rolle: "ki", text: erg.antwort }); }
    if (erg.verworfen) blase("hinweis", "Einen Vorschlag der KI habe ich übersprungen – das darf sie hier nicht.", true);
    for (const a of erg.aktionen || []) {
      if (!offen) break;
      const weiter = await ausfuehren(a);
      if (weiter === "stopp") break;
    }
    if (!offen) return;
    sperren(false);
    try { feld.focus({ preventScroll: true }); } catch (e) { feld.focus(); }
  }

  /** Ja/Nein in der Knopfreihe (Gamepad: links/rechts, A) – loest mit true/false auf */
  function nachfragen(text) {
    blase("frage", text, true);
    return new Promise(fertig => {
      const alte = $$(".knopf", reihe);
      alte.forEach(k => { k.classList.add("versteckt"); k._warDisabled = k.disabled; k.disabled = true; });
      feld.blur();
      const ja = el(`<button class="knopf haupt">Ja, mach das</button>`);
      const nein = el(`<button class="knopf">Nein</button>`);
      const seit = Date.now();
      const ende = ok => {
        ja.remove(); nein.remove();
        alte.forEach(k => { k.classList.remove("versteckt"); k.disabled = k._warDisabled; });
        nachfrageAbbrechen = null;
        fertig(ok);
      };
      ja.onclick = () => { if (Date.now() - seit < 500) return; klang.klick(); ende(true); };     // kein Doppel-Enter
      nein.onclick = () => { klang.klick(); ende(false); };
      reihe.prepend(nein); reihe.prepend(ja);
      nachfrageAbbrechen = () => ende(false);
    });
  }

  async function ausfuehren(a) {
    if (a.bestaetigen) {
      const ok = await nachfragen(a.frage || a.text);
      if (!offen) return "stopp";
      if (!ok) {
        blase("hinweis", "Gut, ich lasse es.", true);
        verlauf.push({ rolle: "ki", text: "(Der Nutzer hat abgelehnt: " + a.art + ")" });
        return "stopp";
      }
    }
    blase("aktion", a.text, true);
    try {
      const ergebnis = await kiAktion(a, f);
      if (ergebnis) { blase("ki", ergebnis, true); verlauf.push({ rolle: "ki", text: ergebnis }); }
      verlauf.push({ rolle: "ki", text: "(Erledigt: " + a.art + (a.name ? " " + a.name : "") + ")" });
    } catch (e) {
      blase("fehler", "Das hat nicht geklappt: " + e.message, true);
      verlauf.push({ rolle: "ki", text: "(Fehlgeschlagen: " + a.art + " – " + e.message + ")" });
      return "stopp";
    }
  }

  return f;
}

/** Eine gepruefte Aktion ausfuehren -> optionaler Ergebnistext fuer den Chat (wirft bei Fehlern). */
async function kiAktion(a, chatFenster) {
  const spiel = async () => {
    let s = (zustand.spiele || []).find(x => x.id === a.spiel);
    if (!s) { await ladeSpiele(); s = (zustand.spiele || []).find(x => x.id === a.spiel); }
    if (!s) throw new Error("Dieses Spiel gibt es nicht (mehr).");
    return s;
  };
  switch (a.art) {
    case "spiel_starten": {
      const s = await spiel();
      if (zustand.laeuft) throw new Error(`Es läuft schon „${zustand.laeuft.name}“. Erst beenden, dann geht ein anderes Spiel.`);
      await new Promise(r => setTimeout(r, 600));
      chatFenster._schliessen();
      await starteSpiel(s);
      return;
    }
    case "spiel_info": spielInfo(await spiel()); return;
    case "handbuch": {
      const s = await spiel();
      if (!(s.handbuecher || []).length) throw new Error("Für dieses Spiel gibt es kein Handbuch.");
      handbuchZeigen(s); return;
    }
    case "bearbeiten": { const s = await spiel(); await bearbeiten(s.id); return; }
    case "fenster": {
      if (zustand.desktop && KIC_NUR_BOX.includes(a.was)) throw new Error("Das regelt in der Windows-App Windows selbst.");
      const f = KIC_FENSTER[a.was];
      if (!f) throw new Error("Dieses Fenster gibt es nicht.");
      f(); return;
    }
    case "archiv_suchen": {
      archivFenster();
      await new Promise(r => setTimeout(r, 450));
      const af = $('.fenster[data-id="archiv"]:not(.geht)');
      const eingabe = af && $(".suchzeile input", af);
      if (!eingabe) return "Bitte erst den Hinweis bestätigen und dann „" + a.suche + "“ ins Suchfeld tippen.";
      eingabe.value = a.suche;
      const k = $(".suchzeile .knopf", af); if (k) k.click();
      return;
    }
    case "cd_wechseln": {
      if (!zustand.laeuft) throw new Error("Gerade läuft kein Spiel.");
      const l = await api("/api/cd", { nr: a.nr });
      zustand.laeuft = l;
      if (typeof laufwerkAktualisieren === "function") laufwerkAktualisieren(l);
      return;
    }
    case "lautstaerke": {
      const r = await api("/api/lautstaerke", { wert: a.wert });
      zustand.lautstaerke = r.lautstaerke ?? a.wert; tonSymbol(); klang.wahl();
      return;
    }
    case "update_pruefen": {
      const st = await api("/api/update");
      if (!st.da) return st.grund;
      if (st.fehler) return "Ich konnte nicht nachsehen: " + st.fehler;
      const nr = st.version && st.version.nummer ? ` (Version ${st.version.nummer})` : "";   // „… Stand (Version 1.0.00 Beta).“
      if (!st.neu.length) return "Die Dave Box ist auf dem neuesten Stand" + nr + ".";
      return "Es gibt ein Update" + (st.neue_nummer ? " auf Version " + st.neue_nummer : "") +
        ". Soll ich es einspielen? Sonst: Einstellungen → Updates.";
    }
    case "spiel_beenden":
      if (!zustand.laeuft) throw new Error("Gerade läuft kein Spiel.");
      await api("/api/beenden", {}); versteckeLaeuft(); nachInstallation();
      return;
    case "spiel_entfernen": {
      const s = await spiel();
      await api("/api/entfernen", { id: s.id, dateien: false });
      await ladeSpiele();
      return `„${s.name}“ ist aus der Liste genommen. Die Dateien sind noch da – über „Spiel hinzufügen“ kommt es zurück.`;
    }
    case "cd_ersetzen": {
      const s = await spiel();
      if (!(s.cds || []).length) throw new Error("Dieses Spiel hat keine CD.");
      await cdAustauschen(s, s.cds, a.nr || 0);
      return;
    }
    case "wlan":
      if (zustand.desktop) throw new Error("Das regelt in der Windows-App Windows selbst.");
      if (a.was === "trennen") await api("/api/wlan", { aktion: "trennen" });
      else await api("/api/wlan", { aktion: "schalten", an: a.was === "an" });
      return;
    case "loesung": {
      const s = await spiel();
      if (zustand.laeuft) throw new Error("Erst das laufende Spiel beenden.");
      if (a.was === "setup") await api("/api/start", { id: s.id, modus: "setup" });
      else await api("/api/hilfe", { id: s.id, loesung: a.was });
      chatFenster._schliessen();
      return;
    }
    case "update_einspielen": {
      const r = await api("/api/update", {});
      if (!r.neustart) return "Die Dave Box ist auf dem neuesten Stand.";
      if (typeof updateWarten === "function") updateWarten();
      return "Fertig! Die Dave Box startet neu …";
    }
    case "neustart":
      await systemAktion("neustart");
      return;
  }
  throw new Error("Diese Aktion kenne ich nicht.");
}

kiChatKnopfBauen();
kiChatPruefen();
setInterval(kiChatPruefen, 10000);
