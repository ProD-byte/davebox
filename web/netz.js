/* ================================================================ WLAN & Bluetooth
   Fenster wie bei Windows: an/aus, Netze/Geraete suchen, verbinden, trennen, vergessen.
   Kennwoerter gehen nur an den Server (NetworkManager) und werden nirgends gespeichert. */

/* ---------- Symbole ---------- */

function wlanBild(stufe, aus) {
  // 4 Balken; stufe 0..4 = wie viele davon "voll" sind
  const c = document.createElement("canvas"); c.width = 16; c.height = 16;
  const x = c.getContext("2d");
  [[1, 4], [5, 7], [9, 10], [13, 13]].forEach(([sp, h], i) => {
    x.fillStyle = !aus && i < stufe ? FARBEN.b : FARBEN.g;
    x.fillRect(sp, 15 - h, 2, h);
  });
  if (aus) {
    x.fillStyle = FARBEN.r;
    for (let i = 0; i < 7; i++) { x.fillRect(1 + i, 1 + i, 2, 1); x.fillRect(7 - i, 1 + i, 2, 1); }
  }
  return c.toDataURL();
}

const BT_ZEILEN = (() => {
  const w = { 3: [7, 8], 4: [7, 9], 5: [5, 7, 10], 6: [6, 7, 9], 7: [7, 8], 8: [6, 7, 9], 9: [5, 7, 10], 10: [7, 9], 11: [7, 8] };
  const rand = { 1: [5, 10], 2: [4, 11], 12: [4, 11], 13: [5, 10] };
  const z = [];
  for (let y = 0; y < 16; y++) {
    let r = "";
    for (let i = 0; i < 16; i++) {
      if (rand[y]) r += i === rand[y][0] || i === rand[y][1] ? "k" : (i > rand[y][0] && i < rand[y][1] ? (y === 1 || y === 13 ? "k" : "b") : ".");
      else if (y >= 3 && y <= 11) r += i === 3 || i === 12 ? "k" : (i > 3 && i < 12 ? ((w[y] || []).includes(i) ? "w" : "b") : ".");
      else r += ".";
    }
    z.push(r);
  }
  return z;
})();
SYMBOLE.bt = sprite(BT_ZEILEN);
SYMBOLE.bt_aus = sprite(BT_ZEILEN.map(r => r.replace(/b/g, "g")));
SYMBOLE.wlan = wlanBild(4, false);
SYMBOLE.tastatur = sprite([
  "................", "................", "................", "................",
  ".kkkkkkkkkkkkkk.", ".kddddddddddddk.", ".kdwdwdwdwdwddk.", ".kddddddddddddk.",
  ".kdwdwdwdwdwddk.", ".kddddddddddddk.", ".kddwwwwwwwwddk.", ".kddddddddddddk.",
  ".kkkkkkkkkkkkkk.", "................", "................", "................"]);
const BT_ART_SYMBOL = { gamepad: "spiele", kopfhoerer: "ton", lautsprecher: "ton", tastatur: "tastatur", maus: "programm" };
const BT_ART_TEXT = { gamepad: "Gamepad", kopfhoerer: "Kopfhörer", lautsprecher: "Lautsprecher", tastatur: "Tastatur", maus: "Maus", telefon: "Telefon", computer: "Computer" };

function signalStufe(s) { return s >= 75 ? 4 : s >= 50 ? 3 : s >= 30 ? 2 : s > 0 ? 1 : 0; }

/* ---------- Leiste ---------- */

function netzLeiste(st) {
  const w = $("#wlan-knopf"), b = $("#bt-knopf");
  if (w && st.wlan) {
    w.classList.toggle("versteckt", !st.wlan.da);
    w.style.backgroundImage = `url(${wlanBild(st.wlan.ssid ? signalStufe(st.wlan.signal) : 0, !st.wlan.an)})`;
    w.title = !st.wlan.an ? "WLAN aus" : st.wlan.ssid ? `WLAN: ${st.wlan.ssid}` : "WLAN: nicht verbunden";
  }
  if (b && st.bt) {
    b.classList.toggle("versteckt", !st.bt.da);
    b.style.backgroundImage = `url(${st.bt.an ? SYMBOLE.bt : SYMBOLE.bt_aus})`;
    b.title = !st.bt.an ? "Bluetooth aus" : st.bt.verbunden ? `Bluetooth: ${st.bt.verbunden} verbunden` : "Bluetooth an";
  }
  zustand.wlan = st.wlan; zustand.bt = st.bt;
}

/* ---------- gemeinsamer Schalter ---------- */

function schalterElement(an, beiAenderung) {
  const s = el(`<button class="schalter"><span class="schalter-bahn"><span class="schalter-knopf"></span></span><span class="schalter-text"></span></button>`);
  const malen = () => { s.classList.toggle("an", an); $(".schalter-text", s).textContent = an ? "An" : "Aus"; };
  malen();
  s.onclick = async () => { klang.schalter(!an); s.disabled = true; try { an = await beiAenderung(!an); malen(); } finally { s.disabled = false; } };
  s._setzen = v => { an = v; malen(); };
  return s;
}

/** Rechte Spalte einer WLAN-/Bluetooth-Zeile: Zustand als Marke (z. B. gruen „Verbunden“) + Zusatz. */
function funkInfo(ziel, marke, zusatz) {
  ziel.innerHTML = "";
  if (marke) {
    const m = document.createElement("span");
    m.className = "funk-marke " + marke[1];
    m.textContent = marke[0];
    ziel.appendChild(m);
  }
  if (zusatz) {
    const z = document.createElement("span");
    z.className = "funk-zusatz";
    z.textContent = zusatz;
    ziel.appendChild(z);
  }
}

/* ---------- WLAN ---------- */

function wlanFenster() {
  const d = el(`<div class="funk">
    <div class="funk-kopf"><img class="sym" style="width:48px;height:48px"><div class="funk-status"></div><span class="schalter-platz"></span></div>
    <div class="liste funk-liste"></div>
  </div>`);
  const liste = $(".funk-liste", d), statusText = $(".funk-status", d), kopfBild = $(".funk-kopf img", d);
  let auswahl = null, daten = { an: false, netze: [] };

  const f = fenster({ titel: "WLAN", inhalt: d, breite: 900, id: "wlan", knoepfe: [
    { text: "Verbinden", haupt: true, id: "verbinden", aktion: () => { if (auswahl) verbinden(auswahl); return false; } },
    { text: "Trennen", id: "trennen", aktion: async () => { await aktion({ aktion: "trennen" }); return false; } },
    { text: "Vergessen", id: "vergessen", aktion: () => { if (auswahl) frage("Netz vergessen", `Soll „${auswahl.ssid}“ vergessen werden? Beim nächsten Mal muss das Kennwort neu eingegeben werden.`, "Vergessen", () => aktion({ aktion: "vergessen", ssid: auswahl.ssid })); return false; } },
    { text: "Verborgenes Netz …", id: "verborgen", aktion: () => { verborgenesNetz(); return false; } },
    { text: "Schließen" }] });
  const k = id => $(`[data-k="${id}"]`, f);

  const schalter = schalterElement(false, async an => {
    const st = await api("/api/wlan", { aktion: "schalten", an });
    await laden(an);
    return st.an;
  });
  $(".schalter-platz", d).appendChild(schalter);

  function knoepfe() {
    const v = daten.netze.find(n => n.verbunden);
    k("verbinden").disabled = !daten.an || !auswahl || auswahl.verbunden;
    k("trennen").disabled = !v;
    k("vergessen").disabled = !auswahl || !auswahl.bekannt;
    k("verborgen").disabled = !daten.an;
  }

  function zeichnen() {
    const v = daten.netze.find(n => n.verbunden);
    schalter._setzen(daten.an);
    kopfBild.src = wlanBild(v ? signalStufe(v.signal) : 0, !daten.an);
    statusText.textContent = !daten.an ? "WLAN ist ausgeschaltet." : v ? `Verbunden mit „${v.ssid}“` : "Nicht verbunden";
    liste.innerHTML = "";
    if (!daten.an) liste.innerHTML = '<div class="leer">Schalte das WLAN ein, um Netze zu sehen.</div>';
    else if (!daten.netze.length) liste.innerHTML = '<div class="leer">Keine Netze gefunden.</div>';
    daten.netze.forEach(n => {
      const b = el(`<button><img class="art"><span class="dname kein-tr"></span><span class="funk-info"></span></button>`);
      $("img", b).src = wlanBild(signalStufe(n.signal), false);
      $(".dname", b).textContent = n.ssid;
      funkInfo($(".funk-info", b), n.verbunden ? ["Verbunden", "gruen"] : n.bekannt ? ["Gespeichert", ""] : null,
        n.gesichert ? "🔒" : "offen");
      if (auswahl && auswahl.ssid === n.ssid) { b.classList.add("gewaehlt"); auswahl = n; }
      b.onclick = () => { klang.wahl(); $$("button", liste).forEach(x => x.classList.remove("gewaehlt")); b.classList.add("gewaehlt"); auswahl = n; knoepfe(); };
      b.ondblclick = () => { auswahl = n; if (!n.verbunden) verbinden(n); };
      liste.appendChild(b);
    });
    if (auswahl && !daten.netze.some(n => n.ssid === auswahl.ssid)) auswahl = null;
    knoepfe();
  }

  async function laden(neu) {
    if (neu) statusText.textContent = "Suche Netze …";
    try { daten = await api("/api/wlan" + (neu ? "?neu=1" : "")); }
    catch (e) { meldung("WLAN", e.message, true); return; }
    zeichnen();
  }

  async function aktion(werte) {
    try { await api("/api/wlan", werte); } catch (e) { meldung("WLAN", e.message, true); }
    await laden(false); statusHolen();
  }

  function verbinden(n) {
    if (n.gesichert && !n.bekannt) { kennwortFenster(n.ssid, kw => wirklichVerbinden(n.ssid, kw)); return; }
    wirklichVerbinden(n.ssid, null);
  }

  async function wirklichVerbinden(ssid, kennwort, verborgen) {
    statusText.textContent = `Verbinde mit „${ssid}“ …`;
    k("verbinden").disabled = true;
    try {
      await api("/api/wlan", { aktion: "verbinden", ssid, kennwort, verborgen: !!verborgen });
      klang.wahl();
    } catch (e) {
      meldung("WLAN", e.message, true);
      if (/Kennwort/.test(e.message)) { await laden(false); kennwortFenster(ssid, kw => wirklichVerbinden(ssid, kw, verborgen)); return; }
    }
    await laden(false); statusHolen();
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

  laden(true);
  return f;
}

function kennwortFenster(ssid, weiter) {
  const d = el(`<div class="formular"><p style="margin-top:0">Kennwort für „<b class="kein-tr"></b>“:</p>
    <div class="kennwort-zeile"><input class="eingabe" type="password" autocomplete="off" spellcheck="false"><button class="knopf zeigen">👁</button></div>
    <div class="kennwort-hinweis">Meist steht es auf der Unterseite des Routers („WLAN-Netzwerkschlüssel“).</div></div>`);
  $("b", d).textContent = ssid;
  const ein = $("input", d);
  $(".zeigen", d).onclick = () => { ein.type = ein.type === "password" ? "text" : "password"; ein.focus(); };
  const f = fenster({ titel: "WLAN-Kennwort", inhalt: d, breite: 700, modal: true, knoepfe: [
    { text: "Verbinden", haupt: true, aktion: () => { if (!ein.value) return false; const kw = ein.value; ein.value = ""; weiter(kw); } },
    { text: "Abbrechen" }] });
  ein.addEventListener("keydown", e => { if (e.key === "Enter") { e.stopPropagation(); if (ein.value) { const kw = ein.value; ein.value = ""; f._schliessen(); weiter(kw); } } });
  setTimeout(() => ein.focus(), 60);
}

/* ---------- Bluetooth ---------- */

function btFenster() {
  const d = el(`<div class="funk">
    <div class="funk-kopf"><img class="sym" style="width:48px;height:48px"><div class="funk-status"></div><span class="schalter-platz"></span></div>
    <div class="liste funk-liste"></div>
    <div class="kennwort-hinweis">Neues Gerät? Erst in den Kopplungsmodus bringen (meist Knopf gedrückt halten, bis die Lampe blinkt), dann „Suchen“.</div>
  </div>`);
  const liste = $(".funk-liste", d), statusText = $(".funk-status", d), kopfBild = $(".funk-kopf img", d);
  let auswahl = null, daten = { an: false, geraete: [] }, beschaeftigt = false;

  const f = fenster({ titel: "Bluetooth", inhalt: d, breite: 900, id: "bt", knoepfe: [
    { text: "Verbinden", haupt: true, id: "verbinden", aktion: () => { if (auswahl) koppeln(auswahl); return false; } },
    { text: "Trennen", id: "trennen", aktion: async () => { if (auswahl) await aktion({ aktion: "trennen", mac: auswahl.mac }); return false; } },
    { text: "Entfernen", id: "entfernen", aktion: () => { if (auswahl) frage("Gerät entfernen", `Soll „${auswahl.name}“ entfernt werden? Zum erneuten Verbinden muss es wieder gekoppelt werden.`, "Entfernen", () => aktion({ aktion: "entfernen", mac: auswahl.mac })); return false; } },
    { text: "Suchen", id: "suchen", aktion: () => { laden(true); return false; } },
    { text: "Schließen" }] });
  const k = id => $(`[data-k="${id}"]`, f);

  const schalter = schalterElement(false, async an => {
    const st = await api("/api/bluetooth", { aktion: "schalten", an });
    await laden(false);
    return st.an;
  });
  $(".schalter-platz", d).appendChild(schalter);

  function knoepfe() {
    k("verbinden").disabled = beschaeftigt || !daten.an || !auswahl || auswahl.verbunden;
    k("trennen").disabled = beschaeftigt || !auswahl || !auswahl.verbunden;
    k("entfernen").disabled = beschaeftigt || !auswahl || !auswahl.gekoppelt;
    k("suchen").disabled = beschaeftigt || !daten.an;
  }

  function zeichnen() {
    schalter._setzen(daten.an);
    kopfBild.src = daten.an ? SYMBOLE.bt : SYMBOLE.bt_aus;
    const n = daten.geraete.filter(g => g.verbunden).length;
    statusText.textContent = daten.da === false ? "Kein Bluetooth gefunden." : !daten.an ? "Bluetooth ist ausgeschaltet." : n ? `${n} Gerät${n > 1 ? "e" : ""} verbunden` : "Kein Gerät verbunden";
    liste.innerHTML = "";
    if (!daten.an) liste.innerHTML = '<div class="leer">Schalte Bluetooth ein, um Geräte zu sehen.</div>';
    else if (!daten.geraete.length) liste.innerHTML = '<div class="leer">Keine Geräte gefunden. Gerät in den Kopplungsmodus bringen und „Suchen“ drücken.</div>';
    daten.geraete.forEach(g => {
      const b = el(`<button><img class="art"><span class="dname kein-tr"></span><span class="funk-info"></span></button>`);
      $("img", b).src = SYMBOLE[BT_ART_SYMBOL[g.art]] || SYMBOLE.bt;
      $(".dname", b).textContent = g.name;
      funkInfo($(".funk-info", b), g.verbunden ? ["Verbunden", "gruen"] : g.gekoppelt ? ["Gekoppelt", ""] : ["Neu", "neu"],
        BT_ART_TEXT[g.art] || "");
      if (auswahl && auswahl.mac === g.mac) { b.classList.add("gewaehlt"); auswahl = g; }
      b.onclick = () => { klang.wahl(); $$("button", liste).forEach(x => x.classList.remove("gewaehlt")); b.classList.add("gewaehlt"); auswahl = g; knoepfe(); };
      b.ondblclick = () => { auswahl = g; if (!g.verbunden) koppeln(g); };
      liste.appendChild(b);
    });
    if (auswahl && !daten.geraete.some(g => g.mac === auswahl.mac)) auswahl = null;
    knoepfe();
  }

  async function laden(suchen) {
    if (suchen) { beschaeftigt = true; knoepfe(); statusText.textContent = "Suche Geräte … (ca. 8 Sekunden)"; }
    try { daten = await api("/api/bluetooth" + (suchen ? "?suchen=1" : "")); }
    catch (e) { meldung("Bluetooth", e.message, true); }
    beschaeftigt = false;
    zeichnen();
  }

  async function aktion(werte) {
    try { await api("/api/bluetooth", werte); } catch (e) { meldung("Bluetooth", e.message, true); }
    await laden(false); statusHolen();
  }

  async function koppeln(g) {
    beschaeftigt = true; knoepfe();
    statusText.textContent = `${g.gekoppelt ? "Verbinde" : "Kopple"} „${g.name}“ … (bis zu 30 Sekunden)`;
    try { await api("/api/bluetooth", { aktion: "koppeln", mac: g.mac }); klang.wahl(); }
    catch (e) { meldung("Bluetooth", e.message, true); }
    beschaeftigt = false;
    await laden(false); statusHolen();
  }

  laden(false);
  return f;
}
