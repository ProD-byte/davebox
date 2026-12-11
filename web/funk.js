/* ================================================================ Sprechfunk (wie TeamSpeak/Discord)
   Quatschen mit allen Freunden, die den Sprechfunk auch an haben – im Heimnetz und in den Freunde-Netzen.
   Push-to-Talk mit frei waehlbarer Taste (auch Maustaste, wirkt auch mitten im Spiel) oder Dauersenden.
   Ton und Taste laufen im Server (funk.py), die Oberflaeche zeigt nur an und stellt ein. */
"use strict";

// Mikrofon mit Funkwellen
SYMBOLE.funk = sprite([
  "................", "......kkkk......", ".....kwwwwk.....", "..k..kwppwk..k..",
  ".k...kwppwk...k.", "k.k..kwppwk..k.k", "k.k..kwwwwk..k.k", "k.k..kwwwwk..k.k",
  ".k..kkwwwwkk..k.", "..k.k.kkkk.k.k..", "....k......k....", ".....kk..kk.....",
  ".......kk.......", ".......kk.......", ".....kkkkkk.....", "................"]);
// helle Fassung fuer die dunkle Taskleiste
SYMBOLE.funk_leiste = sprite([
  "................", "......ssss......", ".....ssssss.....", ".y...sdddds...y.",
  "y....ssssss....y", "y....sdddds....y", ".y...ssssss...y.", ".....ssssss.....",
  "...s.ssssss.s...", "...s..ssss..s...", "....s......s....", ".....ssssss.....",
  ".......ss.......", ".......ss.......", ".....ssssss.....", "................"]);
MENUE_SYMBOLE.funk = "funk";
MENUE_AKTIONEN.funk = () => funkFenster();

/* Knopf in der Taskleiste (rechts): Mikrofon – grau aus, gruen an, leuchtend beim Senden */
const funkLeiste = (() => {
  let k = null, zeit = null;
  function malen(st) {
    const rechts = $("#leiste-rechts");
    if (!rechts) return;
    if (!k) {
      k = el(`<button id="funk-knopf" class="funk-leiste" title="Sprechfunk"><i></i><span></span></button>`);
      $("i", k).style.backgroundImage = `url(${SYMBOLE.funk_leiste})`;
      k.onclick = () => { klang.klick(); funkFenster(); };
      const vor = $("#ton-knopf");
      rechts.insertBefore(k, vor);
    }
    const an = !!(st && st.an);
    k.classList.toggle("an", an);
    k.classList.toggle("sendet", !!(st && st.sendet));
    const sprechen = an ? (st.leute || []).filter(x => x.spricht).map(x => x.box.replace(/^Dave Box\s*/i, "")) : [];
    k.classList.toggle("hoert", sprechen.length > 0);
    $("span", k).textContent = !an ? "" : sprechen.length ? sprechen.join(", ") : String((st.leute || []).length || "");
    k.title = !an ? "Sprechfunk (aus)" : st.sendet ? "Du sprichst gerade" :
      sprechen.length ? sprechen.join(", ") + " spricht" : `Sprechfunk an – ${(st.leute || []).length} Freunde im Funk`;
  }
  async function pruefen() {
    clearTimeout(zeit);
    let st = null;
    try { st = await api("/api/funk"); } catch (e) { /* naechstes Mal */ }
    malen(st);
    zeit = setTimeout(pruefen, st && st.an ? 300 : 4000);
  }
  setTimeout(pruefen, 1200);
  return { malen, pruefen };
})();

function funkFenster() {
  const d = el(`<div class="funk">
      <div class="lan-kopf"><img class="sym"><div><b>Mit Freunden quatschen – wie TeamSpeak.</b>
        Alle, die den Sprechfunk an haben, hören sich gegenseitig – im Heimnetz und im Freunde-Netz, auch während ihr spielt.
        <span class="lan-tipp"> Tipp: mit Headset, sonst hören die anderen sich selbst als Echo.</span></div></div>
      <div class="lan-firewall versteckt"><span>Die Windows-Firewall lässt den Sprechfunk noch nicht durch. Einmal freigeben (nur fürs Heimnetz):</span><button class="knopf haupt">Freigeben</button></div>
      <div class="zuschau-schalter"><i class="zuschau-lampe"></i><div><b class="funk-zustand"></b><small class="funk-info"></small></div>
        <button class="knopf haupt funk-schalter"></button></div>
      <div class="funk-teil">
        <div class="lan-abschnitt">So sprichst du</div>
        <label class="funk-wahl"><input type="radio" name="funk-modus" value="ptt"><span><b>Push-to-Talk</b><small>Nur senden, solange du die Sprechtaste hältst.</small></span>
          <span class="funk-taste"><code></code><button class="knopf klein">Taste ändern</button></span></label>
        <label class="funk-wahl"><input type="radio" name="funk-modus" value="dauer"><span><b>Dauersenden</b><small>Immer senden, sobald du sprichst (Rauschen wird ausgefiltert).</small></span></label>
        <div class="funk-regler">
          <span>Mikrofon</span><div class="funk-pegel"><i></i></div><button class="knopf klein funk-stumm">Stumm</button>
        </div>
        <div class="funk-regler"><span>Lautstärke</span><input type="range" min="0" max="150" step="5" class="funk-lautst"><b class="funk-lautst-zahl"></b></div>
        <div class="lan-abschnitt">Im Funk</div>
        <div class="funk-leute"></div>
      </div>
    </div>`);
  $(".lan-kopf img", d).src = SYMBOLE.funk;
  const f = fenster({ titel: "Sprechfunk", inhalt: d, breite: 900, id: "funk", knoepfe: [{ text: "Schließen" }] });
  let st = null, lernt = false;

  $(".lan-firewall button", d).onclick = async e => {
    const k = e.currentTarget; klang.klick();
    k.disabled = true; k.textContent = "Bitte bei Windows bestätigen …";
    try { await api("/api/lan/firewall", {}); $(".lan-firewall", d).classList.add("versteckt"); }
    catch (err) { k.disabled = false; k.textContent = "Freigeben"; meldung("Sprechfunk", err.message, true); }
  };
  const aktion = async (a, wert) => {
    try { malen(await api("/api/funk", { aktion: a, wert })); funkLeiste.pruefen(); }
    catch (e) { meldung("Sprechfunk", e.message, true); }
  };
  $(".funk-schalter", d).onclick = () => { klang.klick(); aktion(st && st.an ? "aus" : "an"); };
  $$('input[name="funk-modus"]', d).forEach(r => r.onchange = () => { klang.klick(); aktion("modus", r.value); });
  $(".funk-stumm", d).onclick = () => { klang.klick(); aktion("stumm", !(st && st.stumm)); };
  const regler = $(".funk-lautst", d);
  regler.oninput = () => { $(".funk-lautst-zahl", d).textContent = regler.value + " %"; };
  regler.onchange = () => aktion("lautst", +regler.value);
  $(".funk-taste button", d).onclick = async e => {
    e.preventDefault(); klang.klick();
    const k = e.currentTarget;
    lernt = true; k.disabled = true;
    $(".funk-taste code", d).textContent = "Jetzt die Taste drücken …";
    try { malen(await api("/api/funk", { aktion: "taste_lernen" })); klang.erfolg && klang.erfolg(); }
    catch (err) { meldung("Sprechfunk", err.message, true); }
    lernt = false; k.disabled = false;
    if (st) malen(st);
  };

  function malen(neu) {
    st = neu;
    d.classList.toggle("an", st.an);
    $(".funk-zustand", d).textContent = st.an ? "Sprechfunk ist an" : "Sprechfunk ist aus";
    $(".funk-info", d).textContent = st.fehler ? st.fehler :
      !st.an ? "Einschalten, dann hören dich alle Freunde, die auch im Funk sind." :
      st.sendet ? "Du sprichst gerade …" :
      st.modus === "ptt" ? (st.taste ? `Sprechtaste: ${st.taste.name} – halten zum Sprechen.` : "Noch keine Sprechtaste gewählt – unten festlegen.")
                         : "Dauersenden: Sobald du sprichst, hören dich alle.";
    $(".funk-schalter", d).textContent = st.an ? "Ausschalten" : "Einschalten";
    $(".lan-firewall", d).classList.toggle("versteckt", !(st.firewall === false));
    $$('input[name="funk-modus"]', d).forEach(r => r.checked = r.value === st.modus);
    if (!lernt) $(".funk-taste code", d).textContent = st.taste ? st.taste.name : "keine";
    $(".funk-stumm", d).textContent = st.stumm ? "Stumm ✓" : "Stumm";
    $(".funk-stumm", d).classList.toggle("haupt", !!st.stumm);
    if (document.activeElement !== regler) { regler.value = st.lautst; $(".funk-lautst-zahl", d).textContent = st.lautst + " %"; }
    $(".funk-pegel i", d).style.width = st.an ? Math.min(100, Math.round(st.pegel / 60)) + "%" : "0";
    $(".funk-pegel", d).classList.toggle("sendet", !!st.sendet);
    const liste = $(".funk-leute", d);
    const leute = st.leute || [];
    const schl = JSON.stringify([st.an, leute.map(x => [x.ich, x.spricht, x.hoert]), (st.online || []).map(x => x.ich + x.funk)]);
    if (liste.dataset.s !== schl) {
      liste.dataset.s = schl;
      liste.innerHTML = "";
      if (!st.an) liste.innerHTML = '<div class="lan-leer">Erst einschalten.</div>';
      else if (!leute.length) {
        const off = (st.online || []).filter(x => !x.funk).map(x => x.box);
        liste.innerHTML = '<div class="lan-leer"></div>';
        $(".lan-leer", liste).textContent = off.length ? `Noch niemand im Funk. Online, aber ohne Funk: ${off.join(", ")}.` : "Noch niemand im Funk.";
      }
      leute.forEach(x => {
        const z = el(`<div class="funk-person"><i></i><b></b><small></small></div>`);
        $("b", z).textContent = x.box;
        $("small", z).textContent = x.spricht ? "spricht …"
          : x.hoert === true ? "hört dich ✓"
          : x.hoert === false ? "hört dich nicht – dort die Firewall freigeben (Knopf im Funk-Fenster)"
          : x.freunde ? "Freunde-Netz" : "Heimnetz";
        z.classList.toggle("spricht", x.spricht);
        z.classList.toggle("hoert-nicht", x.hoert === false);
        liste.appendChild(z);
      });
    }
    funkLeiste.malen(st);
  }

  async function auffrischen() {
    if (!document.body.contains(f) || f.classList.contains("geht")) return;
    try { malen(await api("/api/funk")); } catch (e) { /* naechstes Mal */ }
    setTimeout(auffrischen, 250);
  }
  auffrischen();
  return f;
}
