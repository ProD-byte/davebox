/* ================================================================ Ersteinrichtung
   Fuer das fertige SD-Image: Beim ersten Start fuehrt die Dave Box selbst durch die Einrichtung –
   Bildschirm (zuerst, damit man ueberhaupt etwas lesen kann: vier grosse Pfeile, einer zeigt fuer
   jeden nach oben) -> Sprache -> Netz (WLAN mit Land, Kennwort per Bildschirmtastatur, oder LAN-Kabel)
   -> Herunterladen -> fertig. Erscheint nur, solange der Server "offen" meldet (ersteinrichtung.py).
   Alles laeuft im normalen Fenster: Gamepad (Steuerkreuz waehlen, A weiter, B zurueck),
   Touch, Maus und Tastatur gehen ohne Zusatzarbeit. Kennwoerter gehen nur an /api/wlan. */
"use strict";

SYMBOLE.erst = sprite([
  "................", ".......yy.......", "......yooy......", ".....yoooy......", "....yooooy......",
  "...kkkkkkkkkk...", "...kwwwwwwwwk...", "...kwbbbbbbwk...", "...kwbwwwwbwk...", "...kwbbbbbbwk...",
  "...kwwwwwwwwk...", "...kkkkkkkkkk...", ".....kgggk......", "....kkkkkkk.....", "................", "................"]);

const ersteinrichtung = (() => {
  const SCHRITTE = ["Bildschirm", "Sprache", "Name", "Netz", "Herunterladen", "Fertig"];
  const MERKER = "davebox-erst-schritt";
  let f = null, inhalt = null, st = null, schritt = 0, uhr = null, liste = null, pfeileGezeigt = false;

  /* ---------- Rahmen ---------- */

  async function pruefen() {
    try { st = await api("/api/ersteinrichtung"); } catch (e) { return; }
    if (st.offen) starten();
    else localStorage.removeItem(MERKER);
  }

  function starten() {
    if (f) return;
    document.body.classList.add("erst-modus");
    schritt = Math.min(5, Math.max(+(localStorage.getItem(MERKER) || 0), st.schritt || 0));
    const d = el(`<div class="erst"><div class="erst-punkte"></div><div class="erst-inhalt"></div></div>`);
    SCHRITTE.forEach((s, i) => d.firstChild.appendChild(el(`<span><i>${i + 1}</i>${s}</span>`)));
    inhalt = $(".erst-inhalt", d);
    f = fenster({ titel: "Willkommen bei der Dave Box", inhalt: d, breite: 1060, modal: true, id: "ersteinrichtung",
                  knoepfe: [{ text: "…" }] });
    f.classList.add("erst-fenster");
    // B / Esc / Schliessen-Knopf: einen Schritt zurueck statt das Fenster zu schliessen
    f._wirklichZu = f._schliessen;
    f._schliessen = () => { if (schritt > 0 && schritt < 5) { klang.zu(); zeigen(schritt - 1); } };
    f._liste = () => liste || el("<div></div>");
    zeigen(schritt);
  }

  function knoepfe(defs) {
    const reihe = $(".knopfreihe", f);
    reihe.innerHTML = "";
    defs.forEach(k => {
      const b = document.createElement("button");
      b.className = "knopf" + (k.haupt ? " haupt" : "");
      b.textContent = k.text;
      if (k.id) b.dataset.k = k.id;
      b.disabled = !!k.aus;
      b.onclick = () => { klang.klick(); k.aktion(); };
      reihe.appendChild(b);
    });
  }
  const knopf = id => $(`.knopfreihe [data-k="${id}"]`, f);
  // Hauptknopf (Gamepad A / Enter) umsetzen
  function haupt(id) {
    $$(".knopfreihe .knopf", f).forEach(k => k.classList.remove("haupt", "haupt-fokus"));
    const k = knopf(id); if (k) k.classList.add("haupt");
  }

  function zeigen(n) {
    clearInterval(uhr); uhr = null; liste = null;
    schritt = n;
    if (n > 0) pfeileGezeigt = true;          // Pfeile nur beim allerersten Bildschirm-Schritt von selbst
    localStorage.setItem(MERKER, n);
    api("/api/ersteinrichtung", { aktion: "schritt", schritt: n }).catch(() => {});
    $$(".erst-punkte span", f).forEach((s, i) => { s.classList.toggle("jetzt", i === n); s.classList.toggle("erledigt", i < n); });
    inhalt.innerHTML = "";
    [schrittBildschirm, schrittSprache, schrittName, schrittNetz, schrittLaden, schrittFertig][n]();
    mittig();
  }

  // Fenster nach jedem Schritt neu mittig setzen (die Schritte sind unterschiedlich hoch)
  function mittig() {
    if (!f) return;
    f.style.left = Math.round((1280 - f.offsetWidth) / 2) + "px";
    f.style.top = Math.round(Math.max(4, (720 - f.offsetHeight) / 2)) + "px";
  }

  // Liste mit Auswahl: Antippen/Steuerkreuz waehlt, Doppeltipp oder A bestaetigt
  function auswahlListe(ziel, eintraege, gewaehlt, beiWahl, beiDoppel) {
    ziel.innerHTML = "";
    eintraege.forEach((e, i) => {
      const b = e.knopf;
      b.classList.toggle("gewaehlt", i === gewaehlt);
      b.onclick = () => { klang.wahl(); $$(":scope > button", ziel).forEach(x => x.classList.remove("gewaehlt")); b.classList.add("gewaehlt"); beiWahl(e, i); };
      if (beiDoppel) b.ondblclick = () => beiDoppel(e, i);
      ziel.appendChild(b);
    });
  }

  /* ---------- 2. Sprache ---------- */

  function schrittSprache() {
    const jetzt = (zustand.einstellungen || {}).sprache || I18N.lang || "de";
    inhalt.appendChild(el(`<div class="erst-kopf"><img class="sym" src="${SYMBOLE.erst}"><div>
      <h2>Welche Sprache möchtest du?</h2><p>Noch ein paar Fragen, dann kann es losgehen.</p>
      <p class="kein-tr erst-zweit">Hello! Which language would you like?</p></div></div>`));
    const w = el(`<div class="roehre-wahl erst-sprachen" style="grid-template-columns: repeat(2, 1fr)"></div>`);
    inhalt.appendChild(w);
    inhalt.appendChild(el(`<p class="erst-tipp">Bedienen geht mit Touch, Maus, Tastatur oder Gamepad
      (Steuerkreuz wählen, A weiter, B zurück).</p>`));
    let wahl = SPRACHEN.findIndex(s => s[0] === jetzt); if (wahl < 0) wahl = 0;
    const eintraege = SPRACHEN.map(([k, name, text]) => {
      const b = el(`<button class="roehre-karte kein-tr"><b></b><small></small></button>`);
      $("b", b).textContent = name; $("small", b).textContent = text;
      return { k, knopf: b };
    });
    const weiter = async () => {
      const k = SPRACHEN[wahl][0];
      if (k !== I18N.lang) {
        try { zustand.einstellungen = await api("/api/einstellungen", { sprache: k }); }
        catch (e) { meldung("Sprache", e.message, true); return; }
        localStorage.setItem(MERKER, 2);
        await api("/api/ersteinrichtung", { aktion: "schritt", schritt: 2 }).catch(() => {});
        i18nWechseln(k);          // laedt neu und macht mit dem Netz weiter
        return;
      }
      zeigen(2);
    };
    auswahlListe(w, eintraege, wahl, (e, i) => { wahl = i; }, weiter);
    liste = w;
    knoepfe([{ text: "Zurück", aktion: () => zeigen(0) }, { text: "Weiter", haupt: true, aktion: weiter }]);
  }

  /* ---------- 3. Name ---------- */
  // Wie auf dem Miyoo: man meldet sich mit seinem Namen an. So begruesst einen die Box, und so
  // sehen einen die Freunde im Netz (LAN-Party, Nachrichten).
  function schrittName() {
    inhalt.appendChild(el(`<div class="erst-kopf"><img class="sym" src="${SYMBOLE.erst}"><div>
      <h2>Wie heißt du?</h2><p>So begrüßt dich die Dave Box – und so sehen dich deine Freunde im Netz.</p></div></div>`));
    const d = el(`<div class="formular erst-name"><input class="eingabe" maxlength="24" autocomplete="off" spellcheck="false"
      placeholder="Dein Name"></div>`);
    inhalt.appendChild(d);
    const ein = $("input", d);
    ein.value = (zustand.einstellungen || {}).name || "";
    const weiter = async () => {
      const name = ein.value.trim();
      if (!name) { klang.fehler(); meldung("Dein Name", "Bitte gib einen Namen ein – ein Spitzname reicht.", true); ein.focus(); return; }
      try { zustand.einstellungen = await api("/api/einstellungen", { name }); }
      catch (e) { meldung("Dein Name", e.message, true); return; }
      zeigen(3);
    };
    ein.addEventListener("keydown", e => { if (e.key === "Enter") { e.stopPropagation(); weiter(); } });
    knoepfe([{ text: "Zurück", aktion: () => zeigen(1) }, { text: "Weiter", haupt: true, aktion: weiter }]);
    setTimeout(() => ein.focus(), 60);
  }

  /* ---------- 4. Netz ---------- */

  function schrittNetz() {
    const d = el(`<div class="erst-netz">
      <div class="erst-kopf"><img class="sym erst-wlanbild"><div><h2>Ins Internet</h2>
        <p class="erst-status"></p></div>
        <button class="knopf erst-land">WLAN-Land: <span class="erst-land-name"></span></button></div>
      <div class="liste funk-liste erst-liste"><div class="leer">Suche Netze …</div></div>
      <p class="erst-tipp">Lieber mit Kabel? Steck einfach ein LAN-Kabel ein – die Dave Box merkt das von selbst.</p>
    </div>`);
    inhalt.appendChild(d);
    const lst = $(".erst-liste", d), statusText = $(".erst-status", d), bild = $(".erst-wlanbild", d);
    liste = lst;
    let daten = { an: false, netze: [] }, auswahl = null, beschaeftigt = false, fehler = "";

    const landName = () => { const l = (st.laender || []).find(x => x[0] === st.land); return l ? l[1] : st.land; };
    $(".erst-land-name", d).textContent = landName();
    const landKnopf = () => landWaehlen(() => { $(".erst-land-name", d).textContent = landName(); laden(true); });
    $(".erst-land", d).onclick = () => { klang.klick(); landKnopf(); };

    knoepfe([
      { text: "Verbinden", id: "verbinden", aktion: () => { if (auswahl) verbinden(auswahl); } },
      { text: "Neu suchen", id: "suchen", aktion: () => laden(true) },
      { text: "Verborgenes Netz …", id: "verborgen", aktion: verborgenesNetz },
      { text: "WLAN-Land …", id: "land", aktion: landKnopf },            // auch per Gamepad erreichbar
      { text: "Zurück", id: "zurueck", aktion: () => zeigen(2) },
      { text: "Weiter", id: "weiter", aktion: () => weiterOhneNetz() },
    ]);
    if (st.attrappe) {           // am PC: LAN-Kabel spielen
      const b = el(`<button class="knopf klein erst-attrappe">PC-Test: LAN-Kabel ein/aus</button>`);
      b.onclick = async () => { st = await api("/api/ersteinrichtung", { aktion: "lan_attrappe" }); malen(); };
      $(".erst-tipp", d).appendChild(b);
    }

    function verbunden() { return st.netz && st.netz.verbunden; }

    function malen() {
      const n = st.netz || {}, w = n.wlan || {};
      const v = daten.netze.find(x => x.verbunden);
      bild.src = wlanBild(v ? signalStufe(v.signal) : 0, !daten.an);
      statusText.className = "erst-status";
      if (beschaeftigt) statusText.textContent = beschaeftigt;
      else if (fehler) { statusText.textContent = fehler; statusText.classList.add("fehler"); }
      else if (n.lan) { statusText.textContent = "Mit LAN-Kabel verbunden. Du kannst weiter."; statusText.classList.add("gut"); }
      else if (w.ssid) {
        statusText.innerHTML = `Verbunden mit „<b class="kein-tr"></b>“. Du kannst weiter.`;
        $("b", statusText).textContent = w.ssid; statusText.classList.add("gut");
      }
      else if (w.da === false) statusText.textContent = "Diese Box hat kein WLAN – bitte ein LAN-Kabel einstecken.";
      else statusText.textContent = "Wähle dein WLAN und tippe auf „Verbinden“.";

      lst.innerHTML = "";
      if (!daten.an && w.da === false) lst.innerHTML = '<div class="leer">Kein WLAN vorhanden.</div>';
      else if (!daten.netze.length) lst.innerHTML = `<div class="leer">${daten.gesucht ? "Keine Netze gefunden. Ist der Router an? „Neu suchen“ probiert es noch einmal." : "Suche Netze …"}</div>`;
      const eintraege = daten.netze.map(x => {
        const b = el(`<button><img class="art"><span class="dname kein-tr"></span><span class="funk-info"></span></button>`);
        $("img", b).src = wlanBild(signalStufe(x.signal), false);
        $(".dname", b).textContent = x.ssid;
        funkInfo($(".funk-info", b), x.verbunden ? ["Verbunden", "gruen"] : x.bekannt ? ["Gespeichert", ""] : null, x.gesichert ? "🔒" : "offen");
        return { netz: x, knopf: b };
      });
      if (eintraege.length) {
        const i = auswahl ? eintraege.findIndex(e => e.netz.ssid === auswahl.ssid) : -1;
        auswahl = i >= 0 ? eintraege[i].netz : null;
        auswahlListe(lst, eintraege, i, e => { auswahl = e.netz; knoepfeSetzen(); }, e => { auswahl = e.netz; if (!e.netz.verbunden) verbinden(e.netz); });
      }
      knoepfeSetzen();
    }

    function knoepfeSetzen() {
      const an = daten.an && !beschaeftigt;
      knopf("verbinden").disabled = !an || !auswahl || auswahl.verbunden;
      knopf("suchen").disabled = !!beschaeftigt;
      knopf("verborgen").disabled = !an;
      knopf("weiter").textContent = verbunden() ? "Weiter" : "Ohne Internet weiter";
      haupt(verbunden() ? "weiter" : "verbinden");
    }

    async function laden(neu) {
      if (neu) { daten.gesucht = false; beschaeftigt = "Suche Netze …"; malen(); }
      try {
        let w = await api("/api/wlan" + (neu ? "?neu=1" : ""));
        if (!w.an) {                              // WLAN aus oder gesperrt? Fuer die Einrichtung einschalten
          await api("/api/ersteinrichtung", { aktion: "netz_an" }).catch(() => {});
          await api("/api/wlan", { aktion: "schalten", an: true }).catch(() => {});
          w = await api("/api/wlan?neu=1");
        }
        daten = Object.assign(w, { gesucht: true });
      } catch (e) { fehler = e.message; }
      beschaeftigt = false;
      malen();
    }

    async function auffrischen() {
      if (!f || schritt !== 3 || beschaeftigt) return;
      const vorher = JSON.stringify(st.netz);
      try { st = await api("/api/ersteinrichtung"); } catch (e) { return; }
      if (JSON.stringify(st.netz) === vorher) return;      // nichts neu zeichnen, sonst springt die Liste
      if (st.netz.verbunden) laden(false); else malen();   // z. B. LAN-Kabel eingesteckt
    }

    function verbinden(n) {
      fehler = "";
      if (n.gesichert && !n.bekannt) { kennwortFenster(n.ssid, kw => wirklichVerbinden(n.ssid, kw)); return; }
      wirklichVerbinden(n.ssid, null);
    }

    async function wirklichVerbinden(ssid, kennwort, verborgen) {
      fehler = "";
      beschaeftigt = `Verbinde mit „${ssid}“ … (das dauert bis zu einer Minute)`;
      malen();
      try {
        await api("/api/wlan", { aktion: "verbinden", ssid, kennwort, verborgen: !!verborgen });
        klang.wahl();
      } catch (e) {
        klang.fehler();
        fehler = e.message;
        beschaeftigt = false;
        await laden(false);
        if (/Kennwort/.test(e.message)) kennwortFenster(ssid, kw => wirklichVerbinden(ssid, kw, verborgen));
        return;
      }
      beschaeftigt = false;
      await laden(false);
      await auffrischen();
      statusHolen();
    }

    function verborgenesNetz() {
      const d2 = el(`<div class="formular">
        <label>Netzwerkname (SSID)<input class="eingabe" autocomplete="off" spellcheck="false"></label>
        <label>Kennwort (leer lassen, wenn offen)<input class="eingabe" type="password" autocomplete="off"></label></div>`);
      const [name, kw] = $$("input", d2);
      fenster({ titel: "Verborgenes Netz", inhalt: d2, breite: 700, modal: true, knoepfe: [
        { text: "Verbinden", haupt: true, aktion: () => { if (!name.value.trim()) return false; wirklichVerbinden(name.value.trim(), kw.value || null, true); } },
        { text: "Abbrechen" }] });
      setTimeout(() => name.focus(), 60);
    }

    function weiterOhneNetz() {
      if (verbunden()) { zeigen(4); return; }
      frage("Ohne Internet", "Die Spiele auf der Box laufen auch ohne Internet. Spiele aus dem Internet, Cover und Updates gehen dann aber nicht. Das WLAN kannst du später unter Einstellungen → WLAN einrichten.",
        "Ohne Internet weiter", () => { zeigen(4); });
    }

    malen();
    laden(true);
    uhr = setInterval(auffrischen, 2000);
  }

  function landWaehlen(danach) {
    const d = el(`<div><p style="margin-top:0">In welchem Land steht die Dave Box? Davon hängt ab, welche WLAN-Kanäle sie benutzen darf.</p>
      <div class="liste erst-laender"></div></div>`);
    const l = $(".liste", d);
    let wahl = Math.max(0, st.laender.findIndex(x => x[0] === st.land));
    const eintraege = st.laender.map(([k, name]) => {
      const b = el(`<button><span class="dname"></span><span class="dgroesse kein-tr"></span></button>`);
      $(".dname", b).textContent = name; $(".dgroesse", b).textContent = k;
      return { k, knopf: b };
    });
    const uebernehmen = async () => {
      try { st = await api("/api/ersteinrichtung", { aktion: "land", land: st.laender[wahl][0] }); }
      catch (e) { meldung("WLAN-Land", e.message, true); return; }
      w._schliessen(); danach();
    };
    auswahlListe(l, eintraege, wahl, (e, i) => { wahl = i; }, uebernehmen);
    const w = fenster({ titel: "WLAN-Land", inhalt: d, breite: 640, modal: true, knoepfe: [
      { text: "Übernehmen", haupt: true, aktion: () => { uebernehmen(); return false; } }, { text: "Abbrechen" }] });
    w._liste = () => l;
    setTimeout(() => { const g = $(".gewaehlt", l); if (g) g.scrollIntoView({ block: "center" }); }, 50);
  }

  /* ---------- 4. Herunterladen ---------- */

  function schrittLaden() {
    const d = el(`<div><div class="erst-kopf"><img class="sym" src="${SYMBOLE.erst}"><div><h2>Herunterladen</h2>
      <p class="erst-laden-status">Die Dave Box holt sich jetzt das Neueste aus dem Internet.</p></div></div>
      <div class="erst-teile"></div>
      <p class="erst-tipp">Du kannst schon weitermachen – das Laden läuft im Hintergrund weiter.</p></div>`);
    inhalt.appendChild(d);
    const box = $(".erst-teile", d), statusText = $(".erst-laden-status", d);
    knoepfe([
      { text: "Nochmal versuchen", id: "nochmal", aktion: nochmal },
      { text: "Zurück", id: "zurueck", aktion: () => zeigen(3) },
      { text: "Weiter", id: "weiter", haupt: true, aktion: () => zeigen(5) },
    ]);
    knopf("nochmal").classList.add("versteckt");
    let zeilen = {};

    // z. B. Netz war kurz weg: alles noch einmal (schon Geladenes wird uebersprungen)
    async function nochmal() {
      try { st = await api("/api/ersteinrichtung", { aktion: "laden" }); } catch (e) { meldung("Herunterladen", e.message, true); return; }
      box.innerHTML = ""; zeilen = {};
      malen();
      clearInterval(uhr); uhr = setInterval(auffrischen, 700);
    }

    function malen() {
      const l = st.laden || { teile: [] };
      knopf("nochmal").classList.add("versteckt");
      if (!st.netz.verbunden && !l.gestartet) {
        statusText.textContent = "Ohne Internet geht das nicht – das holt die Box später nach (Einstellungen → Updates).";
        statusText.className = "erst-laden-status fehler";
        return;
      }
      if (st.geladen && !l.gestartet) {
        statusText.textContent = "Alles geladen.";
        statusText.className = "erst-laden-status gut";
        return;
      }
      l.teile.forEach(t => {
        let z = zeilen[t.id];
        if (!z) {
          z = zeilen[t.id] = el(`<div class="erst-teil"><div class="erst-teil-kopf"><b></b><span class="erst-prozent"></span></div>
            <div class="erst-balken"><div></div></div><small></small></div>`);
          $("b", z).textContent = t.name;
          box.appendChild(z);
        }
        z.classList.toggle("laeuft", t.laeuft);
        z.classList.toggle("fertig", t.fertig && !t.fehler);
        z.classList.toggle("fehler", !!t.fehler);
        $(".erst-prozent", z).textContent = t.fehler ? "✗" : t.fertig ? "✓" : t.prozent + " %";
        $(".erst-balken div", z).style.width = (t.fehler ? 100 : t.prozent) + "%";
        $("small", z).textContent = t.fehler || t.text;
      });
      const fertig = l.fertig, fehler = l.teile.filter(t => t.fehler).length;
      statusText.textContent = !fertig ? "Die Dave Box holt sich jetzt das Neueste aus dem Internet." :
        fehler ? "Fertig – nicht alles hat geklappt. Das lässt sich später nachholen." : "Alles geladen.";
      statusText.className = "erst-laden-status" + (fertig ? (fehler ? " fehler" : " gut") : "");
      knopf("nochmal").classList.toggle("versteckt", !(fertig && fehler));
      if (fertig) haupt(fehler && st.netz.verbunden ? "nochmal" : "weiter");
      mittig();
    }

    async function auffrischen() {
      if (!f || schritt !== 4) return;
      try { st = await api("/api/ersteinrichtung"); } catch (e) { return; }   // Server startet nach Update kurz neu
      malen();
      if (st.laden.fertig) { clearInterval(uhr); uhr = null; }
    }

    (async () => {
      if (st.netz.verbunden && !st.geladen && !st.laden.gestartet) {
        try { st = await api("/api/ersteinrichtung", { aktion: "laden" }); } catch (e) { meldung("Herunterladen", e.message, true); }
      }
      malen();
      if (st.laden.gestartet && !st.laden.fertig) uhr = setInterval(auffrischen, 700);
    })();
  }

  /* ---------- 1. Bildschirm (zuerst!) ----------
     Steht der Bildschirm verdreht, kann man noch nichts lesen. Darum zuerst ein Vollbild mit vier
     grossen Pfeilen an den Raendern, jeder mit einem Text, der fuer genau den lesbar ist, fuer den
     dieser Pfeil nach oben zeigt. Wer auf "seinen" Pfeil tippt (oder ihn mit Steuerkreuz/Pfeiltasten
     waehlt und A/Enter drueckt), sagt damit, wo fuer ihn oben ist – die Box dreht Bild und Touch passend.
     Touch funktioniert dabei immer: die Touch-Matrix passt zur aktuellen Drehung (davebox_anzeige.py). */

  // Seite im Bild -> Seite am Panel je Drehung (wie RAND_PANEL in davebox_anzeige.py, wlr-randr-Transform)
  const PANEL = {
    0: { oben: "oben", rechts: "rechts", unten: "unten", links: "links" },
    90: { oben: "links", links: "unten", unten: "rechts", rechts: "oben" },
    180: { oben: "unten", unten: "oben", links: "rechts", rechts: "links" },
    270: { oben: "rechts", rechts: "unten", unten: "links", links: "oben" },
  };
  // Drehung, bei der die gewaehlte Bildseite (in der jetzigen Drehung) kuenftig oben ist
  function drehungFuer(seite, jetzt) {
    const panel = (PANEL[jetzt] || PANEL[0])[seite];
    return +Object.keys(PANEL).find(g => PANEL[g].oben === panel);
  }

  function pfeileZeigen(jetzt, gewaehlt) {
    if ($(".erst-pfeile")) return;
    pfeileGezeigt = true;
    if (document.activeElement) document.activeElement.blur();   // sonst loest Enter den Knopf dahinter aus
    const SEITEN = [["oben", 0], ["rechts", 90], ["unten", 180], ["links", -90]];
    const o = el(`<div class="erst-pfeile"></div>`), en = I18N.lang === "en";
    SEITEN.forEach(([s, w]) => {
      const b = el(`<button class="erst-pfeil ${s}" data-s="${s}"><span style="transform: rotate(${w}deg)">▲</span></button>`);
      const t = el(`<div class="erst-pfeil-text ${s}" style="transform: translate(-50%, -50%) rotate(${w}deg)">
        <b>Tippe auf den Pfeil, der nach oben zeigt.</b>
        ${en ? "" : '<span class="kein-tr">Tap the arrow that points up.</span>'}
        <small>Tastatur oder Gamepad: Pfeil wählen, dann Enter oder A.</small>
        <small>Bluetooth-Gamepad: in den Kopplungsmodus schalten – die Box koppelt es von selbst.</small></div>`);
      b.onclick = () => waehlen(s);
      o.appendChild(b); o.appendChild(t);
    });
    document.body.appendChild(o);
    let fokus = "oben";
    const markieren = () => $$(".erst-pfeil", o).forEach(b => b.classList.toggle("fokus", b.dataset.s === fokus));
    markieren();
    const zu = () => { window.tastenFang = null; o.remove(); };
    function waehlen(s) {
      klang.wahl(); zu();
      gewaehlt(drehungFuer(s, jetzt));
    }
    // Steuerkreuz/Pfeiltasten waehlen den Pfeil in dieser Richtung (am Bildschirm), A/Enter nimmt ihn
    window.tastenFang = (art, dx, dy) => {
      if (art === "bewege") { fokus = dy < 0 ? "oben" : dy > 0 ? "unten" : dx < 0 ? "links" : "rechts"; klang.wahl(); markieren(); }
      else if (art === "ok") waehlen(fokus);
      else if (art === "zurueck") { klang.zu(); zu(); }
      return true;
    };
  }

  function schrittBildschirm() {
    const d = el(`<div><div class="erst-kopf"><img class="sym" src="${SYMBOLE.erst}"><div>
      <h2>Hallo! Steht das Bild richtig herum?</h2>
      ${I18N.lang === "en" ? "" : '<p class="kein-tr erst-zweit">Hello! Is the picture the right way up?</p>'}
      <p class="erst-bild-text">Wenn nicht, wähle die passende Drehung – oder „Pfeile zeigen“.</p></div></div>
      <div class="anzeige-drehungen erst-drehungen"><div class="anzeige-leer">Suche Bildschirme …</div></div>
      <p class="erst-tipp erst-touch"></p></div>`);
    inhalt.appendChild(d);
    const box = $(".erst-drehungen", d), tipp = $(".erst-touch", d);
    let a = null, beschaeftigt = false;
    knoepfe([
      { text: "Pfeile zeigen", id: "pfeile", aus: true, aktion: pfeile },
      { text: "Touch kalibrieren", id: "kal", aus: true, aktion: () => touchKalibrieren(m => senden({ aktion: "kalibrieren", matrix: m })) },
      { text: "Ja, weiter", id: "weiter", haupt: true, aktion: () => zeigen(1) },
    ]);
    knopf("kal").classList.add("versteckt");

    async function senden(daten) {
      if (beschaeftigt) return;
      beschaeftigt = true;
      try { a = await api("/api/anzeige", daten); malen(); } catch (e) { meldung("Bildschirm", e.message, true); }
      beschaeftigt = false;
    }

    function pfeile() {
      if (!a || !a.da) return;
      pfeileZeigen(a.zustand.drehung, async grad => {
        if (grad !== a.zustand.drehung) await senden({ aktion: "drehen", grad });
        haupt("weiter");
      });
    }

    function malen() {
      if (!a || !a.da) {
        box.innerHTML = '<div class="anzeige-leer">Die Drehung lässt sich hier nicht einstellen – einfach weiter.</div>';
        liste = null; return;
      }
      knopf("pfeile").disabled = false;
      const jetzt = DREHUNGEN.findIndex(([g]) => g === a.zustand.drehung);
      const eintraege = DREHUNGEN.map(([grad, text]) => {
        const b = el(`<button class="anzeige-drehung"><span class="anzeige-mini"><i>D</i></span><b></b></button>`);
        $(".anzeige-mini", b).style.transform = `rotate(${grad}deg)`;
        $("b", b).textContent = text;
        return { grad, knopf: b };
      });
      auswahlListe(box, eintraege, jetzt, e => { if (a.zustand.drehung !== e.grad) senden({ aktion: "drehen", grad: e.grad }); });
      liste = box;
      const touch = (a.touch || []).length > 0;
      knopf("kal").classList.toggle("versteckt", !touch);
      knopf("kal").disabled = !touch;
      tipp.textContent = a.neustart_noetig ? "Die Drehung wirkt nach dem nächsten Neustart." :
        touch ? "Der Touch dreht sich mit. Trifft der Finger trotzdem nicht genau? Dann „Touch kalibrieren“." : "";
      mittig();
    }

    api("/api/anzeige").then(x => {
      a = x; malen();
      if (a && a.da && !pfeileGezeigt) pfeile();     // beim ersten Mal sofort die Pfeile
    }).catch(() => malen());
  }

  /* ---------- 5. Fertig ---------- */

  function schrittFertig() {
    inhalt.appendChild(el(`<div class="erst-kopf"><img class="sym" src="${SYMBOLE.erst}"><div>
      <h2>Fertig – viel Spaß!</h2>
      <p>Die Dave Box ist eingerichtet. Ein paar Tipps für den Anfang:</p></div></div>`));
    inhalt.appendChild(el(`<ul class="erst-tipps">
      <li><b>Spiele hinzufügen:</b> Dave-Menü → „Spiele aus dem Internet“ oder einen USB-Stick mit Spielen einstecken.</li>
      <li><b>Demoszene:</b> Im Dave-Menü unter „Demoszene“ kannst du dir Klassiker selbst holen.</li>
      <li><b>Notausgang:</b> F12 zwei Sekunden halten (Gamepad: Select + Start) beendet jedes Spiel.</li>
      <li><b>Einstellungen:</b> WLAN, Bluetooth-Gamepads, Lautstärke und Bildschirm findest du im Dave-Menü.</li></ul>`));
    knoepfe([
      { text: "Zurück", id: "zurueck", aktion: () => zeigen(4) },
      { text: "Los geht's!", id: "los", haupt: true, aktion: abschliessen },
    ]);
  }

  async function abschliessen() {
    try { st = await api("/api/ersteinrichtung", { aktion: "fertig" }); }
    catch (e) { meldung("Ersteinrichtung", e.message, true); return; }
    localStorage.removeItem(MERKER);
    clearInterval(uhr);
    const zu = f._wirklichZu; f = null;
    zu();
    document.body.classList.remove("erst-modus");
    if (typeof konfetti === "function") konfetti();
  }

  /** Aus den Einstellungen: Assistenten noch einmal zeigen. */
  async function wiederholen() {
    try { st = await api("/api/ersteinrichtung", { aktion: "wiederholen" }); } catch (e) { meldung("Ersteinrichtung", e.message, true); return; }
    localStorage.setItem(MERKER, 0);
    st.schritt = 0;
    pfeileGezeigt = false;
    starten();
  }

  return { pruefen, wiederholen, offen: () => !!f };
})();

// nach dem Startbildschirm pruefen (app.js blendet ihn nach knapp 2 s aus)
setTimeout(() => ersteinrichtung.pruefen(), 1700);
