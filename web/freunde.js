/* ================================================================ Freunde-Netz (ZeroTier)
   Die Dave Boxen von Freunden treffen sich ueber das Internet in einem gemeinsamen
   virtuellen Heimnetz – dann klappt die LAN-Party, als staende man im selben Zimmer. */

// zwei Freunde vor der Weltkugel
SYMBOLE.freunde = sprite([
  ".....kkkkkk.....", "...kkccnnckk....", "..kcnnccnnnck...", ".kcccnncccnnck..",
  ".kcnncccnnccck..", ".kccnnnccccnck..", "..kcccnnnccck...", "...kkcccnckk....",
  "..kk.kkkkk.kk...", ".kyyk.....kook..", ".kyyk.....kook..", "..kk.......kk...",
  ".kbbbk...krrrk..", "kbbbbbk.krrrrrk.", "kbbbbbk.krrrrrk.", "................"]);

const FREUNDE_STATUS = {
  REQUESTING_CONFIGURATION: ["Verbinde …", "warten"],
  ACCESS_DENIED: ["Wartet auf Freischaltung", "warten"],
  OK: ["Verbunden", "gut"],
  NOT_FOUND: ["Netz nicht gefunden – ID prüfen", "schlecht"],
  PORT_ERROR: ["Fehler im Netzwerk-Dienst", "schlecht"],
  CLIENT_TOO_OLD: ["ZeroTier ist zu alt", "schlecht"],
};

function freundeFenster() {
  const d = el(`<div class="freunde">
      <div class="lan-kopf"><img class="sym"><div><b>Mit Freunden übers Internet spielen.</b>
        Das Freunde-Netz verbindet eure Dave Boxen, als stünden sie im selben Zimmer – ohne Router-Gefummel.
        Danach findet die LAN-Party eure Spiele ganz von selbst.<span class="lan-tipp">Technik: ZeroTier (kostenlos für kleine Gruppen).</span></div></div>
      <div class="freunde-box"></div>
      <div class="lan-abschnitt">Meine Freunde-Netze</div>
      <div class="freunde-netze"></div>
      <div class="freunde-beitritt">
        <input class="eingabe freunde-id" maxlength="16" spellcheck="false" placeholder="Netz-ID (16 Zeichen), z.B. a0b1c2d3e4f56789">
        <span class="freunde-check"></span>
        <button class="knopf haupt" disabled>Beitreten</button>
      </div>
      <details class="freunde-anleitung"><summary>So legt ihr ein Freunde-Netz an (einmalig, ca. 3 Minuten)</summary>
        <ol>
          <li>Einer aus eurer Gruppe meldet sich am PC oder Handy kostenlos auf <b>my.zerotier.com</b> an.</li>
          <li>Dort auf <b>„Create A Network“</b> klicken. Die <b>Network ID</b> (16 Zeichen) ist eure Netz-ID.</li>
          <li>Die Netz-ID an alle Freunde schicken. Jeder trägt sie hier in seiner Dave Box ein und klickt „Beitreten“.</li>
          <li>Auf my.zerotier.com unter <b>„Members“</b> bei jeder Dave Box den Haken bei <b>„Auth“</b> setzen.
              Welche Box welche ist, seht ihr an der <b>Box-Adresse</b> oben.</li>
        </ol>
      </details>
    </div>`);
  $(".lan-kopf img", d).src = SYMBOLE.freunde;
  const f = fenster({ titel: "Freunde-Netz", inhalt: d, breite: 1000, id: "freunde", knoepfe: [
    { text: "Zur LAN-Party", aktion: () => { lanFenster(); } },
    { text: "Schließen" }] });

  const eingabe = $(".freunde-id", d), check = $(".freunde-check", d), kBei = $(".freunde-beitritt .knopf", d);
  eingabe.oninput = () => {
    eingabe.value = eingabe.value.toLowerCase().replace(/[^0-9a-f]/g, "");
    const ok = eingabe.value.length === 16;
    check.textContent = ok ? "✓" : eingabe.value ? `${eingabe.value.length}/16` : "";
    check.classList.toggle("ok", ok);
    kBei.disabled = !ok;
  };
  eingabe.addEventListener("keydown", e => { if (e.key === "Enter" && !kBei.disabled) { e.stopPropagation(); kBei.click(); } });
  kBei.onclick = async () => {
    klang.klick();
    try { malen(await api("/api/freunde", { aktion: "beitreten", id: eingabe.value })); eingabe.value = ""; eingabe.oninput(); }
    catch (e) { meldung("Freunde-Netz", e.message, true); }
  };

  const vorher = {};
  function malen(st) {
    const box = $(".freunde-box", d);
    if (!st.da) {
      const pc = !!zustand.desktop;          // Windows-App (sonst Pi)
      const texte = {
        fehlt: pc ? ["Auf diesem PC fehlt noch <b>ZeroTier One</b> – das kostenlose Programm hinter dem Freunde-Netz. Die Dave Box lädt es und öffnet den Installer; dort einfach durchklicken.", "Jetzt installieren", "zerotier_laden"]
                  : ["Auf dieser Dave Box fehlt noch <b>ZeroTier</b> – das kostenlose Programm hinter dem Freunde-Netz. Die Box holt es selbst aus dem Internet (ca. 1–2 Minuten).", "Jetzt installieren", "zerotier_laden"],
        laedt: ["Lade ZeroTier One herunter …", "", ""],
        installer_offen: ["Der ZeroTier-Installer ist geöffnet: einfach durchklicken und die Windows-Abfrage mit „Ja“ bestätigen. Danach geht es hier von selbst weiter.", "Installer nochmal öffnen", "zerotier_laden"],
        installiert: ["ZeroTier wird installiert … (ca. 1–2 Minuten). Danach geht es hier von selbst weiter.", "", ""],
        gesperrt: ["ZeroTier One ist installiert, aber die Dave Box darf es noch nicht steuern. Einmal freischalten – Windows fragt dabei nach Administratorrechten.", "Freischalten", "freischalten"],
        aus: ["ZeroTier One ist installiert, antwortet aber gerade nicht. Läuft der ZeroTier-Dienst? Sonst den PC einmal neu starten.", "", ""],
      };
      const fehler = (st.vorgang || "").startsWith("fehler: ") ? st.vorgang.slice(8) : "";
      let [text, knopfText, aktion] = (st.grund === "fehlt" || st.grund === "gesperrt") && texte[st.vorgang] && !(st.grund === "gesperrt" && st.vorgang === "installer_offen")
        ? texte[st.vorgang] : (texte[st.grund] || ["Der Freunde-Netz-Dienst (ZeroTier) läuft auf dieser Dave Box nicht.", "", ""]);
      if (fehler) text = fehler;
      const schluessel = (st.grund || "-") + "|" + (st.vorgang || "");
      if (box.dataset.grund !== schluessel) {
        box.dataset.grund = schluessel;
        box.innerHTML = `<div class="freunde-fehlt"><span></span>${knopfText ? '<button class="knopf haupt"></button>' : ""}</div>`;
        $("span", box).innerHTML = text;
        if (knopfText) {
          const k = $("button", box);
          k.textContent = knopfText;
          k.onclick = async () => {
            klang.klick();
            k.disabled = true;
            if (aktion === "freischalten") k.textContent = "Bitte bei Windows bestätigen …";
            try { malen(await api("/api/freunde", { aktion })); }
            catch (e) { meldung("Freunde-Netz", e.message, true); }
            k.disabled = false; k.textContent = knopfText;
          };
        }
      }
      $(".freunde-netze", d).innerHTML = "";
      return;
    }
    box.dataset.grund = "";
    box.innerHTML = `<div class="freunde-adresse"><span>Box-Adresse</span><code></code><small>Daran erkennt ihr diese Dave Box beim Freischalten.</small></div>`;
    $("code", box).textContent = st.adresse || "–";
    if (st.adresse) teilbar($("code", box));
    const liste = $(".freunde-netze", d);
    liste.innerHTML = "";
    if (!st.netze.length) liste.innerHTML = '<div class="lan-leer">Noch in keinem Freunde-Netz. Netz-ID unten eintragen.</div>';
    st.netze.forEach(n => {
      const [text, art] = FREUNDE_STATUS[n.status] || [n.status, "warten"];
      const z = el(`<div class="freunde-netz ${art}"><i class="freunde-lampe"></i><div class="freunde-text"><b></b><small></small>
        <div class="freunde-netz-id"><span>Netz-ID für Freunde</span><code></code></div></div>
        <span class="freunde-status"></span><button class="knopf verlassen">Verlassen</button></div>`);
      $("b", z).textContent = n.name || "Freunde-Netz";
      $("b", z).classList.toggle("kein-tr", !!n.name);
      const ip = (n.adressen.find(a => a.includes(".")) || "").split("/")[0];
      $(".freunde-netz-id code", z).textContent = n.id;
      teilbar($(".freunde-netz-id code", z), n.id);
      $("small", z).textContent = (ip ? `Deine Adresse darin: ${ip}` : "Noch keine Adresse") +
        (n.status === "ACCESS_DENIED" ? " · auf my.zerotier.com unter „Members“ den Haken bei „Auth“ setzen" : "");
      $(".freunde-status", z).textContent = text;
      $("button.verlassen", z).onclick = async () => {
        klang.klick();
        try { malen(await api("/api/freunde", { aktion: "verlassen", id: n.id })); } catch (e) { meldung("Freunde-Netz", e.message, true); }
      };
      if (n.status === "OK" && vorher[n.id] && vorher[n.id] !== "OK") {
        z.classList.add("frisch"); klang.erfolg(); konfetti();
      }
      vorher[n.id] = n.status;
      liste.appendChild(z);
    });
  }

  async function auffrischen() {
    if (!document.body.contains(f) || f.classList.contains("geht")) return;
    try { malen(await api("/api/freunde")); } catch (e) { /* naechstes Mal */ }
    setTimeout(auffrischen, 2000);
  }
  auffrischen();
  setTimeout(() => eingabe.focus(), 80);
  return f;
}
