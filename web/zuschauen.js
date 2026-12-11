/* ================================================================ Freunde schauen zu
   Ein Schalter oeffnet einen kleinen Zuschau-Dienst: Freunde im Heimnetz oder im Freunde-Netz
   oeffnen den Link im Browser und sehen das laufende Spiel live (nur Bild, bedienen koennen sie nichts). */

// Fernseher mit Auge
SYMBOLE.zuschauen = sprite([
  "....k......k....", ".....k....k.....", "......k..k......", "kkkkkkkkkkkkkkkk",
  "kppppppppppppppk", "kppppwwwwwwppppk", "kpppwwkkkkwwpppk", "kppwwkkcckkwwppk",
  "kppwwkkcckkwwppk", "kpppwwkkkkwwpppk", "kppppwwwwwwppppk", "kppppppppppppprk",
  "kkkkkkkkkkkkkkkk", "...kk......kk...", "..kkkk....kkkk..", "................"]);

MENUE_SYMBOLE.zuschauen = "zuschauen";
MENUE_AKTIONEN.zuschauen = () => zuschauFenster();

/* kleines LIVE-Schild oben rechts, solange Zuschauen an ist */
const zuschauSchild = (() => {
  let s = null, zeit = null;
  function malen(st) {
    if (!st || !st.an) { if (s) { s.remove(); s = null; } return; }
    if (!s) {
      s = el(`<button class="zuschau-schild" title="Freunde schauen zu"><i></i><b>LIVE</b><span></span></button>`);
      s.onclick = () => { klang.klick(); zuschauFenster(); };
      document.body.appendChild(s);
    }
    $("span", s).textContent = st.zuschauer ? String(st.zuschauer) : "";
    s.classList.toggle("mit-zuschauern", st.zuschauer > 0);
  }
  async function pruefen() {
    clearTimeout(zeit);
    let st = null;
    try { st = await api("/api/zuschauen"); } catch (e) { /* naechstes Mal */ }
    malen(st);
    if (st) leisteLive(st.live || [], st.online || []);
    if (st) { liveMelden(st.live || []); hilfeFrage(st); steuerLeiste(st); liveFensterAuffrischen(st.live || []); }
    zeit = setTimeout(pruefen, 4000);
  }
  setTimeout(pruefen, 1500);
  return { malen, pruefen };
})();

/* ---------------------------------------------------------------- Freunde spielen gerade
   Boxen im Freunde-Netz (und im Heimnetz) rufen „spiele gerade X“ – hier kommt ein Hinweis mit „Zuschauen“. */
const liveGemeldet = {};
function liveMelden(liste) {
  for (const v of liste) {
    const schl = v.ich + "|" + v.spiel;
    if (liveGemeldet[schl] || document.querySelector(`.live-fenster[data-ich="${v.ich}"]`)) continue;
    liveGemeldet[schl] = Date.now();
    liveHinweis(v);
  }
}

/* Taskleiste (rechts, bei den Symbolen): rotes Live-Zeichen, solange Freunde spielen – antippen = zuschauen */
function liveName(v) { return v.box.replace(/^Dave Box\s*/i, "") || v.box; }
function leisteLive(liste, online = []) {
  const rechts = $("#leiste-rechts");
  if (!rechts) return;
  let k = $("#live-freunde");
  if (!liste.length && !online.length) { if (k) k.remove(); $$(".live-menue").forEach(m => m.remove()); return; }
  if (!k) {
    k = el(`<button id="live-freunde" class="live-leiste"><i></i><span></span></button>`);
    rechts.prepend(k);
    k.onclick = e => {
      e.stopPropagation(); klang.klick();
      const l = k._liste || [], on = k._online || [];
      if (l.length === 1 && on.length <= 1 && !chatStand.ungelesen) return liveAnsehen(l[0]);
      const alt = $(".live-menue");
      if (alt) return alt.remove();
      const m = el(`<div class="live-menue"><div class="live-menue-kopf">Freunde online</div></div>`);
      l.forEach(v => {
        const z = el(`<button class="live-menue-zeile"><i></i><b></b><small></small></button>`);
        $("b", z).textContent = liveName(v);
        $("small", z).textContent = (v.pause ? "Pause · " : "spielt ") + v.spiel + " – zuschauen";
        z.onclick = () => { klang.klick(); m.remove(); liveAnsehen(v); };
        m.appendChild(z);
      });
      on.filter(o => !l.some(v => v.ich === o.ich)).forEach(o => {
        const z = el(`<button class="live-menue-zeile still"><i></i><b></b><small></small></button>`);
        $("b", z).textContent = liveName(o);
        $("small", z).textContent = (o.funk ? "🎙 im Funk · " : "") + (o.freunde ? "online" : "im Heimnetz") + " – 💬 schreiben";
        z.onclick = () => { klang.klick(); m.remove(); chatFenster(o.ich); };
        m.appendChild(z);
      });
      const cz = el(`<button class="live-menue-zeile funk-zeile"><b>💬 Nachrichten</b></button>`);
      cz.onclick = () => { klang.klick(); m.remove(); chatFenster(); };
      m.appendChild(cz);
      const fz = el(`<button class="live-menue-zeile funk-zeile"><b>🎙 Sprechfunk öffnen</b></button>`);
      fz.onclick = () => { klang.klick(); m.remove(); funkFenster(); };
      m.appendChild(fz);
      ($("#fenster-ebene") || document.body).appendChild(m);
      setTimeout(() => document.addEventListener("click", () => m.remove(), { once: true }), 0);
    };
  }
  k._liste = liste; k._online = online;
  const v = liste[0];
  $("span", k).textContent = liste.length === 1 ? `${liveName(v)} · ${v.spiel}` : liste.length ? `${liste.length} Freunde spielen`
    : online.length === 1 ? `${liveName(online[0])} online` : `${online.length} Freunde online`;
  k.title = liste.length ? liste.map(x => `${x.box} spielt ${x.spiel}`).join("\n") + "\nAntippen zum Zuschauen"
    : "Online: " + online.map(x => x.box).join(", ");
  k.classList.toggle("pause", !!liste.length && liste.every(x => x.pause));
  k.classList.toggle("nur-online", !liste.length);
}

function liveHinweis(v) {
  const h = el(`<div class="live-hinweis"><i></i><div><b></b><small></small></div>
      <button class="knopf haupt">Zuschauen</button><button class="knopf live-zu" title="Schließen">✕</button></div>`);
  $("b", h).textContent = v.box;
  $("small", h).textContent = v.pause ? `macht Pause bei ${v.spiel}` : `spielt gerade ${v.spiel}`;
  const weg = () => { h.classList.add("geht"); setTimeout(() => h.remove(), 300); };
  $(".knopf.haupt", h).onclick = () => { klang.klick(); weg(); liveAnsehen(v); };
  $(".live-zu", h).onclick = () => { klang.klick(); weg(); };
  document.querySelectorAll(".live-hinweis").forEach(x => x.remove());
  ($("#fenster-ebene") || document.body).appendChild(h);
  klang.erfolg && klang.erfolg();
  setTimeout(weg, 20000);
}

function liveAnsehen(v) {
  const offen = document.querySelector(`.live-fenster[data-ich="${v.ich}"]`);
  if (offen) return offen;
  const d = el(`<div class="live-fenster"><iframe allow="autoplay; fullscreen" allowfullscreen></iframe>
      <div class="live-steuern"><span>Braucht ${""}Hilfe? Mit Erlaubnis kannst du im Spiel die Tasten drücken.</span>
        <button class="knopf">🎮 Fernsteuern anfragen</button></div></div>`);
  d.dataset.ich = v.ich;
  $("iframe", d).src = v.url;
  $(".live-steuern span", d).textContent = `${v.box} braucht Hilfe? Mit Erlaubnis drückst du die Tasten im Spiel.`;
  $(".live-steuern button", d).onclick = async e => {
    klang.klick();
    e.currentTarget.disabled = true;
    try { await api("/api/zuschauen", { aktion: "hilfe_anfragen", ich: v.ich }); $(".live-steuern span", d).textContent = `Warte auf Erlaubnis von ${v.box} …`; }
    catch (err) { meldung("Fernsteuern", err.message, true); e.currentTarget.disabled = false; }
  };
  const f = fenster({ titel: `${v.box} · ${v.spiel}`, inhalt: d, breite: 1000, knoepfe: [{ text: "Schließen" }] });
  f.classList.add("live-fenster-rahmen");
  return f;
}

/* Helfer: Live-Fenster nachfuehren (Erlaubnis kam -> Bild mit Steuer-Geheimnis neu laden) */
function liveFensterAuffrischen(liste) {
  document.querySelectorAll(".live-fenster").forEach(d => {
    const v = liste.find(x => x.ich === d.dataset.ich);
    if (!v) return;
    const fr = $("iframe", d), info = $(".live-steuern span", d), k = $(".live-steuern button", d);
    if (v.steuern && fr.src !== v.url) {
      fr.src = v.url;
      info.textContent = `${v.box} hat es erlaubt: Ins Bild klicken, dann gehen deine Tasten ans Spiel.`;
      k.classList.add("versteckt");
      klang.erfolg && klang.erfolg();
      setTimeout(() => fr.focus(), 300);
    } else if (v.hilfe === "nein" && k.disabled) {
      info.textContent = `${v.box} möchte gerade keine Hilfe (oder spielt nichts).`;
      k.disabled = false;
    } else if (v.hilfe === "ende" && !v.steuern && k.classList.contains("versteckt")) {
      info.textContent = `${v.box} hat das Fernsteuern beendet.`;
      k.classList.remove("versteckt"); k.disabled = false;
      fr.src = v.url;
    }
  });
}

/* Spieler: Anfrage eines Freundes */
let hilfeOffen = null;
function hilfeFrage(st) {
  if (!st.hilfe_frage) { if (hilfeOffen && document.body.contains(hilfeOffen)) hilfeOffen._schliessen(); hilfeOffen = null; return; }
  if (hilfeOffen && document.body.contains(hilfeOffen)) return;
  const d = el(`<div class="hilfe-frage"><b></b><p>Dann kann er im laufenden Spiel Tasten drücken – nur im Spiel, nichts anderes an deinem Gerät.
      Du siehst die ganze Zeit oben eine Leiste und kannst es jederzeit beenden.</p></div>`);
  $("b", d).textContent = `${st.hilfe_frage.box} möchte deine Box fernsteuern, um dir zu helfen.`;
  let beantwortet = false;
  const antworten = async ja => { beantwortet = true; try { await api("/api/zuschauen", { aktion: "hilfe_antwort", ja }); zuschauSchild.pruefen(); } catch (e) { meldung("Fernsteuern", e.message, true); } };
  hilfeOffen = fenster({ titel: "Fernsteuern erlauben?", inhalt: d, breite: 640, modal: true,
    beimSchliessen: () => { if (!beantwortet) antworten(false); }, knoepfe: [
    { text: "Nein", aktion: () => antworten(false) },
    { text: "Erlauben", haupt: true, aktion: () => antworten(true) }] });
  klang.erfolg && klang.erfolg();
}

/* Spieler: Leiste, solange jemand mitsteuert */
function steuerLeiste(st) {
  let l = document.querySelector(".steuer-leiste");
  if (!st.steuert) { if (l) l.remove(); return; }
  if (!l) {
    l = el(`<div class="steuer-leiste"><span></span><button class="knopf">Beenden</button></div>`);
    $("button", l).onclick = async () => { klang.klick(); try { steuerLeiste(await api("/api/zuschauen", { aktion: "hilfe_beenden" })); } catch (e) {} };
    ($("#fenster-ebene") || document.body).appendChild(l);
  }
  $("span", l).textContent = `🎮 ${st.steuert} steuert mit`;
}

function zuschauFenster() {
  const d = el(`<div class="zuschau">
      <div class="lan-kopf"><img class="sym"><div><b>Freunde schauen dir live beim Spielen zu.</b>
        Schalte Zuschauen ein und schick deinen Freunden den Link. Sie öffnen ihn im Browser – am PC, Handy oder Tablet –
        und sehen und hören dein Spiel live. Mitspielen dürfen sie nur, wenn sie fragen und du „Ja“ sagst.<span class="lan-tipp"> Zu sehen und zu hören ist nur das Spiel, nicht der Rest der Box. Den Ton schalten deine Freunde auf ihrer Seite mit „Ton an“ ein.</span></div></div>
      <div class="lan-firewall versteckt"><span>Die Windows-Firewall lässt Zuschauer noch nicht durch. Einmal freigeben (nur fürs Heimnetz):</span><button class="knopf haupt">Freigeben</button></div>
      <div class="zuschau-schalter"><i class="zuschau-lampe"></i><div><b class="zuschau-zustand"></b><small class="zuschau-zahl"></small></div>
        <button class="knopf haupt zuschau-knopf"></button></div>
      <label class="zuschau-auto"><input type="checkbox"> <span><b>Freunde dürfen automatisch zuschauen</b>
        <small>Sobald du spielst, sehen Freunde im Freunde-Netz einen Hinweis und können mit einem Klick zuschauen – ohne Link.</small></span></label>
      <div class="zuschau-live versteckt"><div class="lan-abschnitt">Freunde spielen gerade</div><div class="zuschau-live-liste"></div></div>
      <div class="zuschau-links versteckt">
        <div class="lan-abschnitt">Links für deine Freunde</div>
        <div class="zuschau-liste"></div>
        <div class="zuschau-hinweis">Freunde woanders brauchen das <a href="#" class="zuschau-freunde">Freunde-Netz</a> und bekommen den Link „Freunde-Netz“.
          Der WLAN-Link (192.168…) klappt nur bei dir zu Hause. Die Links ändern sich bei jedem Einschalten.</div>
      </div>
    </div>`);
  $(".lan-kopf img", d).src = SYMBOLE.zuschauen;
  const f = fenster({ titel: "Freunde schauen zu", inhalt: d, breite: 960, id: "zuschauen", knoepfe: [{ text: "Schließen" }] });
  $(".zuschau-freunde", d).onclick = e => { e.preventDefault(); klang.klick(); f._schliessen(); freundeFenster(); };
  $(".lan-firewall button", d).onclick = async e => {
    const k = e.currentTarget; klang.klick();
    k.disabled = true; k.textContent = "Bitte bei Windows bestätigen …";
    try { await api("/api/lan/firewall", {}); klang.erfolg && klang.erfolg(); $(".lan-firewall", d).classList.add("versteckt"); }
    catch (err) { k.disabled = false; k.textContent = "Freigeben"; meldung("Freunde schauen zu", err.message, true); }
  };
  const knopf = $(".zuschau-knopf", d);
  let st = null;
  const auto = $(".zuschau-auto input", d);
  auto.onchange = async () => {
    klang.klick();
    try { malen(await api("/api/zuschauen", { aktion: "auto", wert: auto.checked })); }
    catch (e) { meldung("Freunde schauen zu", e.message, true); }
  };

  function malen(neu) {
    st = neu;
    d.classList.toggle("an", st.an);
    $(".zuschau-zustand", d).textContent = st.an ? "Zuschauen ist an" : "Zuschauen ist aus";
    $(".zuschau-zahl", d).textContent = !st.an ? "Niemand kann zuschauen."
      : st.zuschauer === 1 ? "1 Freund schaut gerade zu." : st.zuschauer ? `${st.zuschauer} Freunde schauen gerade zu.` : "Noch schaut niemand zu.";
    knopf.textContent = st.an ? "Ausschalten" : "Einschalten";
    auto.checked = st.auto !== false;
    if (st.automatisch) $(".zuschau-zahl", d).textContent += " Automatisch eingeschaltet, weil du spielst.";
    const live = st.live || [];
    $(".zuschau-live", d).classList.toggle("versteckt", !live.length);
    const ll = $(".zuschau-live-liste", d), lschl = JSON.stringify(live.map(v => [v.ich, v.spiel, v.pause]));
    if (ll.dataset.s !== lschl) {
      ll.dataset.s = lschl;
      ll.innerHTML = "";
      live.forEach(v => {
        const z = el(`<div class="zuschau-link freunde"><div class="zuschau-wofuer"><b></b><small></small></div><span class="live-spiel"></span><button class="knopf haupt">Zuschauen</button></div>`);
        $("b", z).textContent = v.box;
        $("small", z).textContent = v.freunde ? "im Freunde-Netz" : "im Heimnetz";
        $(".live-spiel", z).textContent = (v.pause ? "Pause: " : "") + v.spiel;
        $("button", z).onclick = () => { klang.klick(); liveAnsehen(v); };
        ll.appendChild(z);
      });
    }
    knopf.classList.toggle("haupt", !st.an);
    $(".lan-firewall", d).classList.toggle("versteckt", !(st.an && st.firewall === false));
    $(".zuschau-links", d).classList.toggle("versteckt", !st.an);
    const liste = $(".zuschau-liste", d);
    const arten = st.linkarten || (st.links || []).map(url => ({ url, art: "heim" }));
    const schluessel = JSON.stringify(arten);
    if (liste.dataset.s !== schluessel) {
      liste.dataset.s = schluessel;
      liste.innerHTML = "";
      if (st.an && !arten.length) liste.innerHTML = '<div class="lan-leer">Die Box hat gerade keine Netzwerk-Adresse. Ist WLAN oder Kabel verbunden?</div>';
      const mitFreunden = arten.some(a => a.art === "freunde");
      arten.forEach(({ url: l, art }) => {
        const z = el(`<div class="zuschau-link"><div class="zuschau-wofuer"><b></b><small></small></div><code class="kein-tr"></code></div>`);
        $("code", z).textContent = l;
        $("b", z).textContent = art === "freunde" ? "Freunde-Netz" : "Nur im selben WLAN";
        $("small", z).textContent = art === "freunde" ? "für Freunde woanders – diesen schicken" : "für Leute bei dir zu Hause";
        if (art === "heim" && mitFreunden) z.classList.add("neben");
        if (art === "freunde") z.classList.add("freunde");
        teilbar($("code", z), l);
        liste.appendChild(z);
      });
    }
    zuschauSchild.malen(st);
  }

  knopf.onclick = async () => {
    klang.klick();
    knopf.disabled = true;
    try { malen(await api("/api/zuschauen", { aktion: st && st.an ? "aus" : "an" })); if (st.an) klang.erfolg && klang.erfolg(); }
    catch (e) { meldung("Freunde schauen zu", e.message, true); }
    knopf.disabled = false;
  };

  async function auffrischen() {
    if (!document.body.contains(f) || f.classList.contains("geht")) return;
    try { malen(await api("/api/zuschauen")); } catch (e) { /* naechstes Mal */ }
    setTimeout(auffrischen, 2500);
  }
  auffrischen();
  return f;
}
