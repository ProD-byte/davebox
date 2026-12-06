/* ================================================================ „🤖 KI installiert für mich“
   Die gewaehlte KI bedient das Installationsprogramm in der DOSBox des Spiels selbst, bis das Spiel startet
   (Server: ki_installieren.py). Hier: Knopf-Helfer, Fortschritt mit den Schritten in einfachen Worten,
   letztes Bild vom DOSBox-Bildschirm und der Stopp-Knopf. Den Zustand liefert /api/status (ki_install). */
"use strict";

let kiInstallLetzt = null;     // letzter Zustand (fuer Aenderungen)
let kiDaCache = null;

/** Ist eine KI eingerichtet (am PC: Probe ohne KI)? */
async function kiVerfuegbar() {
  if (kiDaCache !== null) return kiDaCache;
  try { const st = await api("/api/ki"); kiDaCache = !!st.da; } catch (e) { kiDaCache = false; }
  setTimeout(() => { kiDaCache = null; }, 30000);
  return kiDaCache;
}

async function kiInstallieren(id) {
  $$('.fenster[data-id="bearbeiten"]').forEach(f => f._schliessen && f._schliessen());
  try {
    const z = await api("/api/ki-installieren", { aktion: "start", id });
    kiInstallStatus(z);
  } catch (e) { meldung("KI installiert für mich", e.message, true); }
}

function kiInstallPanel() {
  let p = $("#ki-install");
  if (p) return p;
  p = el(`<div id="ki-install" class="vollbild versteckt">
    <div class="kii-kopf"><img class="kii-robo" alt=""><div>
      <div class="kii-titel">Die KI installiert für dich</div><div class="kii-name kein-tr"></div></div></div>
    <div class="kii-mitte">
      <div class="kii-bild-rahmen"><img class="kii-bild versteckt" alt="DOSBox-Bildschirm"><div class="kii-kein-bild">Noch kein Bild</div></div>
      <ol class="kii-schritte"></ol>
    </div>
    <div class="kii-jetzt"></div>
    <div class="balken"><div></div></div>
    <div class="kii-zahlen"></div>
    <div class="kii-tipp">Die KI bedient nur die DOSBox dieses Spiels. Anhalten: „Stopp“ oder Notausgang (F12 zwei Sekunden halten).</div>
    <div class="kii-knoepfe"></div>
  </div>`);
  $(".kii-robo", p).src = SYMBOLE.ki;
  const laeuft = $("#laeuft");
  (laeuft ? laeuft.parentNode : document.body).appendChild(p);     // in die Buehne (wie „läuft …“)
  return p;
}

/** Wird bei jedem Status-Abruf aufgerufen (z = st.ki_install oder null). */
function kiInstallStatus(z) {
  const p = kiInstallPanel();
  if (!z) { p.classList.add("versteckt"); kiInstallLetzt = null; return; }
  const neu = !kiInstallLetzt || kiInstallLetzt.id !== z.id || kiInstallLetzt.beginn !== z.beginn;
  const vorher = kiInstallLetzt;
  kiInstallLetzt = z;
  p.classList.remove("versteckt");
  p.dataset.status = z.status;
  $(".kii-name", p).textContent = z.name + (z.ki ? ` · ${z.ki}` : "");
  $(".kii-titel", p).textContent = {
    laeuft: "Die KI installiert für dich", fertig: "Geschafft – das Spiel läuft!",
    gescheitert: "Die KI kommt nicht weiter", gestoppt: "Angehalten", fehler: "Da ging etwas schief", probe: "Probe beendet",
  }[z.status] || "KI-Installation";

  // Schritte (nur neue anhaengen)
  const liste = $(".kii-schritte", p);
  if (neu || liste.children.length > z.schritte.length) liste.innerHTML = "";
  for (let i = liste.children.length; i < z.schritte.length; i++) {
    const s = z.schritte[i];
    const li = el(`<li><span class="kii-zeit"></span><span class="kii-text"></span></li>`);
    $(".kii-zeit", li).textContent = s.zeit;
    $(".kii-text", li).textContent = s.text;
    liste.appendChild(li);
    liste.scrollTop = liste.scrollHeight;
  }
  $(".kii-jetzt", p).textContent = z.status === "laeuft" ? z.text : (z.grund || z.text || "");

  // Fortschritt: was eher an die Grenze kommt – Schritte oder Zeit
  const anteil = z.status === "fertig" ? 1 : Math.min(1, Math.max(z.nr / z.max, z.sekunden / z.grenze));
  $(".balken div", p).style.width = Math.round(anteil * 100) + "%";
  const min = Math.floor(z.sekunden / 60), sek = String(z.sekunden % 60).padStart(2, "0");
  $(".kii-zahlen", p).textContent = `Schritt ${z.nr} von ${z.max} · ${min}:${sek} von ${Math.round(z.grenze / 60)} Minuten`;
  $(".kii-tipp", p).classList.toggle("versteckt", z.status !== "laeuft");

  // Bild vom DOSBox-Bildschirm
  if (z.bild_nr && (!vorher || vorher.bild_nr !== z.bild_nr || neu)) {
    const img = $(".kii-bild", p);
    img.onload = () => { img.classList.remove("versteckt"); $(".kii-kein-bild", p).classList.add("versteckt"); };
    img.src = "/api/ki-installieren/bild?n=" + z.bild_nr + "&t=" + z.beginn;
  } else if (neu && !z.bild_nr) {
    $(".kii-bild", p).classList.add("versteckt"); $(".kii-kein-bild", p).classList.remove("versteckt");
  }

  // Knoepfe je nach Zustand (nur bei Wechsel neu bauen)
  if (neu || !vorher || vorher.status !== z.status) {
    const k = $(".kii-knoepfe", p); k.innerHTML = "";
    const knopf = (text, haupt, aktion) => {
      const b = document.createElement("button");
      b.className = "knopf gross" + (haupt ? " haupt" : ""); b.textContent = text; b.onclick = aktion; k.appendChild(b); return b;
    };
    const schliessen = async () => { try { await api("/api/ki-installieren", { aktion: "weg" }); } catch (e) { /* egal */ } kiInstallStatus(null); };
    if (z.status === "laeuft") {
      knopf("■ Stopp", false, async (ev) => {
        ev.target.disabled = true; ev.target.textContent = "Wird gestoppt …";
        try { kiInstallStatus(await api("/api/ki-installieren", { aktion: "stopp" })); } catch (e) { meldung("Stopp", e.message, true); }
      });
    } else {
      if (vorher && vorher.status === "laeuft") { if (z.status === "fertig") { klang.erfolg(); if (typeof konfetti === "function") konfetti(); } else klang.zu(); }
      ladeSpiele();
      if (z.status === "fertig") {
        knopf("▶ Spielen", true, async () => { await schliessen(); await ladeSpiele(); const s = zustand.spiele.find(x => x.id === z.id); if (s) starteSpiel(s); });
      } else {
        knopf("Selbst installieren", false, async () => {
          await schliessen(); await ladeSpiele(); const s = zustand.spiele.find(x => x.id === z.id); if (s) nochmalInstallieren(s);
        });
        knopf("🤖 Nochmal versuchen", false, async () => { await schliessen(); kiInstallieren(z.id); });
      }
      knopf("Schließen", z.status !== "fertig", schliessen);
    }
  }
}
