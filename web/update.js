/* ================================================================ Updates
   Neue Versionen der Dave Box kommen von GitHub. Das Fenster zeigt die installierte Version,
   was es Neues gibt, und spielt das Update ein (Server startet danach selbst neu). */

// Pfeil nach unten in eine Kiste
SYMBOLE.update = sprite([
  "................", ".......kk.......", "......knnk......", "......knnk......",
  "......knnk......", "...kkkknnkkkk...", "....knnnnnnk....", ".....knnnnk.....",
  "......knnk......", ".k.....kk.....k.", ".kk...........kk", ".kgk.........kgk",
  ".kggkkkkkkkkkggk", ".kggggggggggggk.", "..kkkkkkkkkkkkk.", "................"]);

function updateDatum(iso) {
  try { return new Date(iso).toLocaleDateString(I18N.lang === "en" ? "en-GB" : "de-DE", { day: "numeric", month: "long", year: "numeric" }); }
  catch (e) { return iso; }
}

// kurze Zeile fuer die Einstellungs-Kachel
async function updateKurz() {
  const st = await api("/api/update");
  if (!st.da) return "nicht verfügbar";
  const nr = st.nachruesten || {};
  if (nr.zustand === "fehler") return "Nachrüsten fehlgeschlagen";
  if (st.neu && st.neu.length) return st.neu.length === 1 ? "1 Update da" : `${st.neu.length} Updates da`;
  if (nr.neustart) return "Neustart nötig";
  return st.geprueft ? "aktuell" : "offline";
}

/* ---- Hinweis-Punkt: unaufdringlich zeigen, dass der Nutzer etwas tun kann ----
   Ein kleiner Punkt am Dave-Knopf, an "Einstellungen" und an der Kachel "Updates" – kein Fenster,
   kein Ton. Der Server sieht jede Stunde selbst bei GitHub nach; hier wird nur das Gemerkte
   gelesen (pruefen=0, ohne Netz). Wer das Update-Fenster einmal geoeffnet hat, sieht den Punkt
   erst bei der naechsten Neuigkeit wieder. */
const UPDATE_GESEHEN = "davebox-update-gesehen";
let updateHinweisJetzt = "";

function updateHinweisSchluessel(h) {
  if (!h) return "";
  const teile = [];
  if (h.update) teile.push("u:" + h.commit);
  if (h.nachruesten) teile.push("n:" + h.nachruesten);
  return teile.join("|");
}

function updateHinweisDa() {
  if (!updateHinweisJetzt) return false;
  try { return localStorage.getItem(UPDATE_GESEHEN) !== updateHinweisJetzt; } catch (e) { return true; }
}

function updateHinweisZeigen() {
  const da = updateHinweisDa();
  const k = $("#dave-knopf"); if (k) k.classList.toggle("upd-punkt", da);
  const mu = $('#dave-menue [data-aktion="updates"]'); if (mu) mu.classList.toggle("upd-punkt", da);
  const m = $('#dave-menue [data-aktion="einstellungen"]'); if (m) m.classList.toggle("upd-punkt", da);
}

function updateHinweisGesehen() {
  try { if (updateHinweisJetzt) localStorage.setItem(UPDATE_GESEHEN, updateHinweisJetzt); } catch (e) { /* egal */ }
  updateHinweisZeigen();
}

async function updateHinweisHolen() {
  try {
    const st = await api("/api/update?pruefen=0");
    updateHinweisJetzt = st.da && !st.am_pc ? updateHinweisSchluessel(st.hinweis) : "";
  } catch (e) { return; }
  updateHinweisZeigen();
}
setTimeout(updateHinweisHolen, 5000);
setInterval(updateHinweisHolen, 10 * 60 * 1000);

const UPDATE_NR_TEXT = {
  ok: "System ist auf dem neuesten Stand.",
  offen: "Systemteile werden gleich nachgerüstet …",
  laeuft: "Systemteile werden gerade nachgerüstet – die Box ist dabei normal benutzbar.",
  hole: "Systemteile werden gerade nachgerüstet – die Box ist dabei normal benutzbar.",
  wartet: "Das Nachrüsten wartet auf Internet und holt sich das von selbst nach.",
  unterbrochen: "Das Nachrüsten wurde unterbrochen und wird von selbst nachgeholt.",
  fehler: "Beim Nachrüsten ging etwas schief. Die Box läuft trotzdem weiter.",
};

// Bereich "System" + Kanal im Update-Fenster
function updateSystemTeil(d, st) {
  const nr = st.nachruesten || {};
  if (nr.da && nr.eingerichtet) {
    const box = el(`<div class="upd-system"><b>System:</b> <span class="upd-nr-text"></span></div>`);
    $(".upd-nr-text", box).textContent = UPDATE_NR_TEXT[nr.zustand] || nr.zustand;
    if (nr.zustand === "fehler" && nr.meldung) {
      const m = el(`<p class="upd-hinweis kein-tr"></p>`);
      m.textContent = nr.meldung;
      box.appendChild(m);
      const b = el(`<button class="knopf">Nochmal versuchen</button>`);
      b.onclick = async () => {
        klang.klick();
        b.disabled = true;
        try {
          await api("/api/update/aktion", { aktion: "nachruesten" });
          $(".upd-nr-text", box).textContent = UPDATE_NR_TEXT.laeuft;
        } catch (e) { $(".upd-nr-text", box).textContent = e.message; b.disabled = false; }
      };
      box.appendChild(b);
    }
    if (nr.neustart) {
      box.appendChild(el(`<p class="upd-hinweis">Damit alles wirkt, bitte die Dave Box einmal neu starten.</p>`));
      const b = el(`<button class="knopf">Neu starten</button>`);
      b.onclick = () => { klang.klick(); MENUE_AKTIONEN.neustart(); };
      box.appendChild(b);
    }
    d.appendChild(box);
  } else if (nr.da && !nr.eingerichtet && !st.am_pc) {
    d.appendChild(el(`<p class="upd-hinweis">Systemteile werden auf dieser Box noch nicht nachgerüstet (einmal einrichten.sh laufen lassen).</p>`));
  }

  // Kanal: "Stabil" fuer alle, "Test" fuer den Entwickler – bewusst klein und zugeklappt unten
  const k = el(`<details class="upd-kanal"><summary>Update-Kanal: <span class="upd-kanal-name"></span></summary>
    <p>„Stabil“ bekommt nur Updates, die vorher auf einer Test-Box liefen. „Test“ ist für Entwickler: neue Stände kommen sofort, können aber Fehler haben.</p>
    <div class="upd-kanal-wahl"><button class="knopf" data-kanal="stabil">Stabil</button><button class="knopf" data-kanal="test">Test (Entwickler)</button></div></details>`);
  $(".upd-kanal-name", k).textContent = st.kanal === "test" ? "Test" : "Stabil";
  if (st.kanal === "test") k.classList.add("test");
  $$("[data-kanal]", k).forEach(b => {
    b.classList.toggle("haupt", b.dataset.kanal === st.kanal);
    b.onclick = async () => {
      klang.klick();
      if (b.dataset.kanal === st.kanal) return;
      try { await api("/api/update/aktion", { aktion: "kanal", kanal: b.dataset.kanal }); updateFenster(); }
      catch (e) { $("p", k).textContent = e.message; }
    };
  });
  d.appendChild(k);
}

async function updateFenster() {
  const d = el(`<div class="update-fenster"><p class="upd-zeile">Ich schaue bei GitHub nach …</p></div>`);
  const f = fenster({ titel: "Updates", inhalt: d, breite: 640, id: "update",
                      knoepfe: [{ text: "🔄 Nochmal nachsehen", aktion: () => { updateFenster(); } },
                                { text: "Schließen", haupt: true }] });
  let st;
  try { st = await api("/api/update"); }
  catch (e) { d.innerHTML = ""; d.appendChild(el(`<p></p>`)).textContent = e.message; return; }
  d.innerHTML = "";
  if (!st.da) { d.appendChild(el(`<p></p>`)).textContent = st.grund; return; }
  updateHinweisJetzt = st.am_pc ? "" : updateHinweisSchluessel(st.hinweis);
  updateHinweisGesehen();

  const v = el(`<div class="upd-version"><b>Installiert:</b> <span class="upd-datum"></span> <small class="kein-tr"></small></div>`);
  $(".upd-datum", v).textContent = updateDatum(st.version.datum);
  $("small", v).textContent = "(" + st.version.commit + ")";
  // Versionsnummer (Datei VERSION, z. B. "1.0.00 Beta") – vor der ersten Veroeffentlichung gibt es keine
  if (st.version.nummer) v.insertBefore(el(`<span class="upd-nummer kein-tr"></span> `), $(".upd-datum", v)).textContent = "Version " + st.version.nummer + " · ";
  d.appendChild(v);

  const zeile = el(`<p class="upd-zeile"></p>`);
  d.appendChild(zeile);
  if (st.fehler) zeile.textContent = st.fehler;
  else if (!st.neu.length) zeile.textContent = st.weiter
    ? "Diese Box hat schon einen neueren Test-Stand. Sie bleibt dabei, bis er für alle freigegeben ist."
    : "Die Dave Box ist auf dem neuesten Stand.";
  else {
    zeile.textContent = st.neu.length === 1 ? "Es gibt 1 Update:" : `Es gibt ${st.neu.length} Updates:`;
    if (st.neue_nummer && st.neue_nummer !== st.version.nummer) {
      const n = el(`<p class="upd-version"><b>Neu:</b> <span class="kein-tr"></span></p>`);
      $("span", n).textContent = "Version " + st.neue_nummer;
      d.appendChild(n);
    }
    const liste = el(`<ul class="upd-liste kein-tr"></ul>`);     // Commit-Texte bleiben wie geschrieben
    st.neu.slice(0, 8).forEach(c => { const li = el(`<li></li>`); li.textContent = c.titel; liste.appendChild(li); });
    if (st.neu.length > 8) liste.appendChild(el(`<li>…</li>`));
    d.appendChild(liste);
    if (st.auto_fehler) {
      const af = el(`<p class="upd-fehler"></p>`);
      af.textContent = "Das automatische Update ging nicht: " + st.auto_fehler;
      d.appendChild(af);
    }
    const hinweis = el(`<p class="upd-hinweis"></p>`);
    d.appendChild(hinweis);
    const knopf = el(`<button class="knopf haupt">Jetzt aktualisieren</button>`);
    d.appendChild(knopf);
    if (st.am_pc) {
      knopf.disabled = true;
      hinweis.textContent = "Am PC wird nicht aktualisiert – das ist der Entwicklungsordner.";
    } else if (st.app) {
      hinweis.textContent = "Die Dave Box lädt das Update und startet danach kurz neu. Spiele und Spielstände bleiben.";
    } else if (st.eigene_aenderungen) {
      knopf.disabled = true;
      hinweis.textContent = "Auf der Box wurde am Code etwas geändert – Update abgebrochen, damit nichts verloren geht.";
    } else hinweis.textContent = "Die Dave Box startet danach kurz neu. Spiele und Spielstände bleiben.";
    knopf.onclick = async () => {
      klang.klick();
      knopf.disabled = true;
      zeile.textContent = "Update wird geladen …";
      try {
        const r = await api("/api/update", {});
        if (!r.neustart) { zeile.textContent = "Die Dave Box ist auf dem neuesten Stand."; return; }
        zeile.textContent = "Fertig! Die Dave Box startet neu …";
        updateWarten();
      } catch (e) { zeile.textContent = e.message; knopf.disabled = false; }
    };
  }
  updateAutoTeil(d, st);
  updateSystemTeil(d, st);
}

// Automatisch aktualisieren (Standard: an) – alle Boxen bleiben so auf demselben Stand
function updateAutoTeil(d, st) {
  if (st.am_pc) return;
  const z = el(`<label class="upd-auto"><input type="checkbox"> <span>Automatisch aktualisieren</span>
    <small>Neue Updates kommen von selbst, wenn gerade niemand spielt – so passen alle Dave Boxen bei der LAN-Party zusammen.</small></label>`);
  const c = $("input", z);
  c.checked = st.auto !== false;
  c.onchange = async () => {
    klang.klick();
    try { await api("/api/update/aktion", { aktion: "auto", an: c.checked }); }
    catch (e) { c.checked = !c.checked; meldung("Updates", e.message, true); }
  };
  d.appendChild(z);
}

/** Grosse Ansage ueber allem; schliesst mit Klick, Tipp oder einer Taste (auch Gamepad, das Tasten sendet). */
function updateAnsage(inhalt, schliessbar) {
  const alt = $("#update-ansage");
  if (alt) alt.remove();
  const o = el(`<div id="update-ansage"><div class="ua-karte"></div></div>`);
  $(".ua-karte", o).appendChild(inhalt);
  $("#buehne").appendChild(o);
  if (schliessbar) {
    const zu = e => {
      if (e && e.type === "keydown" && ["Shift", "Control", "Alt", "Meta"].includes(e.key)) return;
      if (e) { e.preventDefault(); e.stopImmediatePropagation(); }
      o.remove();
      removeEventListener("keydown", zu, true);
      klang.klick && klang.klick();
    };
    setTimeout(() => { o.addEventListener("pointerdown", zu); addEventListener("keydown", zu, true); }, 400);
  }
  return o;
}

// Waehrend des Updates: deutlich sagen, was passiert (die Oberflaeche laedt danach von selbst neu)
let updateLaeuftGezeigt = false;
function updateLaeuftZeigen() {
  if (updateLaeuftGezeigt) return;
  updateLaeuftGezeigt = true;
  const d = el(`<div><div class="ua-symbol ua-dreh">⟳</div><h2>Neues Update wird installiert …</h2>
    <p>Die Dave Box holt gerade die neueste Version. Gleich startet die Oberfläche kurz neu –
    bitte nicht ausschalten. Deine Spiele und Spielstände bleiben, wie sie sind.</p></div>`);
  updateAnsage(d, false);
  updateWarten();
}

// nach einem Update (auch einem automatischen): einmal zeigen, dass es neu ist und was dazugekommen ist
function updateGemeldet(m) {
  const schluessel = "davebox-update-gemeldet";
  try { if (localStorage.getItem(schluessel) === m.nach) return; localStorage.setItem(schluessel, m.nach); } catch (e) { return; }
  const d = el(`<div><div class="ua-symbol">✨</div><h2>Neues Update installiert!</h2>
    <p class="ua-version kein-tr"></p><div class="ua-neu-titel">Neu dabei:</div><ul class="ua-neu kein-tr"></ul>
    <p class="ua-weiter">Antippen oder eine Taste drücken zum Schließen</p></div>`);
  $(".ua-version", d).textContent = (m.nummer ? "Dave Box " + m.nummer : "Neuer Stand") + (m.nach ? "  ·  " + m.nach : "") +
    (m.automatisch ? "  ·  von selbst aktualisiert" : "");
  const liste = (m.neu && m.neu.length) ? m.neu : (m.titel ? [m.titel] : []);
  const ul = $(".ua-neu", d);
  liste.forEach(x => { const li = document.createElement("li"); li.textContent = x; ul.appendChild(li); });
  if (!liste.length) { $(".ua-neu-titel", d).remove(); ul.remove(); }
  klang.erfolg && klang.erfolg();
  updateAnsage(d, true);
}

// nach dem Update: warten, bis der Server wieder antwortet, dann neu laden
function updateWarten() {
  const start = Date.now();
  const t = setInterval(async () => {
    try { await fetch("/api/update?pruefen=0", { cache: "no-store" }).then(r => { if (!r.ok) throw 0; }); }
    catch (e) { if (Date.now() - start < 120000) return; }
    if (Date.now() - start > 3000) { clearInterval(t); location.reload(); }
  }, 1500);
}
