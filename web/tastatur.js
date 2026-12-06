/* ================================================================ Bildschirmtastatur
   Fuer alle, die nur mit dem Gamepad (oder dem Finger) spielen: Texte eintippen ohne echte Tastatur.
   - geht von selbst auf, wenn ein Textfeld den Fokus bekommt und zuletzt das Gamepad benutzt wurde
     (oder man mit dem Finger in ein Textfeld tippt)
   - Gamepad X: Tastatur fuer das Textfeld im vorderen Fenster (bzw. das Suchfeld);
     Select schliesst, X danach springt zum naechsten Feld
   - in der Tastatur: Steuerkreuz waehlen, A tippen, B loeschen, X Leerzeichen, Y gross/klein,
     LB/RB Schreibmarke bewegen, Start fertig, Select schliessen
   Deutsche Tastenlage (QWERTZ mit Umlauten); die Tasten werden nicht uebersetzt (kein-tr). */
"use strict";

const tastatur = (() => {
  const REIHEN = {
    abc: [
      "1 2 3 4 5 6 7 8 9 0 ß",
      "q w e r t z u i o p ü",
      "a s d f g h j k l ö ä",
      "⇧ y x c v b n m - . ⌫",
      "?123 @ ␣ ◀ ▶ ✓",
    ],
    sym: [
      "1 2 3 4 5 6 7 8 9 0 ?",
      "! \" § $ % & / ( ) = +",
      "# * ' : ; _ < > \\ € ~",
      "abc , . | ^ ° [ ] { } ⌫",
      "abc @ ␣ ◀ ▶ ✓",
    ],
  };
  const NAMEN = { "␣": "Leertaste", "✓": "✓ Fertig", "⌫": "⌫", "⇧": "⇧", "?123": "?123", "abc": "abc", "◀": "◀", "▶": "▶",
    "⇡": "↑", "⇣": "↓", "⇠": "←", "⇢": "→" };
  // Spiel-Modus (Tastatur fuer ein laufendes DOS-Spiel): oben eine Reihe DOS-Tasten, die sofort ans Spiel gehen
  const DOS_REIHE = "Esc Tab F1 F2 F3 F4 F5 F10 ⇡ ⇣ ⇠ ⇢";
  const DOS_TASTEN = { Esc: "esc", Tab: "tab", F1: "f1", F2: "f2", F3: "f3", F4: "f4", F5: "f5", F10: "f10",
    "⇡": "hoch", "⇣": "runter", "⇠": "links", "⇢": "rechts" };
  let spielModus = false;
  const reihenListe = () => (spielModus ? [DOS_REIHE] : []).concat(REIHEN[modus]);

  let feld = null, zuletzt = null, modus = "abc", gross = false, feststell = false, wahl = { r: 1, s: 0 };
  let letztesGeraet = "", geraetZeit = 0, panel = null;

  // Grossbuchstabe – aber nur, wenn daraus wieder EIN Zeichen wird (ß bleibt ß statt „SS“)
  const hoch = t => { const u = t.toUpperCase(); return u.length === 1 ? u : t; };

  const textArt = el => el && ((el.tagName === "INPUT" && /^(text|search|password|email|url|tel|number)$/i.test(el.type || "text")) ||
    el.tagName === "TEXTAREA") && !el.disabled && !el.readOnly;

  function bauen() {
    if (panel) return panel;
    panel = document.createElement("div");
    panel.id = "bildtastatur"; panel.className = "versteckt";
    panel.innerHTML = `<div class="bt-kopf"><span class="bt-was"></span><div class="bt-vorschau kein-tr"></div></div>
      <div class="bt-tasten"></div>
      <div class="bt-hilfe">Gamepad: A tippen · B löschen · X Leerzeichen · Y groß/klein · LB/RB Schreibmarke · Start fertig</div>`;
    // Klicks auf die Tastatur duerfen dem Textfeld den Fokus nicht wegnehmen
    panel.addEventListener("pointerdown", e => e.preventDefault());
    ($("#buehne") || document.body).appendChild(panel);
    return panel;
  }

  function zeichnen() {
    const p = bauen(), box = $(".bt-tasten", p);
    box.innerHTML = "";
    reihenListe().forEach((reihe, r) => {
      const zeile = document.createElement("div"); zeile.className = "bt-reihe" + (spielModus && r === 0 ? " bt-dos" : "");
      reihe.split(" ").forEach((t, s) => {
        const b = document.createElement("button");
        b.className = "bt-taste" + (t === "␣" || t === "✓" ? "" : " kein-tr"); b.dataset.t = t; b.dataset.r = r; b.dataset.s = s;
        if (t.length > 1 || "␣✓⌫⇧◀▶".includes(t)) b.classList.add("bt-sonder");
        if (t === "␣") b.classList.add("bt-leer");
        if (t === "✓") b.classList.add("bt-fertig");
        if (t === "⇧" && (gross || feststell)) b.classList.add("an");
        if (t === "⇧" && feststell) b.classList.add("fest");
        b.textContent = (t === "✓" && spielModus ? "↵ Senden" : NAMEN[t]) || ((gross || feststell) && t.length === 1 ? hoch(t) : t);
        b.onclick = () => { wahl = { r, s }; markieren(); druecken(t); };
        zeile.appendChild(b);
      });
      box.appendChild(zeile);
    });
    markieren();
  }

  function markieren() {
    const reihen = reihenListe();
    wahl.r = Math.max(0, Math.min(reihen.length - 1, wahl.r));
    wahl.s = Math.max(0, Math.min(reihen[wahl.r].split(" ").length - 1, wahl.s));
    $$(".bt-taste", panel).forEach(b => b.classList.toggle("fokus", +b.dataset.r === wahl.r && +b.dataset.s === wahl.s));
  }

  function vorschau() {
    if (!panel || !feld) return;
    const v = feld.value || "", pw = feld.type === "password";
    const pos = feld.selectionStart ?? v.length;
    const zeig = t => (pw ? "•".repeat(t.length) : t);
    const d = $(".bt-vorschau", panel); d.innerHTML = "";
    const a = document.createElement("span"); a.textContent = zeig(v.slice(0, pos));
    const c = document.createElement("i"); c.className = "bt-marke";
    const b = document.createElement("span"); b.textContent = zeig(v.slice(pos));
    d.append(a, c, b);
    if (!v) { const ph = document.createElement("span"); ph.className = "bt-platzhalter"; ph.textContent = feld.placeholder || ""; d.appendChild(ph); }
    // Beschriftung: Label des Feldes, sonst Fenstertitel
    const lab = (feld.labels && feld.labels[0] && feld.labels[0].textContent) || feld.getAttribute("aria-label") ||
      feld.closest(".fenster")?.querySelector(".titel-text")?.textContent || "";
    $(".bt-was", panel).textContent = lab.trim();
  }

  /* ---------- Text ins Feld schreiben (wie echtes Tippen: Ereignis "input") ---------- */
  function feldHolen() {
    if (feld && feld.isConnected) return feld;
    // manche Felder werden beim Tippen neu gezeichnet (Suche) -> das neue Feld mit Fokus nehmen
    const a = document.activeElement;
    if (textArt(a)) { feld = a; return feld; }
    if (feld && feld.id) { const n = document.getElementById(feld.id); if (textArt(n)) { feld = n; return feld; } }
    return null;
  }

  function einfuegen(text, loeschen = 0) {
    const f = feldHolen(); if (!f) return schliessen();
    const v = f.value || "";
    let a, e;
    try { a = f.selectionStart; e = f.selectionEnd; } catch (x) { a = e = null; }
    if (a == null) { a = e = v.length; }
    if (loeschen && a === e) a = Math.max(0, a - loeschen);     // Ruecktaste: Zeichen vor der Marke
    const neu = v.slice(0, a) + text + v.slice(e);
    const max = f.maxLength > 0 ? f.maxLength : Infinity;
    if (neu.length > max) return klang.fehler && klang.fehler();
    f.value = neu;
    const pos = a + text.length;
    try { f.setSelectionRange(pos, pos); } catch (x) { /* number-Felder kennen das nicht */ }
    f.dispatchEvent(new Event("input", { bubbles: true }));
    f.dispatchEvent(new Event("change", { bubbles: true }));
    setTimeout(() => { feldHolen(); try { feld.setSelectionRange(pos, pos); } catch (x) { /* egal */ } vorschau(); }, 0);
    vorschau();
  }

  function marke(d) {
    const f = feldHolen(); if (!f) return;
    try { const p = Math.max(0, Math.min(f.value.length, (f.selectionStart ?? f.value.length) + d)); f.setSelectionRange(p, p); } catch (x) { /* egal */ }
    vorschau();
  }

  function druecken(t) {
    klang.wahl && klang.wahl();
    if (spielModus && DOS_TASTEN[t]) {                  // DOS-Taste: Text + diese Taste gehen sofort ans Spiel
      const f = feldHolen();
      if (f) f.dispatchEvent(new CustomEvent("spieltaste", { detail: DOS_TASTEN[t], bubbles: true }));
      return;
    }
    switch (t) {
      case "⌫": return einfuegen("", 1);
      case "␣": return einfuegen(" ");
      case "◀": return marke(-1);
      case "▶": return marke(1);
      case "✓": return fertig();
      case "?123": modus = "sym"; return zeichnen();
      case "abc": modus = "abc"; return zeichnen();
      case "⇧":
        if (gross && !feststell) feststell = true; else if (feststell) { feststell = false; gross = false; } else gross = true;
        return zeichnen();
    }
    einfuegen(gross || feststell ? hoch(t) : t);
    if (gross && !feststell) { gross = false; zeichnen(); }
  }

  /* ---------- oeffnen / schliessen ---------- */
  function oeffnen(f) {
    if (!textArt(f)) return;
    feld = f;
    const p = bauen();
    if (p.classList.contains("versteckt") || spielModus !== (f.dataset.spiel === "1")) {
      spielModus = f.dataset.spiel === "1";
      modus = "abc"; feststell = false; wahl = { r: spielModus ? 2 : 1, s: 0 };
      gross = !f.value && f.type !== "password" && f.type !== "email" && !/such/i.test(f.id + f.className);   // Namen beginnen meist gross
      zeichnen();
      p.classList.remove("versteckt");
      klang.auf && klang.auf();
    }
    if (document.activeElement !== f) { try { f.focus({ preventScroll: true }); } catch (x) { f.focus(); } }
    vorschau();
  }

  function schliessen() {
    if (!panel || panel.classList.contains("versteckt")) return;
    panel.classList.add("versteckt");
    klang.zu && klang.zu();
    const f = feld; feld = null; zuletzt = f;
    if (f && f.isConnected && document.activeElement === f) f.blur();
  }

  /** Fertig = wie Enter auf der echten Tastatur (suchen, verbinden, bestaetigen …) */
  function fertig() {
    const f = feldHolen();
    schliessen();
    if (f) f.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true }));
  }

  const offen = () => !!panel && !panel.classList.contains("versteckt");

  /** Gamepad X: Textfeld im vorderen Fenster (oder das Suchfeld) – nochmal X springt zum naechsten Feld */
  function fuerVorne() {
    const f = typeof vordersteFenster === "function" && vordersteFenster();
    const felder = f ? $$("input, textarea", f).filter(x => textArt(x) && x.offsetParent !== null)
      : [$("#suchfeld")].filter(textArt);
    if (!felder.length) {
      if (!f && typeof sucheOeffnen === "function") { sucheOeffnen(); setTimeout(() => { const s = $("#suchfeld"); if (s) oeffnen(s); }, 80); }
      return;
    }
    const i = felder.indexOf(feld || zuletzt);
    oeffnen(felder[(i + 1) % felder.length]);
  }

  /** Bedienung mit dem Gamepad, solange die Tastatur offen ist */
  function pad(k) {
    const reihen = reihenListe().map(r => r.split(" "));
    const mitte = (r, s) => { const b = $(`.bt-taste[data-r="${r}"][data-s="${s}"]`, panel); if (!b) return 0; const q = b.getBoundingClientRect(); return q.left + q.width / 2; };
    const senkrecht = d => {
      const x = mitte(wahl.r, wahl.s), r = (wahl.r + d + reihen.length) % reihen.length;
      let best = 0, abst = Infinity;
      reihen[r].forEach((_, s) => { const a = Math.abs(mitte(r, s) - x); if (a < abst) { abst = a; best = s; } });
      wahl = { r, s: best };
    };
    switch (k) {
      case "links": wahl.s = (wahl.s - 1 + reihen[wahl.r].length) % reihen[wahl.r].length; break;
      case "rechts": wahl.s = (wahl.s + 1) % reihen[wahl.r].length; break;
      case "hoch": senkrecht(-1); break;
      case "runter": senkrecht(1); break;
      case "a": { const b = $(".bt-taste.fokus", panel); if (b) druecken(b.dataset.t); return; }
      case "b": return druecken("⌫");
      case "x": return druecken("␣");
      case "y": return druecken("⇧");
      case "lb": return marke(-1);
      case "rb": return marke(1);
      case "start": return fertig();
      case "select": return schliessen();
      default: return;
    }
    klang.wahl && klang.wahl();
    markieren();
  }

  /* ---------- automatisch oeffnen ---------- */
  function geraet(art) {
    letztesGeraet = art; geraetZeit = Date.now();
    document.documentElement.classList.toggle("pad", art === "pad");     // Gamepad-Hilfezeile nur dann zeigen
  }
  addEventListener("keydown", e => {
    if (!e.isTrusted) return;
    if (offen() && e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); schliessen(); return; }
    geraet("tasten");
    if (offen() && e.key.length === 1) schliessen();        // echte Tastatur da -> Bildschirmtastatur weg
  }, true);
  addEventListener("pointerdown", e => {
    if (panel && panel.contains(e.target)) return;
    geraet(e.pointerType === "touch" ? "finger" : "maus");
    if (e.pointerType === "touch" && textArt(e.target)) setTimeout(() => oeffnen(e.target), 0);
    else if (offen() && !textArt(e.target)) schliessen();
  }, true);
  let fokusVorher = null;
  function fokusNeu(ziel) {
    fokusVorher = ziel;
    if (!textArt(ziel)) return;
    if (offen()) { feld = ziel; vorschau(); return; }
    if ((letztesGeraet === "pad" || letztesGeraet === "finger") && Date.now() - geraetZeit < 120000) oeffnen(ziel);
  }
  addEventListener("focusin", e => fokusNeu(e.target));
  setInterval(() => {
    // Fokus-Wechsel auch ohne focusin bemerken (das gibt es nicht, solange das Browserfenster selbst keinen Fokus hat)
    if (document.activeElement !== fokusVorher) fokusNeu(document.activeElement);
    // Fenster mit dem Feld geschlossen? Dann Tastatur auch zu.
    if (offen() && !feldHolen()) schliessen();
  }, 300);

  return { oeffnen, schliessen, offen, pad, fuerVorne, padBenutzt: () => geraet("pad") };
})();

/* ---------- Tastatur fuer ein laufendes DOS-Spiel ----------
   Gamepad Select + X im Spiel (oder „⌨ Tastatur“ in der Pause): das Spiel haelt an, hier tippt man den Text.
   „↵ Senden“ schickt Text + Enter, die DOS-Tasten oben (Esc, F1 …, Pfeile) schicken Text + diese Taste –
   die Dave Box laesst das Spiel weiterlaufen und tippt alles als echte Tastendruecke hinein. */
let spielTastaturOffen = null;

function spielTastatur(l) {
  if (spielTastaturOffen && spielTastaturOffen.isConnected) return spielTastaturOffen;
  const d = el(`<div class="spieltastatur">
      <div class="st-text">Tippe hier, was das Spiel bekommen soll – z. B. einen Namen für den Spielstand.
        „↵ Senden“ schickt den Text mit Enter, die Tasten oben (Esc, F1 …, Pfeile) schicken ihn mit dieser Taste.</div>
      <input type="text" class="st-feld kein-tr" data-spiel="1" maxlength="200" autocomplete="off" spellcheck="false">
      <div class="st-status"></div>
    </div>`);
  const ein = $(".st-feld", d), status = $(".st-status", d);
  let fertig = false;
  const senden = async (extra) => {
    if (fertig) return false;
    fertig = true;
    status.textContent = "Das Spiel läuft weiter – ich tippe …";
    tastatur.schliessen();
    try { await api("/api/spieltastatur", { aktion: "senden", text: ein.value, ...extra }); }
    catch (e) { meldung("Tastatur", e.message, true); }
    f._schliessen();
    return false;
  };
  const f = fenster({
    id: "spieltastatur", titel: `⌨ Tastatur für „${l.name}“`, inhalt: d, breite: 820, modal: true,
    knoepfe: [
      { text: "↵ Senden", haupt: true, aktion: () => senden({ enter: true }) },
      { text: "Ohne Enter senden", aktion: () => senden({}) },
      { text: "Abbrechen" },
    ],
    beimSchliessen: () => {
      spielTastaturOffen = null;
      tastatur.schliessen();
      if (!fertig && !f._ohneMeldung) { fertig = true; api("/api/spieltastatur", { aktion: "zu" }).catch(() => {}); }
    },
  });
  ein.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); senden({ enter: true }); } });
  ein.addEventListener("spieltaste", e => senden({ taste: e.detail }));
  spielTastaturOffen = f;
  // Fenster sitzt oben, damit die Tastatur darunter Platz hat
  f.style.top = "40px";
  setTimeout(() => tastatur.oeffnen(ein), 60);
  return f;
}

function spielTastaturZu() {
  if (spielTastaturOffen && spielTastaturOffen.isConnected) {
    const f = spielTastaturOffen; spielTastaturOffen = null;
    // der Server hat schon weitergespielt -> beim Schliessen nichts mehr schicken
    f._ohneMeldung = true; tastatur.schliessen(); f._schliessen();
  }
}
