/* Dave Box – Dateien, Spiel-hinzufuegen-Assistent und Bearbeiten */
"use strict";

const SOUND_HINWEIS = "Soundkarte: Sound Blaster 16 · Port 220 · IRQ 5 · DMA 1 · HDMA 5 — Musik: General MIDI / MPU-401 · Port 330";
const TEMPI = [["pentium", "Pentium (schnell)"], ["486", "486er"], ["386", "386er"], ["286", "286er"], ["langsam", "Sehr langsam"], ["xt", "XT (ganz alt)"]];
const GENRES = ["Neu", "Action", "Strategie", "Abenteuer", "Jump & Run", "Knobeln", "Rennen", "Simulation", "Rollenspiel", "Sport", "Lernen"];

function mb(bytes) {
  if (bytes == null) return "?";
  if (bytes >= 1e9) return (bytes / 1e9).toFixed(1).replace(".", ",") + " GB";
  return Math.max(1, Math.round(bytes / 1e6)) + " MB";
}

function el(html) { const d = document.createElement("div"); d.innerHTML = html.trim(); return d.firstElementChild; }

/** Wartet auf eine Hintergrund-Aufgabe und zeigt den Fortschritt in balken/textEl. */
async function aufgabeAbwarten(a, balken, textEl) {
  while (!a.fertig) {
    balken.style.width = a.prozent + "%";
    textEl.textContent = a.text;
    await new Promise(r => setTimeout(r, 400));
    a = await api("/api/aufgabe?id=" + a.id);
  }
  balken.style.width = "100%";
  if (a.fehler) throw new Error(a.fehler);
  return a.ergebnis;
}

/* ================================================================ Datei-Fenster */

const ART_SYMBOL = { ordner: "ordner", programm: "programm", archiv: "archiv", cd: "cd", diskette: "diskette", hoch: "hoch" };

/** Zeigt Eingang und USB-Sticks. Von hier aus: Spiel hinzufuegen oder direkt starten. */
async function dateiFenster(quelleId) {
  let quellenListe = [];
  try { quellenListe = await api("/api/quellen"); } catch (e) { /* leer */ }
  if (!quellenListe.length) { archivFenster(); return; }
  let quelle = quellenListe.find(q => q.id === quelleId) || quellenListe[0];
  let pfad = "", auswahl = null;
  let markiert = new Map(), mehrfach = false, anker = -1, zeilen = [];   // Mehrfachauswahl (zum Loeschen)

  const d = el(`<div>
    <div class="reiter"></div>
    <div class="pfad"></div>
    <div class="liste"></div>
    <div class="fusszeile">Doppelklick auf ein Spiel (ZIP, Ordner, CD- oder Disketten-Abbild) fügt es hinzu. Mehrere auswählen: Strg- oder Umschalt-Klick, oder „☑ Mehrere“.</div>
  </div>`);
  const f = fenster({
    titel: "Spiel hinzufügen – Datei wählen", inhalt: d, breite: 900, id: "dateien",
    knoepfe: [
      { text: "＋ Als Spiel hinzufügen", haupt: true, id: "neu", aktion: () => {
          if (!auswahl) return false;
          if (auswahl.art === "hoch") { oeffne(auswahl.voll); return false; }
          assistent(quelle, auswahl.voll); } },
      { text: "Nur mal starten", id: "direkt", aktion: () => { if (auswahl) direktStarten(quelle, auswahl.voll); } },
      { text: "☑ Mehrere", id: "mehrfach", aktion: () => { mehrfachUmschalten(); return false; } },
      { text: "🗑 Löschen", id: "loeschen", aktion: () => { loeschenFrage(); return false; } },
      { text: "Schließen" },
    ],
  });
  const kNeu = $('[data-k="neu"]', f), kDirekt = $('[data-k="direkt"]', f), kWeg = $('[data-k="loeschen"]', f), kMehr = $('[data-k="mehrfach"]', f);
  f._liste = () => $(".liste", d);

  function knoepfe() {
    const viele = markiert.size > 1;
    kNeu.disabled = !auswahl || auswahl.art === "datei" || viele;
    kNeu.textContent = auswahl && auswahl.art === "hoch" ? "Öffnen" : "＋ Als Spiel hinzufügen";
    kDirekt.disabled = !auswahl || auswahl.art !== "programm" || viele;
    kWeg.disabled = !markiert.size;
    kWeg.textContent = viele ? `🗑 Löschen (${markiert.size})` : "🗑 Löschen";
    kMehr.classList.toggle("gedrueckt", mehrfach);
    $(".liste", d).classList.toggle("mehrfach", mehrfach || viele);
  }

  /** Markierung der Zeilen neu zeichnen (Hintergrund + Haekchen). */
  function markierungZeigen() {
    zeilen.forEach(z => z.b.classList.toggle("gewaehlt", markiert.has(z.eintrag.voll)));
    knoepfe();
  }

  function waehleZeile(i, ev) {
    const z = zeilen[i], e = z.eintrag;
    klang.wahl();
    if (e.art === "hoch") { markiert.clear(); auswahl = e; anker = -1; markierungZeigen(); z.b.classList.add("gewaehlt"); return; }
    if (ev && ev.shiftKey && anker >= 0) {
      if (!(ev.ctrlKey || ev.metaKey)) markiert.clear();
      const [a, b] = [Math.min(anker, i), Math.max(anker, i)];
      for (let k = a; k <= b; k++) if (zeilen[k].eintrag.art !== "hoch") markiert.set(zeilen[k].eintrag.voll, zeilen[k].eintrag);
    } else if (mehrfach || (ev && (ev.ctrlKey || ev.metaKey))) {
      if (markiert.has(e.voll)) markiert.delete(e.voll); else markiert.set(e.voll, e);
      anker = i;
    } else {
      markiert.clear(); markiert.set(e.voll, e); anker = i;
    }
    auswahl = markiert.size ? (markiert.get(e.voll) || [...markiert.values()].pop()) : null;
    markierungZeigen();
  }

  function mehrfachUmschalten() {
    mehrfach = !mehrfach;
    if (!mehrfach && markiert.size > 1) { const letzt = auswahl; markiert.clear(); if (letzt) markiert.set(letzt.voll, letzt); }
    markierungZeigen();
  }

  function alleWaehlen() {
    zeilen.forEach(z => { if (z.eintrag.art !== "hoch") markiert.set(z.eintrag.voll, z.eintrag); });
    auswahl = [...markiert.values()].pop() || null;
    markierungZeigen();
  }

  function loeschenFrage() {
    const liste = [...markiert.values()].filter(e => e.art !== "hoch");
    if (!liste.length) return;
    const wo = quelle.art === "usb" ? `vom Stick „${quelle.name}“` : "aus dem Eingang";
    let was;
    if (liste.length === 1) {
      const e = liste[0], ordner = e.art === "ordner";
      was = `${ordner ? "Den Ordner" : "Die Datei"} „${e.name}“${ordner ? " mit allem darin" : ""}`;
    } else {
      const nO = liste.filter(e => e.art === "ordner").length, nD = liste.length - nO;
      const teile = [];
      if (nD) teile.push(nD === 1 ? "1 Datei" : `${nD} Dateien`);
      if (nO) teile.push(nO === 1 ? "1 Ordner (mit allem darin)" : `${nO} Ordner (mit allem darin)`);
      const namen = liste.slice(0, 6).map(e => "„" + e.name + "“").join(", ") + (liste.length > 6 ? ` und ${liste.length - 6} weitere` : "");
      was = `${teile.join(" und ")} – ${namen} –`;
    }
    frage("Löschen", `${was} ${wo} löschen? `
      + "Das ist endgültig – es gibt keinen Papierkorb. Schon hinzugefügte Spiele in der Dave Box bleiben erhalten.", "Löschen",
      async () => {
        try {
          const r = await api("/api/dateien/loeschen", { quelle: quelle.id, pfade: liste.map(e => e.voll) });
          klang.klick();
          if (r.probleme && r.probleme.length) meldung("Löschen", `${r.geloescht} gelöscht, aber nicht alles ging: ${r.probleme.join(" ")}`, true);
        } catch (x) { meldung("Löschen", x.message, true); }
        oeffne(pfad);
      });
  }
  // Entf-Taste: nur solange dieses Fenster vorne ist
  const entf = ev => {
    if (!f.isConnected || f.classList.contains("geht")) { document.removeEventListener("keydown", entf); return; }
    if (vordersteFenster() !== f || ["INPUT", "TEXTAREA", "SELECT"].includes((ev.target || {}).tagName)) return;
    if (ev.key === "Delete" && markiert.size) { ev.preventDefault(); loeschenFrage(); }
    else if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "a") { ev.preventDefault(); alleWaehlen(); }
  };
  document.addEventListener("keydown", entf);

  function reiter() {
    const r = $(".reiter", d); r.innerHTML = "";
    quellenListe.forEach(q => {
      const b = el(`<button class="reiter-knopf"><img class="art" src="${SYMBOLE[q.art === "usb" ? "usb" : "netz"]}"></button>`);
      b.append(q.name);
      if (q.id === quelle.id) b.classList.add("aktiv");
      b.onclick = () => { klang.klick(); quelle = q; pfad = ""; reiter(); oeffne(""); };
      r.appendChild(b);
    });
    const ia = el(`<button class="reiter-knopf"><img class="art" src="${SYMBOLE.welt}">Spiele aus dem Internet</button>`);
    ia.onclick = () => { klang.klick(); f._schliessen(); archivFenster(); };
    r.appendChild(ia);
  }

  async function oeffne(p) {
    pfad = p; auswahl = null; markiert.clear(); anker = -1; zeilen = []; knoepfe();
    let daten;
    try { daten = await api(`/api/dateien?quelle=${encodeURIComponent(quelle.id)}&pfad=${encodeURIComponent(p)}`); }
    catch (e) { $(".liste", d).innerHTML = ""; meldung("Dateien", e.message, true); return; }
    $(".pfad", d).textContent = quelle.name + ":\\" + p.replace(/\//g, "\\");
    const l = $(".liste", d); l.innerHTML = "";
    const eintraege = [...(p ? [{ name: "..", art: "hoch" }] : []), ...daten.eintraege];
    if (!eintraege.length) l.innerHTML = '<div class="leer">Hier liegt nichts.</div>';
    eintraege.forEach(e => {
      const b = el(`<button><span class="haken"></span><img class="art" src="${SYMBOLE[ART_SYMBOL[e.art] || "datei"]}"><span class="dname"></span><span class="dgroesse"></span></button>`);
      $(".dname", b).textContent = e.art === "hoch" ? "Eine Ebene höher" : e.name;
      if (e.art !== "hoch") $(".dname", b).classList.add("kein-tr");
      if (e.groesse != null) $(".dgroesse", b).textContent = mb(e.groesse);
      const voll = e.art === "hoch" ? p.split("/").slice(0, -1).join("/") : (p ? p + "/" : "") + e.name;
      const eintrag = { ...e, voll };
      if (e.art === "datei") b.classList.add("blass");
      const nr = zeilen.length;
      zeilen.push({ b, eintrag });
      b.onclick = ev => waehleZeile(nr, ev);
      b.ondblclick = ev => {
        if (mehrfach || ev.ctrlKey || ev.shiftKey || ev.metaKey) return;
        if (eintrag.art === "hoch") oeffne(voll);
        else if (eintrag.art === "ordner" && !ordnerSiehtNachSpielAus(e)) oeffne(voll);
        else if (eintrag.art !== "datei") { f._schliessen(); assistent(quelle, voll); }
      };
      l.appendChild(b);
    });
  }
  // Ordner oeffnen wir per Doppelklick; als Spiel nimmt man ihn mit dem Knopf.
  function ordnerSiehtNachSpielAus() { return false; }

  reiter();
  oeffne("");
  return f;
}

async function direktStarten(quelle, pfad) {
  try {
    await api("/api/direkt", { quelle: quelle.id, pfad });
    klang.start();
    zeigeLaeuft({ id: "direkt", name: pfad.split("/").pop() });
  } catch (e) { meldung("Starten", e.message, true); }
}

/* ================================================================ Assistent */

async function assistent(quelle, pfad) {
  const d = el(`<div class="assistent">
    <div class="schritt-pruefen">
      <div class="gross-text">Ich schaue mir „<b class="qname kein-tr"></b>“ an …</div>
      <div class="balken"><div></div></div>
      <div class="balken-text">Bitte warten …</div>
    </div>
  </div>`);
  $(".qname", d).textContent = pfad.split("/").pop();
  const f = fenster({ titel: "Spiel hinzufügen", inhalt: d, breite: 940, id: "assistent", modal: true, knoepfe: [{ text: "Abbrechen" }] });

  let r;
  try {
    const a = await api("/api/analyse", { quelle: quelle.id, pfad });
    r = await aufgabeAbwarten(a, $(".balken div", d), $(".balken-text", d));
  } catch (e) { f._schliessen(); meldung("Spiel hinzufügen", e.message, true); return; }
  if (!f.isConnected) return;
  f._schliessen();
  vorschlagFenster(r);
}

function auswahlListe(programme, gewaehlt, leerText) {
  const s = document.createElement("select"); s.className = "eingabe";
  if (leerText) s.appendChild(new Option(leerText, ""));
  programme.forEach(p => {
    const ort = { cd: "CD: ", diskette: "Diskette: " }[p.ort] || "";
    const zusatz = p.typ === "windows" ? "  (Windows!)" : "";
    const o = new Option(ort + p.pfad.replace(/\//g, "\\") + zusatz, p.ort + "|" + p.pfad);
    if (gewaehlt && gewaehlt.pfad === p.pfad && gewaehlt.ort === p.ort) o.selected = true;
    s.appendChild(o);
  });
  return s;
}

function ausAuswahl(sel, programme) {
  if (!sel.value) return null;
  const [ort, pfad] = [sel.value.slice(0, sel.value.indexOf("|")), sel.value.slice(sel.value.indexOf("|") + 1)];
  return programme.find(p => p.ort === ort && p.pfad === pfad) || null;
}

/** Geladenes Spiel gibt es schon in der Dave Box: CD(s) des vorhandenen Spiels ersetzen statt ein zweites anzulegen. */
function cdErsetzenFrage(r) {
  const g = r.gleich, n = Math.min(g.cds, r.cds.length);
  const d = el(`<div style="display:flex;gap:20px;align-items:flex-start"><img class="sym" style="width:64px;height:64px" src="${SYMBOLE.cd}">
    <div><p style="margin-top:0">„<b class="kein-tr"></b>“ gibt es schon in der Dave Box – mit ${g.cds === 1 ? "einer CD" : g.cds + " CDs"}.</p>
    <p class="cd-frage-text"></p><p style="opacity:.75;margin-bottom:0">Spielstände und Einstellungen bleiben erhalten.</p></div></div>`);
  $("b", d).textContent = g.name;
  $(".cd-frage-text", d).textContent = n === 1
    ? "Soll die neu geladene CD die alte ersetzen? Das hilft z. B., wenn auf der alten Kopie Musikspuren fehlen."
    : `Sollen die ${n} neu geladenen CDs die alten ersetzen (CD 1 für CD 1 usw.)?`;
  fenster({ titel: "CD ersetzen?", inhalt: d, breite: 820, modal: true, knoepfe: [
    { text: n === 1 ? "💿 CD ersetzen" : "💿 CDs ersetzen", haupt: true, aktion: async () => {
        const warte = meldung("CD ersetzen", "Ich lege die neue CD ein … das kann bei großen Abbildern eine Weile dauern.");
        try {
          const e = await api("/api/cd/vorlage", { id: g.id, token: r.token });
          if (warte && warte._schliessen) warte._schliessen();
          await ladeSpiele(); await statusHolen(); zeichneRaster();
          klang.erfolg();
          meldung("CD ersetzt", `${e.ersetzt === 1 ? "Die neue CD ist" : `Die ${e.ersetzt} neuen CDs sind`} in „${g.name}“ eingelegt.`
            + (e.soundtrack ? ` Darauf sind ${e.soundtrack} Musikspuren.` : "")
            + (e.uebrig ? ` ${e.uebrig} weitere CD${e.uebrig > 1 ? "s" : ""} im Download wurde${e.uebrig > 1 ? "n" : ""} nicht gebraucht.` : ""));
        } catch (e) { if (warte && warte._schliessen) warte._schliessen(); meldung("CD ersetzen", e.message, true); }
      } },
    { text: "Als neues Spiel", aktion: () => { r._gleichGefragt = true; vorschlagFenster(r); } },
    { text: "Abbrechen" }] });
}

function vorschlagFenster(r) {
  // Das Spiel gibt es schon (z. B. bessere CD-Fassung von Archive.org geladen): fragen, ob nur die CD ersetzt wird
  if (r.gleich && r.gleich.cds && r.cds.length && !r._gleichGefragt) return cdErsetzenFrage(r);
  const vorschau = { name: r.name, farbe: "#c98a12", cd: r.cds.length ? { D: 1 } : null };
  const was = { cd: "CD-Abbild", diskette: "Disketten-Abbild", archiv: "Archiv", ordner: "Ordner" }[r.art];
  const d = el(`<div class="assistent vorschlag">
    <div class="vs-kopf">
      <canvas class="vs-icon"></canvas>
      <div class="vs-felder">
        <label>Name<input class="eingabe" data-f="name" maxlength="40"></label>
        <div class="zwei">
          <label>Art<select class="eingabe" data-f="genre"></select></label>
          <label>Tempo<select class="eingabe" data-f="tempo"></select></label>
        </div>
      </div>
    </div>
    <div class="vs-fakten"></div>
    <div class="vs-modus">
      <label class="radio"><input type="radio" name="modus" value="spielen"> <b>Direkt spielbar</b> – Dateien kopieren, fertig</label>
      <label class="radio"><input type="radio" name="modus" value="installieren"> <b>Erst installieren</b> – Installationsprogramm starten</label>
    </div>
    <div class="zwei vs-progs">
      <label class="nur-spielen">Startprogramm<span data-p="start"></span></label>
      <label class="nur-spielen">Setup / Sound<span data-p="setup"></span></label>
      <label class="nur-installieren">Installationsprogramm<span data-p="installer"></span></label>
    </div>
    <label class="check"><input type="checkbox" data-f="maus"> Spiel braucht die Maus</label>
    <label class="check versteckt" data-addon><input type="checkbox" data-f="addon"> <span></span></label>
    <ul class="hinweise"></ul>
    <div class="ki versteckt">
      <div class="ki-zeile"><button class="knopf ki-knopf">🤖 KI fragen</button>
        <span class="ki-info">Unsicher? Die KI schaut sich die Dateien an und erklärt, was zu tun ist.</span></div>
      <div class="ki-antwort versteckt"></div>
    </div>
  </div>`);
  const name = $('[data-f=name]', d); name.value = r.name;
  GENRES.forEach(g => $('[data-f=genre]', d).appendChild(new Option(g, g)));
  TEMPI.forEach(([k, t]) => $('[data-f=tempo]', d).appendChild(new Option(t, k)));
  const icon = $(".vs-icon", d);
  const malen = () => { vorschau.name = name.value || "?"; spielSymbol(vorschau, icon); };
  name.oninput = malen; malen();

  const fakten = [
    [was, ""], [r.cds.length ? `${r.cds.length} CD${r.cds.length > 1 ? "s" : ""}` : null, "cd"],
    [r.disketten.length ? `${r.disketten.length} Diskette${r.disketten.length > 1 ? "n" : ""}` : null, "diskette"],
    [r.handbuecher && r.handbuecher.length ? (r.handbuecher.length === 1 ? "Handbuch" : `${r.handbuecher.length} Handbücher`) : null, "datei"],
    [`${mb(r.groesse)} groß`, ""], [r.frei != null ? `${mb(r.frei)} frei` : null, ""],
  ].filter(x => x[0]);
  $(".vs-fakten", d).innerHTML = fakten.map(([t, s]) => `<span class="fakt">${s ? `<img class="art" src="${SYMBOLE[s]}">` : ""}${t}</span>`).join("");

  const starts = r.programme.filter(p => p.rolle === "start" || p.rolle === "andere");
  const setups = r.programme.filter(p => p.rolle === "setup" && p.ort === "dateien");
  const installer = r.programme.filter(p => p.rolle === "install" || p.rolle === "setup");
  const selStart = auswahlListe(starts, r.start);
  const selSetup = auswahlListe(setups, r.setup, "– keins –");
  const selInst = auswahlListe(installer.length ? installer : r.programme, r.installer);
  $('[data-p=start]', d).appendChild(selStart);
  $('[data-p=setup]', d).appendChild(selSetup);
  $('[data-p=installer]', d).appendChild(selInst);

  const radios = $$('input[name=modus]', d);
  const modus = () => (radios.find(x => x.checked) || {}).value;
  const umschalten = () => {
    const m = modus();
    $$(".nur-spielen", d).forEach(x => x.classList.toggle("versteckt", m !== "spielen"));
    $$(".nur-installieren", d).forEach(x => x.classList.toggle("versteckt", m !== "installieren"));
  };
  radios.forEach(x => { x.checked = x.value === (r.empfehlung === "installieren" ? "installieren" : "spielen"); x.onchange = umschalten; });
  if (!installer.length && !r.installer) radios[1].disabled = true;
  if (!starts.length) radios[0].disabled = true;
  umschalten();

  if (r.scummvm || r.diablo) {
    // ScummVM bzw. DevilutionX spielt das Spiel selbst: kein Startprogramm, kein Tempo, keine Installation
    [".vs-modus", ".vs-progs", "label.check"].forEach(s => $(s, d).classList.add("versteckt"));
    $('[data-f=tempo]', d).closest("label").classList.add("versteckt");
    $(".vs-fakten", d).insertAdjacentHTML("beforeend", `<span class="fakt fakt-scummvm">▶ ${r.diablo ? "DevilutionX" : "ScummVM"}</span>`);
  }

  const h = $(".hinweise", d);
  r.hinweise.forEach(t => { const li = document.createElement("li"); li.textContent = t; h.appendChild(li); });
  if (!r.hinweise.length) h.remove();

  // Erweiterung (Add-on): auf das C: des Hauptspiels installieren
  let addon = r.addon_von || null, jahr = null;
  const addonZeile = $("[data-addon]", d), addonBox = $("[data-f=addon]", d);
  const addonZeigen = () => {
    addonZeile.classList.toggle("versteckt", !addon);
    if (addon) $("span", addonZeile).textContent = `Erweiterung – auf Laufwerk C: von „${addon.name}“ installieren`;
  };
  addonBox.checked = !!addon; addonZeigen();

  // KI-Helfer: nur zeigen, wenn er auf dieser Box eingerichtet ist
  const ki = $(".ki", d);
  if (!r.scummvm && !r.diablo) api("/api/ki").then(st => { if (st.da) ki.classList.remove("versteckt"); }).catch(() => {});
  const waehle = (sel, prog) => {
    if (!prog) return;
    const wert = prog.ort + "|" + prog.pfad;
    if (![...sel.options].some(o => o.value === wert)) sel.appendChild(auswahlListe([prog]).options[0]);
    sel.value = wert;
  };
  $(".ki-knopf", d).onclick = async () => {
    const knopf = $(".ki-knopf", d), aus = $(".ki-antwort", d);
    knopf.disabled = true;
    aus.classList.remove("versteckt");
    aus.innerHTML = `<div class="balken"><div></div></div><div class="balken-text">Frage die KI …</div>`;
    let v;
    try {
      const a = await api("/api/ki", { token: r.token });
      v = await aufgabeAbwarten(a, $(".balken div", aus), $(".balken-text", aus));
    } catch (e) { aus.innerHTML = ""; aus.appendChild(el(`<p class="ki-fehler"></p>`)).textContent = e.message; knopf.disabled = false; return; }
    knopf.disabled = false;
    aus.innerHTML = `<p class="ki-text"></p><ol class="ki-schritte"></ol><ul class="ki-wahl"></ul>
      <div class="ki-knoepfe"><button class="knopf haupt ki-ja">✓ Vorschlag übernehmen</button></div>`;
    $(".ki-text", aus).textContent = v.erklaerung || "Die KI hatte dazu keine Erklärung.";
    v.schritte.forEach(t => $(".ki-schritte", aus).appendChild(el("<li></li>")).textContent = t);
    if (!v.schritte.length) $(".ki-schritte", aus).remove();
    const wahl = [];
    const pfad = p => (p.ort === "cd" ? "D:\\" : p.ort === "diskette" ? "A:\\" : "") + p.pfad.replace(/\//g, "\\");
    if (v.titel && v.titel !== name.value.trim()) wahl.push("Name: " + v.titel);
    if (v.art) wahl.push("Art: " + v.art + (v.jahr ? " · " + v.jahr : ""));
    else if (v.jahr) wahl.push("Jahr: " + v.jahr);
    if (v.modus) wahl.push(v.modus === "installieren" ? "Erst installieren" : "Direkt spielbar");
    if (v.installer) wahl.push("Installationsprogramm: " + pfad(v.installer));
    if (v.start) wahl.push("Startprogramm: " + pfad(v.start));
    if (v.erweiterung_von) wahl.push(`Erweiterung zu „${v.erweiterung_von.name}“`);
    wahl.forEach(t => $(".ki-wahl", aus).appendChild(el("<li></li>")).textContent = t);
    if (!wahl.length) { $(".ki-wahl", aus).remove(); $(".ki-knoepfe", aus).remove(); }
    if (v.demo) aus.classList.add("ki-demo");
    const ja = $(".ki-ja", aus);
    if (ja) ja.onclick = () => {
      if (v.titel) { name.value = v.titel; malen(); }
      if (v.art && [...$('[data-f=genre]', d).options].some(o => o.value === v.art)) $('[data-f=genre]', d).value = v.art;
      if (v.jahr) jahr = v.jahr;
      if (v.modus) { const ziel = radios.find(x => x.value === v.modus); if (ziel && !ziel.disabled) { ziel.checked = true; umschalten(); } }
      waehle(selInst, v.installer);
      waehle(selStart, v.start);
      if (v.erweiterung_von) { addon = v.erweiterung_von; addonBox.checked = true; addonZeigen(); }
      ja.disabled = true; ja.textContent = "✓ Übernommen";
    };
  };

  const f = fenster({ titel: "Spiel hinzufügen – Vorschlag", inhalt: d, breite: 980, id: "assistent", modal: true, knoepfe: [
    { text: "＋ Hinzufügen", haupt: true, aktion: async () => {
        const daten = {
          token: r.token, name: name.value.trim() || r.name, genre: $('[data-f=genre]', d).value,
          tempo: $('[data-f=tempo]', d).value, maus: $('[data-f=maus]', d).checked, modus: r.diablo ? "devilutionx" : r.scummvm ? "scummvm" : modus(),
          start: ausAuswahl(selStart, r.programme), setup: ausAuswahl(selSetup, setups),
          installer: ausAuswahl(selInst, r.programme),
          addon_von: addon && addonBox.checked ? addon : null, jahr,
        };
        if (daten.modus === "spielen" && !daten.start) { meldung("Hinzufügen", "Bitte ein Startprogramm auswählen.", true); return false; }
        hinzufuegen(daten);
      } },
    { id: "ki-inst", text: "🤖 KI installiert für mich", aktion: async () => {
        const inst = ausAuswahl(selInst, r.programme) || r.installer;
        if (!inst) { meldung("KI installiert für mich", "Bitte erst ein Installationsprogramm auswählen.", true); return false; }
        hinzufuegen({
          token: r.token, name: name.value.trim() || r.name, genre: $('[data-f=genre]', d).value,
          tempo: $('[data-f=tempo]', d).value, maus: $('[data-f=maus]', d).checked, modus: "installieren",
          start: ausAuswahl(selStart, r.programme), setup: ausAuswahl(selSetup, setups), installer: inst,
          addon_von: addon && addonBox.checked ? addon : null, jahr, ki: true,
        });
      } },
    ...(r.download ? [{ text: "🗑 Download löschen", id: "dl-weg", aktion: () => {
        frage("Download löschen", `„${r.name}“ wirklich löschen? Die geladenen Dateien kommen weg und die Kachel verschwindet. `
          + "Über Archive.org kannst du es jederzeit neu laden.", "Löschen", async () => {
            try {
              const e = await api("/api/download/loeschen", { token: r.token });
              f._schliessen();
              statusHolen();
              meldung("Download löschen", `Gelöscht – ${e.frei_mb} MB wieder frei.`);
            } catch (x) { meldung("Download löschen", x.message, true); }
          });
        return false; } }] : []),
    { text: "Abbrechen" }] });
  // „KI installiert für mich“ nur, wenn es etwas zu installieren gibt und eine KI da ist
  const kiInst = $('[data-k="ki-inst"]', f);
  kiInst.classList.add("versteckt");
  if (!r.scummvm && !r.diablo && (installer.length || r.installer) && typeof kiVerfuegbar === "function")
    kiVerfuegbar().then(da => kiInst.classList.toggle("versteckt", !da));
  setTimeout(() => name.select(), 60);
  return f;
}

async function hinzufuegen(daten) {
  const d = el(`<div class="assistent"><div class="gross-text">„<b class="kein-tr"></b>“ kommt in die Dave Box …</div>
    <div class="balken"><div></div></div><div class="balken-text">Bitte warten …</div></div>`);
  $("b", d).textContent = daten.name;
  const f = fenster({ titel: "Spiel hinzufügen", inhalt: d, breite: 800, id: "assistent", modal: true, knoepfe: [] });
  $(".titel .zu", f).disabled = true;
  let erg;
  try {
    const a = await api("/api/hinzufuegen", daten);
    erg = await aufgabeAbwarten(a, $(".balken div", d), $(".balken-text", d));
  } catch (e) { f._schliessen(); meldung("Spiel hinzufügen", e.message, true); return; }
  f._schliessen();
  await ladeSpiele();
  if (erg.vorlage) {
    meldung("Spiel hinzufügen", `„${daten.name}“ liegt jetzt als „HALB FERTIG“ im Menü. `
      + "Installieren geht, sobald das pausierte Spiel beendet ist: Kachel anklicken.");
  } else if (erg.ki) {
    kiInstallieren(erg.id);
  } else if (erg.installieren) {
    installationLaeuft(erg.id, daten.name);
  } else {
    fertigFenster(erg.id);
    if (typeof probeErgebnis === "function") probeErgebnis(daten.name, erg.probe);
  }
}

let wartetAufInstallation = null;

function installationLaeuft(id, name) {
  wartetAufInstallation = id;
  zeigeLaeuft({ id, name: name + " – Installation" }, [
    "Fragt das Programm nach dem Ziel: einfach so lassen (C:\\…) und Enter drücken.",
    SOUND_HINWEIS,
    "Nächste Diskette oder CD: unten auf das Disketten- bzw. CD-Symbol klicken (oder im Spiel Strg + F4). Am Ende landest du wieder hier.",
  ]);
}

/** Wird aufgerufen, wenn DOSBox nach einer Installation beendet wurde. */
function nachInstallation() {
  const id = wartetAufInstallation; wartetAufInstallation = null;
  if (id) bearbeiten(id, true);
}

function fertigFenster(id) {
  const s = zustand.spiele.find(x => x.id === id);
  if (!s) return;
  // zur Seite mit dem neuen Spiel springen
  zustand.filter = ORDNER_GENRES.includes(s.genre) ? s.genre : "Alle";
  const i = Math.max(0, gefiltert().indexOf(s));
  zustand.seite = Math.floor(i / PRO_SEITE); zustand.gewaehlt = i % PRO_SEITE;
  zeichneAlles();
  klang.erfolg();
  if (typeof konfetti === "function") konfetti();
  const tipp = s.engine === "scummvm" || s.engine === "devilutionx" ? "" :
    `<p class="klein-text">Tipp: Gibt es keinen Ton, im Setup diese Werte wählen:<br>${SOUND_HINWEIS}</p>`;
  const d = el(`<div class="info"><canvas></canvas><div><h2 class="kein-tr"></h2>ist jetzt in der Dave Box. Gleich ausprobieren?
    ${tipp}</div></div>`);
  $("canvas", d).replaceWith(symbolElement(s)); $("h2", d).textContent = s.name;
  fenster({ titel: "Fertig!", inhalt: d, breite: 860, knoepfe: [
    { text: "▶ Spielen", haupt: true, aktion: () => { starteSpiel(s); } },
    ...(s.setup ? [{ text: "Setup", aktion: () => { starteSpiel(s, "setup"); } }] : []),
    { text: "Später" }] });
}

/* ================================================================ Bearbeiten */

async function bearbeiten(id, nachInstall) {
  let daten;
  try { daten = await api("/api/programme?id=" + encodeURIComponent(id)); }
  catch (e) { meldung("Bearbeiten", e.message, true); return; }
  // „KI installiert für mich“: bei HALB FERTIG-Spielen und wenn nach der Installation nichts startet
  const kiDa = nachInstall && typeof kiVerfuegbar === "function" && await kiVerfuegbar();
  const s = daten.spiel;
  const progs = daten.programme.map(p => ({ ...p, ort: "dateien" }));
  const startJetzt = s.start ? progs.find(p => p.pfad.split("/").pop().toUpperCase() === s.start.toUpperCase()) : null;
  const setupJetzt = s.setup ? progs.find(p => p.pfad.split("/").pop().toUpperCase() === s.setup.split("\\").pop().toUpperCase()) : null;

  const d = el(`<div class="assistent vorschlag">
    ${nachInstall ? (progs.length ? `<div class="erfolg">Installation beendet. Jetzt nur noch sagen, womit das Spiel startet:</div>`
      : `<div class="warnung">Auf der Spiel-Festplatte ist nichts angekommen – die Installation hat offenbar nicht geklappt.
         Mit „Nochmal installieren“ startet das Installationsprogramm noch einmal.</div>`) : ""}
    <div class="vs-kopf">
      <canvas class="vs-icon"></canvas>
      <div class="vs-felder">
        <label>Name<input class="eingabe" data-f="name" maxlength="40"></label>
        <div class="zwei">
          <label>Art<select class="eingabe" data-f="genre"></select></label>
          <label>Tempo<select class="eingabe" data-f="tempo"></select></label>
        </div>
      </div>
    </div>
    <div class="zwei">
      <label>Startprogramm<span data-p="start"></span></label>
      <label>Setup / Sound<span data-p="setup"></span></label>
    </div>
    <div class="zwei">
      <label>Startparameter<input class="eingabe" data-f="parameter" placeholder="z.B. -nocutscenes"></label>
      <label class="check unten"><input type="checkbox" data-f="maus"> braucht die Maus</label>
    </div>
    <div class="zwei roehre-zeile">
      <label>Bildschirm<select class="eingabe" data-f="roehre"></select></label>
      <div class="cd-erklaerung">Röhrenmonitor-Look nur für dieses Spiel. Für alle Spiele: Dave-Menü → Einstellungen.</div>
    </div>
    <div class="zwei cd-zeile versteckt">
      <label>CD beim Start<select class="eingabe" data-f="start_cd"></select></label>
      <div class="cd-erklaerung"></div>
    </div>
    <div class="cd-tausch versteckt" style="margin-top:6px"><button class="knopf" type="button">💿 CD austauschen …</button>
      <span class="cd-erklaerung">Andere Fassung der CD einlegen – z. B. wenn auf einer Kopie Musikspuren fehlen und das Spiel deshalb die CD verlangt.</span></div>
  </div>`);
  const name = $('[data-f=name]', d); name.value = s.name;
  const cdWahl = $('[data-f=start_cd]', d);
  if ((daten.cds || []).length) {
    $(".cd-zeile", d).classList.remove("versteckt");
    const ROLLE = { installation: "Installation", filme: "Filme", spiel: "Spiel", daten: "Daten" };
    daten.cds.forEach((c, i) => cdWahl.appendChild(new Option(`${c.titel}${ROLLE[c.rolle] ? " (" + ROLLE[c.rolle] + ")" : ""}`, i)));
    cdWahl.value = String(s.start_cd || 0);
    cdWahl.disabled = daten.cds.length < 2;
    $(".cd-erklaerung", d).textContent = daten.cds.length < 2 ? "Das Spiel hat eine CD – die liegt immer drin."
      : "Diese CD liegt beim Spielstart im Laufwerk. Zum Installieren nimmt die Dave Box automatisch die CD mit dem Installationsprogramm.";
    $(".cd-tausch button", d).onclick = () => cdAustauschen(s, daten.cds, daten.cds.length > 1 ? +cdWahl.value : 0);
  } else {
    // Spiel ohne CD (z. B. von Archive.org als Dateien): CD-Abbild dazulegen, etwa fuer die Musik
    $(".cd-tausch button", d).textContent = "💿 CD einlegen …";
    $(".cd-tausch .cd-erklaerung", d).textContent = "Ein CD-Abbild (ISO, CUE, NRG …) zum Spiel dazulegen – z. B. wenn das Spiel die CD verlangt oder die Musik davon spielt.";
    $(".cd-tausch button", d).onclick = () => cdAustauschen(s, [], 0);
  }
  if (s.engine !== "scummvm" && s.engine !== "devilutionx") $(".cd-tausch", d).classList.remove("versteckt");
  const roehre = $('[data-f=roehre]', d);
  const ueberall = ROEHRE_STUFEN.find(x => x[0] === (zustand.einstellungen || {}).roehre);
  roehre.appendChild(new Option(`Wie bei allen Spielen${ueberall ? " (" + ueberall[1] + ")" : ""}`, ""));
  ROEHRE_STUFEN.forEach(([k, t]) => roehre.appendChild(new Option(t, k)));
  roehre.value = s.roehre || "";
  const genre = $('[data-f=genre]', d);
  [...new Set([...GENRES, s.genre || "Neu"])].forEach(g => genre.appendChild(new Option(g, g)));
  genre.value = s.genre || "Neu";
  const tempo = $('[data-f=tempo]', d);
  TEMPI.forEach(([k, t]) => tempo.appendChild(new Option(t, k)));
  if (!s.tempo && s.zyklen) tempo.appendChild(new Option(`Eigene (${s.zyklen})`, ""));
  tempo.value = s.tempo || (s.zyklen ? "" : "pentium");
  $('[data-f=parameter]', d).value = s.parameter || "";
  $('[data-f=maus]', d).checked = !!s.maus;
  const icon = $(".vs-icon", d);
  const malen = () => spielSymbol({ ...s, name: name.value || "?" }, icon);
  name.oninput = malen; malen();

  const starts = progs.filter(p => p.rolle !== "install");
  const vorschlag = startJetzt || (nachInstall ? starts[0] : null);
  const selStart = auswahlListe(starts, vorschlag, progs.length ? null : "– keine Programme gefunden –");
  const selSetup = auswahlListe(progs.filter(p => p.rolle === "setup" || p.rolle === "andere"), setupJetzt || (nachInstall ? progs.find(p => p.rolle === "setup") : null), "– keins –");
  $('[data-p=start]', d).appendChild(selStart);
  $('[data-p=setup]', d).appendChild(selSetup);
  if (!progs.length && !s.c_ordner) {
    // alte Spiele vom 86Box-PC: Start nicht aenderbar, wenn Ordner (noch) nicht da
    selStart.innerHTML = ""; selStart.appendChild(new Option(s.start || "–", "")); selStart.disabled = true;
    selSetup.innerHTML = ""; selSetup.appendChild(new Option(s.setup || "–", "")); selSetup.disabled = true;
  }
  if (s.engine === "scummvm" || s.engine === "devilutionx") {
    // ScummVM-/Diablo-Spiele: nur Name und Art
    $$(".vorschlag > .zwei", d).forEach(x => x.classList.add("versteckt"));
    tempo.closest("label").classList.add("versteckt");
    $(".roehre-zeile", d).classList.add("versteckt");
  }

  const speichern = async () => {
    const neu = { id: s.id, name: name.value.trim() || s.name, genre: genre.value, maus: $('[data-f=maus]', d).checked,
      parameter: $('[data-f=parameter]', d).value.trim() };
    if ((daten.cds || []).length > 1) neu.start_cd = +cdWahl.value;
    if (s.engine !== "scummvm" && s.engine !== "devilutionx") neu.roehre = roehre.value;
    if (tempo.value) neu.tempo = tempo.value;
    if (!selStart.disabled) {
      const st = ausAuswahl(selStart, starts); if (st) neu.start = st.pfad;
      const se = ausAuswahl(selSetup, progs); neu.setup = se ? se.pfad : "";
    }
    const erg = await api("/api/spiel", neu);
    await ladeSpiele();
    return erg;
  };

  fenster({ titel: (nachInstall ? "Installation fertig – " : "Bearbeiten – ") + s.name, inhalt: d, breite: 980, id: "bearbeiten", modal: !!nachInstall, knoepfe: [
    { text: nachInstall ? "Fertig" : "Speichern", haupt: true, aktion: async () => {
        try { await speichern(); if (nachInstall) fertigFenster(s.id); }
        catch (e) { meldung("Speichern", e.message, true); return false; } } },
    { text: "Probestart", aktion: async () => {
        try { const erg = await speichern(); starteSpiel(erg); }
        catch (e) { meldung("Probestart", e.message, true); return false; } } },
    ...(nachInstall ? [] : [{ text: "Cover suchen", aktion: async () => {
        try {
          const c = await api("/api/cover", { id: s.id });
          await ladeSpiele();
          const neu = zustand.spiele.find(x => x.id === s.id);
          if (neu) { const img = symbolElement(neu); img.classList.add("vs-icon"); icon.replaceWith(img); }
          meldung("Cover", `Gefunden: „${c.titel}“ (${c.quelle}).`);
        } catch (e) { meldung("Cover", e.message, true); }
        return false; } }]),
    ...(nachInstall ? [{ text: "Nochmal installieren", aktion: () => { nochmalInstallieren(s); } }] : [{ text: "Entfernen", aktion: () => { entfernenFrage(s); } }]),
    ...(kiDa && s.engine !== "scummvm" && s.engine !== "devilutionx" && !s.windows && (s.installer || s.start)
      ? [{ text: "🤖 KI installiert für mich", aktion: () => { kiInstallieren(s.id); } }] : []),
  ] });
}

/** Ein CD-Abbild des Spiels durch eine andere Fassung ersetzen (Downloads, USB-Stick).
 *  nr: welche CD (bei mehreren die im Feld „CD beim Start“ gewaehlte). */
async function cdAustauschen(s, cds, nr) {
  cds = cds || [];
  const neu = !cds.length;              // Spiel hat noch keine CD: einlegen statt austauschen
  const TITEL = neu ? "CD einlegen" : "CD austauschen";
  let quellenListe = [];
  try { quellenListe = await api("/api/quellen"); } catch (e) { meldung(TITEL, e.message, true); return; }
  if (!quellenListe.length) { meldung(TITEL, "Kein Speicherort da – steck einen USB-Stick mit dem CD-Abbild ein.", true); return; }
  const CD = /\.(cue|iso|bin|img|mdf|nrg)$/i;
  let quelle = quellenListe[0], pfad = "", wahl = null;
  const d = el(`<div><p style="margin-top:0">${neu ? "Welches CD-Abbild soll zu" : 'Welche Datei soll <b class="kein-tr"></b> von'} „<span class="kein-tr"></span>“ ${neu ? "dazukommen" : "ersetzen"}?
<br>Am besten die CUE-Datei wählen – die BIN-Dateien kommen automatisch mit. Nero-Abbilder (NRG) wandelt die Dave Box selbst um.</p>
    <div class="reiter"></div><div class="pfad kein-tr" style="margin:6px 0;opacity:.7"></div><div class="liste"></div></div>`);
  if (!neu) $("b", d).textContent = cds.length > 1 ? `CD ${nr + 1}` : "die CD";
  $("span", d).textContent = s.name;
  const f = fenster({ titel: TITEL + " – " + s.name, inhalt: d, breite: 880, modal: true, id: "cdtausch", knoepfe: [
    { text: neu ? "Einlegen" : "Austauschen", haupt: true, id: "ok", aktion: async () => {
        if (!wahl) return false;
        const nrg = /\.nrg$/i.test(wahl);
        const w = el(`<div><div class="gross-text"></div><div class="balken"><div></div></div><div class="balken-text">Bitte warten …</div></div>`);
        $(".gross-text", w).textContent = nrg ? "Das ist ein Nero-Abbild (NRG). Ich wandle es in ein normales CD-Abbild um …"
          : "Ich kopiere die CD … das kann bei großen Abbildern eine Weile dauern.";
        const warte = fenster({ titel: TITEL + " – " + s.name, inhalt: w, breite: 760, modal: true });
        try {
          const a = await api("/api/cd/ersetzen", { id: s.id, nr, quelle: quelle.id, pfad: wahl });
          const r = await aufgabeAbwarten(a, $(".balken div", w), $(".balken-text", w));
          if (warte._schliessen) warte._schliessen();
          await ladeSpiele();
          $$('.fenster[data-id="bearbeiten"]').forEach(x => x._schliessen && x._schliessen());
          meldung(TITEL, `${neu ? "Die CD ist eingelegt." : "Die neue CD ist eingelegt."}${r.soundtrack ? ` Darauf sind ${r.soundtrack} Musikspuren.` : ""}`);
        } catch (e) { if (warte._schliessen) warte._schliessen(); meldung(TITEL, e.message, true); }
      } },
    { text: "Abbrechen" }] });
  const okKnopf = $('[data-k="ok"]', f);
  okKnopf.disabled = true;

  function reiter() {
    const r = $(".reiter", d); r.innerHTML = "";
    quellenListe.forEach(q => {
      const b = el(`<button class="reiter-knopf"><img class="art" src="${SYMBOLE[q.art === "usb" ? "usb" : "netz"]}"></button>`);
      b.append(q.name);
      if (q.id === quelle.id) b.classList.add("aktiv");
      b.onclick = () => { klang.klick(); quelle = q; reiter(); oeffne(""); };
      r.appendChild(b);
    });
  }
  async function oeffne(p) {
    pfad = p; wahl = null; okKnopf.disabled = true;
    let daten;
    try { daten = await api(`/api/dateien?quelle=${encodeURIComponent(quelle.id)}&pfad=${encodeURIComponent(p)}`); }
    catch (e) { meldung(TITEL, e.message, true); return; }
    $(".pfad", d).textContent = quelle.name + ":\\" + p.replace(/\//g, "\\");
    const l = $(".liste", d); l.innerHTML = "";
    const eintraege = [...(p ? [{ name: "..", art: "hoch" }] : []),
      ...daten.eintraege.filter(e => e.art === "ordner" || CD.test(e.name))];
    if (!eintraege.length) l.innerHTML = '<div class="leer">Hier liegt kein CD-Abbild.</div>';
    eintraege.forEach(e => {
      const b = el(`<button><img class="art"><span class="dname"></span><span class="dgroesse"></span></button>`);
      $("img", b).src = SYMBOLE[e.art === "ordner" || e.art === "hoch" ? "ordner" : "cd"] || SYMBOLE.datei;
      $(".dname", b).textContent = e.art === "hoch" ? "Eine Ebene höher" : e.name;
      if (e.art !== "hoch") $(".dname", b).classList.add("kein-tr");
      if (e.groesse != null) $(".dgroesse", b).textContent = mb(e.groesse);
      const voll = e.art === "hoch" ? p.split("/").slice(0, -1).join("/") : (p ? p + "/" : "") + e.name;
      b.onclick = () => {
        klang.wahl();
        if (e.art === "hoch" || e.art === "ordner") { oeffne(voll); return; }
        wahl = voll; okKnopf.disabled = false;
        [...l.children].forEach(x => x.classList.toggle("gewaehlt", x === b));
      };
      b.ondblclick = () => { if (e.art !== "hoch" && e.art !== "ordner") okKnopf.click(); };
      l.appendChild(b);
    });
  }
  reiter();
  oeffne("");
}

async function nochmalInstallieren(s) {
  try {
    await api("/api/installieren", { id: s.id });
    $$('.fenster[data-id="bearbeiten"]').forEach(f => f._schliessen && f._schliessen());
    await ladeSpiele();
    installationLaeuft(s.id, s.name);
  } catch (e) { meldung("Nochmal installieren", e.message, true); }
}

function entfernenFrage(s) {
  const d = el(`<div>Soll „<b class="kein-tr"></b>“ aus der Dave Box entfernt werden?
    ${s.c_ordner ? `<label class="check" style="margin-top:14px"><input type="checkbox"> auch alle Dateien löschen (Spielstände gehen verloren)</label>` : ""}</div>`);
  $("b", d).textContent = s.name;
  fenster({ titel: "Entfernen", inhalt: d, breite: 720, modal: true, knoepfe: [
    { text: "Entfernen", haupt: true, aktion: async () => {
        const box = $("input", d);
        try { await api("/api/entfernen", { id: s.id, dateien: !!(box && box.checked) }); await ladeSpiele(); }
        catch (e) { meldung("Entfernen", e.message, true); } } },
    { text: "Abbrechen" }] });
}

/* ================================================================ Archive.org */

// Quellen im Fenster "Spiele aus dem Internet" (links, nach Anbieter gruppiert)
const QUELLEN = [
  { k: "davebox", sym: "spiele", t: "Dave Box", u: "eigene Spiele & Demos" },
  { k: "scummvm", sym: "spiele", t: "Freeware-Spiele", u: "ScummVM · legal" },
  { k: "spiele", sym: "diskette", t: "DOS-Spiele", u: "Archive.org" },
  { k: "mya", sym: "diskette", t: "DOS-Abandonware", u: "MyAbandonware" },
  { k: "demoszene", sym: "ton", t: "Demoszene", u: "Archive.org" },
  { k: "software", sym: "welt", t: "Überall suchen", u: "ganz Archive.org" },
];
// auch die Stufen, zu denen die Suche automatisch weitergeht
const QUELLE_NAME = { ...Object.fromEntries(QUELLEN.map(q => [q.k, q.t])), alle: "DOS-Programme", archiv: "Ganz Archive.org" };
const DATEI_HINWEIS = { roh: "Rohdaten (KryoFlux) – meist nicht nötig", neben: "Cover/Fotos – kein Spiel", abbild: "Disketten-/CD-Abbilder", zusatz: "Zusatz (Musik/Sprache) – zum Spiel dazu", deutsch: "Deutsch" };
const istSv = id => String(id || "").startsWith("svfrei-");
const istMya = id => String(id || "").startsWith("mya-");
const istDave = id => String(id || "").startsWith("dave-");
const quelleName = id => istSv(id) ? "scummvm.org" : istMya(id) ? "MyAbandonware" : istDave(id) ? "GitHub (Dave Box)" : "Archive.org";
const ALLE_ZEIGEN = new Set(["scummvm", "davebox"]);   // diese Quellen zeigen gleich alles, ohne Suchwort

const RECHTSTEXT = "Auf archive.org liegen auch Kopien von Originalspielen. Solche Kopien herunterzuladen ist ohne eigene Lizenz illegal. " +
  "Erlaubt sind z.B. Shareware, Freeware und Demos. Die Dave Box zeigt nur, was archive.org anbietet – was du herunterlädst, verantwortest du selbst.";

function archivFenster(start) {
  if (localStorage.getItem("davebox-archiv-hinweis") !== "1") {
    const d = el(`<div style="display:flex;gap:20px;align-items:flex-start"><img class="sym" style="width:64px;height:64px" src="${SYMBOLE.welt}"><div></div></div>`);
    d.lastChild.textContent = RECHTSTEXT;
    fenster({ titel: "Bevor es losgeht", inhalt: d, breite: 820, modal: true, knoepfe: [
      { text: "Verstanden", haupt: true, aktion: () => { localStorage.setItem("davebox-archiv-hinweis", "1"); archivFenster(start); } },
      { text: "Abbrechen" }] });
    return;
  }
  let sammlung = start || localStorage.getItem("davebox-quelle") || "scummvm", seite = 1, auswahl = null, letzteSuche = "";
  if (!QUELLEN.some(q => q.k === sammlung)) sammlung = "software";
  const d = el(`<div class="netz">
    <nav class="netz-quellen"></nav>
    <div class="netz-rechts">
      <div class="netz-kopf"><div class="netz-titel"></div><div class="netz-anzahl"></div></div>
      <div class="suchzeile"><input class="eingabe"><button class="knopf netz-suchen">🔍 Suchen</button><button class="knopf netz-fav-knopf" title="Diese Suche als Favorit merken – sie steht dann links im Menü.">☆</button><button class="knopf netz-ki-knopf versteckt" title="Name vergessen? Beschreib das Spiel, die KI nennt passende Titel.">🤖 KI hilft</button></div>
      <div class="netz-ki versteckt"></div>
      <div class="netz-kacheln"></div>
      <div class="rechtshinweis"></div>
    </div>
  </div>`);
  const f = fenster({ titel: "Spiele aus dem Internet", inhalt: d, breite: 1180, id: "archiv", knoepfe: [
    { text: "⬇ Laden & hinzufügen", haupt: true, id: "laden", aktion: () => { if (!auswahl) return false; auswahl.demo ? demoAusArchiv(auswahl) : archivDateiWahl(auswahl); } },
    { text: "Schließen" }] });
  const ein = $("input", d), liste = $(".netz-kacheln", d), recht = $(".rechtshinweis", d), anzahlFeld = $(".netz-anzahl", d);
  const kLaden = $('[data-k="laden"]', f);
  kLaden.disabled = true;

  // KI hilft suchen: Beschreibung („das Spiel mit den Lemmingen, die von Klippen springen“) -> Titel + Suchwoerter
  const kiKnopf = $(".netz-ki-knopf", d), kiBox = $(".netz-ki", d);
  api("/api/ki").then(st => kiKnopf.classList.toggle("versteckt", !st.da)).catch(() => {});
  kiKnopf.onclick = async () => {
    const text = ein.value.trim();
    if (!text) { ein.placeholder = "Beschreib das Spiel, z.B. „Lemminge, die von Klippen springen“"; ein.focus(); return; }
    kiKnopf.disabled = true; kiBox.classList.remove("versteckt"); kiBox.textContent = "🤖 Die KI überlegt …";
    try {
      const v = await kiFrage({ aufgabe: "archiv", text });
      kiBox.innerHTML = `<div class="netz-ki-text"></div><div class="netz-ki-chips"></div>`;
      $(".netz-ki-text", kiBox).textContent = "🤖 " + (v.erklaerung || "Vielleicht eins davon:");
      [...new Set([...v.titel, ...v.suchbegriffe])].forEach(t => {
        const c = el(`<button class="chip"></button>`); c.textContent = t;
        c.onclick = () => { klang.klick(); ein.value = t; suchen(); };
        $(".netz-ki-chips", kiBox).appendChild(c);
      });
    } catch (e) { kiBox.textContent = "🤖 " + e.message; }
    kiKnopf.disabled = false;
  };
  f._liste = () => liste;

  function leer(text, sym) {
    liste.innerHTML = "";
    const l = el(`<div class="netz-leer"><img class="sym"><div></div></div>`);
    $("img", l).src = SYMBOLE[sym || "welt"]; $("div", l).textContent = text;
    liste.appendChild(l);
  }

  // Favoriten: gemerkte Suchen (Wort + Quelle), stehen links unter den Quellen
  let favoriten = (zustand.einstellungen && zustand.einstellungen.favoriten) || [];
  api("/api/einstellungen").then(e => { zustand.einstellungen = e; favoriten = e.favoriten || []; reiter(); }).catch(() => {});
  const favKnopf = $(".netz-fav-knopf", d);
  const favIndex = () => favoriten.findIndex(x => x.sammlung === sammlung && x.text.toLowerCase() === ein.value.trim().toLowerCase());
  const favMalen = () => {
    const ist = favIndex() >= 0;
    favKnopf.textContent = ist ? "★" : "☆";
    favKnopf.classList.toggle("an", ist);
    favKnopf.title = ist ? "Aus den Favoriten nehmen" : "Diese Suche als Favorit merken – sie steht dann links im Menü.";
  };
  async function favSpeichern(neu) {
    const alt = favoriten; favoriten = neu; reiter();
    try { zustand.einstellungen = await api("/api/einstellungen", { favoriten: neu }); favoriten = zustand.einstellungen.favoriten || []; }
    catch (e) { favoriten = alt; meldung("Favoriten", e.message, true); }
    reiter();
  }
  favKnopf.onclick = () => {
    const text = ein.value.trim();
    if (!text && !ALLE_ZEIGEN.has(sammlung)) { ein.placeholder = "Erst ein Suchwort eintippen, dann ☆ drücken"; ein.focus(); return; }
    klang.klick();
    const i = favIndex();
    favSpeichern(i >= 0 ? favoriten.filter((_, j) => j !== i) : [...favoriten, { text, sammlung }]);
  };
  ein.addEventListener("input", () => reiter());

  function reiter() {
    const r = $(".netz-quellen", d); r.innerHTML = "";
    QUELLEN.forEach(q => {
      const b = el(`<button class="netz-quelle"><img class="sym"><span><b></b><small></small></span></button>`);
      b.classList.toggle("aktiv", q.k === sammlung);
      b.classList.toggle("frei", ALLE_ZEIGEN.has(q.k));
      $("img", b).src = SYMBOLE[q.sym]; $("b", b).textContent = q.t; $("small", b).textContent = q.u;
      b.onclick = () => { if (q.k === sammlung) return; klang.klick(); sammlung = q.k; localStorage.setItem("davebox-quelle", q.k); reiter(); zeigeQuelle(); };
      r.appendChild(b);
    });
    if (favoriten.length) {
      const kopf = el(`<div class="netz-fav-kopf">★ Favoriten</div>`);
      r.appendChild(kopf);
      favoriten.forEach((fv, i) => {
        const b = el(`<div class="netz-quelle netz-fav" role="button" tabindex="0"><span class="netz-fav-stern">★</span><span><b class="kein-tr"></b><small></small></span><button class="netz-fav-weg" title="Aus den Favoriten nehmen">✖</button></div>`);
        $("b", b).textContent = fv.text || "Alle Freeware-Spiele";
        $("small", b).textContent = QUELLE_NAME[fv.sammlung] || fv.sammlung;
        b.classList.toggle("aktiv", fv.sammlung === sammlung && fv.text.toLowerCase() === ein.value.trim().toLowerCase());
        b.title = (fv.text || QUELLE_NAME[fv.sammlung]) + " – " + (QUELLE_NAME[fv.sammlung] || "");
        const los = () => { klang.klick(); sammlung = fv.sammlung; ein.value = fv.text;
          if (QUELLEN.some(q => q.k === sammlung)) localStorage.setItem("davebox-quelle", sammlung);
          reiter(); suchen(); };
        b.onclick = e => { if (!e.target.closest(".netz-fav-weg")) los(); };
        b.onkeydown = e => { if (e.key === "Enter") { e.stopPropagation(); los(); } };
        $(".netz-fav-weg", b).onclick = e => { e.stopPropagation(); klang.klick(); favSpeichern(favoriten.filter((_, j) => j !== i)); };
        r.appendChild(b);
      });
      $(".netz-fav.aktiv", r)?.scrollIntoView({ block: "nearest" });
    }
    favMalen();
    const frei = ALLE_ZEIGEN.has(sammlung);
    $(".netz-titel", d).textContent = QUELLE_NAME[sammlung];
    recht.textContent = sammlung === "davebox" ? "✔ Selbst gemacht für die Dave Box – frei zum Spielen. Lädt immer die neueste Fassung von GitHub."
      : frei ? "✔ Von den Herstellern verschenkt – völlig legal." : "⚠ Ohne eigene Lizenz erlaubt: Freeware, Shareware und Demos.";
    recht.classList.toggle("gruen", frei);
    ein.placeholder = sammlung === "davebox" ? "Filtern (leer = alle)" : frei ? "Filtern, z.B. Steel Sky (leer = alle)" : sammlung === "demoszene" ? "Demo oder Gruppe, z.B. Second Reality" : "Spiel suchen, z.B. Lemmings";
  }

  function zeigeQuelle() {
    // Freeware: gleich alle zeigen; sonst gibt es schon ein Suchwort -> neu suchen
    if (ALLE_ZEIGEN.has(sammlung) || ein.value.trim()) return suchen();
    auswahl = null; kLaden.disabled = true; anzahlFeld.textContent = "";
    leer("Tippe oben einen Namen ein und drücke Enter.", "welt");
    // zuletzt gesuchtes Wort als Vorschlag (bleibt gespeichert, auch nach Neustart)
    const zuletzt = localStorage.getItem("davebox-letzte-suche");
    if (zuletzt) {
      const v = el(`<div class="netz-zuletzt"><span>Zuletzt gesucht:</span><button class="chip"></button></div>`);
      $("button", v).textContent = "🔍 " + zuletzt;
      $("button", v).onclick = () => { klang.klick(); ein.value = zuletzt; suchen(); };
      $(".netz-leer", liste).appendChild(v);
    }
  }

  async function suchen(anhaengen) {
    const text = ein.value.trim();
    if (!anhaengen) { seite = 1; auswahl = null; kLaden.disabled = true; anzahlFeld.textContent = ""; leer("Suche …", "welt"); }
    letzteSuche = text;
    if (text) localStorage.setItem("davebox-letzte-suche", text);
    let erg;
    try { erg = await api(`/api/archiv/suche?text=${encodeURIComponent(text)}&sammlung=${sammlung}&seite=${seite}`); }
    catch (e) { leer("Keine Verbindung: " + e.message, "info"); return; }
    if (text !== letzteSuche) return;
    let umweg = "";
    // Nichts gefunden: automatisch eine Stufe weiter suchen (MyAbandonware -> DOS -> gesamte Software -> ganz Archive.org)
    const weiter = { mya: "spiele", alle: "software", spiele: "software", software: "archiv" };
    while (!erg.treffer.length && !anhaengen && text && weiter[sammlung]) {
      const naechste = weiter[sammlung];
      try { erg = await api(`/api/archiv/suche?text=${encodeURIComponent(text)}&sammlung=${naechste}&seite=1`); } catch (e) { erg = { treffer: [], anzahl: 0 }; }
      if (text !== letzteSuche) return;
      umweg = `Dort nichts gefunden – das hier kommt aus „${QUELLE_NAME[naechste]}“:`;
      sammlung = naechste; reiter();
    }
    if (!anhaengen) {
      liste.innerHTML = "";
      if (!erg.treffer.length) return leer("Nichts gefunden. Probier ein anderes Wort.", "info");
      if (umweg) { const h = document.createElement("div"); h.className = "netz-umweg"; h.textContent = umweg; liste.appendChild(h); }
    }
    $(".netz-mehr", liste)?.remove();
    erg.treffer.forEach(t => {
      const b = el(`<button class="netz-kachel"><div class="nk-bild"><img loading="lazy" alt=""><div class="nk-voll kein-tr"></div></div><div class="nk-titel kein-tr"></div><div class="nk-neben"></div></button>`);
      const img = $("img", b);
      img.src = t.bild; img.onerror = () => { img.src = SYMBOLE[t.demo ? "ton" : "spiele"]; img.classList.add("ersatz"); };
      $(".nk-titel", b).textContent = t.titel;
      $(".nk-voll", b).textContent = t.titel;
      if (t.text) b.title = t.titel + "\n" + t.text;
      $(".nk-neben", b).textContent = [t.jahr, t.quelle === "scummvm" ? (t.gruppe.includes("Deutsch") ? "auch auf Deutsch" : "") : t.gruppe,
        t.art && t.art !== "software" ? ({ texts: "Text/Buch", movies: "Film", audio: "Ton", image: "Bilder", data: "Daten" }[t.art] || t.art) : "",
        t.downloads ? t.downloads.toLocaleString("de-DE") + "× geladen" : ""].filter(Boolean).join(" · ");
      if (!t.text) b.title = t.titel;
      b.onclick = () => { klang.wahl(); $$(".netz-kachel", liste).forEach(x => x.classList.remove("gewaehlt")); b.classList.add("gewaehlt"); auswahl = t; kLaden.disabled = false; };
      b.ondblclick = () => t.demo ? demoAusArchiv(t) : archivDateiWahl(t);
      liste.appendChild(b);
      // abgeschnittener Name: beim Zeigen/Auswaehlen ganz ueber dem Bild einblenden
      requestAnimationFrame(() => { const ti = $(".nk-titel", b); b.classList.toggle("lang", ti.scrollHeight > ti.clientHeight + 8); });
    });
    const da = $$(".netz-kachel", liste).length;
    anzahlFeld.textContent = erg.anzahl ? `${da < erg.anzahl ? da + " von " : ""}${erg.anzahl.toLocaleString("de-DE")} ${erg.anzahl === 1 ? "Treffer" : "Treffern"}`.replace(/^(\d[\d.]*) Treffern$/, "$1 Treffer") : "";
    if (da < erg.anzahl) {
      const m = el(`<button class="netz-kachel netz-mehr"><div class="nk-plus">+</div><div class="nk-titel">Mehr zeigen</div></button>`);
      m.onclick = () => { klang.klick(); seite++; suchen(true); };
      liste.appendChild(m);
    }
  }

  ein.addEventListener("keydown", e => { if (e.key === "Enter") { e.stopPropagation(); suchen(); } });
  $(".netz-suchen", d).onclick = () => suchen();
  reiter();
  zeigeQuelle();
  setTimeout(() => ein.focus(), 60);
  return f;
}

async function archivDateiWahl(t, spiel) {
  let info;
  try { info = await api("/api/archiv/dateien?id=" + encodeURIComponent(t.id)); }
  catch (e) { meldung(quelleName(t.id), e.message, true); return; }
  if (spiel) return archivSeiteZumSpiel(t, spiel, info);
  if (!info.dateien.length) { meldung(quelleName(t.id), "In diesem Eintrag gibt es keine Datei, die die Dave Box verwenden kann (ZIP, CD- oder Disketten-Abbild).", true); return; }
  const d = el(`<div><p style="margin-top:0">${info.dateien.length > 1 ? "Hier gibt es mehrere Dateien. Kreuze an, was du laden willst (auch mehrere)." : "Diese Datei wird geladen:"}</p>
    <div class="liste mehrfach"></div><div class="dl-summe"></div></div>`);
  const l = $(".liste", d), summe = $(".dl-summe", d);
  const hbWahl = new Set(info.handbuecher);   // Handbuecher: vorausgewaehlt, aber abwaehlbar
  const gewaehlt = new Set(info.vorauswahl ? info.dateien.filter(x => info.vorauswahl.includes(x.name)) : [info.dateien[0]]);
  const zeigeSumme = () => {
    const g = [...gewaehlt].reduce((n, x) => n + x.groesse, 0);
    const n = hbWahl.size;
    const hb = n ? ` · 📖 ${n === 1 ? "Handbuch" : n + " Handbücher"} ${n === 1 ? "lädt" : "laden"} mit` : "";
    summe.textContent = `${gewaehlt.size} ausgewählt · ${mb(g)}${hb}`;
    kLaden.disabled = !gewaehlt.size;
  };
  info.dateien.forEach(x => {
    const b = el(`<button><span class="haken"></span><img class="art"><span class="dname"></span><span class="dgroesse"></span></button>`);
    const s = x.name.toLowerCase();
    $("img", b).src = SYMBOLE[s.endsWith(".zip") || s.endsWith(".7z") || s.endsWith(".rar") || s.endsWith(".mya") ? "archiv" : (s.endsWith(".img") || s.endsWith(".ima")) && x.groesse < 3e6 ? "diskette" : "cd"];
    $(".dname", b).append(Object.assign(document.createElement("span"), { className: "kein-tr", textContent: x.anzeige || x.name })); $(".dgroesse", b).textContent = mb(x.groesse);
    if (DATEI_HINWEIS[x.hinweis]) {
      const h = document.createElement("span"); h.className = "dhinweis " + x.hinweis; h.textContent = DATEI_HINWEIS[x.hinweis];
      $(".dname", b).appendChild(h);
    }
    const malen = () => b.classList.toggle("gewaehlt", gewaehlt.has(x));
    malen();
    b.onclick = () => { klang.wahl(); gewaehlt.has(x) ? gewaehlt.delete(x) : gewaehlt.add(x); malen(); zeigeSumme(); };
    l.appendChild(b);
  });
  info.handbuecher.forEach(x => {
    const b = el(`<button class="handbuch"><span class="haken"></span><img class="art"><span class="dname"></span><span class="dgroesse"></span></button>`);
    $("img", b).src = SYMBOLE.datei;
    $(".dname", b).textContent = (/\.pdf$|manual|handbuch|anleitung/i.test(x.name) ? "📖 Handbuch: " : "🖼 Scans: ") + (x.anzeige || x.name); $(".dgroesse", b).textContent = mb(x.groesse);
    const malen = () => b.classList.toggle("gewaehlt", hbWahl.has(x));
    malen();
    b.onclick = () => { klang.wahl(); hbWahl.has(x) ? hbWahl.delete(x) : hbWahl.add(x); malen(); zeigeSumme(); };
    l.appendChild(b);
  });
  const f = fenster({ titel: info.titel, inhalt: d, breite: 880, modal: true, knoepfe: [
    { text: "⬇ Laden", haupt: true, id: "laden", aktion: () => { if (!gewaehlt.size) return false; archivLaden(t, info.dateien.filter(x => gewaehlt.has(x)), [...hbWahl]); } },
    { text: "Abbrechen" }] });
  const kLaden = $('[data-k="laden"]', f);
  zeigeSumme();
  f._liste = () => l;
}

/** Laedt im Hintergrund: sofort eine Kachel mit Vorschaubild im Menue, die nach dem
 *  Download zur Vorlage fuers Installieren wird (auch waehrend ein Spiel pausiert ist). */
async function archivLaden(t, dateien, handbuecher) {
  try {
    await api("/api/archiv/laden", { id: t.id, titel: t.titel, dateien: dateien.map(x => x.name),
                                     handbuecher: (handbuecher || []).map(x => x.name) });
  } catch (e) { meldung("Herunterladen", e.message, true); return; }
  ["archiv", "archivseite"].forEach(id => { const f = $(`.fenster[data-id=${id}]`); if (f) f._schliessen(); });
  if (zustand.filter !== "Alle") { zustand.filter = "Alle"; zeichneFilter(); }
  zustand.seite = 0;
  await statusHolen();
  zeichneRaster();
  meldung("Herunterladen", `„${t.titel}“ lädt jetzt im Hintergrund${handbuecher && handbuecher.length ? " (mit Handbuch)" : ""}. `
    + "Die Kachel ganz vorne im Menü zeigt den Fortschritt – ist sie fertig, einfach anklicken und installieren.");
}

/* ---------- Download-Seite eines vorhandenen Spiels: weitere Inhalte nachladen ---------- */
function archivSeiteZumSpiel(t, spiel, info) {
  const alle = [
    ...info.handbuecher.map(x => ({ ...x, gruppe: "lesen" })),
    ...(info.sonstige || []).map(x => ({ ...x, gruppe: "lesen" })),
    ...info.dateien.map(x => ({ ...x, gruppe: "spiel" })),
  ];
  const d = el(`<div><p style="margin-top:0">Alles, was es bei <b><span class="aid kein-tr"></span></b> zu „<span class="sname kein-tr"></span>“ gibt.
      Handbücher, Scans, Karten und Texte kommen zum Spiel unter <b>📖 Handbuch</b>.</p>
    <div class="liste mehrfach"></div><div class="dl-summe"></div></div>`);
  $(".aid", d).textContent = istMya(t.id) ? "myabandonware.com/game/" + t.id.slice(4) : istSv(t.id) ? "scummvm.org" : "archive.org/details/" + t.id;
  $(".sname", d).textContent = spiel.name;
  const l = $(".liste", d), summe = $(".dl-summe", d);
  const gewaehlt = new Set();
  const istGross = x => x.groesse > 150e6;
  const zeigeSumme = () => {
    const g = [...gewaehlt].reduce((n, x) => n + x.groesse, 0);
    summe.textContent = gewaehlt.size ? `${gewaehlt.size} ausgewählt · ${mb(g)}` : "Nichts ausgewählt";
    kDazu.disabled = !gewaehlt.size;
    kNeu.disabled = ![...gewaehlt].some(x => x.gruppe === "spiel");
  };
  const ueberschrift = text => l.appendChild(el(`<div class="hinweis-zeile" style="padding:8px 12px 2px;color:#6f6a5e;font-weight:700"></div>`)).textContent = text;
  let letzte = null;
  alle.forEach(x => {
    if (x.gruppe !== letzte) { ueberschrift(x.gruppe === "lesen" ? "Handbücher, Scans & Extras" : "Spieldateien"); letzte = x.gruppe; }
    const b = el(`<button><span class="haken"></span><img class="art"><span class="dname"></span><span class="dgroesse"></span></button>`);
    const s = x.name.toLowerCase();
    $("img", b).src = SYMBOLE[/\.(zip|7z|rar|mya)$/.test(s) ? "archiv" : /\.(img|ima)$/.test(s) && x.groesse < 3e6 ? "diskette" : /\.(iso|cue|bin|nrg|mdf)$/.test(s) ? "cd" : "datei"];
    $(".dname", b).append(Object.assign(document.createElement("span"), { className: "kein-tr", textContent: x.anzeige || x.name })); $(".dgroesse", b).textContent = mb(x.groesse);
    const hinweis = x.gruppe === "lesen" && istGross(x) ? "sehr groß – lädt lange" : DATEI_HINWEIS[x.hinweis];
    if (hinweis) { const h = document.createElement("span"); h.className = "dhinweis " + (x.hinweis || "neben"); h.textContent = hinweis; $(".dname", b).appendChild(h); }
    const malen = () => b.classList.toggle("gewaehlt", gewaehlt.has(x));
    b.onclick = () => { klang.wahl(); gewaehlt.has(x) ? gewaehlt.delete(x) : gewaehlt.add(x); malen(); zeigeSumme(); };
    malen();
    l.appendChild(b);
  });
  if (!alle.length) l.appendChild(el(`<div class="lan-leer">In diesem Eintrag gibt es keine weiteren Dateien.</div>`));
  const f = fenster({ titel: "Download-Seite – " + spiel.name, inhalt: d, breite: 920, id: "archivseite", knoepfe: [
    { text: "⬇ Zum Spiel dazulegen", haupt: true, id: "dazu", aktion: () => { if (!gewaehlt.size) return false; archivDazuLaden(t, spiel, [...gewaehlt]); } },
    { text: "Als neues Spiel laden", id: "neu", aktion: () => {
        const sp = [...gewaehlt].filter(x => x.gruppe === "spiel"); if (!sp.length) return false;
        archivLaden(t, sp, info.handbuecher); } },
    { text: "Schließen" }] });
  const kDazu = $('[data-k="dazu"]', f), kNeu = $('[data-k="neu"]', f);
  zeigeSumme();
  return f;
}

async function archivDazuLaden(t, spiel, dateien) {
  const d = el(`<div class="assistent"><div class="gross-text">Lade Extras zu „<b class="kein-tr"></b>“ …</div>
    <div class="balken"><div></div></div><div class="balken-text">Verbinde …</div></div>`);
  $("b", d).textContent = spiel.name;
  const f = fenster({ titel: "Herunterladen", inhalt: d, breite: 820, id: "assistent", modal: true, knoepfe: [] });
  let r;
  try {
    const a = await api("/api/archiv/dazu", { spiel: spiel.id, id: t.id, dateien: dateien.map(x => x.name) });
    r = await aufgabeAbwarten(a, $(".balken div", d), $(".balken-text", d));
  } catch (e) { f._schliessen(); meldung("Herunterladen", e.message, true); return; }
  f._schliessen();
  await ladeSpiele();
  const neu = zustand.spiele.find(x => x.id === spiel.id) || spiel;
  if (r.neu && r.neu.length) {
    klang.erfolg();
    meldung("Dazugelegt", `Neu unter 📖 Handbuch: ${r.neu.map(n => n.replace(/\/$/, "")).join(", ")}.`);
    handbuchZeigen(neu, r.neu[0]);
  } else {
    meldung("Dazugelegt", "Geladen – aber darin war nichts Neues zum Lesen oder Anschauen (oder es war schon da).");
  }
}
