/* ================================================================ Fernwartung (SSH)
   Zeigt, ob man sich vom PC aus per SSH auf die Dave Box einloggen kann.
   Eingerichtet wird SSH beim Bau des SD-Images (werkzeuge/pi_ssh_einrichten.sh):
   nur mit Schluessel, ohne Passwort. Hier gibt es nichts einzustellen – nur anzusehen. */

// kleiner Bildschirm mit Eingabezeile und ein Schluessel davor
SYMBOLE.fernwartung = sprite([
  "................", ".kkkkkkkkkkkkkk.", ".kppppppppppppk.", ".kpnpppppppppk..",
  ".kppnppppppppk..", ".kpnpppppppppk..", ".kppppnnnppppk..", ".kppppppppppppk.",
  ".kkkkkkkkkkkkkk.", "......kggk......", "....kkkkkkkk....", "................",
  "..kkk...........", ".kyyykkkkkkkk...", ".kyyyyyyyyyyyk..", "..kkk.....kk.k..."]);

function fernwartungFenster() {
  const d = el(`<div class="freunde fernwartung">
      <div class="lan-kopf"><img class="sym"><div><b>Fernwartung per SSH.</b>
        Damit kann man sich vom PC aus über das Heimnetz auf diese Dave Box einloggen – zum Beispiel,
        damit Claude hier nach dem Rechten sieht oder Neues einbaut.
        <span class="lan-tipp">Anmeldung nur mit dem Schlüssel des eingerichteten PCs – ein Passwort gibt es nicht.</span></div></div>
      <div class="freunde-box"></div>
    </div>`);
  $(".lan-kopf img", d).src = SYMBOLE.fernwartung;
  const f = fenster({ titel: "Fernwartung (SSH)", inhalt: d, breite: 860, id: "fernwartung", knoepfe: [{ text: "Schließen" }] });

  function malen(st) {
    const box = $(".freunde-box", d);
    if (!st.da) {
      box.innerHTML = `<div class="freunde-netz"><i class="freunde-lampe aus"></i><div class="freunde-text">
        <b>Nicht verfügbar</b><small>Fernwartung gibt es nur auf der Dave Box selbst, nicht in der Vorschau am PC.</small></div></div>`;
      return;
    }
    const ip = st.ip || "";
    box.innerHTML = `<div class="freunde-netz ${st.laeuft ? "gut" : "schlecht"}"><i class="freunde-lampe"></i>
        <div class="freunde-text"><b></b><small></small></div><span class="freunde-status"></span></div>
      <div class="freunde-adresse fern-befehl"><span>Am PC eingeben</span><code></code></div>
      <div class="fern-klein"></div>`;
    $("b", box).textContent = st.laeuft ? "SSH-Dienst läuft" : "SSH-Dienst ist aus";
    $(".freunde-text small", box).textContent = st.laeuft
      ? `Box-Name: ${st.name}` + (ip ? ` · Adresse im Heimnetz: ${ip}` : " · noch keine Netzwerk-Adresse")
      : "Er wird beim Einrichten des SD-Images eingeschaltet (pi_ssh_einrichten.sh).";
    $(".freunde-status", box).textContent = st.laeuft ? "bereit" : "aus";
    $("code", box).textContent = ip ? `ssh ${st.benutzer}@${ip}` : `ssh ${st.benutzer}@${st.name}.local`;
    teilbar($("code", box));
    const weitere = (st.adressen || []).filter(a => a !== ip);
    $(".fern-klein", box).textContent = (weitere.length ? `Weitere Adressen: ${weitere.join(", ")} · ` : "") +
      `Mit eingerichtetem Kurznamen am PC einfach: ssh davebox`;
  }

  async function auffrischen() {
    if (!document.body.contains(f) || f.classList.contains("geht")) return;
    try { malen(await api("/api/fernwartung")); } catch (e) { malen({ da: false }); }
    setTimeout(auffrischen, 3000);
  }
  auffrischen();
  return f;
}
