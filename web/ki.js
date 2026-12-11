/* ================================================================ KI-Helfer (Einstellungen)
   Anmelden bei einer KI direkt in der Dave Box – fuer den Knopf „KI fragen“ beim Spiel-Hinzufuegen.
   Claude: mit dem Claude-Konto (Link oeffnen, Code eintippen) oder mit einem API-Schluessel.
   ChatGPT / Gemini: mit API-Schluessel, Modell waehlbar. Eine davon ist „die“ KI der Box.
   Die Arbeit machen ki_helfer.py / ki_andere.py ueber /api/ki. Schluessel kommen nie zurueck zur Seite. */
"use strict";

// kleiner Roboterkopf
SYMBOLE.ki = sprite([
  ".......kk.......", ".......ky.......", "...kkkkkkkkkk...", "..kssssssssssk..", "..ksbbssssbbsk..",
  ".kksbcbsssbcbskk", ".kksbbssssbbskk.", "..kssssssssssk..", "..ksskkkkkkssk..", "..kssswwwwsssk..",
  "..kssssssssssk..", "...kkkkkkkkkk...", ".....kddddk.....", "...kkddddddkk...", "..kddddddddddk..", "..kkkkkkkkkkkk.."]);

/** Kleine KI-Frage (Suche) als Hintergrund-Aufgabe: wartet und gibt das Ergebnis zurueck. */
async function kiFrage(daten) {
  let a = await api("/api/ki", daten);
  while (!a.fertig) {
    await new Promise(r => setTimeout(r, 400));
    a = await api("/api/aufgabe?id=" + a.id);
  }
  if (a.fehler) throw new Error(a.fehler);
  return a.ergebnis;
}

function kiFenster() {
  const d = el(`<div class="ki-einst">
      <div class="lan-kopf"><img class="sym"><div><b>KI-Helfer.</b>
        Beim Hinzufügen eines Spiels kann eine KI sich die Dateien ansehen und erklären, welches Programm
        installiert und was im Installationsprogramm eingestellt werden muss (Knopf „🤖 KI fragen“).
        <span class="lan-tipp">Wähle Claude, ChatGPT oder Gemini und melde die Dave Box dort an. Jede Frage kostet
        ein wenig Guthaben beim jeweiligen Anbieter.</span></div></div>
      <div class="ki-box"><div class="anzeige-leer">Schaue nach …</div></div>
      <div class="ki-teilen"></div>
    </div>`);
  $(".lan-kopf img", d).src = SYMBOLE.ki;
  const box = $(".ki-box", d);
  const f = fenster({ titel: "KI-Helfer", inhalt: d, breite: 900, id: "ki", knoepfe: [{ text: "Fertig", haupt: true }] });
  let st = null, beschaeftigt = false, reiter = null;
  const NAMEN = { claude: "Claude", openai: "ChatGPT", gemini: "Gemini" };

  async function senden(daten, knopf) {
    if (beschaeftigt) return;
    beschaeftigt = true; box.classList.add("arbeitet");
    const alt = knopf && knopf.textContent;
    if (knopf) { knopf.disabled = true; knopf.textContent = "Bitte warten …"; }
    try { st = await api("/api/ki", daten); malen(); return true; }
    catch (e) {
      if (knopf) { knopf.disabled = false; knopf.textContent = alt; }
      meldung("KI-Helfer", e.message, true);
      api("/api/ki").then(x => { st = x; malen(); }).catch(() => {});   // z. B. abgelaufene Anmeldung neu zeigen
      return false;
    }
    finally { beschaeftigt = false; box.classList.remove("arbeitet"); }
  }

  // Reiter oben: Claude | ChatGPT | Gemini (✓ = angemeldet, ★ = wird benutzt)
  function reiterZeichnen() {
    reiter = reiter || (NAMEN[st.aktiv] ? st.aktiv : "claude");
    const leiste = el(`<div class="ki-reiter"></div>`);
    Object.entries(NAMEN).forEach(([id, name]) => {
      const an = id === "claude" ? st.claude_da : st.andere[id].angemeldet;
      const b = el(`<button class="knopf"></button>`);
      b.textContent = (st.aktiv === id ? "★ " : an ? "✓ " : "") + name;
      b.classList.toggle("an", reiter === id);
      b.onclick = () => { reiter = id; malen(); };
      leiste.appendChild(b);
    });
    box.appendChild(leiste);
  }

  // „Diese KI benutzen“ bzw. „wird benutzt“
  function benutzenZeile(id, ziel) {
    if (st.aktiv === id) { ziel.appendChild(el(`<span class="ki-aktiv">★ wird benutzt</span>`)); return; }
    const b = el(`<button class="knopf haupt">Diese KI benutzen</button>`);
    b.onclick = () => senden({ aktion: "waehlen", anbieter: id }, b);
    ziel.appendChild(b);
  }

  function malenAnderer(id) {
    const a = st.andere[id];
    if (a.angemeldet) {
      const z = el(`<div class="ki-ok"><span class="ki-haken">✓</span><div><b>Angemeldet</b> <span></span>
          <label class="ki-modell">Modell: <select class="eingabe kein-tr"></select></label></div></div>`);
      $("b + span", z).textContent = `bei ${a.name} mit dem API-Schlüssel …${a.ende}`;
      const sel = $("select", z);
      (a.modelle.length ? a.modelle : [a.modell]).forEach(m => sel.appendChild(new Option(m, m)));
      sel.value = a.modell;
      sel.onchange = () => senden({ aktion: "modell", anbieter: id, modell: sel.value });
      const ab = el(`<button class="knopf">Abmelden</button>`);
      ab.onclick = () => senden({ aktion: "abmelden", anbieter: id }, ab);
      benutzenZeile(id, z); z.appendChild(ab);
      box.appendChild(z);
      return;
    }
    const tipp = id === "openai"
      ? "Ein ChatGPT-Abo (Plus/Pro) enthält keinen API-Zugang – der Schlüssel braucht Guthaben bei OpenAI."
      : "Bei Google AI Studio gibt es einen kostenlosen Einstieg mit Grenzen.";
    const sch = el(`<div class="ki-teil">
        <b></b>
        <p>Einen Schlüssel bekommst du unter <span class="kein-tr"></span>. Er bleibt nur auf dieser Dave Box gespeichert.
          <span class="ki-tipp"></span></p>
        <div class="ki-reihe"><input class="eingabe ki-schl" type="password" autocomplete="off" spellcheck="false">
          <button class="knopf haupt ki-schl-ok">Prüfen &amp; speichern</button></div>
      </div>`);
    $("b", sch).textContent = `Bei ${a.name} (${a.firma}) anmelden: API-Schlüssel eingeben`;
    $("p span.kein-tr", sch).textContent = a.schluessel_seite;
    $(".ki-tipp", sch).textContent = tipp;
    const feld = $(".ki-schl", sch), ok = $(".ki-schl-ok", sch);
    feld.placeholder = id === "openai" ? "sk-…" : "AIza…";
    ok.onclick = () => senden({ aktion: "schluessel", anbieter: id, schluessel: feld.value }, ok).then(x => { if (!x) feld.select(); });
    feld.onkeydown = e => { if (e.key === "Enter") ok.click(); };
    box.appendChild(sch);
  }

  function malen() {
    box.innerHTML = "";
    reiterZeichnen();
    if (reiter !== "claude") { malenAnderer(reiter); return; }
    if (st.claude_da) {
      const wie = { konto: "mit deinem Claude-Konto", schluessel: `mit dem API-Schlüssel …${st.ende}`,
                    umgebung: "über die Einstellungen der Box (ANTHROPIC_API_KEY)" }[st.art] || "";
      const z = el(`<div class="ki-ok"><span class="ki-haken">✓</span><div><b>Angemeldet</b> <span></span>
          <small>Modell: <span class="kein-tr"></span></small></div></div>`);
      $("b + span", z).textContent = wie;
      $("small span", z).textContent = st.modell;
      if (st.art !== "umgebung") {
        const ab = el(`<button class="knopf">Abmelden</button>`);
        ab.onclick = () => senden({ aktion: "abmelden" }, ab);
        benutzenZeile("claude", z);
        z.appendChild(ab);
      } else benutzenZeile("claude", z);
      box.appendChild(z);
      return;
    }
    if (!st.modell || /Paket/.test(st.grund || "")) {
      box.appendChild(el(`<div class="ki-teil"><b>Nicht verfügbar</b><p></p></div>`));
      $(".ki-teil p", box).textContent = st.grund;
      return;
    }

    // 1) Claude-Konto
    const konto = el(`<div class="ki-teil">
        <b>Mit Claude-Konto anmelden</b>
        <p>Die Dave Box zeigt dir einen Link. Öffne ihn am Handy oder PC (oder tippe hier drauf),
          melde dich bei Claude an und tippe den angezeigten Code hier ein.</p>
        <div class="ki-reihe"><button class="knopf haupt ki-los">Anmelden</button></div>
      </div>`);
    const an = st.anmeldung;
    if (!st.ant) {
      $(".ki-los", konto).disabled = true;
      $("p", konto).textContent = "Das Anmelde-Werkzeug „ant“ fehlt auf dieser Box – bitte unten den API-Schlüssel nehmen.";
    } else if (an && an.laeuft && an.link) {
      const schritt = el(`<div class="ki-schritt">
          <div class="ki-link-zeile">1. Link öffnen: <a target="_blank" rel="noopener" class="kein-tr"></a></div>
          <div class="ki-reihe">2. Code: <input class="eingabe ki-code" autocomplete="off" spellcheck="false">
            <button class="knopf haupt ki-code-ok">OK</button><button class="knopf ki-abbr">Abbrechen</button></div>
        </div>`);
      const a = $("a", schritt); a.href = an.link; a.textContent = an.link;
      const code = $(".ki-code", schritt), ok = $(".ki-code-ok", schritt);
      ok.onclick = () => senden({ aktion: "code", code: code.value }, ok);
      code.onkeydown = e => { if (e.key === "Enter") ok.click(); };
      $(".ki-abbr", schritt).onclick = () => senden({ aktion: "abbrechen" });
      $(".ki-reihe", konto).replaceWith(schritt);
      setTimeout(() => code.focus(), 50);
    }
    if (an && an.fehler) konto.appendChild(el(`<p class="ki-fehler"></p>`)).textContent = an.fehler;
    const los = $(".ki-los", konto);
    if (los) los.onclick = () => senden({ aktion: "anmelden" }, los);
    box.appendChild(konto);

    // 2) API-Schluessel
    const sch = el(`<div class="ki-teil">
        <b>Oder: API-Schlüssel eingeben</b>
        <p>Einen Schlüssel bekommst du in der Claude Console unter <span class="kein-tr">platform.claude.com → Settings → API Keys</span>.
          Er bleibt nur auf dieser Dave Box gespeichert.</p>
        <div class="ki-reihe"><input class="eingabe ki-schl" type="password" placeholder="sk-ant-…" autocomplete="off" spellcheck="false">
          <button class="knopf ki-schl-ok">Prüfen &amp; speichern</button></div>
      </div>`);
    const feld = $(".ki-schl", sch), sOk = $(".ki-schl-ok", sch);
    sOk.onclick = () => senden({ aktion: "schluessel", schluessel: feld.value }, sOk).then(ok => { if (!ok) feld.select(); });
    feld.onkeydown = e => { if (e.key === "Enter") sOk.click(); };
    box.appendChild(sch);
  }

  api("/api/ki").then(x => { st = x; malen(); })
    .catch(e => { box.innerHTML = ""; box.appendChild(el(`<p class="ki-fehler"></p>`)).textContent = e.message; });

  // ---- KI mit Freunden teilen
  const teil = $(".ki-teilen", d);
  async function teilenMalen(tz) {
    teil.innerHTML = "";
    if (tz.freund && !tz.eigene_ki) box.before(teil); else box.after(teil);
    if (tz.freund && !tz.eigene_ki) {
      const b = el(`<div class="ki-ok ki-geteilt"><span class="ki-haken">✓</span><div><b></b><small>Deine Fragen laufen über die Box deines Freundes – du brauchst keinen eigenen Zugang.</small></div>
          <button class="knopf klein">Nicht mehr benutzen</button></div>`);
      $("b", b).textContent = `Du benutzt die KI von ${tz.freund.box}` + (tz.freund.ki ? ` (${tz.freund.ki})` : "");
      $("button", b).onclick = () => { klang.klick(); teilenSenden({ aktion: "annehmen", von: tz.freund.ich, ja: false })
        .then(() => api("/api/ki").then(x => { st = x; malen(); })); };
      teil.appendChild(b);
      return;
    }
    if (!tz.eigene_ki) return;
    teil.appendChild(el(`<div class="lan-abschnitt">Mit Freunden teilen</div>`));
    teil.appendChild(el(`<p class="ki-teilen-tipp">Freunde ohne eigenen KI-Zugang können deine KI mitbenutzen. Ihre Fragen laufen über diese Box
      und kosten dein Guthaben – dein Schlüssel bzw. deine Anmeldung bleibt hier und wird nie weitergegeben.
      Pro Freund legst du fest, wie viele Fragen am Tag erlaubt sind. Der Freund muss das Angebot auf seiner Box annehmen.</p>`));
    if (tz.firewall === false) {
      const fw = el(`<div class="lan-firewall"><span>Die Windows-Firewall lässt Freunde noch nicht durch. Einmal freigeben (nur fürs Heimnetz/Freunde-Netz):</span><button class="knopf haupt klein">Freigeben</button></div>`);
      $("button", fw).onclick = async e => {
        e.currentTarget.disabled = true; e.currentTarget.textContent = "Bitte bei Windows bestätigen …";
        try { await api("/api/lan/firewall", {}); } catch (err) { meldung("KI teilen", err.message, true); }
        teilenLaden();
      };
      teil.appendChild(fw);
    }
    if (!tz.leute.length) {
      teil.appendChild(el(`<div class="lan-leer">Gerade ist kein Freund online. Sobald eine andere Dave Box an ist, steht sie hier.</div>`));
      return;
    }
    tz.leute.forEach(x => {
      const z = el(`<div class="ki-freund"><i></i><span><b></b><small></small></span>
          <label class="ki-limit">pro Tag <select class="eingabe"></select></label><button class="knopf klein"></button></div>`);
      z.classList.toggle("an", !!x.online);
      z.classList.toggle("frei", !!x.frei);
      $("b", z).textContent = x.box;
      $("small", z).textContent = (x.online ? "online" : "offline") + (!x.frei ? "" : !x.zugestellt
        ? " · Angebot wird zugestellt, sobald die Box an ist" : ` · heute ${x.heute} von ${x.limit} Fragen`);
      const sel = $("select", z);
      [5, 10, 20, 50, 100].forEach(n => sel.appendChild(new Option(n + " Fragen", n)));
      sel.value = String([5, 10, 20, 50, 100].includes(x.limit) ? x.limit : 20);
      sel.onchange = () => teilenSenden({ aktion: "frei", ich: x.ich, an: true, limit: +sel.value });
      $(".ki-limit", z).classList.toggle("versteckt", !x.frei);
      const k = $("button", z);
      k.textContent = x.frei ? "Teilen beenden" : "KI teilen";
      k.classList.toggle("haupt", !x.frei);
      k.onclick = () => { klang.klick(); teilenSenden({ aktion: "frei", ich: x.ich, an: !x.frei, limit: +sel.value }); };
      teil.appendChild(z);
    });
  }
  async function teilenSenden(daten) {
    try { teilenMalen(await api("/api/ki/teilen", daten)); } catch (e) { meldung("KI teilen", e.message, true); }
  }
  async function teilenLaden() {
    try { teilenMalen(await api("/api/ki/teilen")); } catch (e) { /* aeltere Box */ }
  }
  (async function teilenAuffrischen() {
    if (!document.body.contains(f) || f.classList.contains("geht")) return;
    if (!teil.contains(document.activeElement)) await teilenLaden();
    setTimeout(teilenAuffrischen, 5000);
  })();
  return f;
}
