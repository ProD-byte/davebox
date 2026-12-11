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
    zeit = setTimeout(pruefen, st && st.an ? 4000 : 30000);
  }
  setTimeout(pruefen, 1500);
  return { malen, pruefen };
})();

function zuschauFenster() {
  const d = el(`<div class="zuschau">
      <div class="lan-kopf"><img class="sym"><div><b>Freunde schauen dir live beim Spielen zu.</b>
        Schalte Zuschauen ein und schick deinen Freunden den Link. Sie öffnen ihn im Browser – am PC, Handy oder Tablet –
        und sehen und hören dein Spiel live. Bedienen können sie nichts.<span class="lan-tipp"> Zu sehen und zu hören ist nur das Spiel, nicht der Rest der Box. Den Ton schalten deine Freunde auf ihrer Seite mit „Ton an“ ein.</span></div></div>
      <div class="lan-firewall versteckt"><span>Die Windows-Firewall lässt Zuschauer noch nicht durch. Einmal freigeben (nur fürs Heimnetz):</span><button class="knopf haupt">Freigeben</button></div>
      <div class="zuschau-schalter"><i class="zuschau-lampe"></i><div><b class="zuschau-zustand"></b><small class="zuschau-zahl"></small></div>
        <button class="knopf haupt zuschau-knopf"></button></div>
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

  function malen(neu) {
    st = neu;
    d.classList.toggle("an", st.an);
    $(".zuschau-zustand", d).textContent = st.an ? "Zuschauen ist an" : "Zuschauen ist aus";
    $(".zuschau-zahl", d).textContent = !st.an ? "Niemand kann zuschauen."
      : st.zuschauer === 1 ? "1 Freund schaut gerade zu." : st.zuschauer ? `${st.zuschauer} Freunde schauen gerade zu.` : "Noch schaut niemand zu.";
    knopf.textContent = st.an ? "Ausschalten" : "Einschalten";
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
        const z = el(`<div class="zuschau-link"><div class="zuschau-wofuer"><b></b><small></small></div><code class="kein-tr"></code><button class="knopf">Kopieren</button></div>`);
        $("code", z).textContent = l;
        $("b", z).textContent = art === "freunde" ? "Freunde-Netz" : "Nur im selben WLAN";
        $("small", z).textContent = art === "freunde" ? "für Freunde woanders – diesen schicken" : "für Leute bei dir zu Hause";
        if (art === "heim" && mitFreunden) z.classList.add("neben");
        if (art === "freunde") z.classList.add("freunde");
        $("button", z).onclick = async e => {
          klang.klick();
          try { await navigator.clipboard.writeText(l); e.currentTarget.textContent = "Kopiert ✓"; }
          catch (err) { const r = document.createRange(); r.selectNodeContents($("code", z)); getSelection().removeAllRanges(); getSelection().addRange(r); }
        };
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
