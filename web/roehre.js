/* ================================================================ Roehrenmonitor
   Spiele wie auf einem alten Roehrenmonitor: Scanlines, Leuchten, leichte Woelbung.
   Die eigentliche Arbeit machen die CRT-Shader von DOSBox Staging; hier wird nur
   gewaehlt (fuer alle Spiele, pro Spiel unter "Bearbeiten" ueberschreibbar). */

const ROEHRE_STUFEN = [
  ["aus", "Scharf (ohne Röhre)", "Klare, scharfe Pixel wie auf einem heutigen Bildschirm."],
  ["echt", "Röhre (echter PC-Monitor)", "Wie damals: grobe Spiele bekommen Scanlines, hochauflösende bleiben scharf – genau wie am VGA-Monitor."],
  ["kraeftig", "Röhre kräftig (Arcade)", "Dicke Scanlines und Leuchtpunkte bei jedem Spiel – wie am Spielautomaten."],
];

// kleiner Roehrenmonitor fuer die Einstellungen
SYMBOLE.roehre = sprite([
  "................", ".kkkkkkkkkkkkkk.", ".kggggggggggggk.", ".kgkkkkkkkkkkgk.",
  ".kgkpcpcpcpcpkgk", ".kgkcpcpcpcpckgk", ".kgkpcyypcpcpkgk", ".kgkcpyycpcpckgk",
  ".kgkpcpcpcnnpkgk", ".kgkcpcpcpnnckgk", ".kgkkkkkkkkkkgk.", ".kggggggggggrgk.",
  ".kkkkkkkkkkkkkk.", "....kggggggk....", "...kkkkkkkkkk...", "................"]);

async function einstellungenLaden() {
  try { zustand.einstellungen = await api("/api/einstellungen"); } catch (e) { zustand.einstellungen = { roehre: "echt" }; }
  skalieren();   // Monitor-Gehaeuse ja/nein haengt an den Einstellungen
}
einstellungenLaden();

// kleine Pixel-Szene (160x100) als Vorschau
function roehreSzene(c) {
  c.width = 160; c.height = 100;
  const x = c.getContext("2d");
  const himmel = ["#14506a", "#1c6d8a", "#2f8fae", "#4fb0c8", "#7fd3ef"];
  himmel.forEach((f, i) => { x.fillStyle = f; x.fillRect(0, i * 12, 160, 12); });
  x.fillStyle = "#ffd23f"; x.fillRect(116, 14, 18, 18); x.fillStyle = "#ff8a1f"; x.fillRect(116, 28, 18, 4);
  x.fillStyle = "#3aa055";
  for (let i = 0; i < 160; i++) { const h = 62 + Math.round(Math.sin(i / 14) * 6 + Math.sin(i / 5) * 2); x.fillRect(i, h, 1, 100 - h); }
  x.fillStyle = "#2a7a3e"; x.fillRect(0, 82, 160, 18);
  // kleines Haus
  x.fillStyle = "#e2462b"; for (let i = 0; i < 12; i++) x.fillRect(20 + i, 52 - i, 24 - 2 * i, 1);
  x.fillStyle = "#f4f0e6"; x.fillRect(22, 52, 20, 16);
  x.fillStyle = "#14506a"; x.fillRect(26, 56, 5, 5); x.fillStyle = "#6f4a2a"; x.fillRect(34, 58, 5, 10);
  // Figur
  const fig = ["..kk..", ".kyyk.", ".kyyk.", "kbbbbk", ".bbbb.", ".b..b.", ".k..k."];
  fig.forEach((z, j) => [...z].forEach((p, i) => { if (p !== ".") { x.fillStyle = FARBEN[p]; x.fillRect(84 + i * 2, 66 + j * 2, 2, 2); } }));
  // Schrift
  if (typeof schreibe === "function") schreibe(x, "DAVE BOX", 50, 88, 1, "#ffd23f");
}

function roehreFenster() {
  const jetzt = (zustand.einstellungen || {}).roehre || "echt";
  const d = el(`<div><p style="margin-top:0">Wie sollen die Spiele aussehen? Gilt für alle Spiele – einzelne Spiele kannst du unter „Bearbeiten“ anders einstellen.</p>
    <div class="roehre-wahl"></div></div>`);
  const w = $(".roehre-wahl", d);
  ROEHRE_STUFEN.forEach(([k, titel, text], i) => {
    const b = el(`<button class="roehre-karte"><div class="roehre-gehaeuse"><div class="roehre-bild ${k}"><canvas></canvas></div><i class="roehre-led"></i></div>
      <b></b><small></small></button>`);
    roehreSzene($("canvas", b));
    $("b", b).textContent = titel; $("small", b).textContent = text;
    b.style.animationDelay = (i * 70) + "ms";
    b.classList.toggle("gewaehlt", k === jetzt);
    b.onclick = async () => {
      klang.schalter(k !== "aus");
      $$(".roehre-karte", w).forEach(x => x.classList.toggle("gewaehlt", x === b));
      try { zustand.einstellungen = await api("/api/einstellungen", { roehre: k }); }
      catch (e) { meldung("Bildschirm", e.message, true); }
    };
    w.appendChild(b);
  });
  const f = fenster({ titel: "Röhren-Look", inhalt: d, breite: 1060, id: "roehre", knoepfe: [{ text: "Fertig", haupt: true }] });
  // Monitor-Gehaeuse um die ganze Oberflaeche (links in der Knopfreihe)
  const zeile = el(`<div class="rahmen-zeile" title="Auf kleinen Displays ist es von selbst aus, damit alles groß bleibt."><b>Monitor-Gehäuse</b></div>`);
  zeile.appendChild(schalterElement(rahmenAn(), async an => {
    zustand.einstellungen = await api("/api/einstellungen", { rahmen: an ? "an" : "aus" });
    skalieren();
    return rahmenAn();
  }));
  $(".knopfreihe", f).prepend(zeile);
}
