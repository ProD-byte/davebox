/* ================================================================ Suche in den eigenen Spielen
   🔍 vorne in der Reiterleiste (oder Strg+F / „/“) oeffnet ein Suchfeld; die Kacheln zeigen sofort,
   was passt (Name, Art, Jahr – Gross/Klein, Umlaute und Satzzeichen egal).
   Weiss man den Namen nicht genau („das mit dem Zauberer und dem Turm“), hilft „🤖 KI fragen“:
   die KI waehlt NUR aus den Spielen dieser Dave Box aus. */
"use strict";

zustand.suche = null;          // null = Suchfeld zu, sonst der Suchtext
zustand.sucheIds = null;       // Ergebnis der KI (Liste von Spiel-IDs) oder null
let sucheKiDa = false, sucheInfo = "";

const suchNorm = t => (t || "").toString().toLowerCase()
  .replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss")
  .normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, " ").trim();

function suchTreffer() {
  if (zustand.sucheIds) return zustand.sucheIds.map(id => zustand.spiele.find(s => s.id === id)).filter(Boolean);
  const worte = suchNorm(zustand.suche).split(" ").filter(Boolean);
  const alle = [...zustand.spiele].sort((a, b) => a.name.localeCompare(b.name, "de"));
  if (!worte.length) return alle;
  return alle.filter(s => {
    const heu = suchNorm([s.name, s.genre, s.jahr, s.gruppe].filter(Boolean).join(" "));
    const kompakt = heu.replace(/ /g, "");
    return worte.every(w => heu.includes(w) || kompakt.includes(w));
  });
}

function sucheOeffnen() {
  if (zustand.suche != null) { $("#suchfeld")?.focus(); return; }
  klang.klick();
  zustand.suche = ""; zustand.sucheIds = null; sucheInfo = ""; zustand.seite = 0; zustand.gewaehlt = 0;
  api("/api/ki").then(st => { sucheKiDa = !!st.da; if (zustand.suche != null) zeichneFilter(); }).catch(() => {});
  zeichneAlles();
  setTimeout(() => $("#suchfeld")?.focus(), 30);
}

function sucheZu() {
  if (zustand.suche == null) return;
  klang.zu();
  zustand.suche = null; zustand.sucheIds = null; sucheInfo = ""; zustand.seite = 0; zustand.gewaehlt = 0;
  zeichneAlles();
}

async function sucheKi() {
  const text = (zustand.suche || "").trim();
  if (!text) { $("#suchfeld")?.focus(); return; }
  sucheInfo = "🤖 Die KI schaut in deine Spiele …"; zeichneFilter();
  try {
    const v = await kiFrage({ aufgabe: "eigene", text });
    if (zustand.suche == null) return;
    zustand.sucheIds = v.ids; zustand.seite = 0; zustand.gewaehlt = 0;
    sucheInfo = "🤖 " + (v.erklaerung || (v.ids.length ? "Das könnte es sein:" : "Keins deiner Spiele passt dazu."));
  } catch (e) { sucheInfo = "🤖 " + e.message; }
  zeichneAlles();
}

/** Wird von zeichneFilter() gerufen. Gibt true zurueck, wenn statt der Reiter das Suchfeld gezeichnet wurde. */
function suchLeiste(f) {
  if (zustand.suche == null) {
    const b = el(`<button class="chip such-chip" title="Spiel suchen (Strg + F)">🔍</button>`);
    b.onclick = sucheOeffnen;
    f.appendChild(b);
    return false;
  }
  const hatteFokus = document.activeElement && document.activeElement.id === "suchfeld";
  const pos = hatteFokus ? document.activeElement.selectionStart : null;
  const z = el(`<div class="such-zeile">
      <span class="such-lupe">🔍</span>
      <input id="suchfeld" type="text" class="such-eingabe" placeholder="Spiel suchen – Name, Art oder Jahr" autocomplete="off" spellcheck="false">
      <button class="chip such-ki">🤖 KI fragen</button>
      <span class="such-info"></span>
      <button class="chip such-zu" title="Suche schließen">✕</button>
    </div>`);
  const ein = $("input", z);
  ein.value = zustand.suche;
  ein.oninput = () => {
    zustand.suche = ein.value; zustand.sucheIds = null; zustand.seite = 0; zustand.gewaehlt = 0;
    if (sucheInfo) { sucheInfo = ""; $(".such-info", z).textContent = ""; }
    zeichneRaster();
  };
  ein.onkeydown = e => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); sucheZu(); }
    else if (e.key === "Enter" && !suchTreffer().length && sucheKiDa) { e.preventDefault(); e.stopPropagation(); sucheKi(); }
  };
  $(".such-ki", z).classList.toggle("versteckt", !sucheKiDa);
  $(".such-ki", z).onclick = sucheKi;
  $(".such-zu", z).onclick = sucheZu;
  $(".such-info", z).textContent = sucheInfo;
  f.appendChild(z);
  if (hatteFokus) { ein.focus(); ein.setSelectionRange(pos, pos); }
  return true;
}

/** Leere Trefferliste: Hinweis + (wenn eine KI eingerichtet ist) grosser Knopf „KI fragen“. */
function suchLeer(r) {
  const d = el(`<div class="leer-hinweis such-leer"><div></div></div>`);
  $("div", d).textContent = zustand.sucheIds ? "Die KI hat keins deiner Spiele gefunden."
    : `Kein Spiel passt zu „${zustand.suche}“.`;
  if (sucheKiDa && !zustand.sucheIds && zustand.suche.trim()) {
    const b = el(`<button class="knopf haupt">🤖 KI fragen – welches Spiel meine ich?</button>`);
    b.onclick = sucheKi;
    d.appendChild(b);
  }
  r.appendChild(d);
}

// Strg+F oder „/“ oeffnet die Suche (nicht, wenn ein Fenster vorne liegt oder man gerade tippt)
addEventListener("keydown", e => {
  if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return;
  if (typeof vordersteFenster === "function" && vordersteFenster()) return;
  if ((e.key === "f" && (e.ctrlKey || e.metaKey)) || e.key === "/") { e.preventDefault(); sucheOeffnen(); }
}, true);
