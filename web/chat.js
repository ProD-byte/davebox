/* ================================================================ Nachrichten (Chat mit Freunden)
   Direkt von Box zu Box (Heimnetz und Freunde-Netze), Verlauf je Freund. Neue Nachricht: Hinweis unten rechts
   und Zaehler am Freunde-Knopf der Taskleiste. Server: /api/chat (server.py, lan.py chat_senden). */
"use strict";

// Sprechblase mit drei Punkten
SYMBOLE.chat = sprite([
  "................", "................", "..kkkkkkkkkkkk..", ".kwwwwwwwwwwwwk.", ".kwwwwwwwwwwwwk.", ".kwwbbwwbbwwbbk.",
  ".kwwbbwwbbwwbbk.", ".kwwwwwwwwwwwwk.", ".kwwwwwwwwwwwwk.", "..kkkkwwkkkkkk..", ".....kwk........", "....kwk.........",
  "...kk...........", "................", "................", "................"]);
MENUE_SYMBOLE.chat = "chat";
MENUE_AKTIONEN.chat = () => chatFenster();

const chatStand = { ungelesen: 0, zuletzt: null, erstes: true };

function chatZeit(s) {
  const d = new Date(s * 1000), heute = new Date();
  const uhr = d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  return d.toDateString() === heute.toDateString() ? uhr : d.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" }) + " " + uhr;
}

/* Hinweis unten rechts bei einer neuen Nachricht */
function chatHinweis(n) {
  const h = el(`<div class="live-hinweis chat-hinweis"><img class="sym"><div><b></b><small></small></div>
      <button class="knopf haupt">Antworten</button><button class="knopf live-zu" title="Schließen">✕</button></div>`);
  $("img", h).src = SYMBOLE.chat;
  $("b", h).textContent = n.box;
  $("small", h).textContent = n.text.length > 90 ? n.text.slice(0, 88) + " …" : n.text;
  const weg = () => { h.classList.add("geht"); setTimeout(() => h.remove(), 300); };
  $(".knopf.haupt", h).onclick = () => { klang.klick(); weg(); chatFenster(n.wer); };
  $(".live-zu", h).onclick = () => { klang.klick(); weg(); };
  $$(".chat-hinweis").forEach(x => x.remove());
  ($("#fenster-ebene") || document.body).appendChild(h);
  klang.erfolg && klang.erfolg();
  setTimeout(weg, 15000);
}

/* Ein Freund bietet seine KI an: erst nach „Annehmen“ gehen Fragen dorthin (bleibt stehen, bis entschieden) */
function kiAngebotHinweis(a) {
  if ($(`.ki-angebot[data-von="${a.ich}"]`)) return;
  const h = el(`<div class="live-hinweis chat-hinweis ki-angebot"><img class="sym"><div><b></b><small></small></div>
      <button class="knopf haupt">Annehmen</button><button class="knopf">Nein</button></div>`);
  h.dataset.von = a.ich;
  $("img", h).src = SYMBOLE.ki || SYMBOLE.chat;
  $("b", h).textContent = `${a.box} teilt die KI mit dir`;
  $("small", h).textContent = `Du kannst dann ${a.name || "die KI"} benutzen, ohne eigenen Zugang. Deine Fragen gehen an diese Box.`;
  const antwort = async ja => {
    klang.klick(); h.remove();
    try { await api("/api/ki/teilen", { aktion: "annehmen", von: a.ich, ja }); }
    catch (e) { meldung("KI teilen", e.message, true); }
    if (ja) meldung("KI teilen", `Ab jetzt hilft dir ${a.name || "die KI"} von ${a.box}, solange deren Box an ist.`);
  };
  $(".knopf.haupt", h).onclick = () => antwort(true);
  $$(".knopf", h)[1].onclick = () => antwort(false);
  ($("#fenster-ebene") || document.body).appendChild(h);
  klang.erfolg && klang.erfolg();
}

/* Zaehler am Freunde-Knopf der Taskleiste */
function chatZaehler() {
  const k = $("#live-freunde");
  if (!k) return;
  let z = $(".chat-zahl", k);
  if (!chatStand.ungelesen) { if (z) z.remove(); return; }
  if (!z) { z = el(`<em class="chat-zahl"></em>`); k.appendChild(z); }
  z.textContent = chatStand.ungelesen > 9 ? "9+" : chatStand.ungelesen;
}

(async function chatPruefen() {
  try {
    const st = await api("/api/chat");
    const n = st.neueste;
    const schl = n ? n.wer + n.id : null;
    const offen = $('.fenster[data-id="chat"]:not(.geht)');
    if (!chatStand.erstes && schl && schl !== chatStand.zuletzt && !(offen && offen._mit === n.wer)) chatHinweis(n);
    chatStand.zuletzt = schl;
    chatStand.erstes = false;
    chatStand.ungelesen = st.ungelesen;
    chatZaehler();
    (st.ki_angebote || []).forEach(kiAngebotHinweis);
  } catch (e) { /* naechstes Mal */ }
  setTimeout(chatPruefen, 3000);
})();

function chatFenster(mit) {
  const alt = $('.fenster[data-id="chat"]:not(.geht)');
  if (alt) { if (mit) alt._waehlen(mit); nachVorne(alt); return alt; }
  const d = el(`<div class="chat">
      <div class="chat-freunde"></div>
      <div class="chat-rechts">
        <div class="chat-kopf"><b></b><small></small></div>
        <div class="chat-verlauf"></div>
        <div class="chat-eingabe"><input class="eingabe" maxlength="500" placeholder="Nachricht schreiben …"><button class="knopf haupt">Senden</button></div>
      </div>
    </div>`);
  const f = fenster({ titel: "Nachrichten", inhalt: d, breite: 1080, id: "chat", knoepfe: [{ text: "Schließen" }] });
  const eingabe = $(".chat-eingabe input", d), senden = $(".chat-eingabe .knopf", d);
  let st = null, gewaehlt = mit || null;

  f._waehlen = wer => { gewaehlt = wer; f._mit = wer; laden(); setTimeout(() => eingabe.focus(), 50); };
  f._mit = gewaehlt;

  async function schicken() {
    const text = eingabe.value.trim();
    if (!text || !gewaehlt) return;
    klang.klick();
    senden.disabled = true;
    try { eingabe.value = ""; malen(await api("/api/chat", { aktion: "senden", an: gewaehlt, text })); }
    catch (e) { eingabe.value = text; meldung("Nachrichten", e.message, true); }
    senden.disabled = false;
    eingabe.focus();
  }
  senden.onclick = schicken;
  eingabe.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); schicken(); } });

  function malen(neu) {
    st = neu;
    const freunde = st.freunde || [];
    if (!gewaehlt && freunde.length) { gewaehlt = freunde[0].ich; f._mit = gewaehlt; }
    // Liste links
    const l = $(".chat-freunde", d);
    const schl = JSON.stringify(freunde.map(x => [x.ich, x.online, x.ungelesen, x.letzte]).concat([gewaehlt]));
    if (l.dataset.s !== schl) {
      l.dataset.s = schl;
      l.innerHTML = freunde.length ? "" : '<div class="lan-leer">Noch kein Freund online. Sobald eine andere Dave Box im Heimnetz oder Freunde-Netz an ist, steht sie hier.</div>';
      freunde.forEach(x => {
        const b = el(`<button class="chat-freund"><i></i><span><b></b><small></small></span><em></em></button>`);
        b.classList.toggle("an", x.online);
        b.classList.toggle("gewaehlt", x.ich === gewaehlt);
        $("b", b).textContent = x.box;
        $("small", b).textContent = x.letzte || (x.online ? "online" : "offline");
        $("em", b).textContent = x.ungelesen ? x.ungelesen : "";
        b.onclick = () => { klang.klick(); f._waehlen(x.ich); };
        l.appendChild(b);
      });
    }
    // Rechts: Gespraech
    const wer = freunde.find(x => x.ich === gewaehlt);
    $(".chat-kopf b", d).textContent = wer ? wer.box : "Nachrichten";
    $(".chat-kopf small", d).textContent = !wer ? "" : wer.online ? (wer.freunde ? "online · Freunde-Netz" : "online · Heimnetz")
      : "offline – Nachrichten gehen erst wieder, wenn die Box an ist";
    eingabe.disabled = senden.disabled = !(wer && wer.online);
    if (st.nachrichten) {
      const v = $(".chat-verlauf", d);
      const s2 = JSON.stringify(st.nachrichten.map(n => [n.id, n.ok]));
      if (v.dataset.s !== s2) {
        const unten = v.scrollHeight - v.scrollTop - v.clientHeight < 40;
        v.dataset.s = s2;
        v.innerHTML = st.nachrichten.length ? "" : '<div class="lan-leer">Noch keine Nachrichten. Schreib einfach los!</div>';
        st.nachrichten.forEach(n => {
          const z = el(`<div class="chat-blase"><span></span><small></small></div>`);
          z.classList.add(n.von === "ich" ? "ich" : "du");
          $("span", z).textContent = n.text;
          $("small", z).textContent = chatZeit(n.zeit) + (n.von === "ich" ? (n.ok === true ? " ✓" : n.ok === false ? " – nicht angekommen" : " …") : "");
          if (n.ok === false) z.classList.add("fehler");
          v.appendChild(z);
        });
        if (unten || v.dataset.erst !== "1") { v.scrollTop = v.scrollHeight; v.dataset.erst = "1"; }
      }
    }
  }

  async function laden() {
    try { malen(await api("/api/chat" + (gewaehlt ? "?mit=" + encodeURIComponent(gewaehlt) : ""))); }
    catch (e) { /* naechstes Mal */ }
  }
  async function auffrischen() {
    if (!document.body.contains(f) || f.classList.contains("geht")) return;
    await laden();
    if (!gewaehlt && st && st.freunde.length) await laden();
    setTimeout(auffrischen, 1500);
  }
  auffrischen();
  setTimeout(() => eingabe.focus(), 120);
  return f;
}
