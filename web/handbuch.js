/* ================================================================ Handbuecher & Scans
   PDFs, alte DOS-Anleitungen (MANUAL.TXT, README …) und Bilder-Sammlungen (Handbuch-Scans,
   Coverscans, Disketten-Etiketten) zu einem Spiel ansehen. Ersetzt die einfache Ansicht aus app.js. */

const HB_ART = { pdf: ["PDF", "📕"], bilder: ["Bilder", "🖼"], text: ["Text", "📄"], html: ["Seite", "📄"] };

async function handbuchZeigen(s, name) {
  let liste;
  try { liste = await api(`/api/handbuecher?id=${encodeURIComponent(s.id)}`); }
  catch (e) { meldung("Handbuch", e.message, true); return; }
  if (!liste.length) { meldung("Handbuch", "Zu diesem Spiel ist (noch) kein Handbuch da."); return; }

  const d = el(`<div class="hb${liste.length > 1 ? "" : " einzeln"}">
      <div class="hb-liste"></div>
      <div class="hb-ansicht"></div>
    </div>`);
  let aktuell = null;
  const f = fenster({ titel: "Handbuch – " + s.name, inhalt: d, breite: 1240, id: "handbuch", knoepfe: [
    { text: "🗑 Entfernen", id: "weg", aktion: () => {
        if (!aktuell) return false;
        frage("Entfernen", `„${aktuell.titel}“ endgültig von der Dave Box löschen? Das lässt sich nicht rückgängig machen – über die Download-Seite kannst du es aber neu laden.`,
          "Löschen", async () => {
            try {
              const rest = await api("/api/handbuch/entfernen", { id: s.id, name: aktuell.name });
              await ladeSpiele();
              f._schliessen();
              if (rest.length) handbuchZeigen(zustand.spiele.find(x => x.id === s.id) || s);
            } catch (e) { meldung("Entfernen", e.message, true); }
          });
        return false; } },
    { text: "Schließen", haupt: true }] });
  const ansicht = $(".hb-ansicht", d);
  const url = n => `/handbuch/${encodeURIComponent(s.id)}/${n.split("/").map(encodeURIComponent).join("/")}`;
  let tasten = null;

  function zeige(e, knopf) {
    aktuell = e;
    $$(".hb-liste button", d).forEach(b => b.classList.toggle("an", b === knopf));
    ansicht.innerHTML = ""; tasten = null;
    if (e.art === "pdf") {
      const i = el(`<iframe class="hb-pdf"></iframe>`); i.src = url(e.name); ansicht.appendChild(i);
    } else if (e.art === "html") {
      // alte HTML-Anleitungen ohne Skripte anzeigen
      const i = el(`<iframe class="hb-pdf" sandbox></iframe>`); i.src = url(e.name); ansicht.appendChild(i);
    } else if (e.art === "text") {
      const p = el(`<pre class="hb-text">Lade …</pre>`); ansicht.appendChild(p);
      fetch(url(e.name)).then(r => r.text()).then(t => { p.textContent = t; }).catch(() => { p.textContent = "Konnte die Datei nicht lesen."; });
    } else {
      blaettern(e);
    }
  }

  function blaettern(e) {
    let nr = 0, gross = false;
    const b = el(`<div class="hb-bilder">
        <div class="hb-buehne"><img class="hb-seite" draggable="false"></div>
        <div class="hb-leiste">
          <button class="knopf hb-zurueck">◀</button>
          <span class="hb-nr kein-tr"></span>
          <button class="knopf hb-vor">▶</button>
          <span class="hb-tipp">Klick ins Bild: vergrößern</span>
        </div>
        <div class="hb-daumen"></div>
      </div>`);
    ansicht.appendChild(b);
    const img = $(".hb-seite", b), buehne = $(".hb-buehne", b), daumen = $(".hb-daumen", b);
    e.seiten.forEach((sname, i) => {
      const t = el(`<button class="hb-d kein-tr"><img loading="lazy"></button>`);
      $("img", t).src = url(e.name + sname); t.title = sname.replace(/\.[^.]+$/, "");
      t.onclick = () => { nr = i; male(); };
      daumen.appendChild(t);
    });
    function male() {
      img.src = url(e.name + e.seiten[nr]);
      $(".hb-nr", b).textContent = `${e.seiten[nr].replace(/\.[^.]+$/, "")} · ${nr + 1} / ${e.seiten.length}`;
      $(".hb-zurueck", b).disabled = nr === 0;
      $(".hb-vor", b).disabled = nr === e.seiten.length - 1;
      $$(".hb-d", b).forEach((t, i) => t.classList.toggle("an", i === nr));
      const akt = $$(".hb-d", b)[nr]; if (akt) akt.scrollIntoView({ block: "nearest", inline: "center" });
      buehne.scrollTop = 0; buehne.scrollLeft = 0;
    }
    const geh = r => { const n = Math.max(0, Math.min(e.seiten.length - 1, nr + r)); if (n !== nr) { nr = n; klang.klick(); male(); } };
    $(".hb-zurueck", b).onclick = () => geh(-1);
    $(".hb-vor", b).onclick = () => geh(1);
    img.onclick = () => { gross = !gross; buehne.classList.toggle("gross", gross); $(".hb-tipp", b).textContent = gross ? "Klick ins Bild: ganze Seite" : "Klick ins Bild: vergrößern"; };
    tasten = ev => {
      if (ev.key === "ArrowRight" || ev.key === "PageDown" || ev.key === " ") { geh(1); ev.preventDefault(); ev.stopPropagation(); }
      else if (ev.key === "ArrowLeft" || ev.key === "PageUp") { geh(-1); ev.preventDefault(); ev.stopPropagation(); }
    };
    male();
  }

  liste.forEach((e, i) => {
    const [artText, zeichen] = HB_ART[e.art] || ["", "📄"];
    const k = el(`<button><span class="hb-zeichen"></span><span class="hb-name"><b></b><small></small></span></button>`);
    $(".hb-zeichen", k).textContent = zeichen;
    $("b", k).textContent = e.titel;
    $("small", k).textContent = e.art === "bilder" ? `${e.seiten.length} Bilder` : `${artText} · ${Math.max(1, Math.round(e.groesse / 1024))} KB`;
    k.onclick = () => { klang.klick(); zeige(e, k); };
    $(".hb-liste", d).appendChild(k);
    if ((name && e.name === name) || (!name && i === 0)) setTimeout(() => zeige(e, k));
  });

  const taste = ev => { if (!document.body.contains(f)) { document.removeEventListener("keydown", taste, true); return; } if (tasten) tasten(ev); };
  document.addEventListener("keydown", taste, true);
  return f;
}

// Den Knopf "Handbuch" im Info-Fenster ("Rueckseite der Packung") setzt spielInfo in app.js selbst.
