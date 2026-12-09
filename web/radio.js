/* ================================================================ Retro-Internetradio
   Statt der eingebauten Chiptune-Musik kann auf dem Schreibtisch ein Retro-Sender laufen.
   Abgespielt wird nur der offizielle, frei hoerbare Stream des Senders (nichts wird gespeichert).
   Je Sender mehrere Adressen (Relais): faellt eine aus, kommt die naechste. Geht gar nichts
   (kein Internet, Sender weg), spielt fuer ein paar Minuten wieder die eingebaute Musik.
   Standard: bei jedem Start ein zufaelliger Sender; in der Lautstaerke (Ton-Einstellungen) waehlbar.
   Gesteuert wird alles von musikAnpassen() (musik.js). */

const RADIO_SENDER = [
  { k: "slay", name: "SLAY Radio", info: "C64-Remixe", seite: "https://www.slayradio.org/",
    urls: ["http://relay3.slayradio.org:8000/", "http://relay4.slayradio.org:8000/"] },
  { k: "nectarine", name: "Nectarine", info: "Demoszene-Radio", seite: "https://scenestream.net/",
    urls: ["http://necta.burn.net:8000/nectarine", "http://nectarine.ers35.net:8000/necta192.mp3", "http://pmaster.no:9000/necta"] },
  { k: "cvgm", name: "CVGM", info: "Chip- & Spielemusik", seite: "https://www.cvgm.net/",
    urls: ["https://slacker.cvgm.net/cvgm192", "https://slacker.cvgm.net/cvgm128.ogg"] },
  { k: "kohina", name: "Kohina", info: "Oldschool C64 & Amiga", seite: "https://www.kohina.com/",
    urls: ["https://kohina.brona.dk/icecast/stream.ogg", "http://kohina.duckdns.org:8000/stream.ogg"] },
  { k: "rainwave", name: "Rainwave Chiptune", info: "Chiptune & Spielemusik", seite: "https://rainwave.cc/",
    urls: ["https://relay.rainwave.cc/chiptune.mp3", "http://allrelays.rainwave.cc/chiptune.mp3"] },
];

const radio = (() => {
  const leise = () => Math.min(1, 0.28 * musikFaktor());   // so leise wie die eingebaute Musik, mal Musik-Regler
  let audio = null, sender = null, nr = 0, gestoertBis = 0, blende = null, versuche = 0;

  function sender_(k) { return RADIO_SENDER.find(s => s.k === k) || null; }

  function blenden(ziel, dauer, danach) {
    clearInterval(blende);
    if (!audio) return;
    const a = audio, start = a.volume, t0 = Date.now();
    blende = setInterval(() => {
      const f = Math.min(1, (Date.now() - t0) / dauer);
      a.volume = Math.max(0, Math.min(1, start + (ziel - start) * f));
      if (f >= 1) { clearInterval(blende); if (danach) danach(); }
    }, 50);
  }

  function stoppen() {
    clearInterval(blende);
    if (!audio) return;
    audio.onerror = audio.onplaying = audio.onstalled = null;
    try { audio.pause(); audio.removeAttribute("src"); audio.load(); } catch (e) { /* weg */ }
    audio = null;
  }

  function starten() {
    stoppen();
    const s = sender_(sender);
    if (!s) return;
    const a = audio = new Audio();
    a.preload = "none"; a.volume = 0;
    let erledigt = false;                    // Fehler und abgelehntes play() kommen oft beide: nur einmal weiter
    const kaputt = () => { if (!erledigt && audio === a) { erledigt = true; naechste(); } };
    a.onplaying = () => { versuche = 0; blenden(leise(), 2500); };
    a.onerror = kaputt;
    a.onstalled = () => setTimeout(() => { if (a.paused) kaputt(); }, 8000);
    a.src = s.urls[nr % s.urls.length];
    a.play().catch(e => {
      if (audio !== a) return;
      if (e && e.name === "NotAllowedError") stoppen();   // Browser will erst eine Eingabe: musikAnpassen versucht es dann neu
      else kaputt();
    });
  }

  function naechste() {
    const s = sender_(sender);
    versuche++;
    if (!s || versuche >= s.urls.length) {   // alle Relais tot: eine Weile die eingebaute Musik
      gestoertBis = Date.now() + 5 * 60 * 1000; versuche = 0;
      stoppen();
      if (typeof musikAnpassen === "function") setTimeout(musikAnpassen, 50);
      return;
    }
    nr++;
    starten();
  }

  /** Sender spielen (k = Kurzname). Laeuft er schon, passiert nichts. */
  function an(k) {
    if (k !== sender) { sender = k; nr = 0; versuche = 0; gestoertBis = 0; stoppen(); }
    if (audio) { if (audio.volume < leise() && !audio.paused) blenden(leise(), 1500); return; }
    starten();
  }

  function aus() {
    if (!audio) return;
    const a = audio;
    blenden(0, 800, () => { if (audio === a) stoppen(); });
  }

  /** Soll statt des Radios gerade die eingebaute Musik laufen (kein Internet / Sender gestoert)? */
  function gestoert() {
    return Date.now() < gestoertBis || !!(zustand.wlan && zustand.wlan.an === false) || navigator.onLine === false;
  }

  // "zufall" (Standard): bei jedem Start der Dave Box ein anderer Sender, solange sie laeuft derselbe
  const zufall = RADIO_SENDER[Math.floor(Math.random() * RADIO_SENDER.length)].k;
  /** Einstellung -> Sender-Kurzname ("" = eingebaute Musik) */
  function aufloesen(wert) { return wert === "zufall" ? zufall : (sender_(wert) ? wert : ""); }

  /** Musik-Regler geaendert: sofort uebernehmen */
  function regeln() { if (audio && !audio.paused) { clearInterval(blende); audio.volume = leise(); } }

  return { an, aus, regeln, gestoert, aufloesen, laeuft: () => !!audio && !audio.paused, sender: () => sender_(sender) };
})();


/* ---------- Lauftext in der Taskleiste: Sender und (wenn der Sender es verraet) das laufende Stueck ---------- */
const radioLauf = (() => {
  let titel = "", fuer = "", holtSeit = 0, text = "";

  async function holen(k) {
    holtSeit = Date.now();
    try { titel = (await api("/api/radio/titel?sender=" + encodeURIComponent(k))).titel || ""; }
    catch (e) { titel = ""; }
    fuer = k;
  }

  function zeigen() {
    const b = $("#radio-lauf");
    if (!b) return;
    // DOS-Musik-Player laeuft? Dann zeigt der Lauftext dessen Titel
    const jb = typeof jukeboxJetzt === "function" ? jukeboxJetzt() : null;
    const s = !jb && radio.laeuft() && radio.sender();
    b.classList.toggle("versteckt", !s && !jb);
    if (jb) { setzen(jb); return; }
    if (!s) return;
    if (fuer !== s.k) { titel = ""; fuer = s.k; holtSeit = 0; }
    if (Date.now() - holtSeit > 20000) holen(s.k);
    setzen(`📻 ${s.name}` + (titel ? `  ·  ♪ ${titel}` : `  ·  ${s.info}`));
  }

  function setzen(neu) {
    const b = $("#radio-lauf");
    if (neu === text) return;
    text = neu;
    const band = $(".radio-band", b);
    band.textContent = neu;
    // gleichmaessiges Tempo (~70 Pixel/s), egal wie lang der Text ist
    requestAnimationFrame(() => {
      const weg = band.scrollWidth + b.clientWidth;
      band.style.setProperty("--lauf-start", b.clientWidth + "px");
      band.style.setProperty("--lauf-ende", -band.scrollWidth + "px");
      band.style.animation = "none"; void band.offsetWidth; band.style.animation = "";   // von vorn
      band.style.animationDuration = Math.max(6, weg / 70) + "s";
    });
  }

  setInterval(zeigen, 1000);
  document.addEventListener("DOMContentLoaded", () => {
    const b = $("#radio-lauf");
    if (b) b.onclick = () => { klang.klick(); if (typeof jukeboxJetzt === "function" && jukeboxJetzt()) jukeboxFenster(); else tonFenster(); };
  });
  return { zeigen };
})();
