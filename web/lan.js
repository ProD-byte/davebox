/* ================================================================ LAN-Party
   DOS-Spiele zusammen im Heimnetz spielen (IPX ueber das WLAN/Netzwerkkabel).
   Eine Dave Box eroeffnet, die anderen sehen das Spiel und klicken "Mitspielen". */

// zwei kleine Monitore mit Kabel dazwischen
SYMBOLE.lan = sprite([
  "................", "kkkkkk....kkkkkk", "kcccck....kyyyyk", "kcccck....kyyyyk",
  "kcccck....kyyyyk", "kkkkkk....kkkkkk", "..kk........kk..", ".kkkk......kkkk.",
  "...k........k...", "...k........k...", "...kooooooook...", "................",
  "....kk....kk....", "....kk....kk....", "................", "................"]);

MENUE_SYMBOLE.lan = "lan";
MENUE_AKTIONEN.lan = () => lanFenster();

const LAN_SPIELE_TIPP = "Klappt mit allen DOS-Spielen, die ein IPX-Netzwerkspiel haben – z.B. Doom, Duke Nukem 3D, " +
  "Warcraft II, Command & Conquer, Descent, Heretic, Rise of the Triad. Im Spiel dann „Mehrspieler“ → „IPX“ bzw. „Netzwerk“ wählen.";

function lanHinweis(l) {
  if (!l || !l.lan) return null;
  return l.lan.rolle === "server"
    ? "🖧 LAN-Party ist offen – andere Dave Boxen im Netz sehen dich und können mitspielen. Im Spiel „Mehrspieler → IPX/Netzwerk“ wählen."
    : `🖧 Verbunden mit ${l.lan.box || l.lan.ip}. Im Spiel „Mehrspieler → IPX/Netzwerk“ wählen und beitreten.`;
}

async function lanEroeffnen(s) {
  menueSchliessen();
  if (zustand.laeuft) return;
  try {
    const l = await api("/api/lan/eroeffnen", { id: s.id });
    $$('.fenster[data-id="lan"]').forEach(x => x._schliessen());
    klang.start();
    zeigeLaeuft(l && l.id ? l : { id: s.id, name: s.name });
  } catch (e) { meldung("LAN-Party", e.message, true); }
}

async function lanMitspielen(sid, ip, port, box) {
  if (zustand.laeuft) return;
  try {
    const l = await api("/api/lan/mitspielen", { id: sid, ip, port, box });
    $$('.fenster[data-id="lan"]').forEach(x => x._schliessen());
    klang.start();
    zeigeLaeuft(l);
  } catch (e) { meldung("LAN-Party", e.message, true); }
}

// Spiel fehlt (oder andere Fassung): beim Gastgeber holen, danach gleich mitspielen
async function lanHolen(o, ersetzen) {
  if (zustand.laeuft) return;
  const w = el(`<div><div class="gross-text"></div><div class="balken"><div></div></div><div class="balken-text">Bitte warten …</div></div>`);
  $(".gross-text", w).textContent = `Ich hole „${o.spiel}“ von ${o.box} – danach geht's gleich los …`;
  const warte = fenster({ titel: "Spiel vom Gastgeber holen", inhalt: w, breite: 820, modal: true, knoepfe: [] });
  let r;
  try {
    const a = await api("/api/lan/holen", { ip: o.ip, port: o.holen.port, t: o.holen.t, box: o.box, ersetzen: !!ersetzen });
    r = await aufgabeAbwarten(a, $(".balken div", w), $(".balken-text", w));
  } catch (e) { warte._schliessen(); meldung("LAN-Party", e.message, true); return; }
  warte._schliessen();
  if (r && r.frage === "vorhanden") {
    frage("Gibt es schon", `„${o.spiel}“ ist schon in deiner Dave Box. Durch die Fassung von ${o.box} ersetzen? ` +
      "Spielstände, die nur bei dir liegen, gehen dabei verloren.", "Ersetzen", () => lanHolen(o, true));
    return;
  }
  klang.erfolg && klang.erfolg();
  try { await ladeSpiele(); } catch (e) { }
  lanMitspielen(r.id, o.ip, o.port, o.box);
}

async function lanFirewall(knopf) {
  knopf.disabled = true; knopf.textContent = "Bitte bei Windows bestätigen …";
  try { await api("/api/lan/firewall", {}); klang.erfolg && klang.erfolg(); knopf.closest(".lan-firewall").remove(); }
  catch (e) { knopf.disabled = false; knopf.textContent = "Freigeben"; meldung("LAN-Party", e.message, true); }
}

function lanFenster() {
  const d = el(`<div class="lan">
      <div class="lan-kopf"><img class="sym"><div><b>Zusammen spielen wie auf einer LAN-Party.</b>
        Alle Dave Boxen im selben Netz (WLAN oder Kabel) finden sich von selbst.<span class="lan-tipp"></span></div></div>
      <div class="lan-firewall versteckt"><span>Die Windows-Firewall lässt LAN-Partys noch nicht durch – andere Dave Boxen sehen dich dann nicht
        und können keine Spiele bei dir holen. Einmal freigeben (nur fürs Heimnetz):</span><button class="knopf haupt">Freigeben</button></div>
      <div class="lan-abschnitt">Offene Spiele im Netz</div>
      <div class="lan-offen"><div class="lan-suche"><i></i><i></i><i></i> Suche nach anderen Dave Boxen …</div></div>
      <div class="lan-abschnitt">Selbst ein Spiel eröffnen</div>
      <div class="lan-spiele"></div>
      <button class="lan-freunde-knopf"><img class="sym"><span><b>Freunde übers Internet?</b> Mit dem Freunde-Netz klappt die LAN-Party auch quer durch Deutschland.</span><em>Freunde-Netz ›</em></button>
      <details class="lan-ip"><summary>Über IP-Adresse mitspielen (für Bastler mit Portfreigabe)</summary>
        <div class="lan-ip-zeile"><select class="eingabe"></select><input class="eingabe" placeholder="IP-Adresse, z.B. 192.168.178.42">
        <button class="knopf">Verbinden</button></div>
        <div class="lan-ip-hinweis">Wer eröffnet, muss dafür im Router den UDP-Port 21213 zu seiner Dave Box weiterleiten.</div>
      </details>
    </div>`);
  $(".lan-kopf img", d).src = SYMBOLE.lan;
  if (SYMBOLE.freunde) $(".lan-freunde-knopf img", d).src = SYMBOLE.freunde;
  $(".lan-freunde-knopf", d).onclick = () => { klang.klick(); f._schliessen(); freundeFenster(); };
  $(".lan-tipp", d).textContent = " " + LAN_SPIELE_TIPP;
  const f = fenster({ titel: "LAN-Party", inhalt: d, breite: 1060, id: "lan", knoepfe: [{ text: "Schließen" }] });

  // eigene Spiele zum Eroeffnen (ohne ScummVM, ohne Demos)
  const eigene = zustand.spiele.filter(s => s.engine !== "scummvm" && s.engine !== "devilutionx" && s.genre !== "Demoszene" && s.start && s.status !== "installieren");
  const sp = $(".lan-spiele", d);
  if (!eigene.length) sp.innerHTML = '<div class="lan-leer">Noch keine DOS-Spiele in der Dave Box.</div>';
  eigene.forEach((s, i) => {
    const b = el(`<button class="lan-spiel"><span class="lan-bild"></span><span class="lan-name kein-tr"></span><span class="lan-los">Eröffnen</span></button>`);
    $(".lan-bild", b).appendChild(symbolElement(s));
    $(".lan-name", b).textContent = s.name;
    b.style.animationDelay = (i * 40) + "ms";
    b.onclick = () => { klang.klick(); lanEroeffnen(s); };
    sp.appendChild(b);
  });
  const sel = $(".lan-ip select", d);
  eigene.forEach(s => sel.appendChild(new Option(s.name, s.id)));
  $(".lan-ip .knopf", d).onclick = () => {
    const ip = $(".lan-ip input", d).value.trim();
    if (!sel.value) return;
    klang.klick(); lanMitspielen(sel.value, ip);
  };

  // offene Spiele regelmaessig abfragen, solange das Fenster offen ist
  const offen = $(".lan-offen", d);
  $(".lan-firewall button", d).onclick = e => { klang.klick(); lanFirewall(e.currentTarget); };
  let bekannt = "";
  async function auffrischen() {
    if (!document.body.contains(f) || f.classList.contains("geht")) return;
    let erg;
    try { erg = await api("/api/lan"); } catch (e) { erg = { offen: [] }; }
    const fw = $(".lan-firewall", d);
    if (fw) fw.classList.toggle("versteckt", erg.firewall !== false);
    const schluessel = JSON.stringify(erg.offen.map(o => [o.ip, o.spiel, o.spiel_id, o.gleich, !!o.holen, o.box_gleich]));
    if (schluessel !== bekannt) {
      const vorher = bekannt ? JSON.parse(bekannt).length : 0; bekannt = schluessel;
      offen.innerHTML = "";
      if (!erg.offen.length) offen.innerHTML = '<div class="lan-suche"><i></i><i></i><i></i> Suche nach anderen Dave Boxen …</div>';
      erg.offen.forEach(o => {
        const z = el(`<div class="lan-party"><img class="sym"><div class="lan-party-text"><b class="kein-tr"></b><small></small></div><button class="knopf haupt"></button></div>`);
        $("img", z).src = SYMBOLE.lan;
        $("b", z).textContent = o.spiel;
        const min = o.seit ? Math.max(0, Math.round((Date.now() / 1000 - o.seit) / 60)) : 0;
        $("small", z).textContent = `${o.box} · ${o.freunde ? "🌍 Freunde-Netz" : o.ip} · offen seit ${min < 1 ? "gerade eben" : min + " Min."}` +
          (o.gleich === true ? " · ✓ gleiche Fassung" : o.gleich === false ? " · ⚠ andere Fassung" : "") +
          (o.box_gleich === false ? " · ⚠ andere Dave-Box-Version" : "");
        if (o.box_gleich === false) $("small", z).title = "Die Dave Boxen haben verschiedene Stände. Updates kommen von selbst, " +
          "wenn gerade niemand spielt – oder unter Einstellungen → Updates „Jetzt aktualisieren“.";
        const b = $("button", z);
        if (o.spiel_id && o.gleich === false) {
          // andere Fassung (Version/Patch) als beim Gastgeber: Netzspiel klappt dann meist nicht
          b.textContent = "⚠ Andere Fassung"; b.classList.remove("haupt");
          b.title = "Deine Fassung des Spiels ist anders als die des Gastgebers.";
          b.onclick = () => {
            klang.klick();
            if (!o.holen) {
              frage("Andere Fassung", `Dein „${o.spiel}“ ist nicht dieselbe Fassung wie bei ${o.box} (andere Version oder anderer Patch). ` +
                "Im Netz finden sich verschiedene Fassungen meist nicht oder laufen auseinander. Am besten spielen alle dieselbe Fassung – " +
                "z. B. in der Windows-App per Rechtsklick „Auf Dave Box übertragen“ auf alle Boxen schicken.",
                "Trotzdem versuchen", () => lanMitspielen(o.spiel_id, o.ip, o.port, o.box));
              return;
            }
            const t = el("<div></div>");
            t.textContent = `Dein „${o.spiel}“ ist nicht dieselbe Fassung wie bei ${o.box} (andere Version oder anderer Patch). ` +
              "Im Netz finden sich verschiedene Fassungen meist nicht oder laufen auseinander. " +
              `Am besten holst du dir die Fassung von ${o.box} – deine eigene wird dabei ersetzt, Spielstände, die nur bei dir liegen, können verloren gehen.`;
            fenster({ titel: "Andere Fassung", inhalt: t, breite: 760, modal: true, knoepfe: [
              { text: "⬇ Fassung vom Gastgeber holen", haupt: true, aktion: () => { lanHolen(o, true); } },
              { text: "Trotzdem versuchen", aktion: () => { lanMitspielen(o.spiel_id, o.ip, o.port, o.box); } },
              { text: "Abbrechen" }] });
          };
        }
        else if (o.spiel_id) { b.textContent = "▶ Mitspielen"; b.onclick = () => { klang.klick(); lanMitspielen(o.spiel_id, o.ip, o.port, o.box); }; }
        else if (o.holen) {
          b.textContent = "⬇ Holen & mitspielen";
          b.title = `Das Spiel fehlt dir – die Dave Box holt es von ${o.box} und startet es dann.`;
          b.onclick = () => { klang.klick(); lanHolen(o, false); };
        }
        else { b.textContent = "Spiel fehlt"; b.disabled = true; b.classList.remove("haupt"); b.title = "Dieses Spiel ist in deiner Dave Box nicht drin."; }
        offen.appendChild(z);
      });
      if (erg.offen.length > vorher) klang.usb();     // neue Party entdeckt: kleines "Pling"
    }
    setTimeout(auffrischen, 1500);
  }
  auffrischen();
  return f;
}
