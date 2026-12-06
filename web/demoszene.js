/* ================================================================ Demoszene
   Kunst aus Code und Musik: Klassiker der DOS-Demoszene direkt von archive.org
   einbinden. Wer sie nicht mag, loescht sie wie jedes Spiel. */

// kleiner Monitor mit "Copper-Balken" – das Erkennungszeichen der Szene
SYMBOLE.demo = sprite([
  "................", ".kkkkkkkkkkkkkk.", ".kggggggggggggk.", ".kgkkkkkkkkkkgk.",
  ".kgkyyyyyyyyykgk", ".kgkoooooooookgk", ".kgkrrrrrrrrrkgk", ".kgkbbbbbbbbbkgk",
  ".kgkccccccccckgk", ".kgknnnnnnnnnkgk", ".kgkkkkkkkkkkgk.", ".kggggggggggggk.",
  ".kkkkkkkkkkkkkk.", "......kggk......", "....kkkkkkkk....", "................"]);

MENUE_SYMBOLE.demoszene = "demo";
MENUE_AKTIONEN.demoszene = () => demoszeneFenster();

async function demoszeneFenster() {
  let liste;
  try { liste = await api("/api/demoszene"); }
  catch (e) { meldung("Demoszene", e.message, true); return; }
  const d = el(`<div class="demoszene">
      <div class="demo-kopf"><img class="sym"><div><b>Die Demoszene</b> – Kunst aus Code und Musik, gebaut von Gruppen auf der ganzen Welt.
        Keine Spiele, sondern kleine Shows: Grafik und Trackermusik in Echtzeit, oft nur ein paar hundert Kilobyte groß.
        <span class="demo-quelle">Alle Demos kommen direkt von archive.org (Sammlung „MS-DOS demoscene“). Gefällt dir eine nicht, lösch sie einfach wie ein Spiel.</span></div></div>
      <div class="demo-abschnitt">Klassiker</div><div class="demo-raster" data-art="demo"></div>
      <div class="demo-abschnitt">Musik machen wie damals (Tracker)</div><div class="demo-raster" data-art="tracker"></div>
    </div>`);
  $(".demo-kopf img", d).src = SYMBOLE.demo;
  const f = fenster({ titel: "Demoszene", inhalt: d, breite: 1180, id: "demoszene", knoepfe: [
    { text: "★ Alle Klassiker einbinden", haupt: true, id: "alle", aktion: () => { alleEinbinden(); return false; } },
    { text: "Mehr Demos suchen", aktion: () => { archivFenster("demoszene"); } },
    { text: "Schließen" }] });
  const kAlle = $('[data-k="alle"]', f);

  const karten = new Map();
  liste.forEach((t, i) => {
    const k = el(`<div class="demo-karte"><div class="demo-bild"><img loading="lazy" alt=""></div>
        <div class="demo-titel kein-tr"></div><div class="demo-neben"></div><div class="demo-satz"></div>
        <div class="demo-fuss"><button class="knopf"></button><a class="demo-link" target="_blank" rel="noopener">archive.org ↗</a></div></div>`);
    k.style.animationDelay = (i * 35) + "ms";
    $("img", k).src = t.bild;
    $(".demo-titel", k).textContent = t.titel;
    $(".demo-neben", k).textContent = `${t.gruppe} · ${t.jahr}`;
    $(".demo-satz", k).textContent = t.satz;
    $(".demo-link", k).href = t.link;
    karten.set(t.id, { k, t });
    malen(t.id);
    $(`.demo-raster[data-art="${t.art}"]`, d).appendChild(k);
  });

  function malen(id, text) {
    const { k, t } = karten.get(id), b = $("button", k);
    k.classList.toggle("dabei", !!t.spiel);
    b.classList.toggle("haupt", !!t.spiel);
    b.disabled = !!text;
    b.textContent = text || (t.spiel ? "▶ Abspielen" : "⬇ Einbinden");
    b.onclick = () => {
      if (t.spiel) { const s = zustand.spiele.find(x => x.id === t.spiel); if (s) { f._schliessen(); starteSpiel(s); } }
      else einbinden([id]);
    };
    kAlle.disabled = [...karten.values()].every(x => x.t.spiel || x.t.art !== "demo");
  }

  async function einbinden(ids) {
    klang.klick();
    ids.forEach(id => malen(id, "Warte …"));
    let a;
    try { a = await api("/api/demoszene", { ids }); }
    catch (e) { ids.forEach(id => malen(id)); meldung("Demoszene", e.message, true); return; }
    // Fortschritt auf der Karte, die gerade dran ist
    while (!a.fertig) {
      const m = /^\((\d+) von/.exec(a.text || "");
      const jetzt = ids[m ? +m[1] - 1 : 0];
      if (jetzt && karten.has(jetzt)) malen(jetzt, /Packe/.test(a.text) ? "Packe aus …" : "Lade …");
      await new Promise(r => setTimeout(r, 400));
      a = await api("/api/aufgabe?id=" + a.id);
    }
    const neu = await api("/api/demoszene");
    neu.forEach(t => { if (karten.has(t.id)) { karten.get(t.id).t.spiel = t.spiel; malen(t.id); } });
    await ladeSpiele();
    const erg = a.ergebnis || { fehler: [a.fehler] };
    if (erg.ids && erg.ids.length) {
      klang.erfolg(); konfetti();
      ids.forEach(id => { const x = karten.get(id); if (x && x.t.spiel) { x.k.classList.add("frisch"); setTimeout(() => x.k.classList.remove("frisch"), 900); } });
    }
    if (erg.fehler && erg.fehler.filter(Boolean).length) meldung("Demoszene", erg.fehler.filter(Boolean).join("\n"), true);
  }

  function alleEinbinden() {
    const offen = [...karten.values()].filter(x => !x.t.spiel && x.t.art === "demo").map(x => x.t.id);
    if (offen.length) einbinden(offen);
  }
  return f;
}

// Treffer aus dem Reiter Demoszene direkt einbinden (archive.org kennt das Startprogramm)
async function demoAusArchiv(t) {
  const d = el(`<div class="assistent"><div class="gross-text">Binde „<b class="kein-tr"></b>“ ein …</div>
    <div class="balken"><div></div></div><div class="balken-text">Verbinde …</div></div>`);
  $("b", d).textContent = t.titel;
  const f = fenster({ titel: "Demoszene", inhalt: d, breite: 820, id: "assistent", modal: true, knoepfe: [] });
  try {
    const a = await api("/api/demoszene", { ids: [t.id] });
    const erg = await aufgabeAbwarten(a, $(".balken div", d), $(".balken-text", d));
    f._schliessen();
    if (erg.fehler && erg.fehler.length) { meldung("Demoszene", erg.fehler.join("\n"), true); return; }
    await ladeSpiele();
    $$('.fenster[data-id="archiv"]').forEach(x => x._schliessen());
    fertigFenster(erg.ids[0]);
  } catch (e) { f._schliessen(); meldung("Demoszene", e.message, true); }
}
