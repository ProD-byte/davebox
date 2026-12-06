/* ================================================================ Spielhilfe
   Wenn ein Spiel gleich nach dem Start abbricht: verstaendlich sagen, was los ist,
   den letzten DOS-Bildschirm zeigen und eine Loesung per Knopfdruck anbieten.
   Ausserdem: Spielzeit huebsch formatieren ("vor 3 Tagen", "2 Std. 10 Min."). */

const HILFE_KNOEPFE = {
  setup: "Setup starten",
  langsamer: "Langsamer starten",
  loadfix: "Mit Speicher-Trick starten",
};

/** b: Bericht vom Server ({id, name, grund, rat, loesung, meldung, bildschirm}); probe: beim Hinzufuegen */
function absturzFenster(b, probe) {
  klang.fehler();
  const d = el(`<div class="absturz">
      <div class="absturz-kopf"><img class="sym"><div><b class="absturz-grund"></b><div class="absturz-rat"></div></div></div>
      <div class="absturz-schirm-titel">Das stand zuletzt auf dem DOS-Bildschirm:</div>
      <pre class="absturz-schirm kein-tr"></pre>
    </div>`);
  $("img", d).src = SYMBOLE.aus;
  $(".absturz-grund", d).textContent = b.grund;
  $(".absturz-rat", d).textContent = b.rat || "";
  const schirm = $(".absturz-schirm", d);
  const zeilen = b.bildschirm || [];
  if (!zeilen.length) { schirm.remove(); $(".absturz-schirm-titel", d).remove(); }
  zeilen.forEach(z => {
    const span = document.createElement("span");
    span.textContent = z + "\n";
    if (b.meldung && z.includes(b.meldung)) span.className = "absturz-zeile";
    schirm.appendChild(span);
  });
  const knoepfe = [];
  if (b.loesung && HILFE_KNOEPFE[b.loesung]) {
    knoepfe.push({ text: HILFE_KNOEPFE[b.loesung], haupt: true, aktion: async () => {
      try {
        if (b.loesung === "setup") await api("/api/start", { id: b.id, modus: "setup" });
        else await api("/api/hilfe", { id: b.id, loesung: b.loesung });
      } catch (e) { meldung(b.name, e.message, true); }
    } });
  }
  if (!probe) knoepfe.push({ text: "Nochmal starten", aktion: async () => {
    try { await api("/api/start", { id: b.id }); } catch (e) { meldung(b.name, e.message, true); }
  } });
  // Erster Start klappt nicht: die KI kann das Spiel selbst einrichten
  knoepfe.push({ id: "ki-inst", text: "🤖 KI installiert für mich", aktion: () => { kiInstallieren(b.id); } });
  knoepfe.push({ text: "Schließen" });
  const titel = probe ? `„${b.name}“ startet noch nicht richtig` : `„${b.name}“ hat sofort aufgehört`;
  const f = fenster({ titel, inhalt: d, breite: 860, modal: true, id: "absturz", knoepfe });
  const kiKnopf = $('[data-k="ki-inst"]', f);
  kiKnopf.classList.add("versteckt");
  if (typeof kiVerfuegbar === "function") kiVerfuegbar().then(da => kiKnopf.classList.toggle("versteckt", !da));
  return f;
}

/** Nach "Spiel hinzufuegen": Ergebnis der unsichtbaren Startprobe melden. */
function probeErgebnis(name, probe) {
  if (!probe) return;
  if (probe.ok === false) return absturzFenster(probe, true);
  if (probe.ok && probe.angepasst && probe.angepasst.length) {
    meldung("Spiel hinzufügen", `Ich habe „${name}“ kurz ausprobiert. Es lief erst nicht – mit ` +
      probe.angepasst.join(" und ") + " klappt es jetzt. Das ist schon fest eingestellt.");
  }
}

/* ---------- Spielzeit ---------- */
function dauerText(sek) {
  const min = Math.round(sek / 60);
  if (min < 60) return `${Math.max(1, min)} Min.`;
  const std = Math.floor(min / 60), rest = min % 60;
  return rest ? `${std} Std. ${rest} Min.` : `${std} Std.`;
}

function zuletztText(ts) {
  if (!ts) return "";
  const jetzt = new Date(), dann = new Date(ts * 1000);
  const tage = Math.round((new Date(jetzt.toDateString()) - new Date(dann.toDateString())) / 86400000);
  if (tage <= 0) return "heute";
  if (tage === 1) return "gestern";
  if (tage < 7) return `vor ${tage} Tagen`;
  if (tage < 14) return "letzte Woche";
  if (tage < 60) return `vor ${Math.round(tage / 7)} Wochen`;
  return `vor ${Math.round(tage / 30)} Monaten`;
}
