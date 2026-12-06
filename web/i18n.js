/* ================================================================ Sprachen der Oberflaeche
   Die Dave Box ist auf Deutsch geschrieben. Laeuft sie in einer anderen Sprache, stellt diese
   Schicht ALLE angezeigten Texte um: jeder Text, der im Woerterbuch (sprachen/<code>.json) steht,
   wird ersetzt – sobald er auf dem Bildschirm erscheint (auch Server-Meldungen).
   Was NICHT im Woerterbuch steht, bleibt wie es ist: Spielnamen, Dateinamen, Namen von Freunden.
   Elemente mit class="kein-tr" (z. B. Spielname auf der Kachel) werden nie angefasst.

   Woerterbuch:  { "texte":  { "Deutscher Text": "English text", ... },
                   "muster": [ ["Lade (.+) herunter", "Downloading $1"], ... ] }
   Muster sind JS-Regex ohne ^/$ (werden ganz verglichen). Fangen sie selbst ein Wort aus "texte"
   ein (z. B. ein Genre), wird das mit uebersetzt – alles andere ($1 = Spielname) bleibt. */

const I18N = { lang: "de", texte: null, muster: [], fertig: false };

function tr(text) {
  if (I18N.lang === "de" || !I18N.texte || typeof text !== "string") return text;
  const m = text.match(/^(\s*)([\s\S]*?)(\s*)$/);
  const kern = m[2].replace(/\s+/g, " ");
  if (!kern) return text;
  // Bruchstueck ohne Buchstaben neben einem Namen, z. B. „ <b>Doom</b> “ -> englische Anfuehrungszeichen
  if (!/[A-Za-zÄÖÜäöüß]/.test(kern)) return /[„“‚‘]/.test(text) ? text.replace(/“/g, "”").replace(/„/g, "“").replace(/‘/g, "’").replace(/‚/g, "‘") : text;
  const neu = trKern(kern);
  return neu === null ? text : m[1] + neu + m[3];
}

function trKern(kern) {
  if (Object.prototype.hasOwnProperty.call(I18N.texte, kern)) return I18N.texte[kern];
  for (const [re, ersatz] of I18N.muster) {
    const t = kern.match(re);
    if (t) return ersatz.replace(/\$(\d)/g, (_, i) => {
      const g = t[+i] ?? "";
      return Object.prototype.hasOwnProperty.call(I18N.texte, g) ? I18N.texte[g] : g;
    });
  }
  // "1997 · Strategie", "Tastatur / Gamepad" -> Teile einzeln
  for (const trenner of [" · ", " – ", " | "]) {
    if (kern.includes(trenner)) {
      let geaendert = false;
      const teile = kern.split(trenner).map(x => { const y = trKern(x.trim()); if (y !== null) geaendert = true; return y ?? x; });
      if (geaendert) return teile.join(trenner);
    }
  }
  // "Text:" / "Text …" / "Text?" mit Satzzeichen am Ende, das im Woerterbuch fehlt
  const z = kern.match(/^(.*?)(\s*(?:…|\.\.\.|:|!|\?))$/);
  if (z && z[1] && Object.prototype.hasOwnProperty.call(I18N.texte, z[1])) return I18N.texte[z[1]] + z[2];
  return null;
}

const I18N_ATTRIBUTE = ["title", "placeholder", "aria-label", "alt", "data-tipp"];

function trKnoten(n) {
  if (n.nodeType === 3) {
    const p = n.parentElement;
    if (!p || p.closest(".kein-tr, script, style, textarea, [contenteditable]")) return;
    const neu = tr(n.data);
    if (neu !== n.data) n.data = neu;
  } else if (n.nodeType === 1) {
    if (n.matches(".kein-tr, script, style, textarea")) return;
    for (const a of I18N_ATTRIBUTE) {
      const v = n.getAttribute(a);
      if (v) { const neu = tr(v); if (neu !== v) n.setAttribute(a, neu); }
    }
    if (n.tagName === "INPUT" && (n.type === "button" || n.type === "submit") && n.value) {
      const neu = tr(n.value); if (neu !== n.value) n.value = neu;
    }
    for (const k of n.childNodes) trKnoten(k);
  }
}

async function i18nStarten() {
  let lang = localStorage.getItem("davebox-sprache") || "de";
  try { lang = (await (await fetch("/api/einstellungen")).json()).sprache || lang; } catch (e) {}
  localStorage.setItem("davebox-sprache", lang);
  I18N.lang = lang;
  document.documentElement.lang = lang;
  if (lang === "de") return;
  try {
    const w = await (await fetch(`/sprachen/${lang}.json`, { cache: "no-store" })).json();
    I18N.texte = w.texte || {};
    I18N.muster = (w.muster || []).map(([q, z]) => [new RegExp("^(?:" + q + ")$"), z]);
  } catch (e) { console.warn("Sprache fehlt:", lang, e); return; }
  trKnoten(document.body);
  document.title = tr(document.title);
  new MutationObserver(liste => {
    for (const m of liste) {
      if (m.type === "characterData") trKnoten(m.target);
      else if (m.type === "attributes") {
        const v = m.target.getAttribute(m.attributeName);
        if (v && !m.target.closest(".kein-tr")) { const neu = tr(v); if (neu !== v) m.target.setAttribute(m.attributeName, neu); }
      }
      else m.addedNodes.forEach(trKnoten);
    }
  }).observe(document.body, { childList: true, subtree: true, characterData: true,
                              attributes: true, attributeFilter: I18N_ATTRIBUTE });
}
i18nStarten();

// Sprache wechseln: neu laden, damit wirklich alles (auch schon Gezeichnetes) umgestellt ist
function i18nWechseln(lang) {
  localStorage.setItem("davebox-sprache", lang);
  setTimeout(() => location.reload(), 250);
}
