/* ================================================================ Effekte
   Konfetti, funkelnde Sterne und das Einstellungen-Fenster. */

SYMBOLE.zahnrad = sprite([
  "................", "......kkkk......", "...kk.kggk.kk...", "..kggkkggkkggk..",
  "..kggggggggggk..", "...kggwwwwggk...", ".kkkggw..wggkkk.", ".kgggw....wgggk.",
  ".kgggw....wgggk.", ".kkkggw..wggkkk.", "...kggwwwwggk...", "..kggggggggggk..",
  "..kggkkggkkggk..", "...kk.kggk.kk...", "......kkkk......", "................"]);

/* ---------- Konfetti (Pixel-Schnipsel) ---------- */
function konfetti(anzahl = 140) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const c = document.createElement("canvas");
  c.className = "konfetti"; c.width = 1280; c.height = 720;
  $("#buehne").appendChild(c);
  const x = c.getContext("2d");
  const farben = [FARBEN.y, FARBEN.o, FARBEN.r, FARBEN.c, FARBEN.n, FARBEN.w, FARBEN.b];
  const teile = Array.from({ length: anzahl }, () => ({
    x: 640 + (Math.random() - .5) * 200, y: 330 + (Math.random() - .5) * 60,
    vx: (Math.random() - .5) * 17, vy: -Math.random() * 15 - 5,
    g: 6 + Math.random() * 8, f: farben[Math.floor(Math.random() * farben.length)],
    d: Math.random() * Math.PI, dv: (Math.random() - .5) * .4,
  }));
  const anfang = performance.now();
  (function bild(jetzt) {
    const t = (jetzt - anfang) / 1000;
    x.clearRect(0, 0, 1280, 720);
    teile.forEach(p => {
      p.vy += 0.42; p.vx *= 0.99; p.x += p.vx; p.y += p.vy; p.d += p.dv;
      const b = Math.abs(Math.cos(p.d)) * p.g + 2;          // Schnipsel "dreht" sich
      x.globalAlpha = Math.max(0, 1 - Math.max(0, t - 1.6) / 0.6);
      x.fillStyle = p.f; x.fillRect(Math.round(p.x), Math.round(p.y), Math.round(b), Math.round(p.g * .6));
    });
    if (t < 2.2) requestAnimationFrame(bild); else c.remove();
  })(anfang);
}

/* ---------- funkelnde Sterne im Hintergrund ---------- */
(function sterneStreuen() {
  const h = $("#sterne");
  if (!h) return;
  for (let i = 0; i < 46; i++) {
    const s = document.createElement("i");
    s.style.left = (Math.random() * 100).toFixed(1) + "%";
    s.style.top = (Math.random() * 88).toFixed(1) + "%";
    s.style.animationDelay = (Math.random() * 6).toFixed(2) + "s";
    s.style.animationDuration = (3 + Math.random() * 4).toFixed(2) + "s";
    if (Math.random() < .25) s.className = "gross";
    h.appendChild(s);
  }
})();

/* ---------- Eigener Name (auch in der Ersteinrichtung) ---------- */
function nameFenster() {
  const d = el(`<div class="formular"><p style="margin-top:0">Wie heißt du? So begrüßt dich die Dave Box – und so sehen dich deine Freunde im Netz.</p>
    <input class="eingabe" maxlength="24" autocomplete="off" spellcheck="false" placeholder="Dein Name"></div>`);
  const ein = $("input", d);
  ein.value = (zustand.einstellungen || {}).name || "";
  const speichern = async () => {
    const name = ein.value.trim();
    if (!name) { klang.fehler(); ein.focus(); return false; }
    try { zustand.einstellungen = await api("/api/einstellungen", { name }); }
    catch (e) { meldung("Dein Name", e.message, true); return false; }
  };
  const f = fenster({ titel: "Dein Name", inhalt: d, breite: 640, modal: true, id: "name", knoepfe: [
    { text: "Speichern", haupt: true, aktion: speichern }, { text: "Abbrechen" }] });
  ein.addEventListener("keydown", e => { if (e.key === "Enter") { e.stopPropagation(); speichern().then(r => { if (r !== false) f._schliessen(); }); } });
  setTimeout(() => ein.focus(), 60);
}

/* ---------- Einstellungen: grosse, freundliche Kacheln ---------- */
function einstellungenFenster() {
  const punkte = [
    ["ton", "Lautstärke", () => tonFenster()],
    ["anzeige", "Bildschirm", () => anzeigeFenster()],
    ["roehre", "Röhren-Look", () => roehreFenster()],
    ["wlan", "WLAN", () => wlanFenster()],
    ["bt", "Bluetooth", () => btFenster()],
    ["freunde", "Freunde-Netz", () => freundeFenster()],
    ["fernwartung", "Fernwartung", () => fernwartungFenster()],
    ["cd", "Cover suchen", () => coverFuerAlle()],
    ["sprache", "Sprache", () => spracheFenster()],
    ["update", "Updates", () => updateFenster()],
    ["ki", "KI-Helfer", () => kiFenster()],
    ["info", "Über Dave Box", () => MENUE_AKTIONEN.ueber()],
    ["erst", "Ersteinrichtung", () => ersteinrichtung.wiederholen()],
    ["funk", "Sprechfunk", () => funkFenster()],
    ["name", "Dein Name", () => nameFenster()],
  ];
  const d = el(`<div class="einstellungen"></div>`);
  punkte.forEach(([sym, text, aktion], i) => {
    const b = el(`<button class="einst-kachel"><img><span></span><small></small></button>`);
    $("img", b).src = SYMBOLE[sym] || (sym === "name" && SYMBOLE.freunde) || SYMBOLE.info;
    $("span", b).textContent = text;
    b.style.animationDelay = (i * 50) + "ms";
    b.onclick = () => { klang.klick(); f._schliessen(); aktion(); };
    // installiertes Desktop-Programm: Bildschirm, Funk, SSH und Updates regelt das Betriebssystem bzw. der Installer
    if (zustand.desktop && ["anzeige", "wlan", "bt", "fernwartung", "update", "erst"].includes(sym)) b.classList.add("versteckt");
    d.appendChild(b);
  });
  // kleine Zustandszeilen unter WLAN / Bluetooth / Lautstaerke
  const z = $$("small", d);
  z[0].textContent = (zustand.lautstaerke ?? 50) + " %";
  z[2].textContent = { aus: "scharf", echt: "Röhre", kraeftig: "Röhre kräftig" }[(zustand.einstellungen || {}).roehre] || "Röhre";
  if (zustand.wlan) z[3].textContent = !zustand.wlan.an ? "aus" : zustand.wlan.ssid || "nicht verbunden";
  if (zustand.bt) z[4].textContent = !zustand.bt.an ? "aus" : zustand.bt.verbunden ? zustand.bt.verbunden + " verbunden" : "an";
  z[5].textContent = "übers Internet";
  z[6].textContent = "SSH";
  z[7].textContent = "für alle Spiele";
  z[8].textContent = spracheName();
  z[9].textContent = "schaue nach …";
  updateKurz().then(t => { z[9].textContent = t; z[9].parentNode.classList.toggle("upd-punkt", updateHinweisDa()); }).catch(() => { z[9].textContent = "offline"; });
  z[1].textContent = "Drehung & Touch";
  z[10].textContent = "…";
  api("/api/ki").then(st => { z[10].textContent = st.angemeldet ? st.aktiv_name : "nicht angemeldet"; }).catch(() => { z[10].textContent = ""; });
  api("/api/anzeige").then(st => {
    if (!st.da) { z[1].textContent = "nicht verfügbar"; return; }
    const an = (st.anzeigen || []).filter(x => x.verbunden).map(x => x.art === "dsi" ? "DSI" : "HDMI");
    z[1].textContent = (an.join(" + ") || "kein Bild?") + ((st.touch || []).length ? " · Touch" : "");
  }).catch(() => {});
  api("/api/fernwartung").then(st => {
    z[6].textContent = !st.da ? "nicht verfügbar" : !st.laeuft ? "SSH aus" : st.ip ? "SSH · " + st.ip : "SSH an";
  }).catch(() => {});
  z[14].textContent = (zustand.einstellungen || {}).name || "noch keiner";
  z[14].classList.toggle("kein-tr", !!(zustand.einstellungen || {}).name);
  z[13].textContent = "…";
  api("/api/funk").then(st => {
    z[13].textContent = !st.an ? "aus" : st.modus === "dauer" ? "an · Dauersenden" : st.taste ? "an · " + st.taste.name : "an";
  }).catch(() => { z[13].textContent = ""; });
  api("/api/freunde").then(st => {
    const ok = (st.netze || []).filter(n => n.status === "OK").length;
    z[5].textContent = !st.da ? "nicht verfügbar" : ok ? `${ok} verbunden` : (st.netze || []).length ? "wartet …" : "übers Internet";
  }).catch(() => {});
  const f = fenster({ titel: "Einstellungen", inhalt: d, breite: 940, id: "einstellungen", knoepfe: [{ text: "Schließen" }] });
}
