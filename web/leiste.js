/* ================================================================ Taskleiste wie bei Windows
   Unten in der Leiste steht alles, was gerade offen ist – antippen holt es nach vorne, ✕ beendet es:
     - jedes offene Fenster (Einstellungen, Info, Handbuch …); das vorderste erscheint gedrueckt
     - „♫ DOS-Musik“, solange der Player offen ist oder Musik laeuft (✕ = Musik aus und Fenster zu)
     - das laufende bzw. pausierte Spiel steht weiter in #leiste-aufgabe (app.js) und hat dort sein ✕
   Kurze Meldungen und Fragen (modale Fenster) erscheinen nicht – die sind ohnehin gleich wieder weg. */
"use strict";

function leisteOffenZeichnen() {
  let box = $("#leiste-offen");
  if (!box) {
    box = document.createElement("div");
    box.id = "leiste-offen";
    $("#leiste-aufgabe").after(box);
  }
  const eintraege = [];
  const jbFenster = $('.fenster[data-id="jukebox"]:not(.geht)');
  const musik = typeof jukebox !== "undefined" && jukebox.album && jukebox.nr >= 0;
  if (jbFenster || musik) {
    eintraege.push({
      schluessel: "musik", text: (typeof jukeboxSpielt === "function" && jukeboxSpielt() ? "♫ " : "⏸ ") + "DOS-Musik",
      vorne: !!(jbFenster && jbFenster.classList.contains("vorne")),
      oeffnen: () => jbFenster ? nachVorne(jbFenster) : jukeboxFenster(),
      beenden: () => {
        if (jukebox.audio) jukebox.audio.pause();
        jukebox.nr = -1;
        if (jbFenster) jbFenster._schliessen();
        if (typeof jukeboxAnzeigen === "function") jukeboxAnzeigen();
      },
      titel: "DOS-Musik – ✕ hält die Musik an und schließt den Player",
    });
  }
  $$("#fenster-ebene .fenster:not(.geht)").forEach(f => {
    if (f.dataset.modal || f === jbFenster) return;
    const t = ($(".titel-text", f) || {}).textContent || "Fenster";
    eintraege.push({ schluessel: "f:" + (f._leisteNr || (f._leisteNr = ++leisteZaehler)), text: t, vorne: f.classList.contains("vorne"),
                     oeffnen: () => nachVorne(f), beenden: () => f._schliessen(), titel: t + " – ✕ schließt das Fenster" });
  });

  // nur neu zeichnen, wenn sich etwas geaendert hat (sonst flackert es und Klicks gehen verloren)
  const kennung = JSON.stringify(eintraege.map(e => [e.schluessel, e.text, e.vorne]));
  box._eintraege = eintraege;
  if (box._kennung === kennung) return;
  box._kennung = kennung;
  box.innerHTML = "";
  eintraege.forEach((e, i) => {
    const b = el(`<div class="leiste-eintrag knopf kein-tr" role="button" tabindex="0"><span class="le-text"></span>
      <button class="le-zu" aria-label="Beenden">✕</button></div>`);
    $(".le-text", b).textContent = e.text;
    b.title = e.titel;
    b.classList.toggle("gedrueckt", e.vorne);
    b.onclick = ev => {
      const x = box._eintraege[i];
      if (!x) return;
      klang.klick();
      if (ev.target.closest(".le-zu")) x.beenden(); else x.oeffnen();
      setTimeout(leisteOffenZeichnen, 200);
    };
    box.appendChild(b);
  });
}

let leisteZaehler = 0;

/** ✕ fuer das Spiel in der Leiste (laufend oder pausiert): nachfragen, dann beenden */
function leisteSpielKnopf(knopf, l) {
  const zu = el(`<span class="le-zu" role="button" aria-label="Spiel beenden" title="Spiel beenden">✕</span>`);
  knopf.classList.add("leiste-eintrag");
  knopf.appendChild(zu);
  zu.addEventListener("click", ev => {
    ev.stopPropagation();
    klang.klick();
    frage("Spiel beenden", `„${l.name}“ beenden? Nicht gespeicherte Spielstände gehen verloren.`, "Beenden",
      async () => { await api("/api/beenden", {}); versteckeLaeuft(); if (typeof nachInstallation === "function") nachInstallation(); });
  });
}

(function leisteStarten() {
  const st = document.createElement("style");
  st.textContent = `
  #leiste-aufgabe { flex: 0 1 auto; min-width: 0; }
  #leiste-offen { flex: 1; min-width: 0; display: flex; gap: 8px; overflow: hidden; }
  .leiste-eintrag { height: 56px; display: inline-flex; align-items: center; gap: 6px; padding: 0 6px 0 14px; min-width: 120px;
    max-width: 280px; flex: 0 1 auto; font-size: 20px; white-space: nowrap; cursor: pointer; }
  .leiste-eintrag .le-text { overflow: hidden; text-overflow: ellipsis; min-width: 0; flex: 1; text-align: left; }
  .leiste-eintrag .le-zu { flex: none; width: 34px; height: 34px; display: inline-flex; align-items: center; justify-content: center;
    font-size: 18px; padding: 0; border: 2px solid; border-color: var(--grau-hell) var(--schwarz) var(--schwarz) var(--grau-hell);
    background: var(--grau); color: #333; cursor: pointer; }
  .leiste-eintrag .le-zu:hover { background: #c0392b; color: #fff; }
  #leiste-aufgabe .leiste-eintrag { max-width: 360px; }`;
  document.head.appendChild(st);
  const los = () => {
    leisteOffenZeichnen();
    new MutationObserver(() => setTimeout(leisteOffenZeichnen, 0))
      .observe($("#fenster-ebene"), { childList: true, subtree: true, attributes: true, attributeFilter: ["class"] });
    setInterval(leisteOffenZeichnen, 1000);              // Musik an/aus
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", los); else los();
})();
